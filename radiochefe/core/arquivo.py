from __future__ import annotations

import os
import threading
import time
from pathlib import Path

TENTATIVAS = 5


def gravar_inteiro(caminho: Path, texto: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    prov = caminho.with_name(f"{caminho.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        prov.write_text(texto, encoding="utf-8")
        for tentativa in range(TENTATIVAS):
            try:
                prov.replace(caminho)
                return
            except PermissionError:
                if tentativa == TENTATIVAS - 1:
                    raise
                time.sleep(0.2 * (tentativa + 1))
    finally:
        prov.unlink(missing_ok=True)
