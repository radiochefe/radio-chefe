from __future__ import annotations

import json
from functools import lru_cache

from radiochefe.tracks.model import PASTA


@lru_cache(maxsize=1)
def desenhos() -> dict[str, dict]:
    try:
        d = json.loads((PASTA / "desenhos.json").read_text(encoding="utf-8"))
        return {k: v for k, v in d.items() if v.get("nome") and v.get("traco")}
    except (OSError, ValueError, AttributeError):
        return {}
