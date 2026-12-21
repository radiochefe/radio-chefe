from __future__ import annotations

import base64
import zlib
from functools import lru_cache

import numpy as np
from PIL import Image

W = 60
ALTO, LARGO, AVANCO = 22, 14, 13.6
JANELA = 46
BRANCO = 0.8
FOLGA = 6
SOBE = (-1.13, -0.53)

_ALGARISMOS = (
    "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"
)


@lru_cache(maxsize=4)
def _moldes(w: int) -> np.ndarray:
    dig = np.frombuffer(zlib.decompress(base64.b64decode("".join(_ALGARISMOS))), dtype=np.uint8).reshape(10, ALTO, LARGO)
    out = []
    for n in range(101):
        s, m = str(n), np.zeros((ALTO, JANELA), dtype=np.float32)
        for i, ch in enumerate(s):
            x = round(JANELA / 2 + (i - (len(s) - 1) / 2) * AVANCO - LARGO / 2)
            m[:, x:x + LARGO] = np.maximum(m[:, x:x + LARGO], dig[int(ch)])
        pequeno = Image.fromarray(m).resize((max(4, round(JANELA * w / W)), max(4, round(ALTO * w / W))), Image.Resampling.BOX)
        m = np.array(pequeno.resize((JANELA, ALTO), Image.Resampling.BICUBIC))
        m -= m.mean()
        out.append(m.ravel() / np.linalg.norm(m))
    return np.stack(out, axis=1)


def semelhanca(img: np.ndarray, x: float, y: float, w: float) -> np.ndarray | None:
    lx, ly = (JANELA / 2 + FOLGA) * w / W, (ALTO / 2 + FOLGA) * w / W
    caixa = (x - lx, y - ly, x + lx, y + ly)
    if caixa[0] < 0 or caixa[1] < 0 or caixa[2] > img.shape[1] or caixa[3] > img.shape[0]:
        return None
    x0, y0 = int(caixa[0]), int(caixa[1])
    claro = Image.fromarray(img[y0:int(caixa[3]) + 2, x0:int(caixa[2]) + 2].min(axis=2).astype(np.uint8))
    caixa = (caixa[0] - x0, caixa[1] - y0, min(caixa[2] - x0, claro.width), min(caixa[3] - y0, claro.height))
    p = np.asarray(claro.resize((JANELA + 2 * FOLGA, ALTO + 2 * FOLGA), Image.Resampling.BICUBIC, box=caixa), dtype=np.float32)
    p = np.maximum(p, BRANCO * np.percentile(p[FOLGA:-FOLGA, 2 * FOLGA:-2 * FOLGA], 96))
    v = np.lib.stride_tricks.sliding_window_view(p, (ALTO, JANELA)).reshape(-1, ALTO * JANELA)
    v = v - v.mean(axis=1, keepdims=True)
    v = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-3)
    return (v @ _moldes(round(w))).max(axis=0)
