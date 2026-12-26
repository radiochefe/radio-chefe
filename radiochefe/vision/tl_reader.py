from __future__ import annotations

import logging
import re
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

PASTA_AMOSTRAS = Path("data/logs/limite_tela")
TENTATIVAS_S = (0.25, 0.9, 1.6)
_FRACAO = re.compile(r"(?<!\d)(\d{1,2})\s*(?:/|de)\s*(\d{1,2})(?!\d)")
_PENA = re.compile(r"(\d{1,2})\s*:\s*([\do]{2})\s*[.,]\s*[\do]{3}\s*(?:de|of)?\s*pen")
_ULTIMO = re.compile(r"aviso final|final warning")
_EVITAR = ("volta", "lap", "posic", "pos ", "pos.", "marcha", "gear", "km", "setor", "sector", "tempo")
_FAVOR = ("limite", "pista", "aviso", "track", "advert", "corte", "fora", "exced")


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def parse_limit(lines: list[str], count: int) -> int | None:
    if any(_ULTIMO.search(_norm(x)) for x in lines):
        return count
    melhor: tuple[int, int] | None = None
    for linha in lines:
        n = _norm(linha)
        favor = any(p in n for p in _FAVOR)
        if not favor and any(p in n for p in _EVITAR):
            continue
        for a, b in _FRACAO.findall(n):
            na, mb = int(a), int(b)
            if not (1 <= mb <= 30) or na < 1:
                continue
            pontos = (2 if favor else 0) + (2 if na == count else 0)
            if pontos < 2 or (not favor and na != count):
                continue
            if melhor is None or pontos > melhor[0]:
                melhor = (pontos, mb)
    return melhor[1] if melhor else None


def parse_penalty(lines: list[str]) -> float | None:
    for linha in lines:
        m = _PENA.search(_norm(linha))
        if m:
            s = int(m.group(1)) * 60 + int(m.group(2).replace("o", "0"))
            if 0 < s <= 600:
                return float(s)
    return None


class TrackLimitReader:

    def __init__(self, process_names: tuple[str, ...], on_limit, pasta: Path = PASTA_AMOSTRAS,
                 on_penalty=None) -> None:
        self.process_names = process_names
        self.on_limit = on_limit
        self.on_penalty = on_penalty
        self.pasta = pasta
        self._ocupado = threading.Lock()

    def start(self, count: int) -> None:
        if not self._ocupado.acquire(blocking=False):
            return
        threading.Thread(target=self._run, args=(count,), name="limite-tela", daemon=True).start()

    def _run(self, count: int) -> None:
        try:
            from radiochefe.vision.screen_ocr import capture, find_game_window, ocr, window_client_rect

            ultimo, limite, punicao = None, None, None
            inicio = time.monotonic()
            for espera in TENTATIVAS_S:
                time.sleep(max(0.0, espera - (time.monotonic() - inicio)))
                hwnd = find_game_window(self.process_names)
                rect = window_client_rect(hwnd) if hwnd else None
                if not rect:
                    return
                img = capture(rect)
                lidas = ocr(img)
                linhas = [ln.text for ln in lidas]
                if limite is None and parse_limit(linhas, count) is None:
                    linhas += self._de_perto(img, lidas, ocr)
                ultimo = (img, linhas)
                if limite is None:
                    limite = parse_limit(linhas, count)
                    if limite is not None:
                        self.on_limit(limite, next((x for x in linhas if _FRACAO.search(_norm(x))), ""))
                if punicao is None and self.on_penalty is not None:
                    punicao = parse_penalty(linhas)
                    if punicao is not None:
                        self.on_penalty(punicao)
                if punicao is not None or (limite is not None and count <= limite):
                    return
            if ultimo is not None and limite is None:
                self._amostra(*ultimo, count)
        except Exception:  # noqa: BLE001 - ler a tela nunca derruba o rádio
            log.exception("Não consegui ler o limite de pista na tela")
        finally:
            self._ocupado.release()

    @staticmethod
    def _de_perto(img, lidas: list, ocr) -> list[str]:
        ln = next((x for x in lidas if "limite" in _norm(x.text) or "track limit" in _norm(x.text)), None)
        if ln is None or not getattr(ln, "w", 0):
            return []
        caixa = (max(int(ln.x - 0.8 * ln.w), 0), max(int(ln.y - 4 * ln.h), 0),
                 min(int(ln.x + 1.8 * ln.w), img.width), min(int(ln.y + 6 * ln.h), img.height))
        return [f"limite {x.text}" if _FRACAO.search(x.text) and not any(p in _norm(x.text) for p in _EVITAR) else x.text
                for x in ocr(img.crop(caixa), upscale=3.0)]

    def _amostra(self, img, linhas: list[str], count: int) -> None:
        del img
        try:
            self.pasta.mkdir(parents=True, exist_ok=True)
            base = self.pasta / f"{datetime.now():%Y-%m-%d_%H%M%S}_aviso{count}"
            base.with_suffix(".txt").write_text("\n".join(linhas), encoding="utf-8")
            for p in sorted(self.pasta.glob("*.txt"))[:-6]:
                p.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            log.exception("Não consegui guardar a amostra do limite de pista")
