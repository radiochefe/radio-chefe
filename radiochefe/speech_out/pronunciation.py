from __future__ import annotations

import logging
import re
from pathlib import Path

import yaml

from radiochefe import idioma

log = logging.getLogger(__name__)

ARQUIVO = Path("voice/pronuncia.pt-BR.yaml")


class Pronunciation:
    def __init__(self, path: Path | None = None) -> None:
        path = path or idioma.arquivo_pronuncia()
        self.rules: list[tuple[re.Pattern, str]] = []
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except FileNotFoundError:
            data = {}
        except yaml.YAMLError as e:
            log.error("Erro em %s (pronúncia padrão): %s", path, e)
            data = {}
        for written, spoken in sorted(data.items(), key=lambda kv: -len(str(kv[0]))):
            pattern = re.compile(r"(?<!\w)" + re.escape(str(written)) + r"(?!\w)", re.IGNORECASE)
            self.rules.append((pattern, str(spoken)))

    def apply(self, text: str) -> str:
        for pattern, spoken in self.rules:
            text = pattern.sub(spoken, text)
        return text
