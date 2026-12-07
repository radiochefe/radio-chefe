from __future__ import annotations

import logging
import re
import struct
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

from radiochefe.state.field import spoken_name

log = logging.getLogger(__name__)

_MAGIC_SIMBOLOS = struct.pack("<i", 2125658996)
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "Ø": "O", "ø": "o"})
_VOGAIS = set("aeiouy")
PARECIDAS = 3
MIN_PEDACO = 4
_GENERICAS = {"the", "real", "oficial", "official", "racing", "race", "sim", "simracing", "team", "equipe", "gamer",
              "game", "games", "play", "player", "yt", "ttv", "tv", "br", "bra", "dos", "das", "del", "van", "von", "der",
              "pro", "jr", "junior", "ai"}


def sem_acento(texto: str) -> str:
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(ch for ch in t if unicodedata.category(ch) != "Mn")


def ler_palavras(modelo: Path) -> list[str]:
    arq = next((p for p in (modelo / "Gr.fst", modelo / "graph" / "Gr.fst") if p.exists()), None)
    if arq is None:
        return []
    try:
        b = arq.read_bytes()
        o = b.find(_MAGIC_SIMBOLOS)
        if o < 0:
            return []
        o += 4
        o += 4 + struct.unpack_from("<i", b, o)[0]
        _, total = struct.unpack_from("<qq", b, o)
        o += 16
        out = []
        for _ in range(total):
            n = struct.unpack_from("<i", b, o)[0]
            o += 4
            out.append(b[o:o + n].decode("utf-8", "replace"))
            o += n + 8
        return out
    except (OSError, struct.error):
        log.warning("Não consegui ler as palavras do modelo de voz em %s", arq)
        return []


def som(palavra: str) -> str:
    p = sem_acento(palavra)
    for de, para in (("sch", "x"), ("ch", "x"), ("sh", "x"), ("ph", "f"), ("th", "t"), ("lh", "li"), ("nh", "ni"),
                     ("ck", "k"), ("qu", "k"), ("oo", "u"), ("ee", "i")):
        p = p.replace(de, para)
    p = re.sub(r"c(?=[eiy])", "s", p)
    p = re.sub(r"g(?=[eiy])", "j", p)
    p = p.translate(str.maketrans({"c": "k", "q": "k", "w": "u", "y": "i", "z": "s", "h": ""}))
    p = re.sub(r"(.)\1+", r"\1", p)
    p = re.sub(r"[mn]$", "n", p)
    p = re.sub(r"m(?=[^aeiou])", "n", p)
    return re.sub(r"o$", "u", re.sub(r"e$", "i", p))


def _distancia(a: str, b: str, limite: int) -> int:
    if abs(len(a) - len(b)) > limite:
        return limite + 1
    ant = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(ant[j] + 1, cur[j - 1] + 1, ant[j - 1] + (x != y)))
        if min(cur) > limite:
            return limite + 1
        ant = cur
    return ant[-1]


def pedacos(nome: str) -> list[str]:
    n = spoken_name(nome) or nome or ""
    n = re.sub(r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Þ][a-zà-ÿ])", " ", n)
    out = []
    for bruto in re.split(r"[\s_.\-*/|,;:!?#]+", n):
        t = re.sub(r"^\d+|\d+$", "", bruto)
        t = sem_acento(t.translate(_LEET))
        t = re.sub(r"[^a-z]", "", t)
        t = re.sub(r"(.)\1{2,}", r"\1", t)
        t = re.sub(r"([aeiou])\1$", r"\1", t)
        if len(t) >= 3 and set(t) & _VOGAIS:
            out.append(t)
    return out


class Vocabulario:

    def __init__(self, palavras: Iterable[str]) -> None:
        self._escrita: dict[str, list[str]] = defaultdict(list)
        self._curtas: dict[str, list[str]] = defaultdict(list)
        self._som: dict[str, dict[int, list[tuple[str, str]]]] = defaultdict(lambda: defaultdict(list))
        for p in palavras:
            if len(p) < 2 or not p.isalpha():
                continue
            if len(p) <= 6 and set(sem_acento(p)) & _VOGAIS:
                self._curtas[som(p)].append(p)
            if len(p) < 3:
                continue
            self._escrita[sem_acento(p)].append(p)
            s = som(p)
            if len(s) >= 3:
                self._som[s[0]][len(s)].append((s, p))

    def iguais(self, t: str) -> list[str]:
        achadas = self._escrita.get(t, [])
        return [p for p in achadas if "ç" not in p] or achadas

    def separar(self, t: str) -> list[str]:
        melhor: dict[int, list[str]] = {0: []}
        for fim in range(MIN_PEDACO, len(t) + 1):
            for ini in range(fim - MIN_PEDACO + 1):
                if ini in melhor and t[ini:fim] in self._escrita:
                    cand = [*melhor[ini], t[ini:fim]]
                    if fim not in melhor or len(cand) < len(melhor[fim]):
                        melhor[fim] = cand
        return melhor.get(len(t), [])

    def comeco(self, t: str) -> list[str]:
        for fim in range(len(t) - 1, 4, -1):
            if t[:fim] in self._escrita:
                return self._escrita[t[:fim]][:2]
        return []

    def em_duas(self, t: str) -> list[str]:
        out = []
        for i in range(2, len(t) - 1):
            a, b = self._curtas.get(som(t[:i])), self._curtas.get(som(t[i:]))
            if a and b:
                def perto(ps: list[str], alvo: str) -> str:
                    return min(ps, key=lambda p: _distancia(sem_acento(p), alvo, 9))
                out.append((abs(len(t) - 2 * i), f"{perto(a, t[:i])} {perto(b, t[i:])}"))
        return [p for _, p in sorted(out)[:PARECIDAS]]

    def parecidas(self, t: str) -> list[str]:
        normal = 0 if len(som(t)) < 4 else 1 if len(som(t)) < 8 else 2
        achadas = self._perto(t, normal) or self._perto(t, normal + 1)
        if "w" in t:
            achadas = achadas[:2] + (self.iguais(t.replace("w", "v")) or self._perto(t.replace("w", "v"), normal))[:2]
        return list(dict.fromkeys(achadas))

    def _perto(self, t: str, limite: int) -> list[str]:
        s = som(t)
        achadas = []
        for tam in range(len(s) - limite, len(s) + limite + 1):
            for outro, p in self._som.get(s[:1], {}).get(tam, []):
                d = _distancia(s, outro, limite)
                if d <= limite:
                    vogais = sum(x != y for x, y in zip([c for c in s if c not in _VOGAIS],
                                                        [c for c in outro if c not in _VOGAIS], strict=False))
                    achadas.append((d, vogais, _distancia(t, sem_acento(p), 9), p))
        achadas.sort()
        return [p for *_, p in achadas[:PARECIDAS]]


def apelidos(nomes: Iterable[str], vocab: Vocabulario, proibidas: Iterable[str] = ()
             ) -> tuple[dict[str, list[str]], set[str]]:
    nomes = list(dict.fromkeys(n for n in nomes if n))
    proibidas = {sem_acento(p) for p in proibidas}
    partes = {n: pedacos(n) for n in nomes}
    out: dict[str, list[str]] = defaultdict(list)
    certos: set[str] = set()

    def juntar(falado: str, nome: str, certo: bool) -> None:
        if certo:
            certos.add(falado)
        if nome not in out[falado]:
            out[falado].append(nome)

    for nome, ts in partes.items():
        formas: list[tuple[list[str], bool]] = []
        for t in ts:
            if t in _GENERICAS:
                continue
            f = vocab.iguais(t)
            if not f and len(t) >= 2 * MIN_PEDACO and (sep := vocab.separar(t)):
                formas.extend((vocab.iguais(s)[:2], True) for s in sep if s not in _GENERICAS)
                continue
            certo = bool(f)
            f = f[:2] or vocab.comeco(t) or (vocab.parecidas(t) + vocab.em_duas(t))
            if f:
                formas.append((f, certo))
        for f, certo in formas:
            for p in f:
                if sem_acento(p) not in proibidas:
                    juntar(p, nome, certo)
        if len(formas) >= 2:
            (a, certo_a), (b, certo_b) = formas[:2]
            for x in a[:2]:
                juntar(f"{x} {b[0]}", nome, certo_a and certo_b)
    return dict(out), certos
