from __future__ import annotations

from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N


def total(ctx) -> str:
    s = N.extenso(round(ctx.time_penalty_s))
    return L(f" No total, {s} segundos de punição.", f" That's {s} seconds of penalties in total.")


def somar(ctx, segundos: float) -> str:
    tinha = ctx.time_penalty_s > 0
    ctx.time_penalty_s += segundos
    return total(ctx) if tinha else ""
