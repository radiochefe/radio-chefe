from __future__ import annotations

import json
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

PASTA = Path("data/logs")


def setup_logging(verbose: bool = False) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    fh = RotatingFileHandler(PASTA / "radiochefe.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(fh)
    ch = logging.StreamHandler()
    ch.setLevel(logging.WARNING)
    ch.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    root.addHandler(ch)


class LiveLog:
    def __init__(self, path: Path = PASTA / "ao_vivo.jsonl", enabled: bool = True) -> None:
        self.enabled = enabled
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                if path.exists() and path.stat().st_size > 3_000_000:
                    path.replace(path.with_suffix(".1.jsonl"))
            except OSError:
                pass
            self._f = open(path, "a", encoding="utf-8")

    def write(self, tipo: str, texto: str, **extra) -> None:
        if not self.enabled:
            return
        rec = {"hora": datetime.now().isoformat(timespec="seconds"), "tipo": tipo, "texto": texto, **extra}
        try:
            self._f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            self._f.flush()
        except (OSError, ValueError):
            pass

    def close(self) -> None:
        if self.enabled:
            self._f.close()
