from __future__ import annotations

import re
from functools import lru_cache

from radiochefe.speech_out import numbers_en, numbers_ptbr

_MAX = 2000
_PT = {numbers_ptbr.extenso(n, fem): n for n in range(_MAX) for fem in (False, True)}
_EN = {numbers_en.extenso(n): n for n in range(_MAX)}


def _regex(tabela: dict[str, int]) -> str:
    soltas = sorted({p for frase in tabela for p in re.split(r" e | and |[ ]", frase)}, key=len, reverse=True)
    palavra = "(?:" + "|".join(map(re.escape, soltas)) + ")"
    return rf"(?<![\w-]){palavra}(?:(?: e | and | ){palavra})*(?![\w-])"


class _Lingua:
    def __init__(self, tabela, *, so_com_unidade: tuple[str, ...], unidades: str, antes: str) -> None:
        self.tabela = tabela
        self.num = re.compile(_regex(tabela), re.IGNORECASE)
        self.so_com_unidade = so_com_unidade
        self.unidade = re.compile(rf" (?:{unidades})\b", re.IGNORECASE)
        self.antes = re.compile(rf"\b(?:{antes}) $", re.IGNORECASE)

    def trocar(self, texto: str) -> str:
        saida, i = [], 0
        while m := self.num.search(texto, i):
            partes = re.split(r"( e | and | )", m.group())
            while partes and "".join(partes).lower() not in self.tabela:
                partes = partes[:-2]
            palavra = "".join(partes) or m.group()
            fim = m.start() + len(palavra)
            n = self.tabela.get(palavra.lower())
            saida.append(texto[i:m.start()])
            saida.append(palavra if n is None or self._fica(texto, m.start(), fim, palavra) else str(n))
            i = fim
        return "".join(saida) + texto[i:]

    def _fica(self, texto: str, ini: int, fim: int, palavra: str) -> bool:
        antes, depois = texto[:ini], texto[fim:]
        if not antes.strip() and not depois.strip(" .!"):
            return False
        if re.search(r"[A-ZÀ-Ý][\w'.-]+ $", antes) and re.match(r" [A-ZÀ-Ý][a-zà-ÿ]", depois) and not self.antes.search(antes):
            return True
        if palavra.lower() not in self.so_com_unidade:
            return False
        return not (self.unidade.match(depois) or self.antes.search(antes))


_pt = _Lingua(_PT, so_com_unidade=("um", "uma", "zero"),
              unidades="segundos?|décimos?|centésimos?|milésimos?|litros?|minutos?|graus?|por cento|quilômetros?|metros?|vírgula",
              antes="setor|setores|curva|volta|número|pê|vírgula|opção|piloto")
_en = _Lingua(_EN, so_com_unidade=("one", "zero"),
              unidades="seconds?|tenths?|hundredths?|thousandths?|"
                       "litres?|minutes?|degrees?|per ?cent|(?:kilo)?met(?:re|er)s?|point",
              antes="sector|turn|lap|number|p|point|option|driver")

_D = r"(\d+)"


def _tempos(texto: str, lingua: _Lingua, zero: str, cravado: str) -> str:
    def ler(m: re.Match) -> str:
        z, s = m["z"], lingua.tabela.get(m["s"].lower())
        minuto, dec = lingua.tabela.get(m["m"].lower()), lingua.tabela.get(m["d"].lower()) if m["d"] else 0
        if minuto is None or s is None or dec is None:
            return m.group()
        if not 0 < minuto < 60 or (s > 9 if z else not 10 <= s < 60) or not 0 <= dec < 10:
            return m.group()
        return f"{minuto}:{s:02d}.{dec}"

    n = lingua.num.pattern
    return re.sub(rf"(?P<m>{n}), (?P<z>{zero} )?(?P<s>{n})(?:,? {cravado}\b|, (?P<d>{n}))", ler, texto, flags=re.IGNORECASE)


@lru_cache(maxsize=2000)
def algarismos(texto: str) -> str:
    t = _tempos(texto, _pt, "zero", "cravado")
    t = _pt.trocar(t)
    t = re.sub(rf"{_D} vírgula {_D}", r"\1,\2", t)
    t = re.sub(rf"{_D} (segundos?) e {_D} décimos?", r"\1,\3 \2", t)
    t = re.sub(rf"{_D} (litros?|voltas?) e mei[oa]\b", r"\1,5 \2", t)
    t = re.sub(rf"{_D} e mei[oa]\b", r"\1,5", t)
    t = re.sub(rf"\b[Pp]ê {_D}", r"P\1", t)
    t = re.sub(rf"{_D} por cento", r"\1%", t)

    t = _tempos(t, _en, "oh", "dead on")
    t = re.sub(r"\bone and a half\b", "1.5", t, flags=re.IGNORECASE)
    t = _en.trocar(t)
    t = re.sub(rf"{_D} point {_D}", r"\1.\2", t)
    t = re.sub(rf"{_D} and a half\b", r"\1.5", t)
    t = re.sub(rf"\bP {_D}", r"P\1", t)
    return re.sub(rf"{_D} per ?cent", r"\1%", t)
