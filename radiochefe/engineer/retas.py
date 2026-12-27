from __future__ import annotations

from collections.abc import Sequence

import numpy as np

PASSO_M = 5.0
RETA_MIN_M = 250.0
RETAS_MIN_M = 600.0
NO_FUNDO = 0.97
FOLGA = 1.15
TROCA_DE_MARCHA_M = 30.0
PONTO_M = 4.0

Volta = list[tuple[float, float, float]]


class VoltaGravada:

    def __init__(self) -> None:
        self.pontos: Volta = []

    def ponto(self, metro: float | None, velocidade: float | None, acelerador: float | None) -> None:
        if metro is None or velocidade is None or acelerador is None:
            return
        if not self.pontos or metro - self.pontos[-1][0] >= PONTO_M:
            self.pontos.append((metro, velocidade, acelerador))

    def fecha(self) -> Volta:
        volta, self.pontos = self.pontos, []
        return volta


def _sem_cortes(fundo: np.ndarray) -> np.ndarray:
    beiradas = np.flatnonzero(np.diff(np.concatenate(([0], fundo.astype(int), [0]))))
    for fim, volta in zip(beiradas[1:-1:2], beiradas[2::2], strict=True):
        if (volta - fim) * PASSO_M <= TROCA_DE_MARCHA_M:
            fundo[fim:volta] = True
    return fundo


def custo_nas_retas(alto: Sequence[Volta], baixo: Sequence[Volta], comprimento: float) -> float | None:
    voltas = [v for v in (*alto, *baixo) if len(v) > 50]
    if len(voltas) < len(alto) + len(baixo) or min(len(alto), len(baixo)) < 2 or not comprimento:
        return None
    x = np.arange(max(v[0][0] for v in voltas), min(v[-1][0] for v in voltas), PASSO_M)
    if len(x) * PASSO_M < 0.9 * comprimento:
        return None
    vel, fundo = [], np.ones(len(x), dtype=bool)
    for v in voltas:
        d, s, a = (np.array(c, dtype=float) for c in zip(*v, strict=True))
        vel.append(np.maximum(np.interp(x, d, s), 1.0))
        fundo &= _sem_cortes(np.interp(x, d, a) >= NO_FUNDO * np.percentile(a, 95))
    no_baixo = np.array([0.0] * len(alto) + [1.0] * len(baixo))
    beiradas = np.flatnonzero(np.diff(np.concatenate(([0], fundo.astype(int), [0]))))
    total = metros = 0.0
    for i, j in zip(beiradas[::2], beiradas[1::2], strict=True):
        if (j - i) * PASSO_M < RETA_MIN_M:
            continue
        tempo = np.array([np.sum(PASSO_M / v[i:j]) for v in vel])
        entrada = np.array([v[i] for v in vel])
        conta = np.column_stack((np.ones(len(vel)), entrada - entrada.mean(), no_baixo))
        total += float(np.linalg.lstsq(conta, tempo, rcond=None)[0][2])
        metros += (j - i) * PASSO_M
    return total * FOLGA if metros >= RETAS_MIN_M else None
