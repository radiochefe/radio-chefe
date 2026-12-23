from __future__ import annotations

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.engineer.monitors.fuel import SECO_L
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionPhase

CONFIRM_S = 0.5
RUN_BEFORE_S = 2.0
PHASES = {SessionPhase.GREEN, SessionPhase.FORMATION, SessionPhase.COUNTDOWN}


class StallMonitor(Monitor):
    name = "motor"

    def __init__(self, phrases) -> None:
        super().__init__(phrases)
        self.reset()

    def reset(self) -> None:
        self.running_since: float | None = None
        self.off_since: float | None = None
        self.said = False

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not f.in_car or f.menu_open or ctx.over:
            self.off_since = None
            return []
        if f.car.fuel_l is not None and f.car.fuel_l <= SECO_L:
            return []
        t = f.t
        if f.car.engine_running:
            if self.running_since is None:
                self.running_since = t
            self.off_since = None
            self.said = False
            return []
        was_running = self.running_since is not None and (self.off_since or t) - self.running_since >= RUN_BEFORE_S
        if self.off_since is None:
            self.off_since = t
        if (self.said or not was_running or p.pit_mode not in (PitMode.NONE, PitMode.EXITING)
                or f.session.phase not in PHASES or t - self.off_since < CONFIRM_S):
            if not was_running:
                self.running_since = None
            return []
        self.said = True
        self.running_since = None
        m = self.msg(ctx, "apagou", "motor_apagou", Priority.EMERGENCIA, level=1, ttl=4)
        if m is not None:
            m.radio_fx = False
            m.still_valid = lambda: not (ctx.frame and ctx.frame.car.engine_running)
        return [m]
