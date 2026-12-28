from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from radiochefe import campeonato as K
from radiochefe.pista_pelo_nome import mesma_pista
from radiochefe.telemetry.model import class_family

ANTES, DEPOIS = 60, 90
DIA_COMUM = 1 / 3
NOITE = timedelta(hours=6)
CONHECIDOS = 2
METADE, QUASE_TODOS = 0.5, 0.6
PARADO = timedelta(days=45)
SEMPRE_O_MESMO = 3
NO_NOME = tuple((re.compile(rf"\b(?:{n})\b"), re.compile(c), nome) for n, c, nome in (
    (r"porsche cup|carrera cup", r"Carrera Cup", "Carrera Cup"),
    (r"f ?3|formula 3", r"F-3", "F-3"), (r"f ?1|formula 1", r"F-(?!3|4)", "F1"), (r"lmp ?1", r"LMP1|P1", "LMP1"),
    (r"lmp ?2", r"LMP2", "LMP2"), (r"lmp ?3", r"LMP3", "LMP3"), (r"lmdh|lmh|hypercars?|gtp", r"LMDh|Hyper", "LMDh"),
    (r"gt ?1", r"GT1", "GT1"), (r"gt ?3", r"GT3", "GT3"), (r"gt ?4", r"GT4", "GT4"), (r"gte|gt ?2", r"GTE|GT2", "GTE"),
    (r"stock ?cars?", r"StockCar", "StockCarV8"), (r"sprint race", r"SprintRace", "SprintRace"),
    (r"(?:copa )?trucks?", r".*Truck", "Copa Truck")))


@dataclass(frozen=True)
class Sala:
    inicio: str
    pista: str = ""
    classe: str = ""
    pilotos: tuple[str, ...] = ()
    online: bool | None = None


@dataclass
class _Habito:
    dias: Counter = field(default_factory=Counter)
    minutos: list[int] = field(default_factory=list)
    datas: Counter = field(default_factory=Counter)
    classes: set[str] = field(default_factory=set)
    pilotos: set[str] = field(default_factory=set)
    rivais: int = 0
    pais: list[bool] = field(default_factory=list)


def _carro(nome: str) -> str:
    return re.sub(r"\s+-\s+(?:low|high) downforce$", "", _nome(nome))


def _quando(iso: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(iso)) - NOITE
    except ValueError:
        return None


def noite(iso: str) -> str:
    d = _quando(iso)
    return d.date().isoformat() if d else ""


def _nome(n: str) -> str:
    return " ".join(str(n).split()).casefold()


def apelidos(na_sala: list[str], no_camp: list[str]) -> dict[str, str]:
    exatos = {_nome(n): n for n in no_camp}
    out = {n: exatos[_nome(n)] for n in na_sala if _nome(n) in exatos}
    livres_sala, livres_camp = [n for n in na_sala if n not in out], [n for n in no_camp if n not in out.values()]
    pares = [(s, c) for s in livres_sala for c in livres_camp if _parecidos(s, c)]
    for s, c in pares:
        if sum(1 for x, y in pares if s == x or c == y) == 1:
            out[s] = c
    return out


def _parecidos(a: str, b: str) -> bool:
    x, y = K._limpo_nome(a).split(), K._limpo_nome(b).split()
    if not x or not y or len(x[0]) < 4 or x[0] != y[0]:
        return False
    n = min(len(x), len(y))
    return x[:n] == y[:n] or (len(x[0]) >= 5 and " " not in a.strip() and " " not in b.strip())


def _dia_da_etapa(e: dict) -> datetime | None:
    d = _quando(e.get("data") or "")
    return d + NOITE if d and e.get("manual") else d


def _habito(camp: dict, modos: dict[str, str]) -> _Habito:
    h = _Habito()
    for e in camp.get("etapas") or []:
        if d := _dia_da_etapa(e):
            dia = d.date().isoformat()
            if dia not in h.datas:
                h.dias[d.weekday()] += 1
            h.datas[dia] += 1
            if not e.get("manual"):
                h.minutos.append(d.hour * 60 + d.minute)
        if m := modos.get(e.get("sessao") or ""):
            h.pais.append(m == "online")
        for r in e.get("resultado") or []:
            if r["nome"] == K.VOCE:
                h.classes.add(class_family(r.get("classe")))
            else:
                h.pilotos.add(_nome(r["nome"]))
    h.classes |= set(camp.get("classes_dos_carros") or [])
    h.classes.discard("")
    for a, b in (camp.get("iguais") or {}).items():
        h.pilotos |= {_nome(a), _nome(b)} - {_nome(K.VOCE)}
    return h


def _no_ritmo(h: _Habito, d: datetime) -> bool | None:
    total = sum(h.dias.values())
    if not total:
        return None
    if h.dias[d.weekday()] / total >= DIA_COMUM:
        m = d.hour * 60 + d.minute
        return not h.minutos or min(h.minutos) - ANTES <= m <= max(h.minutos) + DEPOIS
    return None if total >= 3 and max(h.dias.values()) / total < DIA_COMUM else False


def pelo_nome(camp: dict, classe: str) -> bool | None:
    nome = K._limpo_nome(camp.get("nome") or "")
    ditos = [c for n, c, _ in NO_NOME if n.search(nome)]
    return any(c.match(classe) for c in ditos) if ditos and classe else None


def classe_escrita(camp: dict) -> str | None:
    if len(carros := set(camp.get("classes_dos_carros") or [])) == 1:
        return class_family(next(iter(carros)))
    nome = K._limpo_nome(camp.get("nome") or "")
    ditos = [n for escrito, _, n in NO_NOME if escrito.search(nome)]
    if "Carrera Cup" in ditos:
        return "Carrera Cup"
    return ditos[0] if len(ditos) == 1 else None


def acabou(camp: dict, regras: dict, dia: str) -> bool:
    quais = K.rodadas(camp)
    todas = set(range(1, regras["etapas_previstas"] + 1))
    if todas and not camp.get("reaberto") and {r[0] for r in quais} >= todas and not K.que_faltam(regras, quais):
        return True
    ultimo = max([_ultima(camp)[:10], *(e["data"] or "" for e in regras["calendario"])], default="")
    try:
        return datetime.fromisoformat(dia) - datetime.fromisoformat(ultimo) > PARADO
    except ValueError:
        return False


def nota(camp: dict, sala: Sala, modos: dict[str, str] | None = None) -> float:
    d = _quando(sala.inicio)
    if d is None or camp.get("finalizado"):
        return 0.0
    regras = K.limpar_regras(camp.get("regras"))
    agenda = regras["calendario"]
    dia, pista = d.date().isoformat(), K._limpo_nome(sala.pista)
    hoje = [e for e in agenda if e["data"] == dia]
    na_pista = any((x := K._limpo_nome(e["nome"])) and pista and (
        pista.startswith(x) or x.startswith(pista) or mesma_pista(e["nome"], [("sala", sala.pista)])) for e in hoje)
    h = _habito(camp, modos or {})
    if not h.datas and not h.pilotos:
        return 1.0 if na_pista else 0.0
    if acabou(camp, regras, dia):
        return 0.0
    if h.pais and sala.online is not None and sala.online != (sum(h.pais) * 2 >= len(h.pais)):
        return 0.0
    if etapas_cheias(camp, regras, h, dia, sala.online):
        return 0.0
    ritmo = True if hoje else _no_ritmo(h, d)
    mesmos = len({_nome(p) for p in sala.pilotos} & h.pilotos)
    parte = mesmos / len(sala.pilotos) if sala.pilotos else 0.0
    classe, dito = class_family(sala.classe), pelo_nome(camp, sala.classe)
    carro = classe in h.classes if h.classes else bool(dito)
    if not carro and not na_pista:
        if dito is False or (not h.classes and not hoje) or (len(h.classes) == 1 and len(h.datas) >= SEMPRE_O_MESMO):
            return 0.0
    if ritmo:
        vale = na_pista or (carro and mesmos >= CONHECIDOS) or parte >= METADE
        return 2 + parte + carro if vale else 0.0
    if ritmo is None or sala.online is False:
        return 1 + parte if carro and parte >= QUASE_TODOS else 0.0
    return 0.0


def etapas_cheias(camp: dict, regras: dict, h: _Habito, dia: str, online: bool | None) -> bool:
    ja = h.datas[dia]
    if not ja or online is False:
        return False
    outras = [n for x, n in h.datas.items() if x != dia]
    return bool(outras) and ja >= max(regras["corridas_por_etapa"], *outras)


def de_qual(camps: list[dict], sala: Sala, modos: dict[str, str] | None = None) -> list[dict]:
    notas = [(nota(c, sala, modos), c) for c in camps]
    melhor = max((n for n, _ in notas), default=0.0)
    return [c for n, c in notas if n > 0 and n >= melhor - 0.25]


@dataclass
class Banco:
    camps: list[dict]
    corridas: list[dict]
    modos: dict[str, str]

    def fora(self) -> list[tuple[dict, list[dict]]]:
        dentro = {e.get("sessao") for c in self.camps for e in c.get("etapas") or []}
        out = []
        for s in self.corridas:
            if s["id"] not in dentro and (s.get("voltas") or 0) > 0:
                cs = de_qual([c for c in self.camps if s["id"] not in (c.get("nao_sao") or []) and (
                    s["sala"].online is not False or s["inicio"] > _ultima(c))], s["sala"], self.modos)
                if cs:
                    out.append((s, cs))
        return out

    def faltando(self, camp: dict, antes_de: str) -> list[dict]:
        return [s for s, cs in self.fora() if len(cs) == 1 and cs[0]["id"] == camp["id"] and s["sala"].online is not False
                and _ultima(camp)[:10] <= s["inicio"][:10] and s["inicio"] < antes_de and nota(camp, s["sala"], self.modos) >= 2]


def _ultima(camp: dict) -> str:
    return max((str(e.get("data") or "") for e in camp.get("etapas") or []), default="")


def ler_banco(con) -> Banco:
    import json

    from radiochefe.storage import nick_steam, sala

    def lido(texto, vazio):
        try:
            return json.loads(texto) or vazio
        except (TypeError, ValueError):
            return vazio

    fechadas = {x["id"] for (d,) in con.execute("SELECT dados FROM ligas") if (x := lido(d, {})) and x.get("finalizado")}
    camps = [c for (d,) in con.execute("SELECT dados FROM campeonatos") if (c := lido(d, {})) and not c.get("finalizado")
             and c.get("liga") not in fechadas]
    if not camps:
        return Banco([], [], {})
    classe_do = {_carro(carro): class_family(classe) for carro, classe in con.execute(
        "SELECT DISTINCT carro, classe FROM sessoes WHERE carro IS NOT NULL AND classe IS NOT NULL")}
    for c in camps:
        c["classes_dos_carros"] = sorted({classe_do[x] for n in c.get("carros") or [] if (x := _carro(n)) in classe_do})
    cols = ("id", "pista", "pista_id", "inicio", "classe", "voltas", "multiclasse", "sala_provas")
    corridas = [dict(zip((*cols, "tabela"), r, strict=True)) for r in con.execute(
        "SELECT s.id, s.pista, s.pista_id, s.inicio, s.classe, s.voltas, s.multiclasse, s.sala_provas, c.dados FROM sessoes s "
        "JOIN classificacao c ON c.sessao = s.id WHERE s.tipo = 'corrida' ORDER BY s.inicio DESC LIMIT 200")][::-1]
    for s in corridas:
        s["tabela"] = lido(s["tabela"], [])
    modos = sala.modos({s["id"]: s["tabela"] for s in corridas}, {s["id"]: s["sala_provas"] for s in corridas}, nick_steam.nick())
    for s in corridas:
        s["sala"] = Sala(s["inicio"] or "", s["pista"] or "", s["classe"] or "", rivais(s["tabela"]),
                         {"online": True, "offline": False}.get(modos.get(s["id"], "")))
    return Banco(camps, corridas, modos)


def rivais(tabela: list[dict]) -> tuple[str, ...]:
    return tuple(str(x["nome"]) for x in tabela if x.get("nome") and not x.get("voce"))
