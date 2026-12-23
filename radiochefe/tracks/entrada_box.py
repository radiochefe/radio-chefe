from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

ARQUIVO = Path("rules/tracks/entradas_box.yaml")
DESVIO_PADRAO_M = 200.0


@lru_cache(maxsize=1)
def _todas() -> dict[str, dict[str, float]]:
    if not ARQUIVO.exists():
        return {}
    return yaml.safe_load(ARQUIVO.read_text(encoding="utf-8")) or {}


def linha(pista_id: str | None) -> float | None:
    return _todas().get(pista_id or "", {}).get("linha")


def desvio(pista_id: str | None, linha_m: float, comprimento: float) -> float:
    medido = _todas().get(pista_id or "", {}).get("desvio")
    return medido if medido is not None else (linha_m - DESVIO_PADRAO_M) % comprimento
