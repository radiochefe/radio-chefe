from __future__ import annotations

import json
import logging
import sqlite3
import statistics
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from radiochefe.state import events as ev
from radiochefe.state import field as fld
from radiochefe.state.fila_sc import FilaDoSafetyCar
from radiochefe.state.race_context import LapRecord, RaceContext
from radiochefe.storage import sala
from radiochefe.storage.acerto import Acerto
from radiochefe.storage.danos import Danos
from radiochefe.storage.fantasmas import Fantasmas, juntar_rastros, juntar_tabelas
from radiochefe.storage.freadas import Freadas
from radiochefe.storage.rastros import Rastros
from radiochefe.storage.tanque import Tanque
from radiochefe.storage.transito import Transito
from radiochefe.storage.trechos import MIN_M, Trecho, Trechos
from radiochefe.telemetry.model import DIA_TESTE, MODOS_DE_TEMPO, PitMode, SessionKind, SessionPhase

log = logging.getLogger(__name__)
_JA_FALHOU: set[str] = set()

DB_PATH = Path("data/radiochefe.db")
TRACE_STEP_M = 20.0
SOBRA_PONTOS = 3
FREANDO_M = 1.5
FINO_M = 4.0
JUNTAR_HORAS = 1.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessoes (
    id TEXT PRIMARY KEY,
    jogo TEXT, pista_id TEXT, pista TEXT, carro TEXT, classe TEXT, tipo TEXT,
    inicio TEXT, fim TEXT,
    voltas INTEGER, largada INTEGER, chegada INTEGER, carros INTEGER,
    melhor_volta REAL, abandono INTEGER, punicao_s REAL, multiclasse INTEGER,
    regras TEXT
);
CREATE TABLE IF NOT EXISTS voltas (
    sessao TEXT, n INTEGER, tempo REAL, combustivel REAL, valida INTEGER, pit INTEGER, verde INTEGER,
    primeira INTEGER, posicao INTEGER, setores TEXT, desgaste REAL, vel_max REAL, dano INTEGER,
    PRIMARY KEY (sessao, n)
);
CREATE TABLE IF NOT EXISTS falas (
    sessao TEXT, t REAL, chave TEXT, prioridade TEXT, texto TEXT
);
CREATE INDEX IF NOT EXISTS falas_sessao ON falas (sessao);
CREATE TABLE IF NOT EXISTS tracados (
    sessao TEXT, n INTEGER, dados TEXT, PRIMARY KEY (sessao, n)
);
CREATE TABLE IF NOT EXISTS classificacao (
    sessao TEXT PRIMARY KEY, dados TEXT
);
CREATE TABLE IF NOT EXISTS favoritas (sessao TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS campeonatos (id TEXT PRIMARY KEY, dados TEXT);
CREATE TABLE IF NOT EXISTS ligas (id TEXT PRIMARY KEY, dados TEXT);
CREATE TABLE IF NOT EXISTS rastros (
    sessao TEXT PRIMARY KEY, dados TEXT
);
CREATE TABLE IF NOT EXISTS freadas (
    sessao TEXT PRIMARY KEY, dados TEXT
);
CREATE TABLE IF NOT EXISTS transito (
    sessao TEXT PRIMARY KEY, dados TEXT
);
CREATE TABLE IF NOT EXISTS eventos (
    sessao TEXT, t REAL, volta INTEGER, tipo TEXT, detalhe TEXT
);
CREATE INDEX IF NOT EXISTS eventos_sessao ON eventos (sessao);
"""

SEM_TEMPO_SEM_LUGAR = ("classificacao", "treino")
TABELA_S = 3.0
TABELA_PROVA_S = 20.0
PAIS_MIN_S = 30.0
COR_VALE_S = 5.0
PARTE_QUE_CONTA = 0.25
PAUSA_MIN_S = 2.0

NEW_SESSION_COLUMNS = [("origem", "TEXT"), ("melhor_sessao", "REAL"), ("largada_classe", "INTEGER"),
                       ("chegada_classe", "INTEGER"), ("carros_classe", "INTEGER"), ("comprimento", "REAL"),
                       ("sala_provas", "TEXT")]
SESSION_COLUMNS = ["id", "jogo", "pista_id", "pista", "carro", "classe", "tipo", "inicio", "fim", "voltas",
                   "largada", "chegada", "carros", "melhor_volta", "abandono", "punicao_s", "multiclasse", "regras",
                   *[c for c, _ in NEW_SESSION_COLUMNS]]


_TIRAR_LUGAR_SEM_TEMPO = ("UPDATE sessoes SET chegada = NULL, chegada_classe = NULL WHERE tipo IN ('classificacao', 'treino') "
                          "AND COALESCE(melhor_volta, 0) <= 0")


def _desgaste_na_escala_da_hud(con: sqlite3.Connection) -> None:
    con.execute("BEGIN IMMEDIATE")
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] < 3:
            novas, antes = [], None
            for rowid, sessao, desgaste, medio, pneus in con.execute(
                    "SELECT rowid, sessao, desgaste, desgaste_medio, pneus FROM voltas ORDER BY sessao, n").fetchall():
                rodas = _rodas(pneus)
                vidas = [r[4] for r in rodas if r[4] is not None]
                gasto = (1 - min(vidas) / 100) if vidas else None
                anterior, antes = antes, (sessao, desgaste, antes[1] if antes and antes[0] == sessao else None)
                if gasto:
                    ja = desgaste is not None and desgaste >= 1.7 * gasto and desgaste - gasto > 0.003
                else:
                    a, b = (anterior[1], anterior[2]) if anterior and anterior[0] == sessao else (None, None)
                    ja = bool(desgaste and a and b is not None and desgaste >= 1.9 * a and a > 0.005
                              and desgaste - a > 3 * max(a - b, 0.0))
                _dobra_rodas(rodas)
                novas.append((_dobro(desgaste, ja), _dobro(medio, ja), json.dumps(rodas) if rodas else pneus, rowid))
            con.executemany("UPDATE voltas SET desgaste = ?, desgaste_medio = ?, pneus = ? WHERE rowid = ?", novas)
            trechos = []
            for rowid, detalhe in con.execute("SELECT rowid, detalhe FROM eventos WHERE tipo = 'trecho'").fetchall():
                try:
                    dados = json.loads(detalhe)
                except (TypeError, ValueError):
                    continue
                if isinstance(dados, dict) and (rodas := _rodas(json.dumps(dados.get("pneus")))):
                    trechos.append((json.dumps({**dados, "pneus": _dobra_rodas(rodas)}, ensure_ascii=False), rowid))
            con.executemany("UPDATE eventos SET detalhe = ? WHERE rowid = ?", trechos)
            con.execute("PRAGMA user_version = 3")
        con.commit()
    except BaseException:
        con.rollback()
        raise


def _rodas(pneus: str | None) -> list:
    try:
        rodas = json.loads(pneus) if pneus else []
    except ValueError:
        return []
    return rodas if isinstance(rodas, list) and len(rodas) == 4 and all(isinstance(r, list) and len(r) > 4 for r in rodas) else []


def _dobra_rodas(rodas: list) -> list:
    for r in rodas:
        if r[4] is not None:
            r[4] = round(max(100 - 2 * (100 - r[4]), 0.0), 1)
    return rodas


def _dobro(desgaste: float | None, ja: bool) -> float | None:
    return desgaste if desgaste is None or ja else min(2 * desgaste, 1.0)


def open_db(path: Path, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False)
        con.row_factory = sqlite3.Row
        return con
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, check_same_thread=False)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(sessoes)")}
    for name, kind in NEW_SESSION_COLUMNS:
        if name not in have:
            con.execute(f"ALTER TABLE sessoes ADD COLUMN {name} {kind}")
    if "compactada" not in have:
        con.execute("ALTER TABLE sessoes ADD COLUMN compactada INTEGER")
    colunas = {r[1] for r in con.execute("PRAGMA table_info(voltas)")}
    if "posicao_classe" not in colunas:
        con.execute("ALTER TABLE voltas ADD COLUMN posicao_classe INTEGER")
    if "desgaste_medio" not in colunas:
        con.execute("ALTER TABLE voltas ADD COLUMN desgaste_medio REAL")
    if "pneus" not in colunas:
        con.execute("ALTER TABLE voltas ADD COLUMN pneus TEXT")
    if "chuva" not in colunas:
        con.execute("ALTER TABLE voltas ADD COLUMN chuva REAL")
    if "danos" not in colunas:
        con.execute("ALTER TABLE voltas ADD COLUMN danos TEXT")
    if "acerto" not in colunas:
        con.execute("ALTER TABLE voltas ADD COLUMN acerto TEXT")
    if "tanque" not in colunas:
        con.execute("ALTER TABLE voltas ADD COLUMN tanque TEXT")
    if "outra_sala" not in have:
        con.execute("ALTER TABLE sessoes ADD COLUMN outra_sala INTEGER")
        conferir_salas(con)
    if con.execute("PRAGMA user_version").fetchone()[0] < 1:
        con.execute("UPDATE sessoes SET tipo = ? WHERE tipo = 'treino' AND carros = 1 "
                    "AND COALESCE(regras, '') NOT LIKE '%\"duration\"%'", (DIA_TESTE,))
        con.execute("PRAGMA user_version = 1")
    if con.execute("PRAGMA user_version").fetchone()[0] < 2:
        con.execute(_TIRAR_LUGAR_SEM_TEMPO)
        con.execute("PRAGMA user_version = 2")
    con.commit()
    if con.execute("PRAGMA user_version").fetchone()[0] < 3:
        _desgaste_na_escala_da_hud(con)
    if con.execute("PRAGMA user_version").fetchone()[0] < 4:
        con.execute("UPDATE voltas SET valida = 1 WHERE valida = 0 AND pit = 0 AND EXISTS (SELECT 1 FROM sessoes s WHERE "
                    "s.id = voltas.sessao AND s.tipo = 'time_attack' AND ABS(s.melhor_volta - voltas.tempo) < 0.002)")
        con.execute("PRAGMA user_version = 4")
        con.commit()
    return con


SQL_RECORDES = ("SELECT s.pista_id || '|' || s.carro AS chave, MIN(v.tempo) AS tempo "
                "FROM voltas v JOIN sessoes s ON s.id = v.sessao "
                "WHERE v.valida = 1 AND v.pit = 0 AND v.tempo > 0 AND s.carro <> '' GROUP BY s.pista_id, s.carro")


@dataclass
class _Sessao:
    id: str
    inicio: str
    t0: float
    laps: list[LapRecord]
    spoken_from: int
    meta: dict = field(default_factory=dict)
    posicoes: dict[int, tuple[int, int | None]] = field(default_factory=dict)
    fim: str | None = None
    meta_t: float = -1e9
    salva_em: int = -1
    tracados: dict[int, dict[str, list]] = field(default_factory=dict)
    pneus: dict[int, dict] = field(default_factory=dict)
    pneus_t: float = -1e9
    acerto: Acerto = field(default_factory=Acerto)
    tanque: Tanque = field(default_factory=Tanque)
    danos: Danos = field(default_factory=Danos)
    trechos: Trechos = field(default_factory=Trechos)
    rastros: Rastros = field(default_factory=Rastros)
    fantasmas: Fantasmas = field(default_factory=Fantasmas)
    freadas: Freadas = field(default_factory=Freadas)
    transito: Transito = field(default_factory=Transito)
    fila_sc: FilaDoSafetyCar = field(default_factory=FilaDoSafetyCar)
    chuva: dict[int, float] = field(default_factory=dict)
    pe: tuple[float, float, float, float] | None = None
    eventos: list[tuple[float, int, str, str]] = field(default_factory=list)
    classificacao: list[dict] = field(default_factory=list)
    carros: dict = field(default_factory=dict)
    voltas_carros: dict = field(default_factory=dict)
    visto_em: dict = field(default_factory=dict)
    _voltas_antes: dict = field(default_factory=dict)
    _classe: dict = field(default_factory=dict)
    _invalida: dict = field(default_factory=dict)
    base: int = 0
    pausa_s: float = 0.0
    carro_ia: bool = False
    andou: float = 0.0
    terminou: bool = False
    com_pais: bool = False
    sem_pais_s: float = 0.0
    tabela_t: float = -1e9
    tabela_vista: list | None = None
    presentes: int = 0
    _t_visto: float | None = None
    testes: int = 0
    _contador: int | None = None
    numeros: list[tuple[int, int]] = field(default_factory=list)

    def modo(self, session) -> str:
        if session.kind is not SessionKind.PRACTICE:
            return session.kind.value
        self.testes += 1 if session.test_day else -1
        return DIA_TESTE if self.testes > 0 else session.kind.value

    def olhar_sala(self, f) -> None:
        dt, self._t_visto = f.t - (self._t_visto if self._t_visto is not None else f.t), f.t
        sala_toda = [c for c in f.cars if c.name and fld.is_competitor(c)]
        rivais = [c for c in sala_toda if not c.is_player] if len(sala_toda) >= 2 else []
        if f.paused and 0 < dt and rivais:
            self.pausa_s += min(dt, 1.0)
        if any(c.nationality for c in rivais):
            self.com_pais = True
        elif rivais and all(c.nationality == 0 for c in sala_toda):
            self.sem_pais_s += min(max(dt, 0.0), 1.0)
        if not self.carro_ia:
            self.carro_ia = any((c.name or "").lower().endswith(sala.MARCA_IA) for c in f.cars)

    def largou_mao(self) -> bool:
        p = self.provas().split()
        ia = (sala.SEM_PAIS in p or sala.PAUSA in p) and sala.COM_PAIS not in p and sala.CARRO_IA not in p
        return self.meta.get("tipo") == "corrida" and ia and not self.terminou and self.andou < PARTE_QUE_CONTA

    def _quanto_andou(self, f, voltas: int) -> None:
        x = f.session
        if x.laps_total:
            self.andou = max(self.andou, voltas / x.laps_total)
        elif x.time_total and x.time_remaining is not None:
            self.andou = max(self.andou, 1 - x.time_remaining / x.time_total)

    def provas(self) -> str:
        return " ".join([sala.PAUSA] * (self.pausa_s >= PAUSA_MIN_S) + [sala.CARRO_IA] * self.carro_ia
                        + [sala.COM_PAIS] * self.com_pais
                        + [sala.SEM_PAIS] * (not self.com_pais and self.sem_pais_s >= PAIS_MIN_S))

    def contar(self, voltas: int, time_trial: bool) -> None:
        antes, self._contador = self._contador, voltas
        if antes is None or voltas == antes:
            return
        if voltas > antes:
            self.numeros.append((voltas, voltas + self.base))
        elif time_trial:
            self.base = max((n for _, n in self.numeros), default=0)

    def numeradas(self) -> list[tuple[int, LapRecord]]:
        if not self.base:
            return [(r.number, r) for r in self.laps]
        out, i = [], 0
        for r in self.laps:
            k = next((j for j in range(i, len(self.numeros)) if self.numeros[j][0] == r.number), None)
            if k is None:
                out.append((max((n for n, _ in out), default=0) + 1, r))
            else:
                out.append((self.numeros[k][1], r))
                i = k + 1
        return out


def _event_row(e: ev.Event, lap: int) -> tuple[str, str] | None:
    if isinstance(e, ev.PitEntered):
        return "box_entrada", ""
    if isinstance(e, ev.PitExited):
        return "box_saida", json.dumps({"pit_lane_s": round(e.lane_time, 1),
                                        "parado_s": round(e.stopped_time, 1) if e.stopped_time else None,
                                        "litros": round(e.fuel_added, 1) if e.fuel_added else None,
                                        "pneus": list(e.tyres), "servicos": e.servicos,
                                        "consertou": list(e.consertou),
                                        "composto": [e.compound_before, e.compound_after] if e.tyres else None,
                                        "onde": [None if x is None else round(x, 1) for x in e.onde] if e.onde else None})
    if isinstance(e, ev.DamageTaken):
        return "dano", json.dumps({k: v for k, v in asdict(e).items() if k != "t"}, ensure_ascii=False, default=str)
    if isinstance(e, ev.TrackLimitWarning):
        return "limite_de_pista", str(e.count)
    if isinstance(e, ev.SafetyCarChanged):
        return "safety_car", "entrou" if e.active else "saiu"
    if isinstance(e, ev.PlayerRetired):
        return "abandono", "desclassificado" if e.disqualified else ""
    if isinstance(e, ev.DriveThroughReceived):
        return "punicao", "drive-through"
    if isinstance(e, ev.StopGoReceived):
        return "punicao", "stop-and-go"
    if isinstance(e, ev.PersonalRecord):
        return "recorde", f"{e.time:.3f}"
    return None


def _voltas_det(ctx: RaceContext, c, voltas_carros: dict | None) -> list[list]:
    tempos = {n: (t, pit) for n, t, pit in ctx.rival_laps.get(c.index, [])}
    pos = (voltas_carros or {}).get(c.index, {})
    out = []
    for n in sorted(set(tempos) | set(pos)):
        t, pit = tempos.get(n, (None, False))
        p = pos.get(n, [None, None, True])
        out.append([n, round(t, 3) if t else None, bool(pit) or n in ctx.car_stops.get(c.index, []), p[2], p[0], p[1],
                    ctx.car_lap_sectors.get(c.index, {}).get(n)])
    return out


def _ordem_do_jogo(todos: dict, agora: dict, abandonou, quando: dict, cruzou_em) -> list:
    ordem = sorted((c for i, c in agora.items() if not abandonou(c)), key=lambda c: c.position)
    sairam = [(i, c) for i, c in todos.items() if i not in agora and not abandonou(c)]
    for _i, c in sorted(sairam, key=lambda x: (-quando.get(x[0], 0.0), x[1].position)):
        ordem.insert(min(c.position - 1, len(ordem)), c)
    fora = sorted((c for c in todos.values() if abandonou(c)),
                  key=lambda c: (-c.laps_completed, cruzou_em(c), c.position))
    return ordem + fora


def classificacao(ctx: RaceContext, vistos: dict | None = None, voltas_carros: dict | None = None,
                  visto_em: dict | None = None) -> list[dict]:
    from radiochefe.telemetry.model import CarStatus

    f = ctx.frame

    def conta(c) -> bool:
        return bool(c.name and c.position and "safety car" not in c.name.lower())

    agora = {c.index: c for c in f.cars if conta(c)}
    if vistos is not None:
        agora = {i: c for i, c in agora.items() if not (
            c.status is CarStatus.DNF and (v := vistos.get(i)) is not None and v.status is CarStatus.FINISHED)}
        vistos.update(agora)
        todos = dict(vistos)
        if visto_em is not None:
            visto_em.update(dict.fromkeys(agora, f.t))
    else:
        todos = agora
    if not todos:
        return []
    fora = (CarStatus.DNF, CarStatus.DQ)
    saiu = {i for i in todos if i not in agora}

    def abandonou(c) -> bool:
        voce = c.is_player and ctx.retired and not ctx.finished
        return c.status in fora or (voce and c.status is not CarStatus.FINISHED) or (
            c.index in saiu and c.status is not CarStatus.FINISHED)

    pela_lista = bool(saiu)
    if f.session.kind is SessionKind.RACE:
        def cruzou_em(c) -> float:
            cruzou = ctx.lap_cross.get(c.index)
            return cruzou[1] if cruzou and cruzou[0] == c.laps_completed and c.laps_completed else 0.0
        if saiu:
            cars = _ordem_do_jogo(todos, agora, abandonou, visto_em or {}, cruzou_em)
        else:
            cars = sorted(todos.values(), key=lambda c: c.position)
            if any(c.is_player and abandonou(c) for c in cars):
                cars = sorted(cars, key=lambda c: c.is_player and abandonou(c))
                pela_lista = True
    else:
        cars = sorted(todos.values(), key=lambda c: (c.index in saiu and not c.best_lap, c.best_lap is None,
                                                     c.best_lap or 0.0, c.position))

    def punicao(c) -> float:
        return (ctx.time_penalty_s if c.is_player else ctx.penalties.get(c.name)) or 0.0

    acabou = f.session.kind is SessionKind.RACE and cars[0].status is CarStatus.FINISHED

    def vem_vindo(c) -> bool:
        return (acabou and c.index not in saiu and c.status in (CarStatus.RACING, CarStatus.IN_PIT_LANE)
                and c.laps_completed > 0)

    def voltas(c) -> int:
        return c.laps_completed + 1 if vem_vindo(c) else c.laps_completed

    def passou_na(c, n: int) -> float | None:
        cruzou = ctx.lap_cross.get(c.index)
        if not cruzou or cruzou[0] not in (n, n + 1):
            return None
        if cruzou[0] == n:
            return cruzou[1]
        ultima = next((t for k, t, _ in reversed(ctx.rival_laps.get(c.index, [])) if k == n + 1), None) or c.last_lap
        return cruzou[1] - ultima if ultima else None

    def diff(a, b):
        if voltas(a) < voltas(b):
            return None, voltas(b) - voltas(a)
        n = min(a.laps_completed, b.laps_completed)
        ta, tb = passou_na(a, n), passou_na(b, n)
        if voltas(a) == voltas(b) and ta is not None and tb is not None:
            d = ta - tb
            if a.status is CarStatus.FINISHED and b.status is CarStatus.FINISHED:
                d += punicao(a) - punicao(b)
            return (round(max(d, 0.0), 3) if d > -0.5 else None), 0
        return None, 0

    lider, rows, prev = cars[0], [], None
    for pos, c in enumerate(cars, 1):
        gap = diff(c, lider) if c is not lider else (None, 0)
        inter = diff(c, prev) if prev is not None else (None, 0)
        rows.append({
            "pos": pos if pela_lista else c.position, "nome": c.name, "carro": c.car_name, "classe": c.race_class,
            "voce": (c.name == ctx.my_name) if ctx.my_name else c.is_player,
            "largada": ctx.grid_positions.get(c.index), "voltas": voltas(c), "previsto": vem_vindo(c), "melhor": c.best_lap,
            "paradas": [n for n in ctx.car_stops.get(c.index, []) if n <= max(c.laps_completed, 1)],
            "fora": abandonou(c),
            "saiu": c.index in saiu,
            "punicao_s": ctx.penalties.get(c.name),
            "desclassificado": c.status is CarStatus.DQ,
            "gap_s": gap[0], "gap_voltas": gap[1], "int_s": inter[0], "int_voltas": inter[1],
            "setores": _setores(ctx, c),
            "voltas_det": _voltas_det(ctx, c, voltas_carros),
            "setores_melhor": _setores_da_melhor(ctx, c),
        })
        prev = c
    if f.session.kind is SessionKind.RACE:
        for r, c in zip(rows, cars, strict=True):
            if c.status is CarStatus.FINISHED and r["voltas_det"] and r["voltas_det"][-1][0] == c.laps_completed:
                r["voltas_det"][-1][4] = r["pos"]
                r["voltas_det"][-1][5] = 1 + sum(1 for x in rows if x["pos"] < r["pos"] and x["classe"] == r["classe"])
    return rows


def _setores_da_melhor(ctx: RaceContext, c) -> list | None:
    jogo = [x for x in (c.best_sectors or ()) if x]
    if len(jogo) == 3 and c.best_lap and abs(sum(jogo) - c.best_lap) < 0.02:
        return [round(x, 3) for x in jogo]
    return ctx.best_lap_sectors.get(c.index)


def _setores(ctx: RaceContext, c) -> list | None:
    medidos = ctx.best_sector_any.get(c.index, [None, None, None])
    jogo = list(c.best_sectors) + [None] * 3
    out = [min((x for x in (medidos[i], jogo[i]) if x), default=None) for i in range(3)]
    return out if any(out) else None


class ReportWriter:
    def __init__(self, path: Path | None = DB_PATH, origem: str = "ao_vivo", inicio: str | None = None) -> None:
        self.path = path
        self.origem = origem
        self.inicio = inicio
        self._t_base: float | None = None
        self.cur: _Sessao | None = None
        self._volta_aberta_em: tuple[_Sessao, int] | None = None
        self._db: sqlite3.Connection | None = None
        self.saved: list[str] = []

    def _conn(self) -> sqlite3.Connection | None:
        if self.path is None:
            return None
        if self._db is None:
            try:
                self._db = open_db(self.path)
                juntar_time_trials(self._db)
            except sqlite3.Error:
                log.exception("Não consegui abrir o banco de relatórios em %s", self.path)
                self._db = None
        return self._db

    def recordes(self) -> dict[str, float]:
        if self.path is None or not self.path.exists():
            return {}
        db = self._conn()
        try:
            return dict(db.execute(SQL_RECORDES).fetchall()) if db is not None else {}
        except sqlite3.Error:
            log.exception("Não consegui ler os recordes das corridas guardadas")
            return {}

    def _fechar_sessao(self, spoken: list) -> None:
        if self.save(spoken) and self._db is not None:
            juntar_time_trials(self._db)
        self.cur = None

    def close(self) -> None:
        if self._db is not None:
            juntar_time_trials(self._db)
            self._db.close()
            self._db = None

    def observe(self, ctx: RaceContext, events: list[ev.Event], spoken: list) -> None:
        f, p = ctx.frame, ctx.player
        if f is None or p is None:
            return
        if any(isinstance(e, ev.SessionReset) for e in events) and self.cur is not None:
            self._fechar_sessao(spoken)
        if self.cur is None or self.cur.laps is not ctx.laps:
            if self.cur is not None:
                self._fechar_sessao(spoken)
            inicio = datetime.now().isoformat(timespec="seconds")
            if self.inicio:
                if self._t_base is None:
                    self._t_base = f.t
                try:
                    inicio = (datetime.fromisoformat(self.inicio) + timedelta(seconds=f.t - self._t_base)).isoformat(
                        timespec="seconds")
                except ValueError:
                    pass
            self.cur = _Sessao(uuid.uuid4().hex, inicio, f.t, ctx.laps, len(spoken))
        s = self.cur
        modo = s.modo(f.session)
        s.olhar_sala(f)
        s.contar(p.laps_completed, modo in MODOS_DE_TEMPO)
        lap_now = p.laps_completed + 1 + s.base
        fila = s.fila_sc.observe(f)
        if fila is not None and fila[0] == "fila":
            s.eventos.append((round(f.t - s.t0, 2), lap_now, "fila_sc", f"{fila[1]:.2f}"))
        for e in events:
            if isinstance(e, ev.LapCompleted) and p.position:
                s.posicoes.setdefault(e.number + s.base, (p.position, fld.class_position(f, p)))
            row = _event_row(e, lap_now)
            if row is not None and row[0] == "safety_car":
                antes = next((x[3] for x in reversed(s.eventos) if x[2] == "safety_car"), "saiu")
                if row[1] == antes.split()[0]:
                    continue
                row = (row[0], f"{row[1]} {ctx.lap_fraction():.2f}")
                if fila is not None and fila[0] == "saiu":
                    row = (row[0], f"{row[1]} {fila[1]:.2f} {fila[2]:.2f}")
            if row is not None and row[0] == "limite_de_pista" and p.lap_distance is not None:
                row = (row[0], f"{row[1]} {p.lap_distance:.0f}")
            if row is not None:
                s.eventos.append((round(f.t - s.t0, 2), lap_now, *row))
        if modo in MODOS_DE_TEMPO or not ctx.laps or p.laps_completed >= ctx.laps[-1].number:
            self._trace(ctx, s, lap_now)
            s.acerto.observe(ctx, lap_now)
            trecho = s.trechos.observe(f, p, lap_now - 1) if Trechos.vale(f.session.kind) else lap_now
            self._pneus(ctx, s, trecho)
            s.tanque.observe(ctx, trecho)
            s.danos.observe(ctx, trecho)
            if modo != "corrida" or f.session.phase is not SessionPhase.COUNTDOWN:
                _sem_derrubar(s.freadas.observe, f, p, lap_now)
            if modo == "corrida":
                _sem_derrubar(s.transito.observe, f, p, lap_now)
        if modo not in MODOS_DE_TEMPO:
            s.rastros.observe(f, p.race_class)
        elif f.session.kind is SessionKind.TIME_ATTACK:
            _sem_derrubar(s.fantasmas.observe, f)
        if f.weather.rain is not None:
            s.chuva[lap_now] = max(s.chuva.get(lap_now, 0.0), round(f.weather.rain, 3))
        self._voltas_dos_carros(f, s)
        end = any(isinstance(e, ev.SessionFinished | ev.PlayerRetired) for e in events)
        s.terminou = s.terminou or not ctx.retired and (ctx.finished or any(isinstance(e, ev.SessionFinished) for e in events))
        if modo == "corrida" and ctx.race_start_t is not None and not ctx.retired:
            s._quanto_andou(f, p.laps_completed)
        if not end and s.meta and f.t - s.meta_t < 1.0:
            return
        s.meta_t = f.t
        mine = [c for c in f.cars if c.race_class == p.race_class and c.name]
        cls_pos = sorted(c.position for c in mine if c.position)
        others = [c.best_lap for c in mine if c.best_lap]
        antes = s.meta or {}
        s.meta = {
            "jogo": f.game, "pista_id": f.session.track_id, "pista": f.session.track_name,
            "carro": p.car_name, "classe": p.car_class, "tipo": modo,
            "largada": ctx.start_position, "chegada": p.position,
            "carros": max(len([c for c in f.cars if c.name and fld.is_competitor(c)]), antes.get("carros") or 0),
            "melhor_volta": p.best_lap or antes.get("melhor_volta"),
            "abandono": bool(ctx.retired), "punicao_s": ctx.time_penalty_s,
            "multiclasse": bool(ctx.multiclass()),
            "regras": {k: v for k, v in asdict(ctx.session_rules).items() if v is not None and k != "raw"},
            "melhor_sessao": min(others) if others else antes.get("melhor_sessao"),
            "largada_classe": ctx.start_class_position,
            "chegada_classe": (cls_pos.index(p.position) + 1) if p.position in cls_pos else None,
            "carros_classe": len(mine), "comprimento": f.session.track_length,
        }
        if modo in MODOS_DE_TEMPO:
            s.classificacao = self._tabela_dos_fantasmas(ctx, s)
        elif modo in ("corrida", "classificacao", "treino"):
            s.classificacao = classificacao(ctx, s.carros, s.voltas_carros, s.visto_em)
            da_classe = [r for r in s.classificacao if r.get("classe") == p.race_class]
            eu = next((i for i, r in enumerate(da_classe) if r.get("voce")), None)
            if eu is not None:
                s.meta["chegada_classe"] = eu + 1
                s.meta["carros_classe"] = max(len(da_classe), s.meta["carros_classe"])
                s.meta["chegada"] = next(r["pos"] for r in s.classificacao if r.get("voce"))
        if modo in SEM_TEMPO_SEM_LUGAR and not s.meta["melhor_volta"]:
            s.meta["chegada"] = s.meta["chegada_classe"] = None
        if s.fim and not end and modo == "corrida":
            if len(s.laps) != s.salva_em:
                self.save(spoken)
            self._tabela_depois_da_bandeirada(f, s)
        if end:
            s.fim = datetime.now().isoformat(timespec="seconds") if self.origem == "ao_vivo" else s.inicio
            self.save(spoken)

    def _tabela_depois_da_bandeirada(self, f, s: _Sessao) -> None:
        linhas = s.classificacao
        presentes = sum(1 for c in f.cars if c.name and fld.is_competitor(c))
        if not linhas or presentes < s.presentes / 2:
            return
        s.presentes = presentes
        espera = TABELA_PROVA_S if any(r["voce"] and r["fora"] for r in linhas) else TABELA_S
        agora = [(r["nome"], r["pos"], r["voltas"], r["previsto"], r["fora"], r["punicao_s"]) for r in linhas]
        if agora == s.tabela_vista or f.t - s.tabela_t < espera:
            return
        db = self._conn()
        if db is None or s.id not in self.saved:
            return
        try:
            with db:
                guardar_tabela(db, s.id, linhas)
        except sqlite3.Error:
            log.exception("Não consegui atualizar a tabela depois da bandeirada")
            return
        s.tabela_t, s.tabela_vista = f.t, agora

    def _pneus(self, ctx: RaceContext, s: _Sessao, lap: int) -> None:
        f, p = ctx.frame, ctx.player
        car = f.car
        if not f.in_car or car.speed < 8.3 or len(car.tyres) != 4 or f.t - s.pneus_t < 0.5:
            return
        if p.pit_mode is not PitMode.NONE:
            return
        s.pneus_t = f.t
        acc = s.pneus.setdefault(lap, {"n": 0, "soma": [[0.0] * 4 for _ in range(4)], "cont": [[0] * 4 for _ in range(4)],
                                       "vida": [None] * 4, "freio": [None] * 4, "cor": []})
        acc["n"] += 1
        if ctx.cor_hud is not None and f.t - ctx.cor_hud[0] <= COR_VALE_S:
            acc["cor"].append(ctx.cor_hud[1])
        for i, ty in enumerate(car.tyres):
            for k, v in enumerate((ty.temp_inner_c, ty.temp_mid_c, ty.temp_outer_c, ty.pressure_kpa)):
                if v is not None and v > 0:
                    acc["soma"][i][k] += v
                    acc["cont"][i][k] += 1
            if ty.wear is not None:
                acc["vida"][i] = round((1 - ty.wear) * 100, 1)
            fr = car.brakes_temp_c[i] if i < len(car.brakes_temp_c) else None
            if fr is not None and (acc["freio"][i] is None or fr > acc["freio"][i]):
                acc["freio"][i] = fr

    @staticmethod
    def _pneus_da_volta(acc: dict | None, leituras: int = 5) -> str | None:
        if not acc or acc["n"] < leituras:
            return None
        def media(i, k):
            return round(acc["soma"][i][k] / acc["cont"][i][k], 1) if acc["cont"][i][k] else None
        fr = acc["freio"]
        cor = [round(statistics.median(x[i] for x in acc["cor"])) for i in range(4)] if len(acc["cor"]) >= 5 else [None] * 4
        return json.dumps([[media(i, 0), media(i, 1), media(i, 2), media(i, 3), acc["vida"][i],
                            round(fr[i]) if fr[i] is not None else None, cor[i]] for i in range(4)])

    def _trace(self, ctx: RaceContext, s: _Sessao, lap: int) -> None:
        f, p = ctx.frame, ctx.player
        if p.lap_distance is None or not f.in_car:
            return
        tr = s.tracados.setdefault(lap, {k: [] for k in ("d", "v", "a", "f", "m", "x", "z",
                                                         "fd", "fv", "fa", "ff", "fm", "ft", "fs")})
        foot = self._pe_sem_pausa(f, p.lap_distance, s, tr)
        b = int(p.lap_distance // TRACE_STEP_M)
        if tr["d"] and (b < tr["d"][-1] - 20 or (b < tr["d"][-1] and len(tr["d"]) <= SOBRA_PONTOS)):
            for k in tr:
                tr[k].clear()
        freando = (f.car.brake or 0.0) > 0.03 or abs(f.car.steering or 0.0) > 0.05
        if not tr["fd"] or p.lap_distance - tr["fd"][-1] >= (FREANDO_M if freando else FINO_M):
            self._ponto_fino(tr, f, p.lap_distance, foot)
        self._volta_aberta_em = (s, lap)
        if tr["d"] and b <= tr["d"][-1]:
            return
        wp = p.world_pos or (None, None, None)
        tr["d"].append(b)
        tr["v"].append(round(f.car.speed * 3.6, 1))
        tr["a"].append(round(foot, 2))
        tr["f"].append(round(f.car.brake or 0.0, 2))
        tr["m"].append(f.car.gear)
        tr["x"].append(round(wp[0], 1) if wp[0] is not None else None)
        tr["z"].append(round(wp[2], 1) if len(wp) > 2 and wp[2] is not None else None)

    @staticmethod
    def _ponto_fino(tr: dict, f, metro: float, foot: float) -> None:
        tr["fd"].append(round(metro, 1))
        tr["fv"].append(round(f.car.speed * 3.6, 1))
        tr["fa"].append(round(foot, 2))
        tr["ff"].append(round(f.car.brake or 0.0, 2))
        tr["fm"].append(f.car.gear)
        tr["fs"].append(round(100 * (f.car.steering or 0.0)))
        tr["ft"].append(round(f.car.lap_time, 3) if f.car.lap_time is not None else None)

    def freada_de_perto(self, f) -> None:
        aberta, p = self._volta_aberta_em, f.player
        if aberta is None or aberta[0] is not self.cur or p is None or p.lap_distance is None or not f.in_car or f.paused:
            return
        tr = aberta[0].tracados.get(aberta[1])
        if tr and tr["fd"] and FREANDO_M <= p.lap_distance - tr["fd"][-1] < 20:
            self._ponto_fino(tr, f, p.lap_distance, f.car.foot or 0.0)

    @staticmethod
    def _pe_sem_pausa(f, metro: float, s: _Sessao, tr: dict) -> float:
        foot = f.car.foot or 0.0
        if s.pe is None:
            s.pe = (f.t, metro, foot, foot)
            return foot
        t, antes_m, antes, bom = s.pe
        if f.car.speed > 15 and f.t > t and 0 <= metro - antes_m < 0.5 * f.car.speed * (f.t - t):
            if antes < bom:
                if tr["fd"] and tr["fd"][-1] == round(antes_m, 1):
                    tr["fa"][-1] = round(bom, 2)
                if tr["a"] and tr["a"][-1] == round(antes, 2) and tr["d"][-1] == int(antes_m // TRACE_STEP_M):
                    tr["a"][-1] = round(bom, 2)
            if metro - antes_m < 0.1:
                s.pe = (f.t, metro, bom, bom)
                return bom
        s.pe = (f.t, metro, foot, antes)
        return foot

    @staticmethod
    def _voltas_dos_carros(f, s: _Sessao) -> None:
        corrida = f.session.kind is SessionKind.RACE
        for c in sorted(f.cars, key=lambda c: c.position or 999):
            if not c.name or not c.position:
                continue
            i = c.index
            s._classe[i] = c.race_class
            antes = s._voltas_antes.get(i)
            if antes is not None and c.laps_completed > antes:
                pos, na_classe = c.position, fld.class_position(f, c)
                if corrida and fld.is_competitor(c):
                    na_frente = [j for j, n in s._voltas_antes.items() if j != i and n >= c.laps_completed]
                    pos = 1 + len(na_frente)
                    na_classe = 1 + sum(1 for j in na_frente if s._classe.get(j) == c.race_class)
                s.voltas_carros.setdefault(i, {})[c.laps_completed] = [pos, na_classe, not s._invalida.get(i, False)]
                if corrida and c.is_player:
                    s.posicoes[c.laps_completed + s.base] = (pos, na_classe)
                s._invalida[i] = False
            elif c.lap_invalid:
                s._invalida[i] = True
            s._voltas_antes[i] = c.laps_completed

    @staticmethod
    def _sem_volta_mas_com_tempos(s: _Sessao) -> bool:
        return s.meta.get("tipo") in ("treino", "classificacao") and any(
            r.get("melhor") and not r.get("voce") for r in s.classificacao or [])

    def _volta_aberta(self, s: _Sessao, n: int) -> tuple | None:
        danos = s.danos.da_volta(n)
        if not s.meta.get("abandono") or danos is None:
            return None
        pneus, tanque = self._pneus_da_volta(s.pneus.get(n)), s.tanque.da_volta(n)
        return round(s.meta_t - s.t0, 2), n, "volta_aberta", json.dumps(
            {"n": n, "pneus": json.loads(pneus) if pneus else None, "danos": json.loads(danos),
             "tanque": json.loads(tanque) if tanque else None})

    @staticmethod
    def _tanque_do_trecho(s: _Sessao, x: Trecho | None, k: int) -> str | None:
        texto = s.tanque.da_volta(k)
        if texto is None or x is None or not x.da_garagem or not s.tanque.encheu_na_garagem(k):
            return texto
        q = json.loads(texto)
        return json.dumps({"ini": q["box"][1], "fim": q["fim"]})

    def _da_volta(self, s: _Sessao, n: int, r: LapRecord) -> tuple:
        x = s.trechos.da_volta(n)
        k = x.k if x else n
        if r.partial:
            return None, self._pneus_da_volta(s.pneus.get(k)), s.danos.da_volta(k), None
        if x is None and s.trechos.todos:
            return r.fuel_used, None, None, None
        gasto = r.fuel_used
        if x is not None and x.por in ("linha", "volta") and (q := s.tanque.voltas.get(k)) and "box" not in q:
            gasto = q["ini"] - q["fim"]
        return gasto, self._pneus_da_volta(s.pneus.get(k)), s.danos.da_volta(k), self._tanque_do_trecho(s, x, k)

    def _trechos_sem_volta(self, s: _Sessao) -> list[tuple]:
        out = []
        for x in s.trechos.sem_volta():
            danos, tanque = s.danos.da_volta(x.k), self._tanque_do_trecho(s, x, x.k)
            curto = x.metros < MIN_M
            if curto and not s.danos.piorou(x.k, None if x.da_garagem else x.k - 1):
                continue
            pneus = self._pneus_da_volta(s.pneus.get(x.k), 1 if curto else 5) or (
                self._pneus_da_volta(s.pneus.get(x.k - 1)) if curto and not x.da_garagem else None)
            if pneus is None:
                continue
            out.append((round(x.t - s.t0, 2), x.depois, "trecho", json.dumps(
                {"saida": x.saida, "fim": x.fim, "tempo": round(x.tempo, 1) if x.tempo else None,
                 "pneus": json.loads(pneus), "danos": json.loads(danos) if danos else None,
                 "tanque": json.loads(tanque) if tanque else None})))
        return out

    @staticmethod
    def _tabela_dos_fantasmas(ctx: RaceContext, s: _Sessao) -> list[dict]:
        p = ctx.player
        if p is None or not s.fantasmas.todos:
            return []
        da_melhor = [round(x, 3) for x in (p.best_sectors or ())[:3] if x]
        meus = da_melhor if len(da_melhor) == 3 else ctx.best_lap_sectors.get(p.index)
        return s.fantasmas.tabela({
            "nome": p.name, "carro": p.car_name, "classe": p.race_class, "voce": True,
            "melhor": round(p.best_lap, 3) if p.best_lap else None, "setores_melhor": meus,
            "setores": ctx.best_sector_any.get(p.index) or meus})

    @staticmethod
    def _rastros_dos_fantasmas(s: _Sessao, numeradas: list[tuple[int, LapRecord]]) -> dict | None:
        if not s.fantasmas.todos:
            return None
        boas = [(r.time, n) for n, r in numeradas if r.time and r.valid and not r.pit and n in s.tracados]
        minha = min(boas, default=None)
        inteiro = (s.tracados[minha[1]] if minha else
                   max((s.tracados[n] for n, _ in numeradas if n in s.tracados), key=lambda t: len(t["d"]), default=None))
        nome = next((x["nome"] for x in s.classificacao if x.get("voce")), "")
        return s.fantasmas.rastros(nome, s.meta.get("comprimento"), inteiro,
                                   (minha[1], minha[0], s.tracados[minha[1]]) if minha else None)

    def save(self, spoken: list) -> bool:
        s = self.cur
        if s is None or not s.meta or (not s.laps and not (s.meta.get("tipo") == "corrida" and s.meta.get("abandono"))
                                       and not self._sem_volta_mas_com_tempos(s)):
            return False
        db = self._conn()
        if db is None or s.largou_mao():
            return False
        m = s.meta
        fim = s.fim or (datetime.now().isoformat(timespec="seconds") if self.origem == "ao_vivo" else s.inicio)
        falas = [(t, msg.key, msg.priority.name, msg.text) for t, msg in spoken[s.spoken_from:]]
        numeradas = s.numeradas()
        done = {n for n, _ in numeradas}
        values = [s.id, m["jogo"], m["pista_id"], m["pista"], m["carro"], m["classe"], m["tipo"], s.inicio, fim,
                  len(s.laps), m["largada"], m["chegada"], m["carros"], m["melhor_volta"], int(m["abandono"]),
                  m["punicao_s"], int(m["multiclasse"]), json.dumps(m["regras"], ensure_ascii=False, default=str),
                  self.origem, m["melhor_sessao"], m["largada_classe"], m["chegada_classe"], m["carros_classe"],
                  m["comprimento"], s.provas()]
        try:
            with db:
                for table in ("voltas", "falas", "tracados", "eventos", "classificacao", "rastros", "freadas", "transito"):
                    db.execute(f"DELETE FROM {table} WHERE sessao = ?", (s.id,))  # nosec B608 - tabela fixa
                db.execute(f"INSERT OR REPLACE INTO sessoes ({','.join(SESSION_COLUMNS)}) "
                           f"VALUES ({','.join('?' * len(SESSION_COLUMNS))})", values)
                db.executemany(
                    "INSERT OR REPLACE INTO voltas (sessao, n, tempo, combustivel, valida, pit, verde, primeira, posicao,"
                    " setores, desgaste, vel_max, dano, posicao_classe, desgaste_medio, pneus, chuva, danos, acerto,"
                    " tanque) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(s.id, n, r.time, gasto, int(r.valid), int(r.pit), int(r.green), int(r.first),
                      s.posicoes.get(n, (None, None))[0], json.dumps(list(r.sectors)), r.wear, r.top_speed,
                      int(r.damaged), s.posicoes.get(n, (None, None))[1], r.wear_avg, pneus,
                      s.chuva.get(n), danos, s.acerto.da_volta(n), tanque)
                     for n, r in numeradas for gasto, pneus, danos, tanque in (self._da_volta(s, n, r),)])
                db.executemany("INSERT OR REPLACE INTO tracados VALUES (?,?,?)",
                               [(s.id, n, json.dumps(tr, separators=(",", ":"))) for n, tr in s.tracados.items()
                                if n in done and len(tr["d"]) >= 10])
                db.executemany("INSERT INTO eventos VALUES (?,?,?,?,?)", [(s.id, *e) for e in s.eventos])
                db.executemany("INSERT INTO eventos VALUES (?,?,?,?,?)", [(s.id, *e) for e in self._trechos_sem_volta(s)])
                aberta = self._volta_aberta(s, max(done, default=0) + 1)
                if aberta:
                    db.execute("INSERT INTO eventos VALUES (?,?,?,?,?)", (s.id, *aberta))
                if s.classificacao:
                    db.execute("INSERT OR REPLACE INTO classificacao VALUES (?,?)",
                               (s.id, json.dumps(s.classificacao, ensure_ascii=False)))
                    if m["tipo"] == "corrida":
                        quali_pelo_grid(db, m["pista_id"], s.inicio, s.classificacao)
                        marcar_outra_sala(db, s.id, m["pista_id"], s.inicio, s.classificacao)
                rastros = s.rastros.dados() or _sem_derrubar(self._rastros_dos_fantasmas, s, numeradas)
                if rastros:
                    db.execute("INSERT OR REPLACE INTO rastros VALUES (?,?)",
                               (s.id, json.dumps(rastros, ensure_ascii=False, separators=(",", ":"))))
                molhadas = {n for n, r in numeradas if r.wet}
                for tabela, analise in (("freadas", _sem_derrubar(s.freadas.dados, molhadas, done)),
                                        ("transito", _sem_derrubar(s.transito.dados, done, molhadas))):
                    if analise:
                        db.execute(f"INSERT OR REPLACE INTO {tabela} VALUES (?,?)", (s.id, analise))  # nosec B608 - tabela fixa
                db.executemany("INSERT INTO falas VALUES (?,?,?,?,?)",
                               [(s.id, round(t - s.t0, 2), k, pr, tx) for t, k, pr, tx in falas])
        except sqlite3.Error:
            log.exception("Não consegui salvar o relatório")
            return False
        if s.id not in self.saved:
            self.saved.append(s.id)
        s.salva_em = len(s.laps)
        return True


def juntar_time_trials(db: sqlite3.Connection) -> int:
    juntados = 0
    try:
        linhas = db.execute("SELECT id, pista_id, carro, tipo, inicio, fim, origem, compactada FROM sessoes "
                            "ORDER BY inicio").fetchall()
        with db:
            ant = None
            for x in linhas:
                sid, pista, carro, tipo, inicio, fim, origem, compactada = tuple(x)
                atual = {"id": sid, "chave": (pista, carro, origem, tipo), "inicio": inicio, "fim": fim or inicio}
                if tipo not in MODOS_DE_TEMPO or compactada or not carro:
                    ant = None
                    continue
                if ant is None or ant["chave"] != atual["chave"] or not _perto(ant["fim"], inicio):
                    ant = atual
                    continue
                _mover_para(db, ant, atual)
                ant["fim"] = max(ant["fim"], atual["fim"])
                juntados += 1
    except sqlite3.Error:
        log.exception("Não consegui juntar os time trials")
        return 0
    return juntados


def _perto(fim: str, inicio: str) -> bool:
    try:
        return (datetime.fromisoformat(inicio) - datetime.fromisoformat(fim)).total_seconds() <= JUNTAR_HORAS * 3600
    except (TypeError, ValueError):
        return False


def _mover_para(db: sqlite3.Connection, ant: dict, atual: dict) -> None:
    de, para = atual["id"], ant["id"]
    n = db.execute("SELECT COALESCE(MAX(n), 0) FROM voltas WHERE sessao = ?", (para,)).fetchone()[0]
    dt = (datetime.fromisoformat(atual["inicio"]) - datetime.fromisoformat(ant["inicio"])).total_seconds()
    db.execute("UPDATE voltas SET sessao = ?, n = n + ? WHERE sessao = ?", (para, n, de))
    db.execute("UPDATE tracados SET sessao = ?, n = n + ? WHERE sessao = ?", (para, n, de))
    db.execute("UPDATE eventos SET sessao = ?, volta = volta + ?, t = t + ? WHERE sessao = ?", (para, n, dt, de))
    db.execute("UPDATE falas SET sessao = ?, t = t + ? WHERE sessao = ?", (para, dt, de))
    _juntar_fantasmas(db, de, para, n)
    _juntar_freadas(db, de, para, n)
    db.execute("UPDATE OR REPLACE favoritas SET sessao = ? WHERE sessao = ?", (para, de))
    a, b = (db.execute("SELECT melhor_volta, melhor_sessao, fim, chegada, chegada_classe, carros, carros_classe "
                       "FROM sessoes WHERE id = ?", (i,)).fetchone() for i in (para, de))
    menor = [min((v for v in (a[i], b[i]) if v), default=None) for i in (0, 1)]
    db.execute("UPDATE sessoes SET melhor_volta = ?, melhor_sessao = ?, fim = ?, chegada = ?, chegada_classe = ?, "
               "carros = ?, carros_classe = ?, voltas = (SELECT COUNT(*) FROM voltas WHERE sessao = ?) WHERE id = ?",
               (*menor, max(a[2] or "", b[2] or "") or None, b[3] or a[3], b[4] or a[4], b[5] or a[5], b[6] or a[6],
                para, para))
    db.execute("DELETE FROM sessoes WHERE id = ?", (de,))


def _sem_derrubar(conta, *args):
    try:
        return conta(*args)
    except Exception:
        nome = conta.__qualname__
        if nome not in _JA_FALHOU:
            _JA_FALHOU.add(nome)
            log.exception("a análise %s falhou", nome)
        return None


def _juntar_fantasmas(db: sqlite3.Connection, de: str, para: str, n: int) -> None:
    for tabela, juntar in (("classificacao", lambda a, b: juntar_tabelas(a or [], b or [])),
                           ("rastros", lambda a, b: juntar_rastros(a, b, n))):
        a, b = ((json.loads(r[0]) if (r := db.execute(f"SELECT dados FROM {tabela} WHERE sessao = ?", (i,)).fetchone())  # nosec B608
                 else None) for i in (para, de))
        if b:
            db.execute(f"INSERT OR REPLACE INTO {tabela} VALUES (?,?)",  # nosec B608 - tabela fixa
                       (para, json.dumps(juntar(a, b), ensure_ascii=False, separators=(",", ":"))))
            db.execute(f"DELETE FROM {tabela} WHERE sessao = ?", (de,))  # nosec B608


def _juntar_freadas(db: sqlite3.Connection, de: str, para: str, n: int) -> None:
    a, b = ((json.loads(r[0]) if (r := db.execute("SELECT dados FROM freadas WHERE sessao = ?", (i,)).fetchone()) else None)
            for i in (para, de))
    if b:
        a = a or {"f": [], "molhadas": []}
        a["f"] += [[z[0] + n, *z[1:]] for z in b["f"]]
        a["molhadas"] += [k + n for k in b["molhadas"]]
        db.execute("INSERT OR REPLACE INTO freadas VALUES (?,?)", (para, json.dumps(a, separators=(",", ":"))))
        db.execute("DELETE FROM freadas WHERE sessao = ?", (de,))


def guardar_tabela(db: sqlite3.Connection, sid: str, linhas: list[dict]) -> None:
    db.execute("INSERT OR REPLACE INTO classificacao VALUES (?,?)", (sid, json.dumps(linhas, ensure_ascii=False)))
    voce = next((r for r in linhas if r.get("voce")), None)
    if voce is None:
        return
    da_classe = [r for r in linhas if r.get("classe") == voce.get("classe")]
    db.execute("UPDATE sessoes SET chegada = ?, chegada_classe = ?, carros_classe = MAX(COALESCE(carros_classe, 0), ?) "
               "WHERE id = ?", (voce["pos"], da_classe.index(voce) + 1, len(da_classe), sid))
    if not voce.get("melhor"):
        db.execute("UPDATE sessoes SET chegada = NULL, chegada_classe = NULL "
                   "WHERE id = ? AND tipo IN ('classificacao', 'treino')", (sid,))


OUTRA_SALA = 0.6
OUTRA_SALA_MIN_S = 300


def _grid_da_quali(quali: list[dict], grid: dict) -> bool | None:
    tempos = sorted((r["melhor"], grid[r["nome"]]) for r in quali if r.get("melhor") and grid.get(r["nome"]))
    if len(tempos) < 4:
        return None
    pares = [a[1] < b[1] for i, a in enumerate(tempos) for b in tempos[i + 1:]]
    return sum(pares) / len(pares) >= OUTRA_SALA


def _quali_antes(db: sqlite3.Connection, pista_id: str, inicio: str) -> tuple[str, float, list[dict]] | None:
    r = db.execute("SELECT s.id, s.inicio, s.fim, c.dados FROM sessoes s JOIN classificacao c ON c.sessao = s.id "
                   "WHERE s.pista_id = ? AND s.tipo = 'classificacao' AND s.inicio < ? AND s.voltas > 0 "
                   "ORDER BY s.inicio DESC LIMIT 1", (pista_id, inicio)).fetchone()
    if not r:
        return None
    agora = datetime.fromisoformat(inicio)
    if (agora - datetime.fromisoformat(r[1])).total_seconds() > 3 * 3600:
        return None
    return r[0], (agora - datetime.fromisoformat(r[2] or r[1])).total_seconds(), json.loads(r[3])


def marcar_outra_sala(db: sqlite3.Connection, sid: str, pista_id: str, inicio: str, corrida: list[dict]) -> bool:
    try:
        q = _quali_antes(db, pista_id, inicio)
        grid = {r["nome"]: r["largada"] for r in corrida if r.get("largada")}
        outra = q is not None and q[1] > OUTRA_SALA_MIN_S and _grid_da_quali(q[2], grid) is False
        db.execute("UPDATE sessoes SET outra_sala = ? WHERE id = ?", (int(outra), sid))
        return outra
    except (ValueError, KeyError, TypeError, sqlite3.Error):
        log.exception("Não consegui conferir se a corrida foi em outra sala")
        return False


def conferir_salas(db: sqlite3.Connection) -> None:
    try:
        corridas = db.execute("SELECT s.id, s.pista_id, s.inicio, c.dados FROM sessoes s JOIN classificacao c "
                              "ON c.sessao = s.id WHERE s.tipo = 'corrida' ORDER BY s.inicio").fetchall()
        for sid, pista_id, inicio, dados in corridas:
            corrida = json.loads(dados)
            marcar_outra_sala(db, sid, pista_id, inicio, corrida)
            q = _quali_antes(db, pista_id, inicio)
            grid = {r["nome"]: r["largada"] for r in corrida if r.get("largada")}
            if q is None or _grid_da_quali(q[2], grid) is not False:
                continue
            ordem = [grid[r["nome"]] for r in q[2] if grid.get(r["nome"])]
            if ordem == sorted(ordem):
                q[2].sort(key=lambda r: r.get("melhor") or 1e9)
                for i, r in enumerate(q[2], 1):
                    r["pos"] = i
                guardar_tabela(db, q[0], q[2])
    except (ValueError, KeyError, TypeError, sqlite3.Error):
        log.exception("Não consegui conferir as salas do histórico")


def quali_pelo_grid(db: sqlite3.Connection, pista_id: str, inicio: str, corrida: list[dict]) -> bool:
    grid = {r["nome"]: r["largada"] for r in corrida if r.get("largada")}
    if not grid:
        return False
    try:
        t_corrida = datetime.fromisoformat(inicio)
        for sid, ini in db.execute("SELECT id, inicio FROM sessoes WHERE pista_id = ? AND tipo = 'classificacao' "
                                   "AND inicio < ? ORDER BY inicio DESC LIMIT 1", (pista_id, inicio)):
            if (t_corrida - datetime.fromisoformat(ini)).total_seconds() > 3 * 3600:
                return False
            linha = db.execute("SELECT dados FROM classificacao WHERE sessao = ?", (sid,)).fetchone()
            if not linha:
                return False
            dados = json.loads(linha[0])
            if all(r.get("melhor") for r in dados):
                return False
            if _grid_da_quali(dados, grid) is False:
                return False
            dados.sort(key=lambda r: (grid.get(r["nome"], 999), r.get("pos") or 999))
            for i, r in enumerate(dados, 1):
                r["pos"] = i
            guardar_tabela(db, sid, dados)
            return True
    except (ValueError, KeyError, TypeError, sqlite3.Error):
        log.exception("Não consegui ajustar a quali pelo grid")
    return False
