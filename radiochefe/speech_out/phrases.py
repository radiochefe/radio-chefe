from __future__ import annotations

import logging
import random
import re
from pathlib import Path

import yaml

from radiochefe import idioma

log = logging.getLogger(__name__)

PASTA = Path("voice/phrases/pt-BR")


_SENTENCE = re.compile(r"([.!?]\s+)([a-záàâãéêíóôõúç])")
_FALTAM_UM = re.compile(r"\b([Ff])altam(?= (?:uma?|meia|meio|menos)\b)")
_UNS_UM = re.compile(r"\buns(?= (?:um|meio)\b)")
_UMAS_UMA = re.compile(r"\bumas (?=(?:uma|meia)\b)")
_HYPERCARS = re.compile(r"\bHypercar cars\b")


class Phrases:
    def __init__(self, nome: str = "", pasta: Path | None = None, chance_nome: float = 0.3,
                 rng: random.Random | None = None) -> None:
        self.nome = nome
        self.chance_nome = chance_nome
        self._rng = rng or random.Random()
        self._ultima: dict[str, int] = {}
        self.frases: dict[str, list[str]] = {}
        self.pasta = pasta or idioma.pasta_frases()
        self.carregar(self.pasta)

    def carregar(self, pasta: Path) -> None:
        frases: dict[str, list[str]] = {}
        for arq in sorted(pasta.glob("*.yaml")):
            try:
                data = yaml.safe_load(arq.read_text(encoding="utf-8")) or {}
            except yaml.YAMLError as e:
                log.error("Erro de YAML em %s (arquivo ignorado): %s", arq, e)
                continue
            for chave, variacoes in data.items():
                if isinstance(variacoes, str):
                    variacoes = [variacoes]
                if not isinstance(variacoes, list) or not all(isinstance(v, str) for v in variacoes):
                    log.error("Frase '%s' em %s precisa ser uma lista de textos (ignorada).", chave, arq)
                    continue
                if chave in frases:
                    log.warning("Frase '%s' repetida (%s); a última vence.", chave, arq)
                frases[chave] = variacoes
        self.frases = frases

    def tem(self, chave: str) -> bool:
        return chave in self.frases

    def montar(self, chave: str, **valores) -> str | None:
        variacoes = self.frases.get(chave)
        if not variacoes:
            log.error("Frase '%s' não existe em %s.", chave, self.pasta)
            return None
        idx = self._rng.randrange(len(variacoes))
        if len(variacoes) > 1 and idx == self._ultima.get(chave):
            idx = (idx + 1) % len(variacoes)
        self._ultima[chave] = idx
        nome_ = f"{self.nome}, " if self.nome and self._rng.random() < self.chance_nome else ""
        try:
            texto = variacoes[idx].format(nome_=nome_, nome=self.nome, **valores)
        except (KeyError, IndexError, ValueError) as e:
            log.error("Frase '%s' com valor faltando ou chave errada (%s): %s", chave, e, variacoes[idx])
            return None
        texto = _SENTENCE.sub(lambda m: m.group(1) + m.group(2).upper(), texto)
        texto = " ".join(texto.split())
        if not idioma.ingles():
            texto = _UMAS_UMA.sub("", _UNS_UM.sub("cerca de", _FALTAM_UM.sub(r"\1alta", texto)))
        else:
            texto = _HYPERCARS.sub("Hypercars", texto)
        return texto[0].upper() + texto[1:] if texto else texto
