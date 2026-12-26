from __future__ import annotations

from radiochefe.engineer import punicao
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import CarStatus, PitMode, SessionKind, SessionPhase

FASES = {SessionPhase.FORMATION, SessionPhase.COUNTDOWN}
ANDANDO_KMH = 40.0
DEPOIS_DO_BRIEFING_S = 6.0
PASSOU_S = 0.5
NA_FRENTE_MAX_S = 5.0
PUNICAO_S = 15.0
PUNIDO_CERTO_S = 10.0
PUNICAO_VELOCIDADE_S = 5.0
PASSADO_MIN_KMH = 30.0


class FormationSpeedMonitor(Monitor):
    name = "apresentacao"

    def __init__(self, phrases, limite_kmh: float = 120.0, limite_s: float = 5.0) -> None:
        super().__init__(phrases)
        self.limite_kmh = limite_kmh
        self.limite_s = limite_s
        self.reset()

    def reset(self) -> None:
        self.andando_desde: float | None = None
        self.lembrou = False
        self.ordem: dict[int, int] = {}
        self.passou_desde: float | None = None
        self.avisou_passou = False
        self.punido = False
        self.acima_desde: float | None = None
        self.punido_velocidade = False

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if (f is None or p is None or not f.in_car or f.menu_open
                or f.session.kind is not SessionKind.RACE or f.session.phase not in FASES
                or p.pit_mode is not PitMode.NONE or ctx.session_rules.rolling_start is False):
            return []
        if self.andando_desde is None:
            if f.car.speed * 3.6 >= ANDANDO_KMH:
                self.andando_desde = f.t
                self.ordem = {c.index: c.position for c in f.cars if c.position}
            return []
        if ctx.jogo_guia:
            self.ordem = {c.index: c.position for c in f.cars if c.position}
            self.passou_desde = self.acima_desde = None
            return [self._lembrete(ctx)]
        return [self._lembrete(ctx), self._passou(ctx), self._correu_demais(ctx)]

    def _na_frente_de_quem_nao_devia(self, ctx: RaceContext) -> bool:
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not p.position or f.session.phase not in FASES:
            return False
        minha = self.ordem.get(p.index)
        return minha is not None and any(
            self.ordem.get(c.index, 999) < minha and c.position and c.position > p.position
            and c.pit_mode is PitMode.NONE and c.status is CarStatus.RACING and (c.speed or 0.0) * 3.6 >= PASSADO_MIN_KMH
            for c in f.cars if not c.is_player)

    def _passou(self, ctx: RaceContext) -> Message | None:
        t = ctx.frame.t
        if not self._na_frente_de_quem_nao_devia(ctx):
            self.passou_desde, self.avisou_passou = None, False
            return None
        if self.passou_desde is None:
            self.passou_desde = t
        if not self.punido and t - self.passou_desde > PUNIDO_CERTO_S:
            self.punido = True
            total = punicao.somar(ctx, PUNICAO_S)
            return self.msg(ctx, "punido_passou", "apresentacao_punido_passou", Priority.ALTA, level=1, ttl=20,
                            punicao=N.extenso(int(PUNICAO_S)), total=total)
        if self.avisou_passou or ctx.jogo_solta_ja or t - self.passou_desde < PASSOU_S:
            return None
        self.avisou_passou = True
        m = self.msg(ctx, "passou", "apresentacao_passou", Priority.EMERGENCIA, level=1, ttl=3)
        if m is not None:
            m.still_valid = lambda: self._na_frente_de_quem_nao_devia(ctx)
        return m

    def _correu_demais(self, ctx: RaceContext) -> Message | None:
        f, p = ctx.frame, ctx.player
        if self.punido_velocidade:
            return None
        if p.position != 1 or self.ordem.get(p.index) != 1 or f.car.speed * 3.6 <= self.limite_kmh:
            self.acima_desde = None
            return None
        if self.acima_desde is None:
            self.acima_desde = f.t
        if f.t - self.acima_desde <= self.limite_s:
            return None
        self.punido_velocidade = True
        total = punicao.somar(ctx, PUNICAO_VELOCIDADE_S)
        return self.msg(ctx, "punido_velocidade", "apresentacao_punido_velocidade", Priority.ALTA, level=1, ttl=20,
                        punicao=N.extenso(int(PUNICAO_VELOCIDADE_S)), limite=N.extenso(int(self.limite_kmh)),
                        total=total)

    def _lembrete(self, ctx: RaceContext) -> Message | None:
        f, p = ctx.frame, ctx.player
        if self.lembrou:
            return None
        if f.t - self.andando_desde < DEPOIS_DO_BRIEFING_S:
            return None
        self.lembrou = True
        if ctx.jogo_guia:
            m = self.msg(ctx, "jogo_guia", "largada_jogo_guia", Priority.ALTA, level=2, ttl=8)
            if m is not None:
                m.still_valid = lambda: ctx.jogo_guia and ctx.frame is not None and ctx.frame.session.phase in FASES
            return m
        sem_volta = ctx.sem_apresentacao()
        if p.position == 1:
            frase = "largada_movimento_lider" if sem_volta else "apresentacao_lider"
            return self.msg(ctx, "lider", frase, Priority.ALTA, level=1, ttl=30,
                            limite=N.extenso(int(self.limite_kmh)), segundos=N.extenso(int(self.limite_s)))
        return self.msg(ctx, "fila", "largada_movimento_fila" if sem_volta else "apresentacao_fila", Priority.ALTA,
                        level=2, ttl=30)
