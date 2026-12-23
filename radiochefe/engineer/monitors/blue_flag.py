from __future__ import annotations

from radiochefe.engineer.car_parts import car_type
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase

PASS_GAP_S = 1.0
PASS_MIN_M = 30.0
LAP_AHEAD = 0.5
SAME_PACE_S = 0.1
REPEAT_S = 90.0
FASTER_REPEAT_S = 600.0
START_QUIET_S = 60.0
FILA_S = 20.0
SEM_ABRIR_S = 120.0


class BlueFlagMonitor(Monitor):
    name = "azul"

    def __init__(self, phrases, car_types: dict | None = None) -> None:
        super().__init__(phrases)
        self.car_types = car_types or {}
        self.reset()

    def reset(self) -> None:
        self.said_t: dict[int, float] = {}
        self.abriu_t = self.livre_t = -1e9
        self.quiet_until: dict[int, float] = {}

    def lapping_cars(self, ctx: RaceContext) -> list[tuple[float, object]]:
        f, p = ctx.frame, ctx.player
        length = f.session.track_length
        my_prog = ctx.progress(p)
        zone = max(PASS_MIN_M, f.car.speed * PASS_GAP_S)
        out = []
        for c in field.class_cars(f, p.car_class):
            if c.is_player or c.lap_distance is None or c.pit_mode is not PitMode.NONE or not field.running(c):
                continue
            d = (p.lap_distance - c.lap_distance) % length
            prog = ctx.progress(c)
            if 0 < d <= zone and prog is not None and my_prog is not None and prog - my_prog >= LAP_AHEAD:
                out.append((d / max(f.car.speed, 10.0), c))
        return sorted(out, key=lambda x: x[0])

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if (f is None or p is None or f.session.kind is not SessionKind.RACE or ctx.over or not f.in_car
                or f.session.phase is not SessionPhase.GREEN or f.flags.full_course_yellow
                or p.pit_mode is not PitMode.NONE or p.lap_distance is None or not f.session.track_length):
            return []
        since = ctx.seconds_since_race_start()
        if since is None or since < START_QUIET_S:
            return []
        t = f.t
        for _gap, c in self.lapping_cars(ctx):
            if t < self.quiet_until.get(c.index, -1e9) or t - self.said_t.get(c.index, -1e9) < REPEAT_S:
                continue
            self.said_t[c.index] = t
            return [self._message(ctx, c, t)]
        return []

    def _message(self, ctx: RaceContext, c, t: float) -> Message | None:
        p = ctx.player
        nome = field.spoken_name(c.name)
        lider = ctx.class_position(c) == 1
        if nome:
            quem = L(f"{nome}, o líder da classe,", f"{nome}, the class leader,") if lider else nome
        else:
            quem = L("o líder da classe", "the class leader") if lider else L("um carro da sua classe", "a car from your class")
        kind = car_type(p.car_class, p.car_name, self.car_types)
        mine, his = ctx.my_pace(), ctx.car_pace(c)
        if kind == "formula":
            return self.msg(ctx, "azul", "azul_formula", Priority.ALTA, level=2, ttl=5, quem=quem)
        if not mine or not his:
            return self.msg(ctx, "azul", "azul_sem_ritmo", Priority.ALTA, level=2, ttl=5, quem=quem)
        delta = mine - his
        if delta > SAME_PACE_S:
            fila, self.abriu_t = t - self.abriu_t < FILA_S, t
            if fila:
                return self.msg(ctx, "azul", "azul_mais_um", Priority.ALTA, level=2, ttl=5, quem=quem.rstrip(","))
            return self.msg(ctx, "azul", "azul_ele_mais_rapido", Priority.ALTA, level=2, ttl=5, quem=quem,
                            delta=N.segundos(delta))
        self.quiet_until[c.index] = t + FASTER_REPEAT_S
        repete, self.livre_t = t - self.livre_t < SEM_ABRIR_S, t
        if repete:
            return None
        frase = "azul_voce_mais_rapido" if -delta > SAME_PACE_S else "azul_mesmo_ritmo"
        return self.msg(ctx, "azul", frase, Priority.NORMAL, level=3, ttl=8, quem=quem,
                        delta=N.segundos(-delta))
