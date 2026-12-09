from __future__ import annotations

from pathlib import Path

IDIOMAS = ("pt-BR", "en")
_atual = "pt-BR"


def definir(idioma: str | None) -> None:
    global _atual
    _atual = idioma if idioma in IDIOMAS else "pt-BR"


def atual() -> str:
    return _atual


def ingles() -> bool:
    return _atual == "en"


def L(pt: str, en: str) -> str:
    return en if _atual == "en" else pt


def pasta_frases() -> Path:
    return Path("voice/phrases") / _atual


def arquivo_comandos() -> Path:
    return Path(f"voice/commands.{_atual}.yaml")


def arquivo_comandos_usuario() -> Path:
    return Path("user/commands.yaml") if _atual == "pt-BR" else Path(f"user/commands.{_atual}.yaml")


def arquivo_pronuncia() -> Path:
    return Path(f"voice/pronuncia.{_atual}.yaml")


def modelo_vosk() -> Path:
    return Path("data/models/vosk-model-small-en-us-0.15" if _atual == "en" else "data/models/vosk-model-small-pt-0.3")


def prefixo_voz() -> str:
    return "en_" if _atual == "en" else "pt_BR-"


def nome_programa() -> str:
    return L("Rádio Chefe", "Radio Chef")


def titulo_janela() -> str:
    from radiochefe import __version__

    return f"{nome_programa()} {__version__}"
