from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

NOME_PASTA = "Radio Chefe"
DO_PROGRAMA = ("rules", "voice", "data/models")
IMPRESSAO = ".impressao"


def instalado() -> bool:
    return bool(getattr(sys, "frozen", False))


def da_loja() -> bool:
    if sys.platform != "win32" or not instalado():
        return False
    try:
        import ctypes

        tamanho = ctypes.c_uint32(0)
        return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(tamanho), None) == 122
    except Exception:  # noqa: BLE001 - na dúvida, é o instalado de sempre
        return False


def pasta_programa() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))


def pasta_modelos() -> Path:
    fora = Path(sys.executable).parent / "modelos"
    return fora if fora.is_dir() else pasta_programa() / "data" / "models"


def impressao_modelos() -> str | None:
    if not instalado():
        return None
    try:
        return (Path(sys.executable).parent / "modelos" / IMPRESSAO).read_text(encoding="ascii").strip() or None
    except OSError:
        return None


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
    notas = [f"{time.strftime('%Y-%m-%d %H:%M:%S')} exe={sys.executable} prog={prog} cwd={os.getcwd()}"]
    for rel in DO_PROGRAMA:
        alvo = pasta_modelos() if rel == "data/models" else prog / rel
        try:
            if not alvo.exists():
                notas.append(f"  {rel}: falta {alvo}")
                continue
            _junção(dados / rel, alvo)
            notas.append(f"  {rel}: ok ({(dados / rel).exists()})")
        except Exception as e:  # noqa: BLE001 - uma pasta com problema não impede as outras nem o programa
            notas.append(f"  {rel}: erro {e!r}")
    os.chdir(dados)
    _anotar(dados, notas)
    return dados


def _anotar(dados: Path, notas: list[str]) -> None:
    try:
        arq = dados / "data" / "logs" / "instalado.log"
        arq.parent.mkdir(parents=True, exist_ok=True)
        antes = arq.read_text(encoding="utf-8").splitlines()[-60:] if arq.exists() else []
        arq.write_text("\n".join(antes + notas) + "\n", encoding="utf-8")
    except OSError:
        pass
