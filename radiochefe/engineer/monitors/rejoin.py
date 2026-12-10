from __future__ import annotations

import math

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase

TROUBLE_RATIO = 0.45
TROUBLE_MIN_NORMAL = 20.0
STOPPED = 4.0
OFF_LINE_M = 16.0
OFF_LINE_SLOW = 0.8
TROUBLE_CONFIRM_S = 1.0
NORMAL_BEFORE_M, NORMAL_AFTER_M = 40.0, 80.0
PIT_GRACE_S = 25.0
RECOVERED_RATIO = 0.8
RECOVERED_S = 2.0
MAX_S = 60.0
CHECK_S = 0.5
BEHIND_MAX_M = 700.0
DANGER_S, CAUTION_S = 5.0, 10.0
FREE_S, FREE_M = 15.0, 1250.0
CLOSING_MIN = 3.0
TALK_GAP_S = 2.0
SPEAK_MIN_ETA_S = 1.2
LIVRE_CONFIRM_S = 1.0
TRAIN_S = 2.5
MAIS_UM_GAP_S = 3.0
START_QUIET_S = 30.0
SPIN_ANGLE = math.radians(60)
SPIN_MIN_SPEED = 4.0
SPIN_CONFIRM_S = 0.3
PIT_ENTRY_ZONE_M = 350.0


class RejoinMonitor(Monitor):
    name = "retorno"

    def __init__(self, phrases, hazards=None, class_names: dict[str, str] | None = None) -> None:
        super().__init__(phrases)
        self.hazards = hazards
        self.class_names = class_names or {}
        self.last_pit_t = -1e9
        self.reset()

    def reset(self) -> None:
        self.trouble_since: float | None = None
        self.active_since: float | None = None
        self.recovered_since: float | None = None
        self.spin_since: float | None = None
        self.rodou = False
        self.next_check = -1e9
        self.state: str | None = None
        self.threat_idx: int | None = None
        self.last_talk = -1e9
        self.had_traffic = False
        self.livre_since: float | None = None
        self.anunciados: set[int] = set()

    def _normal(self, ctx: RaceContext) -> float | None:
        if self.hazards is None:
            return None
        bins = self.hazards._bins(ctx)
        if not bins:
            return None
        d, length = ctx.player.lap_distance, ctx.frame.session.track_length
        vals = []
        x = d - NORMAL_BEFORE_M
        while x <= d + NORMAL_AFTER_M:
            v = self.hazards._bin_of(bins, x % length).normal_speed()
            if v is not None:
                vals.append(v)
            x += 20.0
        return min(vals) if vals else None

    def _off_line(self, ctx: RaceContext) -> float | None:
        if self.hazards is None:
            return None
        bins = self.hazards._bins(ctx)
        p = ctx.player
        return self.hazards._off_line(bins, p.lap_distance, p.world_pos) if bins else None

    def in_trouble(self, ctx: RaceContext) -> bool:
        f = ctx.frame
        v = f.car.speed
        normal = self._normal(ctx)
        if v < STOPPED:
            return True
        if normal is not None and normal >= TROUBLE_MIN_NORMAL and v < TROUBLE_RATIO * normal:
            return True
        lv = f.car.local_velocity
        if lv is not None and lv[1] < -2.0:
            return True
        off = self._off_line(ctx)
        return off is not None and off > OFF_LINE_M and normal is not None and v < OFF_LINE_SLOW * normal

    def _spinning(self, ctx: RaceContext) -> bool:
        lv = ctx.frame.car.local_velocity
        return (lv is not None and math.hypot(*lv) >= SPIN_MIN_SPEED
                and abs(math.atan2(lv[0], lv[1])) > SPIN_ANGLE)

    def _near_pit_entry(self, ctx: RaceContext) -> bool:
        f, p = ctx.frame, ctx.player
        entry, known = ctx.pit_entry_distance()
        if not known and self.hazards is not None:
            entry = getattr(self.hazards, "pit_entry_by_track", {}).get(f.session.track_id)
            known = entry is not None
        return bool(known) and (entry - p.lap_distance) % f.session.track_length < PIT_ENTRY_ZONE_M

    def recovered(self, ctx: RaceContext) -> bool:
        normal = self._normal(ctx)
        v = ctx.frame.car.speed
        return v >= RECOVERED_RATIO * normal if normal else v > 30.0

    def _eta(self, ctx: RaceContext, c, d: float) -> float:
        cap = max(c.speed or 0.0, 1.0)
        bins = self.hazards._bins(ctx) if self.hazards is not None else None
        if not bins:
            return d / cap
        length = ctx.frame.session.track_length
        total_t, walked, x = 0.0, 0.0, c.lap_distance
        while walked < d:
            seg = min(20.0, d - walked)
            v = self.hazards._bin_of(bins, x % length).normal_speed()
            v = min(v, cap) if v else cap
            total_t += seg / max(v, 3.0)
            walked += seg
            x += seg
        return total_t

    def traffic(self, ctx: RaceContext, max_m: float = BEHIND_MAX_M) -> list[tuple[float, float, object]]:
        f, p = ctx.frame, ctx.player
        length, mine = f.session.track_length, f.car.speed
        out = []
        for c in field.competitors(f):
            if c.is_player or not field.distancia_confiavel(c) or c.pit_mode is not PitMode.NONE or not field.running(c):
                continue
            d = (p.lap_distance - c.lap_distance) % length
            closing = (c.speed or 0.0) - mine
            if 0 < d <= max_m and closing >= CLOSING_MIN:
                out.append((self._eta(ctx, c, d), d, c))
        return sorted(out, key=lambda x: x[0])

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or p.lap_distance is None or not f.session.track_length or not f.in_car:
            return []
        t = f.t
        if p.pit_mode is not PitMode.NONE or f.car.pit_requested or f.car.pit_limiter:
            self.last_pit_t = t
        if (ctx.over or p.pit_mode is not PitMode.NONE or f.session.phase is not SessionPhase.GREEN
                or f.flags.full_course_yellow):
            self.reset()
            return []
        if not self._spinning(ctx):
            self.spin_since = None
        elif self.spin_since is None:
            self.spin_since = t
        elif t - self.spin_since >= SPIN_CONFIRM_S:
            self.rodou = True
        if not self.rodou and (t - self.last_pit_t < PIT_GRACE_S
                               or (f.car.speed >= STOPPED and self.active_since is None and self._near_pit_entry(ctx))):
            spin = self.spin_since
            self.reset()
            self.spin_since = spin
            return []
        if f.session.kind is SessionKind.RACE:
            since = ctx.seconds_since_race_start()
            if since is None or (since < START_QUIET_S and not self.rodou):
                return []
        if len(field.competitors(f)) < 2 or f.session.kind is SessionKind.TIME_ATTACK:
            return []
        if self.active_since is None:
            if not self.rodou and not self.in_trouble(ctx):
                self.trouble_since = None
                return []
            if self.trouble_since is None:
                self.trouble_since = t
            if not self.rodou and t - self.trouble_since < TROUBLE_CONFIRM_S:
                return []
            self.active_since, self.next_check = t, t
        if self.recovered(ctx):
            if self.recovered_since is None:
                self.recovered_since = t
            elif t - self.recovered_since >= RECOVERED_S:
                self.reset()
                return []
        else:
            self.recovered_since = None
        if t - self.active_since > MAX_S:
            self.reset()
            return []
        if t < self.next_check:
            return []
        self.next_check = t + CHECK_S
        return [self._evaluate(ctx, t)]

    def _evaluate(self, ctx: RaceContext, t: float) -> Message | None:
        cars = [x for x in self.traffic(ctx) if x[0] >= SPEAK_MIN_ETA_S]
        danger = [x for x in cars if x[0] <= DANGER_S]
        caution = [x for x in cars if DANGER_S < x[0] <= CAUTION_S]
        if danger:
            state, (eta, _d, car) = "perigo", danger[0]
        elif caution:
            state, (eta, _d, car) = "atencao", caution[0]
        else:
            state, eta, car = "livre", None, None
            if self.state is None and any(x[0] <= FREE_S for x in self.traffic(ctx, FREE_M)):
                return None
        new_car = car is not None and car.index != self.threat_idx and car.index not in self.anunciados
        if state != "livre" and self.state in ("perigo", "atencao") and not new_car:
            self.state, self.livre_since = state, None
            return None
        if state == "livre" and self.state in ("perigo", "atencao"):
            if self.livre_since is None:
                self.livre_since = t
            if t - self.livre_since < LIVRE_CONFIRM_S:
                return None
        if state != "livre":
            self.livre_since = None
        if state != "livre" and not new_car and car.index in self.anunciados:
            self.state, self.threat_idx = state, car.index
            return None
        changed = state != self.state or (state != "livre" and new_car)
        if not changed or (state != "perigo" and t - self.last_talk < TALK_GAP_S):
            return None
        prev = self.state
        seguindo = prev in ("perigo", "atencao")
        if seguindo and new_car and t - self.last_talk < MAIS_UM_GAP_S:
            return None
        threat_before = self.threat_idx
        self.state, self.threat_idx, self.last_talk = state, (car.index if car else None), t
        if state == "livre":
            passou = self.had_traffic and seguindo and threat_before is not None \
                and self._really_passed(ctx, threat_before)
            frase = "retorno_passou_livre" if passou else "retorno_livre"
            self.anunciados.clear()
            return self._msg(ctx, frase, Priority.ALTA, ttl=3, state=state)
        self.had_traffic = True
        grupo = [c for e, _d, c in cars if e <= eta + TRAIN_S and c.index not in self.anunciados]
        self.anunciados.update(c.index for c in grupo)
        self.anunciados.add(car.index)
        n = max(len(grupo), 1)
        quem = self._who(ctx, car)
        if seguindo and new_car:
            frase = "retorno_mais_varios" if n > 1 else "retorno_mais_um"
        elif state == "perigo":
            frase = "retorno_vindo_varios" if n > 1 else "retorno_vindo"
        else:
            frase = "retorno_chegando_varios" if n > 1 else "retorno_chegando"
        prio, ttl = (Priority.EMERGENCIA, 2.0) if state == "perigo" else (Priority.ALTA, 3)
        return self._msg(ctx, frase, prio, ttl=ttl, state=state, quem=quem, n=N.extenso(n), car_idx=car.index)

    def _really_passed(self, ctx: RaceContext, idx: int) -> bool:
        f, p = ctx.frame, ctx.player
        c = next((x for x in field.competitors(f) if x.index == idx), None)
        if c is None or c.lap_distance is None or c.pit_mode is not PitMode.NONE or not field.running(c):
            return False
        ahead = (c.lap_distance - p.lap_distance) % f.session.track_length
        return ahead < 300.0

    def _who(self, ctx: RaceContext, car) -> str:
        if car is not None and ctx.multiclass() and car.race_class != ctx.player.race_class:
            return field.class_label(car.car_class, self.class_names)
        return L("Carro", "Car")

    def _still_coming(self, ctx: RaceContext, idx: int) -> bool:
        return any(c.index == idx and eta >= SPEAK_MIN_ETA_S for eta, _d, c in self.traffic(ctx))

    def _msg(self, ctx: RaceContext, phrase: str, prio: Priority, ttl: float, state: str,
             car_idx: int | None = None, **values):
        m = self.msg(ctx, "volta", phrase, prio, level=1, ttl=ttl, **values)
        if m is not None:
            m.radio_fx = False
            if car_idx is None:
                m.still_valid = lambda: self.state == state
            else:
                m.still_valid = lambda: self.state == state and self._still_coming(ctx, car_idx)
        return m
