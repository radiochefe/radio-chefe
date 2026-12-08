from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from radiochefe.tracks.model import PASTA, TrackMap, load_track

DESVIO_MAX_M = 400
PASSO_M = 10
ENCAIXE_MIN = 0.75
FOLGA_M = 20


class Trecho(Protocol):
    inicio_m: float
    fim_m: float


def alinhar(pista: TrackMap, medidas: Sequence[Trecho]) -> TrackMap | None:
    if not pista.corners or not medidas:
        return None

    def nota(desvio: int) -> float:
        return sum(max(0.0, min(c.fim_m + desvio, m.fim_m) - max(c.inicio_m + desvio, m.inicio_m))
                   for c in pista.corners for m in medidas)

    notas = {d: nota(d) for d in range(-DESVIO_MAX_M, DESVIO_MAX_M + 1, PASSO_M)}
    melhor = max(notas.values())
    iguais = [d for d, n in notas.items() if n >= melhor * 0.99]
    desvio = sorted(iguais)[len(iguais) // 2]
    dentro = sum(any(m.inicio_m - FOLGA_M <= (c.inicio_m + c.fim_m) / 2 + desvio <= m.fim_m + FOLGA_M for m in medidas)
                 for c in pista.corners)
    if dentro < ENCAIXE_MIN * len(pista.corners):
        return None
    curvas = [replace(c, inicio_m=max(c.inicio_m + desvio, 0.0), fim_m=c.fim_m + desvio) for c in pista.corners
              if c.fim_m + desvio > 0]
    return replace(pista, corners=curvas, alinhar=False)


def carregar_pista(track_id: str, rascunhos: Path, game: str = "ams2", pasta: Path = PASTA) -> TrackMap | None:
    pista = load_track(track_id, game, pasta)
    if pista and not pista.alinhar:
        return pista
    rascunho = load_track(track_id, game, rascunhos)
    if pista and rascunho:
        return alinhar(pista, rascunho.corners) or replace(rascunho, circuito=pista.circuito)
    return rascunho
