from __future__ import annotations

from radiochefe import idioma
from radiochefe.speech_out import numbers_en, numbers_ptbr


def __getattr__(nome: str):
    return getattr(numbers_en if idioma.ingles() else numbers_ptbr, nome)
