from __future__ import annotations

import logging
import re
import threading
import time
import unicodedata

log = logging.getLogger(__name__)

TENTATIVAS_S = (0.2, 0.8, 1.5, 2.5)
_LIMITE = re.compile(r"(\d{2,3})\s*km\s*/?\s*h", re.I)
_FAVOR = ("pit", "box", "limit", "veloc")
_EVITAR = ("volta", "lap", "posic", "pos ", "pos.", "marcha", "gear", "setor", "sector", "tempo", "combust", "fuel")


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def parse_pit_limit(lines: list[str]) -> int | None:
    melhor: tuple[int, int] | None = None
    for linha in lines:
        n = _norm(linha)
        if any(p in n for p in _EVITAR):
            continue
        favor = any(p in n for p in _FAVOR)
        for m in _LIMITE.finditer(linha):
            v = int(m.group(1))
            if not (20 <= v <= 300):
                continue
            pontos = 2 if favor else 1
            if melhor is None or pontos > melhor[0]:
                melhor = (pontos, v)
    return melhor[1] if melhor else None


class PitLimitReader:

    def __init__(self, process_names: tuple[str, ...], on_limit) -> None:
        self.process_names = process_names
        self.on_limit = on_limit
        self._ocupado = threading.Lock()

    def start(self) -> None:
        if not self._ocupado.acquire(blocking=False):
            return
        threading.Thread(target=self._run, name="limite-pit", daemon=True).start()

    def _run(self) -> None:
        try:
            from radiochefe.vision.screen_ocr import capture, find_game_window, ocr, window_client_rect

            inicio = time.monotonic()
            for espera in TENTATIVAS_S:
                time.sleep(max(0.0, espera - (time.monotonic() - inicio)))
                hwnd = find_game_window(self.process_names)
                rect = window_client_rect(hwnd) if hwnd else None
                if not rect:
                    return
                img = capture(rect)
                linhas = [ln.text for ln in ocr(img)]
                v = parse_pit_limit(linhas)
                if v is not None:
                    self.on_limit(v)
                    return
        except Exception:  # noqa: BLE001 - ler a tela nunca derruba o rádio
            log.exception("Não consegui ler o limite do pit na tela")
        finally:
            self._ocupado.release()
