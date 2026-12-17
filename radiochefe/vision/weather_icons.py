from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cache

import numpy as np

from radiochefe.vision.screen_ocr import OcrLine

CLIMAS = ("claro", "levemente_nublado", "parcialmente_nublado", "totalmente_nublado", "encoberto", "chuva_fina", "chuva",
          "temporal", "tempestade", "neblina", "neblina_chuva", "neblina_pesada", "neblina_pesada_chuva", "enevoado",
          "aleatorio")
LADO = 32
FOLGA = 3
PARECIDO = 0.75
MARGEM = 0.12
CONTRASTE = 70
PROGRESSAO_DY = 80.0
CELULA, PASSO, CELULA_DX, CELULA_DY = 50.0, 52.0, -7.5, 21.0
MAX_CLIMAS = 4

_MODELOS = (
    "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"
)


@dataclass
class Coluna:
    titulo: OcrLine
    escala: float


@cache
def modelos() -> np.ndarray:
    from PIL import Image

    tira = np.asarray(Image.open(io.BytesIO(base64.b64decode("".join(_MODELOS)))).convert("L"), dtype=np.float32)
    return np.stack([_normaliza(tira[:, i * LADO:(i + 1) * LADO]) for i in range(len(CLIMAS))])


def _normaliza(a: np.ndarray) -> np.ndarray:
    a = a - a.mean()
    n = float(np.sqrt((a * a).sum()))
    return a / n if n else a


def reconhece(recorte) -> str | None:
    from PIL import Image

    lado = LADO + 2 * FOLGA
    a = np.asarray(recorte.convert("L").resize((lado, lado), Image.LANCZOS), dtype=np.float32)
    notas = np.full(len(CLIMAS), -1.0)
    for dy in range(2 * FOLGA + 1):
        for dx in range(2 * FOLGA + 1):
            janela = _normaliza(a[dy:dy + LADO, dx:dx + LADO])
            notas = np.maximum(notas, (modelos() * janela).sum(axis=(1, 2)))
    ordem = np.argsort(notas)
    if notas[ordem[-1]] < PARECIDO or notas[ordem[-1]] - notas[ordem[-2]] < MARGEM:
        return None
    return CLIMAS[int(ordem[-1])]


def _vazio(recorte) -> bool:
    a = np.asarray(recorte.convert("L"), dtype=np.float32)
    return bool(np.percentile(a, 97) - np.median(a) < CONTRASTE)


def colunas(lines: list[OcrLine], altura: int) -> list[Coluna]:
    out = []
    for ln in lines:
        if SequenceMatcher(None, ln.text.strip().lower(), "clima").ratio() < 0.8:
            continue
        baixo = [o.y - ln.y for o in lines if abs(o.x - ln.x) <= 12 * altura / 1080 and o.y > ln.y
                 and SequenceMatcher(None, o.text.strip().lower(), "progressão do clima").ratio() >= 0.8]
        if baixo and 0.8 <= min(baixo) / (PROGRESSAO_DY * altura / 1080) <= 1.25:
            out.append(Coluna(ln, min(baixo) / PROGRESSAO_DY))
    return out


def le_climas(img, coluna: Coluna) -> tuple[str, ...] | None:
    e, sobra = coluna.escala, CELULA * FOLGA / LADO
    out: list[str] = []
    for k in range(MAX_CLIMAS):
        x = coluna.titulo.x + (CELULA_DX + k * PASSO) * e
        y = coluna.titulo.y + CELULA_DY * e
        dentro = img.crop((round(x), round(y), round(x + CELULA * e), round(y + CELULA * e)))
        if _vazio(dentro):
            break
        nome = reconhece(img.crop((round(x - sobra * e), round(y - sobra * e),
                                   round(x + (CELULA + sobra) * e), round(y + (CELULA + sobra) * e))))
        if nome is None:
            return None
        out.append(nome)
    return tuple(out) or None
