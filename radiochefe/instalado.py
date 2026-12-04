from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

NOME_PASTA = "Radio Chefe"
DO_PROGRAMA = ("rules", "voice", "data/models")


def instalado() -> bool:
    return bool(getattr(sys, "frozen", False))


def pasta_programa() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))


def pasta_dados() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / NOME_PASTA


def _junção(link: Path, alvo: Path) -> None:
    import _winapi

    if link.is_junction() or link.is_symlink():
        try:
            if Path(os.readlink(link)).resolve() == alvo.resolve():
                return
        except OSError:
            pass
        link.unlink() if link.is_symlink() else os.rmdir(link)
    elif link.exists():
        shutil.rmtree(link)
    link.parent.mkdir(parents=True, exist_ok=True)
    _winapi.CreateJunction(str(alvo), str(link))


def preparar() -> Path | None:
    if not instalado():
        return None
    dados, prog = pasta_dados(), pasta_programa()
    dados.mkdir(parents=True, exist_ok=True)
    for rel in DO_PROGRAMA:
        alvo = prog / rel
        if alvo.exists():
            _junção(dados / rel, alvo)
    os.chdir(dados)
    return dados
