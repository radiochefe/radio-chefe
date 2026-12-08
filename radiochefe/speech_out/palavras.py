from __future__ import annotations

import numpy as np

PASSO = 0.01
PAUSA_MIN = 0.12
PESO_PAUSA = 2.0


def _silencios(som: np.ndarray) -> list[tuple[int, int]]:
    bordas = np.flatnonzero(np.diff(som.astype(np.int8)))
    return [(int(a) + 1, int(b) + 1) for a, b in zip(bordas[:-1], bordas[1:], strict=True) if not som[a + 1]]


def _fins_de_frase(pausas: list[tuple[int, int]], som: np.ndarray, pesos: list[int]) -> list[tuple[int, int]]:
    falado = np.cumsum(som)
    alvo = np.cumsum(pesos)[:-1] / sum(pesos) * falado[-1]
    melhor: list[tuple[float, list[int]]] = [(0.0, [])] * len(pausas)
    for k, x in enumerate(alvo):
        novo: list[tuple[float, list[int]]] = []
        for j, (a, b) in enumerate(pausas):
            antes = min(melhor[:j], default=(np.inf, [])) if k else (0.0, [])
            novo.append((antes[0] + abs(falado[a] - x) - PESO_PAUSA * (b - a), [*antes[1], j]))
        melhor = novo
    return [pausas[j] for j in min(melhor)[1]] if len(alvo) else []


def tempos(palavras: list[str], audio: np.ndarray, sr: int) -> list[float]:
    n = int(sr * PASSO)
    quadros = audio[:audio.size // n * n].reshape(-1, n)
    if not palavras or not len(quadros):
        return []
    forca = np.sqrt((quadros.astype(np.float64) ** 2).mean(axis=1))
    som = forca > 0.03 * forca.max()
    if not som.any():
        return []
    ini, fim = int(np.flatnonzero(som)[0]), int(np.flatnonzero(som)[-1]) + 1

    frases: list[list[str]] = [[]]
    for p in palavras:
        frases[-1].append(p)
        if p.rstrip("\"”')")[-1:] in (".", "!", "?"):
            frases.append([])
    frases = [f for f in frases if f]
    pausas = [s for s in _silencios(som) if (s[1] - s[0]) * PASSO >= PAUSA_MIN]
    if len(pausas) >= len(frases) - 1:
        maiores = _fins_de_frase(pausas, som, [sum(len(p) + 1 for p in f) for f in frases])
    else:
        frases, maiores = [palavras], []
    trechos = list(zip([ini] + [b for _, b in maiores], [a for a, _ in maiores] + [fim], strict=True))

    saida: list[float] = []
    for frase, (a, b) in zip(frases, trechos, strict=True):
        falado = np.flatnonzero(som[a:b]) + a
        pesos = np.array([len(p) + 1 for p in frase], float)
        antes = np.concatenate([[0.0], np.cumsum(pesos)[:-1]]) / pesos.sum()
        saida += [float(falado[min(int(x * falado.size), falado.size - 1)]) * PASSO for x in antes]
    return [round(t, 2) for t in saida + [fim * PASSO]]
