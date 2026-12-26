from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from radiochefe.vision.session_rules import SessionRules, missing_values, parse, parse_value, read_weather

log = logging.getLogger(__name__)

POLL_S = 3.0
NEW_SETUP_AFTER_S = 15 * 60


class RulesWatcher:
    def __init__(self, process_names: tuple[str, ...], in_menu: Callable[[], bool],
                 on_rules: Callable[[SessionRules], None] | None = None,
                 on_new_setup: Callable[[list[str]], None] | None = None) -> None:
        self.process_names = process_names
        self.in_menu = in_menu
        self.on_rules = on_rules
        self.on_new_setup = on_new_setup
        self.on_tela: Callable | None = None
        self.rules = SessionRules()
        self._last_screen: set[str] = set()
        self._anotou = False
        self.last_read_at = 0.0
        self.race_happened = False
        self.sala_desde: float | None = None
        self.sessao_desde = 0.0
        self._corrida_em = 0.0
        self._lido_em: dict[str, float] = {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="regras", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def mark_race(self) -> None:
        self.race_happened = True
        self._corrida_em = time.monotonic()

    def read_once(self) -> SessionRules | None:
        from radiochefe.vision.screen_ocr import capture, find_game_window, ocr, window_client_rect

        hwnd = find_game_window(self.process_names)
        rect = window_client_rect(hwnd) if hwnd else None
        if not rect:
            return None
        img = capture(rect)
        lines = ocr(img)
        if self.on_tela:
            self.on_tela(img, lines)
        found = parse(lines)
        self._retry_missing(img, lines, found)
        read_weather(img, lines, found)
        self._anota_leitura_pela_metade(lines, found)
        if not found.known():
            return None
        return self.accept(found)

    def _anota_leitura_pela_metade(self, lines, found: SessionRules) -> None:
        if self._anotou or found.mandatory_pit is not None or found.practice_weather is None:
            return
        self._anotou = True
        log.info("Tela Sessões lida pela metade: %s", " | ".join(f"{ln.x:.0f},{ln.y:.0f} {ln.text}" for ln in lines[:90]))

    def accept(self, found: SessionRules) -> SessionRules:
        now = time.monotonic()
        screen = found.present()
        conflicts = self.rules.conflicts(found, same_screen=screen == self._last_screen)
        ainda_nela = self.race_happened and self.sala_desde is not None and self.sessao_desde <= self._corrida_em
        nova_corrida = self.race_happened and not ainda_nela
        if nova_corrida or now - self.last_read_at > NEW_SETUP_AFTER_S or conflicts:
            fica = SessionRules()
            if not nova_corrida and self.sala_desde is not None:
                for nome in self.rules.present():
                    if self._lido_em.get(nome, 0.0) >= self.sala_desde:
                        setattr(fica, nome, getattr(self.rules, nome))
                fica.raw = {k: v for k, v in self.rules.raw.items() if getattr(fica, k, None) is not None}
            if conflicts and not fica.known() and self.on_new_setup:
                self.on_new_setup(conflicts)
            self.rules = fica
            if nova_corrida:
                self.race_happened = False
        self._last_screen = screen
        self.rules.merge(found)
        self._lido_em.update(dict.fromkeys(screen, now))
        self.last_read_at = now
        if self.on_rules:
            self.on_rules(self.rules)
        return found

    @staticmethod
    def _retry_missing(img, lines, found: SessionRules) -> None:
        for name, kind, ln in missing_values(lines, found):
            h = max(ln.h, 12)
            boxes = [(ln.x - 10, ln.y + h * 0.8, ln.x + max(ln.w, 160), ln.y + h * 2.6),
                     (ln.x + ln.w + 10, ln.y - h * 0.4, ln.x + ln.w + 480, ln.y + h * 1.4)]
            for x0, y0, x1, y1 in boxes:
                box = (max(int(x0), 0), max(int(y0), 0), min(int(x1), img.width), min(int(y1), img.height))
                if box[2] - box[0] < 8 or box[3] - box[1] < 6:
                    continue
                v = RulesWatcher._read_value(img.crop(box), name, kind)
                if v is not None:
                    setattr(found, name, v)
                    found.raw[name] = str(v)
                    break

    @staticmethod
    def _read_value(crop, name: str, kind: str):
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont

        from radiochefe.vision.screen_ocr import ocr

        g = np.asarray(crop.convert("L")).astype(int)
        ys, xs = np.nonzero(np.abs(g - np.median(g)) > 40)
        if xs.size == 0:
            return None
        tight = crop.crop((max(int(xs.min()) - 4, 0), 0, int(xs.max()) + 5, crop.height))
        bright = tuple(int(c) for c in crop.getpixel((int(xs[0]), int(ys[0]))))
        for piece, scale in ((tight, 1), (crop, 2), (tight, 2)):
            c = piece.resize((piece.width * scale, piece.height * scale), Image.LANCZOS) if scale > 1 else piece
            canvas = Image.new("RGB", (c.width + 260, c.height + 80), c.getpixel((0, 0)))
            try:
                font = ImageFont.truetype("segoeui.ttf", int(14 * scale))
            except OSError:
                font = ImageFont.load_default()
            ImageDraw.Draw(canvas).text((30, 40 + c.height // 2 - int(10 * scale)), "Valor", font=font, fill=bright)
            canvas.paste(c, (30 + int(48 * scale) + 20, 40))
            for o in ocr(canvas, upscale=1):
                text = o.text.replace("Valor", "").strip()
                v = parse_value(name, kind, text) if text else None
                if v is not None:
                    return v
        return None

    def _run(self) -> None:
        while not self._stop.wait(POLL_S):
            try:
                if self.in_menu():
                    self.read_once()
            except Exception:  # noqa: BLE001 - falha de leitura de tela nunca derruba o programa
                log.exception("Falha ao ler a tela do jogo")
