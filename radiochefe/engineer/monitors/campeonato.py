from __future__ import annotations

import logging
import sqlite3
from datetime import datetime

from radiochefe import campeonato as K
from radiochefe.engineer import campeonato_falado as F
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.reconhecer import Banco, Sala, acabou, de_qual, ler_banco, noite, rivais
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext
from radiochefe.storage.reports import open_db
from radiochefe.telemetry.model import SessionKind, SessionPhase

log = logging.getLogger(__name__)

NO_GRID_S = 12.0
TENTA_S = 3.0
SEM_PAIS_S = 3.0
DEPOIS_S = 5.0


def distancias(ctx: RaceContext) -> dict[str, float]:
    f, eu = ctx.frame, ctx.player
    lap = ctx.my_pace() or ctx.fastest_lap_time()
    if f is None or eu is None or not lap or (meu := ctx.progress(eu)) is None:
        return {}
    return {c.name: (onde - meu) * lap for c in field.class_cars(f, eu.car_class)
            if c.name and (onde := ctx.progress(c)) is not None and (c.is_player or field.running(c))}


class CampeonatoMonitor(Monitor):
    name = "campeonato"

    def __init__(self, phrases, report) -> None:
        super().__init__(phrases)
        self.report = report
        self.strategy = None
        self.reset()

    def reset(self) -> None:
        self.banco: Banco | None = None
        self.camp: dict | None = None
        self.falta = False
        self.disse_antes = self.disse_depois = False
        self._no_grid_t: float | None = None
        self._tentou_t = -1e9
        self._fim_t: float | None = None

    def _ler(self) -> Banco:
        vazio = Banco([], [], {})
        if self.report.path is None or not self.report.path.exists():
            return vazio
        try:
            con = open_db(self.report.path, readonly=True)
            try:
                return ler_banco(con)
            finally:
                con.close()
        except sqlite3.Error:
            log.info("campeonatos: banco sem as tabelas")
            return vazio

    def _sala(self) -> Sala | None:
        s = self.report.cur
        if s is None or not s.meta or not s.classificacao:
            return None
        online = True if s.com_pais else False if s.sem_pais_s >= SEM_PAIS_S or s.pausa_s >= 2 else None
        return Sala(s.inicio, s.meta["pista"] or "", s.meta["classe"] or "", rivais(s.classificacao), online)

    def reconhecer(self) -> dict | None:
        if self.camp is not None:
            return self.camp
        sala = self._sala()
        if sala is None:
            return None
        if self.banco is None:
            self.banco = self._ler()
        achados = de_qual(self.banco.camps, sala, self.banco.modos)
        if len(achados) == 1:
            self.camp, self.falta = self._em_dia(self.banco, achados[0], sala.inicio, correndo=True)
            log.info("campeonato reconhecido (falta etapa: %s)", self.falta)
        elif not achados and (camp := self.banco.com_etapa_esquecida(sala)) is not None:
            self.camp, self.falta = camp, True
            log.info("campeonato reconhecido contra a IA, com uma etapa por adicionar")
        return self.camp

    @staticmethod
    def _em_dia(b: Banco, camp: dict, agora: str, correndo: bool) -> tuple[dict, bool]:
        soltas = b.faltando(camp, agora)
        hoje = [s for s in soltas if noite(s["inicio"]) == noite(agora) and s["sala"].online is not False]
        por_noite: dict[str, int] = {}
        for e in camp.get("etapas") or []:
            por_noite[n] = por_noite.get(n := noite(e.get("data") or ""), 0) + 1
        ja = por_noite.pop(noite(agora), 0)
        por_etapa = max((camp.get("regras") or {}).get("corridas_por_etapa") or 1, *por_noite.values(), 1)
        cabem = por_etapa - ja - (1 if correndo else 0)
        for s in hoje[-cabem:] if cabem > 0 else []:
            camp = F.juntar(camp, s)
        return camp, len(soltas) > len(hoje)

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        f = ctx.frame
        if self.report.path is None or f is None or f.session.kind is not SessionKind.RACE:
            return []
        if any(isinstance(e, ev.SessionFinished) for e in events) and not ctx.retired:
            self._fim_t = f.t
        if self._fim_t is not None:
            if self.disse_depois or f.t - self._fim_t < DEPOIS_S:
                return []
            self.disse_depois = True
            return [self._depois(ctx)]
        if ctx.race_start_t is not None or ctx.over or self.disse_antes:
            return []
        if not f.in_car or f.session.phase not in (SessionPhase.FORMATION, SessionPhase.COUNTDOWN):
            self._no_grid_t = None
            return []
        if self._no_grid_t is None:
            self._no_grid_t = f.t
        if f.t - self._no_grid_t < NO_GRID_S or f.t - self._tentou_t < TENTA_S:
            return []
        self._tentou_t = f.t
        camp = self.reconhecer()
        if camp is None:
            return []
        self.disse_antes = True
        texto = self._sem_etapa(camp) if self.falta else F.antes_da_largada(self._conta(camp, True))
        m = self.msg(ctx, "antes", "campeonato_texto", Priority.ALTA, level=3, ttl=75, texto=texto)
        if m is not None:
            m.still_valid = lambda: ctx.race_start_t is None
        return [m]

    def _depois(self, ctx: RaceContext) -> Message | None:
        camp = self.reconhecer()
        if camp is None or self.falta or not (texto := F.depois_da_bandeirada(self._conta(camp, ctx=ctx))):
            return None
        m = self.msg(ctx, "depois", "campeonato_texto", Priority.ALTA, level=2, ttl=60, texto=texto)
        if m is not None:
            m.post_race_ok = True
        return m

    def no_resultado(self, ctx: RaceContext) -> str:
        try:
            camp = self.reconhecer()
            texto = "" if camp is None or self.falta else F.depois_da_bandeirada(self._conta(camp, ctx=ctx))
        except Exception:  # noqa: BLE001 - a conta do campeonato com defeito não pode calar o resultado da corrida
            log.exception("campeonato na bandeirada")
            return ""
        if not texto:
            return ""
        self.disse_depois = True
        return " " + texto

    def _conta(self, camp: dict, antes_do_verde: bool = False, ctx: RaceContext | None = None) -> F.Conta:
        s = self.report.cur
        assert s is not None and s.meta is not None
        linhas, paradas = (s.classificacao, False) if ctx is None else self._como_termina(ctx, s.classificacao)
        c = F.Conta(camp, linhas, s.inicio, s.meta["pista"] or "", antes_do_verde)
        c.paradas = paradas
        return c

    def _como_termina(self, ctx: RaceContext, linhas: list[dict]) -> tuple[list[dict], bool]:
        eu = next((r for r in linhas if r.get("voce")), None)
        if eu is None or eu.get("fora"):
            return linhas, False
        fim = ctx.finished or ctx.over
        tempos = {} if fim or self.strategy is None else self.strategy.como_termina(ctx)
        paradas = bool(tempos)
        if not tempos:
            tempos = distancias(ctx)
            if not ctx.punicao_no_fim() and (fim or not any(ctx.penalties.values())):
                return linhas, False
        for nome in tempos:
            pune = ctx.punicao_no_fim() if nome == eu["nome"] else 0.0 if fim else ctx.penalties.get(nome) or 0.0
            tempos[nome] -= pune
        if fim:
            atras = [r for r in linhas[linhas.index(eu) + 1:] if r["classe"] == eu["classe"] and not r.get("fora")]
            caem = [r for r in atras if tempos.get(r["nome"], -1e9) > tempos.get(eu["nome"], 0.0)]
            if not caem:
                return linhas, False
            fila = [r for r in linhas if r is not eu]
            fila.insert(fila.index(caem[-1]) + 1, eu)
            return fila, False
        vagas = [i for i, r in enumerate(linhas) if r["nome"] in tempos and not r.get("fora")]
        ordem = sorted((linhas[i] for i in vagas), key=lambda r: -tempos[r["nome"]])
        fila = list(linhas)
        for i, r in zip(vagas, ordem, strict=True):
            fila[i] = r
        return fila, paradas and fila != linhas

    @staticmethod
    def _sem_etapa(camp: dict) -> str:
        return L(f"{F.nome_falado(camp['nome'])}: falta adicionar a etapa anterior no programa, sem ela a conta sai errada.",
                 f"{F.nome_falado(camp['nome'])}: the previous round hasn't been added to the program,"
                 " so the numbers would be wrong.")

    def resposta(self, ctx: RaceContext, sem_sessao: bool) -> str:
        f = ctx.frame
        if not sem_sessao and f is not None and f.session.kind is SessionKind.RACE and (camp := self.reconhecer()) is not None:
            if self.falta:
                return self._sem_etapa(camp)
            if ctx.over:
                texto = F.depois_da_bandeirada(self._conta(camp, ctx=ctx))
            elif ctx.race_start_t is None:
                texto = F.antes_da_largada(self._conta(camp, True))
            else:
                texto = F.durante(self._conta(camp, ctx=ctx))
            if texto:
                return texto
        b = self._ler()
        com = [c for c in b.camps if c.get("etapas")]
        agora = datetime.now()
        if com and not (com := [c for c in com if not acabou(c, K.limpar_regras(c.get("regras")), agora.date().isoformat())]):
            return L("Você não tem campeonato em andamento.", "You don't have a championship running.")
        if not com:
            return L("Você ainda não tem campeonato com corridas no programa.", "You don't have a championship with races yet.")
        camp = max(com, key=lambda c: max(str(e.get("data") or "") for e in c["etapas"]))
        camp, falta = self._em_dia(b, camp, agora.isoformat(timespec="seconds"), correndo=False)
        return self._sem_etapa(camp) if falta else F.fora_da_corrida(camp)
