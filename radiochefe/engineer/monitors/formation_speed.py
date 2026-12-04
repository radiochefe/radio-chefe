from __future__ import annotations

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase

FASES = {SessionPhase.FORMATION, SessionPhase.COUNTDOWN}
ANDANDO_KMH = 40.0
DEPOIS_DO_BRIEFING_S = 6.0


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

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if (self.lembrou or f is None or p is None or not f.in_car or f.menu_open
                or f.session.kind is not SessionKind.RACE or f.session.phase not in FASES
                or p.pit_mode is not PitMode.NONE or ctx.session_rules.rolling_start is False):
            return []
        if self.andando_desde is None:
            if f.car.speed * 3.6 >= ANDANDO_KMH:
                self.andando_desde = f.t
            return []
        if f.t - self.andando_desde < DEPOIS_DO_BRIEFING_S:
            return []
        self.lembrou = True
        if p.position == 1:
            return [self.msg(ctx, "lider", "apresentacao_lider", Priority.ALTA, level=1, ttl=30,
                             limite=N.extenso(int(self.limite_kmh)), segundos=N.extenso(int(self.limite_s)))]
        return [self.msg(ctx, "fila", "apresentacao_fila", Priority.ALTA, level=2, ttl=30)]
