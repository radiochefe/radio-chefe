from __future__ import annotations

import logging
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from radiochefe import idioma
from radiochefe.speech_out import numeros as N

log = logging.getLogger(__name__)

PADRAO = Path("voice/commands.pt-BR.yaml")
USUARIO = Path("user/commands.yaml")

NUMEROS = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
    "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14,
    "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20,
}
NUMEROS = {normalize_key: v for k, v in NUMEROS.items() for normalize_key in (k, k.replace("ê", "e"))}
_NUMEROS_FALADOS = ["um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez",
                    "onze", "doze", "treze", "catorze", "quinze", "dezesseis", "dezessete", "dezoito",
                    "dezenove", "vinte", "vinte e um", "vinte e dois", "vinte e três", "vinte e quatro", "vinte e cinco",
                    "vinte e seis", "vinte e sete", "vinte e oito", "vinte e nove", "trinta"]
_NUMEROS_EN = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
               "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "twenty one",
               "twenty two", "twenty three", "twenty four", "twenty five", "twenty six", "twenty seven", "twenty eight",
               "twenty nine", "thirty"]
_NUM_EN = {w: i for i, w in enumerate(_NUMEROS_EN, 1) if " " not in w} | {"to": 2, "too": 2, "for": 4}


NOME_CURTO = 6
WAKE_MAX_ANTES = 1

_CHAMANDO = {"o", "oh", "e", "ei", "hey", "ai", "ae", "opa", "oi", "ok", "alo", "eh", "ah", "a", "um", "uh", "hi", "hello", "yo"}
_SOBRAS = {"tras", "de tras", "pra tras", "para tras", "pra frente", "para frente", "parada", "volta", "carro",
           "behind", "ahead", "lap", "stop"}
JANELA_MAX_PALAVRAS = 2
_ANTES_E_CONVERSA = {"quando", "que", "do", "no", "pro", "ao", "com", "when", "that", "the", "of", "to", "with"}
_PENDURADAS = {"da", "de", "do", "das", "dos", "que", "um", "uma", "com", "the", "of", "with", "to", "that"}
_SO_COM_A_CHAMADA_INTEIRA = {"tanque", "tank", "carro", "car", "motor", "engine"}
_ENCHIMENTO = {"o", "a", "os", "as", "e", "ai", "ae", "me", "da", "de", "do", "na", "no", "pra", "por", "favor",
               "ta", "hey", "the", "uh", "please", "oh"}
_MUDA_O_SENTIDO = {"devo", "deve", "vou", "vai", "quando", "tenho", "tem", "preciso", "precisa", "posso", "pode",
                   "hora", "que", "se", "onde", "como", "box", "should", "when", "do", "pit",
                   "antes", "depois", "cedo", "tarde", "volta", "before", "after", "later", "lap"}


def numeros_falados() -> list[str]:
    return _NUMEROS_EN if idioma.ingles() else _NUMEROS_FALADOS


LITROS_MAX = 150
_UNID = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
         "oito": 8, "nove": 9}
_DEZ_A_DEZENOVE = {"dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14, "quinze": 15,
                   "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19}
_DEZENAS = {"vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70,
            "oitenta": 80, "noventa": 90}
_CENTENAS = {"cem": 100, "cento": 100, "duzentos": 200}


def read_number(words: list[str], i: int) -> tuple[int, int] | None:
    if i >= len(words):
        return None
    w = words[i]
    if w.isdigit():
        return int(w), i + 1
    if idioma.ingles():
        if w not in _NUM_EN or (w in ("to", "too", "for") and (i == 0 or words[i - 1] != "number")):
            return None
        seguinte = words[i + 1] if w == "twenty" and i + 1 < len(words) else ""
        depois = _NUM_EN.get(seguinte, 0) if seguinte not in ("to", "too", "for") else 0
        return (20 + depois, i + 2) if 0 < depois < 10 else (_NUM_EN[w], i + 1)
    total, j, ok = 0, i, False

    def conj(k: int) -> bool:
        return k + 1 < len(words) and words[k] == "e"

    if words[j] in _CENTENAS:
        total, j, ok = _CENTENAS[words[j]], j + 1, True
        if total == 100 and words[i] == "cem":
            return total, j
        if conj(j):
            j += 1
        elif total:
            return total, j
    if j < len(words) and words[j] in _DEZENAS:
        total, j, ok = total + _DEZENAS[words[j]], j + 1, True
        if conj(j) and words[j + 1] in _UNID:
            total, j = total + _UNID[words[j + 1]], j + 2
        return total, j
    if j < len(words) and words[j] in _DEZ_A_DEZENOVE:
        return total + _DEZ_A_DEZENOVE[words[j]], j + 1
    if j < len(words) and words[j] in _UNID:
        return total + _UNID[words[j]], j + 1
    if ok:
        return total, (j - 1 if j > i and words[j - 1] == "e" else j)
    return None


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    t = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in t)
    return " ".join(t.split())


@dataclass(slots=True)
class Command:
    name: str
    description: str = ""
    phrases: list[str] = field(default_factory=list)
    always_on: bool = False


@dataclass(slots=True)
class Intent:
    name: str
    text: str
    number: int | None = None
    pilotos: list[str] | None = None
    parcial: bool = False

    @property
    def sem_piloto(self) -> bool:
        return self.name == "piloto_info" and not self.number and not self.pilotos and posicao_falada(self.text) is None


_EM_VOLTA_DA_POSICAO = {"pe", "p", "posicao", "position", "colocado", "lugar", "informacoes", "sobre", "info", "on"}


def posicao_falada(texto: str) -> int | None:
    ordem = ({"leader": 1, "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5} if idioma.ingles() else
             {"lider": 1, "primeiro": 1, "segundo": 2, "terceiro": 3, "quarto": 4, "quinto": 5})
    return next((ordem[w] for w in normalize(texto).split() if w in ordem), None)


def _sem_lugares(frase: str) -> str:
    for lugar in ("{n}", "{litros}", "{piloto}"):
        frase = frase.replace(lugar, " ")
    return frase


class CommandSet:
    def __init__(self, padrao: Path | None = None, usuario: Path | None = None) -> None:
        padrao = padrao or idioma.arquivo_comandos()
        usuario = usuario or idioma.arquivo_comandos_usuario()
        self.wake: list[str] = [idioma.L("rádio chefe", "radio chef")]
        self.commands: dict[str, Command] = {}
        self.problems: list[str] = []
        self.pilotos: dict[str, list[str]] = {}
        self.pilotos_certos: set[str] = set()
        self._load(padrao, usuario)
        self._index()

    def _read(self, path: Path) -> dict:
        if not path.exists():
            return {}
        try:
            return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            self.problems.append(f"Erro de YAML em {path}: {e}")
            log.error("Erro de YAML em %s (ignorado): %s", path, e)
            return {}

    def _load(self, padrao: Path, usuario: Path) -> None:
        base, extra = self._read(padrao), self._read(usuario)
        self.wake = list(extra.get("ativacao") or base.get("ativacao") or self.wake)
        merged: dict[str, dict] = {}
        for src in (base.get("comandos") or {}, extra.get("comandos") or {}):
            for name, spec in src.items():
                if not isinstance(spec, dict):
                    self.problems.append(f"Comando '{name}' mal formado (ignorado).")
                    continue
                merged.setdefault(name, {}).update(spec)
        for name, spec in merged.items():
            frases = [str(f) for f in spec.get("frases") or [] if str(f).strip()]
            ok = []
            for fr in frases:
                if normalize(fr).startswith("radio"):
                    self.problems.append(f"'{fr}' ({name}) começa com 'rádio' e confunde com a ativação: ignorada.")
                else:
                    ok.append(fr)
            self.commands[name] = Command(name, str(spec.get("descricao", "")), ok, bool(spec.get("sempre_ativo")))
        for p in self.problems:
            log.warning(p)

    def _index(self) -> None:
        seen: dict[str, str] = {}
        entries = []
        self._com_piloto: list[tuple[str, str, str]] = []
        for cmd in self.commands.values():
            for fr in cmd.phrases:
                fr = fr.replace("{litros}", "{n}")
                if "{piloto}" in fr:
                    pre, _, post = fr.partition("{piloto}")
                    self._com_piloto.append((normalize(pre), normalize(post), cmd.name))
                    continue
                has_n = "{n}" in fr
                if has_n:
                    pre, _, post = fr.partition("{n}")
                    key = f"{normalize(pre)}|{{n}}|{normalize(post)}"
                else:
                    key = normalize(fr)
                if key in seen and seen[key] != cmd.name:
                    self.problems.append(f"'{fr}' está em '{seen[key]}' e em '{cmd.name}': vale o primeiro.")
                    continue
                seen[key] = cmd.name
                entries.append((key, cmd.name, has_n))
        self._entries = sorted(entries, key=lambda e: (not e[2], -len(e[0])))
        self._com_piloto.sort(key=lambda e: -len(e[0] + e[1]))
        self._wake_norm = [normalize(w) for w in self.wake]

    def palavras(self) -> set[str]:
        frases = [*self.wake, *(f for c in self.commands.values() for f in c.phrases)]
        return {w for f in frases for w in normalize(_sem_lugares(f)).split()}

    def _frases_de_piloto(self, falados: Iterable[str]) -> list[str]:
        falados = list(falados)
        return [fr.replace("{piloto}", a) for c in self.commands.values() for fr in c.phrases if "{piloto}" in fr
                for a in falados]

    def grammar_pilotos(self) -> list[str]:
        frases = self._frases_de_piloto(self.pilotos)
        chamadas = [*self.wake, *(w.split()[-1] for w in self.wake)]
        return sorted({*frases, *chamadas, *(f"{w} {f}" for w in chamadas for f in frases)})

    def pede_piloto(self, text: str) -> bool:
        t = f" {self.strip_wake(text)} "
        for pre, post, _ in self._com_piloto:
            if self._sem_enchimento(pre) and f" {pre} " in t:
                achou = self.match(resto) if (resto := t.split(f" {pre} ", 1)[1].strip()) else None
                return achou is None or bool(achou.pilotos)
            if post and t.endswith(f" {post} "):
                achou = self.match(t)
                return achou is None or bool(achou.pilotos)
        return False

    def _match_piloto(self, text: str, t: str, parcial: bool) -> Intent | None:
        for falado in sorted(self.pilotos, key=len, reverse=True):
            alvo = f" {normalize(falado)} "
            i = t.find(alvo)
            if i < 0:
                continue
            antes, depois = t[:i].strip(), t[i + len(alvo):].strip()
            for pre, post, name in self._com_piloto:
                if parcial or not (pre or post):
                    ok = (self._sem_enchimento(antes) == self._sem_enchimento(pre)
                          and self._sem_enchimento(depois) == self._sem_enchimento(post))
                else:
                    ok = f" {antes} ".endswith(f" {pre} " if pre else " ") and f" {depois} ".startswith(
                        f" {post} " if post else " ")
                curto = len(normalize(falado).replace(" ", "")) < NOME_CURTO
                if ok and parcial and curto and not self._sem_enchimento(f"{pre} {post}"):
                    continue
                if ok:
                    return Intent(name, text, pilotos=list(self.pilotos[falado]))
        return None

    def resposta_de_quem(self, text: str) -> Intent | None:
        t = self._sem_enchimento(self.strip_wake(text))
        words = [w for w in t.split() if w not in _EM_VOLTA_DA_POSICAO]
        if (got := read_number(words, 0)) and got[0] and got[1] == len(words):
            return Intent("piloto_info", text, got[0])
        if len(words) == 1 and (pos := posicao_falada(words[0])):
            return Intent("piloto_info", text, pos)
        achou = self.match(text, estrito=True)
        return achou if achou is not None and achou.pilotos else None

    def check_vocabulary(self, knows_word) -> list[str]:
        removed = []
        for cmd in self.commands.values():
            keep = []
            for fr in cmd.phrases:
                words = [w for w in _sem_lugares(fr).lower().split() if w]
                unknown = [w for w in words if not knows_word(w)]
                if unknown:
                    removed.append(f"'{fr}' ({cmd.name}): o reconhecedor não conhece {', '.join(unknown)}")
                else:
                    keep.append(fr)
            cmd.phrases = keep
        for w in list(self.wake):
            if not all(knows_word(x) for x in w.lower().split()):
                removed.append(f"ativação '{w}' tem palavra desconhecida")
        self.problems.extend(removed)
        self._index()
        return removed

    def grammar(self) -> list[str]:
        frases: set[str] = set(self.wake)
        for cmd in self.commands.values():
            for fr in cmd.phrases:
                if "{piloto}" in fr:
                    continue
                if "{litros}" in fr:
                    frases.update(fr.replace("{litros}", N.extenso(n)) for n in range(1, LITROS_MAX + 1))
                elif "{n}" in fr:
                    frases.update(fr.replace("{n}", n) for n in numeros_falados())
                else:
                    frases.add(fr)
        frases.update(self._frases_de_piloto(self.pilotos_certos))
        frases.update(f"{w} {f}" for w in self.wake for f in list(frases) if f not in self.wake)
        return sorted(frases) + ["[unk]"]

    def _wake_variants(self) -> list[str]:
        variants = list(self._wake_norm)
        for w in self._wake_norm:
            parts = w.split()
            if len(parts) > 1:
                variants.append("^" + parts[-1])
        return variants

    def _after_wake(self, t: str) -> str | None:
        words = t.split()
        for w in self._wake_variants():
            if w.startswith("^"):
                if t == w[1:] or t.startswith(w[1:] + " "):
                    return t[len(w) - 1:].strip()
                continue
            n = len(w.split())
            for i in range(min(WAKE_MAX_ANTES, len(words) - n) + 1):
                if " ".join(words[i:i + n]) == w:
                    if i and words[0] in _ANTES_E_CONVERSA:
                        return None
                    return " ".join(words[i + n:])
        return None

    def chamada_no_meio(self, text: str) -> bool:
        words = normalize(text).split()
        for w in self._wake_norm:
            n = len(w.split())
            for i in range(min(WAKE_MAX_ANTES, len(words) - n) + 1):
                if " ".join(words[i:i + n]) == w:
                    return bool(i) and words[0] not in _CHAMANDO
        return False

    def has_wake(self, text: str) -> bool:
        return self._after_wake(normalize(text)) is not None

    def strip_wake(self, text: str) -> str:
        t = normalize(text)
        depois = self._after_wake(t)
        if depois is not None:
            return depois
        for w in self._wake_variants():
            if not w.startswith("^"):
                t = t.replace(w, " ")
        return " ".join(t.split())

    def sobra_de_conversa(self, text: str) -> bool:
        t = normalize(text)
        return t in _SOBRAS or self._sem_enchimento(t) in _SOBRAS

    def _curta_o_bastante(self, t: str) -> bool:
        vocab = {w for c in self.commands.values() if c.always_on for f in c.phrases for w in normalize(f).split()}
        extras = [w for w in t.split() if w not in vocab]
        return len(extras) <= 1 and not any(w in _MUDA_O_SENTIDO for w in extras)

    def _chamada_parcial(self, t: str) -> bool:
        words = t.split()
        for w in self._wake_norm:
            n = len(w.split())
            if any(" ".join(words[i:i + n]) == w for i in range(min(WAKE_MAX_ANTES, len(words) - n) + 1)):
                return False
        return self._after_wake(t) is not None

    def chamada_parcial(self, text: str) -> bool:
        return self._chamada_parcial(normalize(text))

    @staticmethod
    def _sem_enchimento(texto: str) -> str:
        return " ".join(w for w in texto.split() if w not in _ENCHIMENTO)

    def match(self, text: str, only_always_on: bool = False, estrito: bool = False, janela: bool = False) -> Intent | None:
        t = f" {self.strip_wake(text)} "
        if not t.strip():
            return None
        if only_always_on and not self._curta_o_bastante(t):
            return None
        pendurada = t.split()[-1] in _PENDURADAS
        parcial = estrito or self._chamada_parcial(normalize(text))
        resto = self._sem_enchimento(t)
        if self.pilotos and not only_always_on and (achou := self._match_piloto(text, t, parcial)):
            return achou
        for key, name, has_n in self._entries:
            if only_always_on and not self.commands[name].always_on:
                continue
            if has_n:
                pre, _, post = key.split("|")
                words = t.split()
                for i in range(len(words)):
                    got = read_number(words, i)
                    if not got or not got[0]:
                        continue
                    num, j = got
                    before = " ".join(words[:i])
                    after = " ".join(words[j:])
                    if (not pre or f" {before} ".endswith(f" {pre} ")) and (not post or f" {after} ".startswith(f" {post} ")):
                        if parcial and (self._sem_enchimento(before) != self._sem_enchimento(pre)
                                        or self._sem_enchimento(after) != self._sem_enchimento(post)):
                            continue
                        return Intent(name, text, num)
            elif f" {key} " in t:
                if parcial and resto != self._sem_enchimento(key):
                    continue
                if " " not in key and (pendurada or key in _SO_COM_A_CHAMADA_INTEIRA and self._chamada_parcial(normalize(text))):
                    continue
                if janela and " " not in key and len(resto.split()) > JANELA_MAX_PALAVRAS:
                    continue
                return Intent(name, text)
        return None
