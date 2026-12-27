from __future__ import annotations

import logging
import sqlite3
from datetime import datetime

from radiochefe.engineer import campeonato_falado as F
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.reconhecer import Banco, Sala, de_qual, ler_banco, noite, rivais
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.storage.reports import open_db
from radiochefe.telemetry.model import SessionKind, SessionPhase

log = logging.getLogger(__name__)

NO_GRID_S = 12.0
TENTA_S = 3.0
SEM_PAIS_S = 3.0
DEPOIS_S = 5.0


class CampeonatoMonitor(Monitor):
    name = "campeonato"

    def __init__(self, phrases, report) -> None:
        super().__init__(phrases)
        self.report = report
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
        return self.camp

    @staticmethod
    def _em_dia(b: Banco, camp: dict, agora: str, correndo: bool) -> tuple[dict, bool]:
        soltas = b.faltando(camp, agora)
        hoje = [s for s in soltas if noite(s["inicio"]) == noite(agora)]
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
        if camp is None or self.falta or not (texto := F.depois_da_bandeirada(self._conta(camp))):
            return None
        m = self.msg(ctx, "depois", "campeonato_texto", Priority.ALTA, level=2, ttl=60, texto=texto)
        if m is not None:
            m.post_race_ok = True
        return m

    def _conta(self, camp: dict, antes_do_verde: bool = False) -> F.Conta:
        s = self.report.cur
        assert s is not None and s.meta is not None
        return F.Conta(camp, s.classificacao, s.inicio, s.meta["pista"] or "", antes_do_verde)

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
                texto = F.depois_da_bandeirada(self._conta(camp))
            elif ctx.race_start_t is None:
                texto = F.antes_da_largada(self._conta(camp, True))
            else:
                texto = F.durante(self._conta(camp))
            if texto:
                return texto
        b = self._ler()
        com = [c for c in b.camps if c.get("etapas")]
        if not com:
            return L("Você ainda não tem campeonato com corridas no programa.", "You don't have a championship with races yet.")
        camp = max(com, key=lambda c: max(str(e.get("data") or "") for e in c["etapas"]))
        camp, falta = self._em_dia(b, camp, datetime.now().isoformat(timespec="seconds"), correndo=False)
        return self._sem_etapa(camp) if falta else F.fora_da_corrida(camp)
