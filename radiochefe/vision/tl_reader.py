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
_EVITAR = ("volta", "lap", "posic", "pos ", "pos.", "marcha", "gear", "km", "setor", "sector", "tempo")
_FAVOR = ("limite", "pista", "aviso", "track", "advert", "corte", "fora", "exced")


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def parse_limit(lines: list[str], count: int) -> int | None:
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


class TrackLimitReader:

    def __init__(self, process_names: tuple[str, ...], on_limit, pasta: Path = PASTA_AMOSTRAS) -> None:
        self.process_names = process_names
        self.on_limit = on_limit
        self.pasta = pasta
        self._ocupado = threading.Lock()

    def start(self, count: int) -> None:
        if not self._ocupado.acquire(blocking=False):
            return
        threading.Thread(target=self._run, args=(count,), name="limite-tela", daemon=True).start()

    def _run(self, count: int) -> None:
        try:
            from radiochefe.vision.screen_ocr import capture, find_game_window, ocr, window_client_rect

            ultimo = None
            inicio = time.monotonic()
            for espera in TENTATIVAS_S:
                time.sleep(max(0.0, espera - (time.monotonic() - inicio)))
                hwnd = find_game_window(self.process_names)
                rect = window_client_rect(hwnd) if hwnd else None
                if not rect:
                    return
                img = capture(rect)
                linhas = [ln.text for ln in ocr(img)]
                ultimo = (img, linhas)
                m = parse_limit(linhas, count)
                if m is not None:
                    self.on_limit(m, next((x for x in linhas if _FRACAO.search(_norm(x))), ""))
                    return
            if ultimo is not None:
                self._amostra(*ultimo, count)
        except Exception:  # noqa: BLE001 - ler a tela nunca derruba o rádio
            log.exception("Não consegui ler o limite de pista na tela")
        finally:
            self._ocupado.release()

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
