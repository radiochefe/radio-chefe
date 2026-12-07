from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable

import numpy as np

_VALOR = re.compile(r"(?<!\d)(\d{1,3})\s*[.,:]\s*(\d{2})(?!\d)")
MAX_S = 600.0


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if c.isalnum())


def valor(texto: str) -> float | None:
    m = _VALOR.search(re.sub("[OoQ]", "0", texto))
    s = int(m.group(1)) + int(m.group(2)) / 100 if m else 0.0
    return s if 0 < s <= MAX_S else None


def _etiqueta(a: np.ndarray, x0: int, y: float, h: float) -> tuple[int, int, int, int] | None:
    y0, y1 = max(int(y - 0.9 * h), 0), min(int(y + 0.9 * h) + 1, a.shape[0])
    faixa = a[y0:y1, x0:].astype(np.int16)
    if not faixa.size:
        return None
    r, g, b = faixa[..., 0], faixa[..., 1], faixa[..., 2]
    verm = (r >= 140) & (r - g >= 80) & (r - b >= 80)
    col = np.concatenate(([False], verm.mean(axis=0) >= 0.25, [False]))
    d = np.diff(col.astype(np.int8))
    for ini, fim in reversed(list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0], strict=True))):
        if 2.0 * h <= fim - ini <= 9.0 * h:
            lin = np.nonzero(verm[:, ini:fim].mean(axis=1) >= 0.25)[0]
            if len(lin) >= 0.8 * h:
                return x0 + int(ini), y0 + int(lin[0]), x0 + int(fim), y0 + int(lin[-1]) + 1
    return None


def _ler_etiqueta(img, caixa: tuple[int, int, int, int], ocr: Callable) -> float | None:
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    x0, y0, x1, y1 = caixa
    m = max(1, (y1 - y0) // 8)
    c = img.crop((x0 + m, y0 + m, x1 - m, y1 - m)).convert("RGB").getchannel("G")
    votos: list[float] = []
    for alto in (40, 56, 72, 90, 34, 48, 64, 80, 104):
        k = c.resize((max(1, round(c.width * alto / c.height)), alto), Image.LANCZOS)
        k = ImageOps.invert(ImageOps.autocontrast(k, cutoff=(20, 1)))
        corpo = round(alto * 0.62)
        try:
            fonte = ImageFont.truetype("segoeui.ttf", corpo)
        except OSError:
            fonte = ImageFont.load_default()
        folha = Image.new("RGB", (k.width + 4 * corpo + 80, alto + 80), "white")
        ImageDraw.Draw(folha).text((30, 40 + alto // 2), "Valor", font=fonte, fill="black", anchor="lm")
        folha.paste(k.convert("RGB"), (30 + 3 * corpo, 40))
        v = valor(" ".join(ln.text for ln in ocr(folha, upscale=1)).replace("Valor", ""))
        if v is not None:
            if v in votos:
                return v
            votos.append(v)
    return votos[0] if len(votos) == 1 else None


def ler_punicoes(img, linhas, nomes: Iterable[str], ocr: Callable | None = None) -> dict[str, float]:
    if ocr is None:
        from radiochefe.vision.screen_ocr import ocr
    por_nome = {_norm(n): n for n in nomes if len(_norm(n)) >= 3}
    achados = [(ln, por_nome[_norm(ln.text)]) for ln in linhas if _norm(ln.text) in por_nome]
    if len(achados) < 2:
        return {}
    a = np.asarray(img.convert("RGB"))
    out: dict[str, float] = {}
    for ln, nome in achados:
        caixa = _etiqueta(a, int(ln.x + ln.w), ln.y + ln.h / 2, ln.h)
        v = _ler_etiqueta(img, caixa, ocr) if caixa else None
        if v is not None:
            out[nome] = v
    return out
