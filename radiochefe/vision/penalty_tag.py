from __future__ import annotations

import logging
import re
import threading
import time

import numpy as np

from radiochefe.vision.results_reader import _norm

log = logging.getLogger(__name__)

ALCANCE = 16.0
ENTRADA_S = (0.3, 1.3)
EXCESSO_S = (1.0, 2.5, 4.5, 7.5, 11.0, 16.0, 22.0)
SEM_NADA_MIN = 3


def achar_nome(linhas, nome: str) -> list:
    partes = [p for p in re.split(r"\s+", nome.strip()) if len(_norm(p)) >= 3]
    if not partes:
        return []
    alvo = _norm(partes[-1])
    return [ln for ln in linhas if any(_norm(p) == alvo for p in re.split(r"[\s—–\-.|]+", ln.text)) and len(ln.text) <= 40]


def vermelho(img, ln) -> tuple[int, int, int, int] | None:
    h = max(ln.h, 8.0)
    x0 = int(ln.x + ln.w)
    y0, y1 = max(int(ln.y - 0.25 * h), 0), int(ln.y + 1.25 * h) + 1
    a = np.asarray(img.convert("RGB"))[y0:y1, x0:int(x0 + ALCANCE * h)].astype(np.int16)
    if not a.size:
        return None
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    verm = (r >= 150) & (r - g >= 80) & (r - b >= 60)
    cols = np.nonzero(verm.sum(axis=0) >= 1)[0]
    if not len(cols):
        return None
    for grupo in np.split(cols, np.nonzero(np.diff(cols) > max(2, 0.35 * h))[0] + 1):
        ini, fim = int(grupo[0]), int(grupo[-1]) + 1
        lin = np.nonzero(verm[:, ini:fim].any(axis=1))[0]
        alto, largo = int(lin[-1] - lin[0]) + 1, fim - ini
        cheio = verm[lin[0]:lin[-1] + 1, ini:fim].mean()
        if 0.4 * h <= alto <= 1.15 * h and 0.5 * h <= largo <= 2.8 * h and 0.12 <= cheio <= 0.8:
            return x0 + ini, y0 + int(lin[0]), x0 + fim, y0 + int(lin[-1]) + 1
    return None


def ler_letras(img, caixa: tuple[int, int, int, int], ocr) -> str | None:
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    x0, y0, x1, y1 = caixa
    a = np.asarray(img.convert("RGB").crop((x0 - 2, y0 - 2, x1 + 2, y1 + 2))).astype(np.int16)
    forca = np.clip((a[..., 0] - np.maximum(a[..., 1], a[..., 2])) * 2, 0, 255).astype(np.uint8)
    for alto in (48, 64, 36, 80):
        k = Image.fromarray(forca)
        k = ImageOps.invert(k.resize((max(1, round(k.width * alto / k.height)), alto), Image.LANCZOS))
        try:
            fonte = ImageFont.truetype("segoeui.ttf", round(alto * 0.9))
        except OSError:
            fonte = ImageFont.load_default()
        folha = Image.new("RGB", (k.width + 5 * alto + 80, alto + 80), "white")
        ImageDraw.Draw(folha).text((30, 40 + alto // 2), "Valor", font=fonte, fill="black", anchor="lm")
        folha.paste(k.convert("RGB"), (30 + 3 * alto, 40))
        texto = _norm(" ".join(ln.text for ln in ocr(folha, upscale=1))).replace("valor", "")
        if texto in ("dt", "ot", "d1", "di"):
            return "DT"
        if re.fullmatch(r"[0-9oq]{1,3}s", texto):
            return "0s"
    return None


def olhar(img, nome: str, ocr) -> tuple[bool, list[tuple[int, int, int, int]]]:
    achadas = achar_nome(ocr(img), nome)
    return bool(achadas), [c for ln in achadas if (c := vermelho(img, ln)) is not None]


class PenaltyTagReader:

    def __init__(self, process_names: tuple[str, ...]) -> None:
        self.process_names = process_names
        self._vez = threading.Lock()

    def start(self, nome: str, esperas: tuple[float, ...], fim) -> None:
        threading.Thread(target=self._run, args=(nome, esperas, fim), name="punicao-tabela", daemon=True).start()

    def _run(self, nome: str, esperas: tuple[float, ...], fim) -> None:
        try:
            from radiochefe.vision.screen_ocr import ocr

            with self._vez:
                fim(*self._procurar(nome, esperas, time.monotonic(), self._foto, ocr))
        except Exception:  # noqa: BLE001 - ler a tela nunca derruba o rádio
            log.exception("Não consegui olhar a punição na tabela")

    def _foto(self):
        from radiochefe.vision.screen_ocr import capture, find_game_window, window_client_rect

        hwnd = find_game_window(self.process_names)
        rect = window_client_rect(hwnd) if hwnd else None
        return capture(rect) if rect else None

    @staticmethod
    def _procurar(nome, esperas, inicio, foto, ocr) -> tuple[bool | None, str | None]:
        limpas, algum, antes = 0, False, []
        for espera in esperas:
            time.sleep(max(0.0, espera - (time.monotonic() - inicio)))
            img = foto()
            if img is None:
                break
            tem_nome, caixas = olhar(img, nome, ocr)
            for c in caixas:
                if any(abs(c[0] - a[0]) <= 4 and abs(c[2] - a[2]) <= 4 for a in antes):
                    return True, ler_letras(img, c, ocr)
            if tem_nome:
                antes, algum, limpas = caixas, algum or bool(caixas), limpas + (not caixas)
        return (False if limpas >= SEM_NADA_MIN and not algum else None), None
