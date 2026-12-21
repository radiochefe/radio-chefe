from __future__ import annotations

import math
from collections import deque

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import CarStatus, Flag, PitMode, SessionKind, SessionPhase

BIN_M = 20.0
MIN_SAMPLES = 20
LOOK_AHEAD_S = 9.0
LOOK_AHEAD_MIN_M = 250.0
MIN_AHEAD_M = 15.0
SLOW_RATIO = 0.45
REJOIN_FAR_S = 6.0
SLOW_FAR_S = 4.0
SLOW_MIN_NORMAL = 22.0
STOPPED_SPEED = 3.0
SPIN_ANGLE = math.radians(60)
SPIN_MIN_SPEED = 8.0
SPIN_CONFIRM_S = 0.1
SIDEWAYS_RECENT_S = 3.0
OFF_FAR_S = 6.0
SAME_INCIDENT_S = 10.0
AMARELA_PERTO_M = 1000.0
AMARELA_LENTO = 8.0
SPIN_DROP = 0.4
OFF_TRACK_M = 16.0
OFF_TRACK_FAR_M = 25.0
PIT_ZONE_BEFORE_M = 800.0
PIT_EXIT_GRACE_S = 20.0
BACKWARDS_M = 4.0
WRONG_WAY_MAX_SPEED = 30.0
REJOIN_WINDOW_S = 12.0
REPEAT_SAME_CAR_S = 20.0
REPEAT_ANY_S = 4.0
START_QUIET_S = 25.0
PIT_MERGE_WINDOW_S = 2.5
PIT_MERGE_REPEAT_S = 10.0
PIT_MERGE_LOOK_S = 7.0
PIT_MOVING_MIN = 15.0
MY_EXIT_GRACE_S = 8.0
PERTO_S = 4.0
JUNTAR_S = 2.0
LONGE_ENTRE_S = 10.0
SEMPRE_NA_HORA = ("contramao", "parado_pista")


SEVERITY = {"lento": 1, "voltando": 1, "fora": 2, "parado_fora": 2, "rodou": 3, "parado_pista": 4, "contramao": 4}


class _Bin:
    __slots__ = ("speeds", "pos", "n_pos")

    def __init__(self) -> None:
        self.speeds: deque[float] = deque(maxlen=40)
        self.pos: list[float] | None = None
        self.n_pos = 0

    def normal_speed(self) -> float | None:
        if len(self.speeds) < MIN_SAMPLES:
            return None
        v = sorted(self.speeds)
        return v[len(v) // 2]


class HazardMonitor(Monitor):
    name = "perigo"

    def __init__(self, phrases) -> None:
        super().__init__(phrases)
        self.track_bins: dict[str, list[_Bin]] = {}
        self.pit_exit_by_track: dict[str, float] = {}
        self.pit_entry_by_track: dict[str, float] = {}
        self.reset()

    def reset(self) -> None:
        self.hist: dict[int, deque[tuple[float, float, float]]] = {}
        self.trouble_t: dict[int, float] = {}
        self.sideways_since: dict[int, float] = {}
        self.sideways_t: dict[int, float] = {}
        self.slow_since: dict[int, tuple[float, float]] = {}
        self.warned_t: dict[int, tuple[float, str]] = {}
        self.last_warn_t = -1e9
        self.last_warn_kind = ""
        self.longe_desde: float | None = None
        self.last_far_t = -1e9
        self.pit_warned: set[int] = set()
        self.prev_pit: dict[int, PitMode] = {}
        self.exited_t: dict[int, float] = {}
        self.amarela_atras = False

    def _bins(self, ctx: RaceContext) -> list[_Bin] | None:
        f = ctx.frame
        if not f.session.track_id or not f.session.track_length or f.session.track_length > 100_000:
            return None
        bins = self.track_bins.get(f.session.track_id)
        if bins is None:
            bins = [_Bin() for _ in range(int(f.session.track_length // BIN_M) + 1)]
            self.track_bins[f.session.track_id] = bins
        return bins

    @staticmethod
    def _bin_of(bins: list[_Bin], d: float) -> _Bin:
        return bins[min(max(int(d // BIN_M), 0), len(bins) - 1)]

    def _learn(self, bins: list[_Bin], d: float, speed: float, pos) -> None:
        b = self._bin_of(bins, d)
        normal = b.normal_speed()
        b.speeds.append(speed)
        if pos is None or (normal is not None and speed < 0.85 * normal):
            return
        if b.pos is None:
            b.pos, b.n_pos = list(pos), 1
            return
        b.n_pos += 1
        a = max(1.0 / b.n_pos, 0.05)
        b.pos = [p0 + a * (p1 - p0) for p0, p1 in zip(b.pos, pos, strict=False)]

    def _really_backwards(self, c, old) -> bool:
        bins = getattr(self, "_bins_now", None)
        pos0 = old[3] if len(old) > 3 else None
        if c.speed > 100.0:
            return False
        if bins and c.world_pos is not None and c.lap_distance is not None:
            off = self._off_line(bins, c.lap_distance, c.world_pos)
            if off is not None and off > 12.0:
                return False
        if bins and pos0 is not None and c.world_pos is not None and c.lap_distance is not None:
            i = min(max(int(c.lap_distance // BIN_M), 0), len(bins) - 1)
            a, b = bins[i - 1], bins[(i + 1) % len(bins)]
            if a.pos is not None and b.pos is not None and a.n_pos >= MIN_SAMPLES and b.n_pos >= MIN_SAMPLES:
                tx, tz = b.pos[0] - a.pos[0], b.pos[2] - a.pos[2]
                dx, dz = c.world_pos[0] - pos0[0], c.world_pos[2] - pos0[2]
                if math.hypot(tx, tz) > 1.0 and math.hypot(dx, dz) > 1.0:
                    return tx * dx + tz * dz < 0
        return c.speed < WRONG_WAY_MAX_SPEED

    def _off_line(self, bins: list[_Bin], d: float, pos) -> float | None:
        i = min(max(int(d // BIN_M), 0), len(bins) - 1)
        b, nxt = bins[i], bins[(i + 1) % len(bins)]
        if pos is None or b.pos is None or nxt.pos is None or b.n_pos < MIN_SAMPLES or nxt.n_pos < MIN_SAMPLES:
            return None
        dx, dz = nxt.pos[0] - b.pos[0], nxt.pos[2] - b.pos[2]
        norm = math.hypot(dx, dz)
        if norm < 1.0:
            return None
        px, pz = pos[0] - b.pos[0], pos[2] - b.pos[2]
        return abs(px * dz - pz * dx) / norm

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or p.lap_distance is None or not f.in_car:
            return []
        if f.session.kind is SessionKind.TIME_ATTACK:
            return []
        bins = self._bins(ctx)
        self._bins_now = bins
        if bins is None:
            return []
        t, length = f.t, f.session.track_length
        out: list[Message | None] = []
        racing = f.session.phase is SessionPhase.GREEN and not f.flags.full_course_yellow
        since_start = ctx.seconds_since_race_start()
        quiet = (f.session.kind is SessionKind.RACE and (since_start is None or since_start < START_QUIET_S))

        if p.pit_mode is PitMode.NONE and racing:
            mine = self._bin_of(bins, p.lap_distance).normal_speed()
            if f.car.speed > STOPPED_SPEED * 3 and (mine is None or f.car.speed >= 0.85 * mine):
                self._learn(bins, p.lap_distance, f.car.speed, p.world_pos)
        look = max(LOOK_AHEAD_MIN_M, f.car.speed * LOOK_AHEAD_S)
        candidates = []
        for c in f.cars:
            if c.is_player or c.speed is None or not field.distancia_confiavel(c):
                continue
            prev_pit = self.prev_pit.get(c.index, c.pit_mode)
            self.prev_pit[c.index] = c.pit_mode
            if prev_pit is PitMode.EXITING and c.pit_mode is PitMode.NONE and f.session.track_id:
                self.pit_exit_by_track.setdefault(f.session.track_id, c.lap_distance)
                self.pit_warned.discard(c.index)
                self.exited_t[c.index] = t
            if prev_pit is PitMode.NONE and c.pit_mode is PitMode.ENTERING and f.session.track_id:
                self.pit_entry_by_track.setdefault(f.session.track_id, c.lap_distance)
            if c.pit_mode is not PitMode.NONE or c.status in (CarStatus.IN_GARAGE, CarStatus.FINISHED):
                self.hist.pop(c.index, None)
                continue
            h = self.hist.setdefault(c.index, deque(maxlen=20))
            h.append((t, c.lap_distance, c.speed, c.world_pos))
            normal = self._bin_of(bins, c.lap_distance).normal_speed()
            off = self._off_line(bins, c.lap_distance, c.world_pos)
            if (racing and c.speed > STOPPED_SPEED * 3 and (normal is None or c.speed >= 0.85 * normal)
                    and (off is None or off < OFF_TRACK_M / 2)):
                self._learn(bins, c.lap_distance, c.speed, c.world_pos)
            if not racing or quiet or p.pit_mode is not PitMode.NONE:
                continue
            ahead = (c.lap_distance - p.lap_distance) % length
            if not MIN_AHEAD_M < ahead < look:
                continue
            entry = self.pit_entry_by_track.get(f.session.track_id) or ctx.pit_entry_by_track.get(f.session.track_id)
            going_in = entry is not None and (entry - c.lap_distance) % length < PIT_ZONE_BEFORE_M
            near_pit = going_in or t - self.exited_t.get(c.index, -1e9) < PIT_EXIT_GRACE_S
            kind = self._classify(c, h, normal, off, t, near_pit)
            if kind == "lento" and ahead / max(f.car.speed, 10.0) > SLOW_FAR_S:
                since, seen = self.slow_since.get(c.index, (t, t))
                since = t if t - seen > 0.5 else since
                self.slow_since[c.index] = (since, t)
                low = min((x[2] for x in h if t - x[0] <= 1.5), default=c.speed)
                if t - since < 1.0 or c.speed > low + 1.0:
                    kind = None
            elif kind != "lento":
                self.slow_since.pop(c.index, None)
            if kind == "fora" and ahead / max(f.car.speed, 10.0) > OFF_FAR_S:
                kind = None
            if kind == "voltando" and ahead / max(f.car.speed, 10.0) > REJOIN_FAR_S:
                kind = None
            if kind:
                candidates.append((ahead, c, kind))

        if candidates and (self.amarela_atras or f.flags.player not in (Flag.YELLOW, Flag.DOUBLE_YELLOW)):
            out.append(self._avisar(ctx, t, candidates))
        else:
            self.longe_desde = None
        out.append(self._pit_merge(ctx, t))
        out.append(self._my_pit_exit(ctx, t))
        return out

    def _avisar(self, ctx: RaceContext, t: float, candidates: list) -> Message | None:
        f = ctx.frame
        speed = max(f.car.speed, 10.0)
        perto = [x for x in candidates if x[0] / speed <= PERTO_S or x[2] in SEMPRE_NA_HORA]
        if not perto:
            novos = [x for x in candidates if t - self.warned_t.get(x[1].index, (-1e9, ""))[0] > REPEAT_SAME_CAR_S]
            if not novos:
                return None
            if self.longe_desde is None:
                self.longe_desde = t
            if t - self.longe_desde < JUNTAR_S or t - self.last_far_t < LONGE_ENTRE_S or t - self.last_warn_t <= REPEAT_ANY_S:
                return None
            self.longe_desde = None
            if len({x[1].index for x in novos}) > 1:
                self.last_far_t = self.last_warn_t = t
                self.last_warn_kind = "varios"
                for _a, c, k in novos:
                    self.warned_t[c.index] = (t, k)
                indices = [x[1].index for x in novos]
                m = self.msg(ctx, "frente", "perigo_varios", Priority.ALTA, level=1, ttl=5, n=N.extenso(len(indices)))
                if m is not None:
                    m.still_valid = lambda ii=indices: any(self._ainda_a_frente(ctx, i) for i in ii)
                return m
            candidates = novos
        else:
            candidates = perto
        ahead, c, kind = min(candidates, key=lambda x: (-SEVERITY[x[2]], x[0]))
        last_t, last_kind = self.warned_t.get(c.index, (-1e9, ""))
        worse = bool(last_kind) and SEVERITY[kind] > SEVERITY[last_kind] and t - last_t > 1.0
        if worse and kind == self.last_warn_kind and t - self.last_warn_t <= REPEAT_ANY_S:
            worse = False
            self.warned_t[c.index] = (t, kind)
        if (t - last_t > REPEAT_SAME_CAR_S and t - self.last_warn_t > REPEAT_ANY_S) or worse:
            self.warned_t[c.index] = (t, kind)
            self.last_warn_t, self.last_warn_kind = t, kind
            eta = ahead / speed
            if eta > PERTO_S and kind not in SEMPRE_NA_HORA:
                self.last_far_t = t
            prio = Priority.EMERGENCIA if eta < 6.0 or kind in ("contramao", "parado_pista") else Priority.ALTA
            m = self.msg(ctx, "frente", f"perigo_{kind}", prio, level=1, ttl=4)
            if m is not None:
                m.still_valid = lambda i=c.index: self._ainda_a_frente(ctx, i)
            return m
        return None

    @staticmethod
    def _ainda_a_frente(ctx: RaceContext, index: int) -> bool:
        f, p = ctx.frame, ctx.player
        c = next((x for x in f.cars if x.index == index), None) if f else None
        if c is None or p is None or c.lap_distance is None or p.lap_distance is None or not f.session.track_length:
            return False
        return 0 < (c.lap_distance - p.lap_distance) % f.session.track_length < f.session.track_length / 2

    def onde_foi(self, ctx: RaceContext) -> str | None:
        f, p = ctx.frame, ctx.player
        bins = self._bins(ctx) if f is not None else None
        if p is None or p.lap_distance is None or not bins:
            return None
        length, atras = f.session.track_length, False
        for c in f.cars:
            if (c.is_player or c.speed is None or c.pit_mode is not PitMode.NONE or not field.distancia_confiavel(c)
                    or c.status in (CarStatus.IN_GARAGE, CarStatus.FINISHED)):
                continue
            normal = self._bin_of(bins, c.lap_distance).normal_speed()
            if c.speed >= max(AMARELA_LENTO, SLOW_RATIO * (normal or 0.0)):
                continue
            d = (c.lap_distance - p.lap_distance + length / 2) % length - length / 2
            if 0 < d <= AMARELA_PERTO_M:
                return "frente"
            atras = atras or -AMARELA_PERTO_M <= d <= 0
        return "atras" if atras else None

    def ja_avisado(self, ctx: RaceContext) -> bool:
        t = ctx.frame.t
        avisados = {i for i, (quando, _) in self.warned_t.items() if t - quando < SAME_INCIDENT_S}
        novos = [i for i, quando in self.trouble_t.items()
                 if t - quando < 1.0 and i not in avisados and self._ainda_a_frente(ctx, i)]
        return bool(avisados) and not novos

    def _spinning(self, c, h, t: float) -> bool:
        ant = next((x for x in reversed(h) if t - x[0] >= 0.15), None)
        if (c.heading is None or c.world_pos is None or ant is None or ant[3] is None or t - ant[0] > 0.6
                or not SPIN_MIN_SPEED < c.speed < 100.0):
            self.sideways_since.pop(c.index, None)
            return False
        dx, dz = c.world_pos[0] - ant[3][0], c.world_pos[2] - ant[3][2]
        andou = math.hypot(dx, dz) / (t - ant[0])
        dif = abs(math.remainder(c.heading - math.atan2(dx, dz), math.tau))
        if dif < SPIN_ANGLE or not 0.6 * c.speed < andou < 1.6 * c.speed:
            self.sideways_since.pop(c.index, None)
            return False
        self.sideways_t[c.index] = t
        return t - self.sideways_since.setdefault(c.index, t) >= SPIN_CONFIRM_S

    def _classify(self, c, h, normal: float | None, off: float | None, t: float, near_pit: bool = False) -> str | None:
        old = next((x for x in h if t - x[0] >= 0.9), None) if len(h) > 1 else None
        if old is not None:
            back = old[1] - h[-1][1]
            if back > BACKWARDS_M and back < 500 and c.speed > STOPPED_SPEED \
                    and self._really_backwards(c, old):
                self.trouble_t[c.index] = t
                return "contramao"
        if self._spinning(c, h, t):
            self.trouble_t[c.index] = t
            return "rodou"
        slow = normal is not None and normal >= SLOW_MIN_NORMAL and c.speed < SLOW_RATIO * normal
        losing = normal is not None and c.speed < 0.8 * normal
        off_track = off is not None and normal is not None and (
            (off > OFF_TRACK_M and losing) or (off > OFF_TRACK_FAR_M and c.speed < 0.95 * normal))
        if near_pit and c.speed >= STOPPED_SPEED:
            return None
        if c.speed < STOPPED_SPEED and (slow or off_track):
            self.trouble_t[c.index] = t
            return "parado_fora" if off_track else "parado_pista"
        if slow or off_track:
            first = c.index not in self.trouble_t or t - self.trouble_t[c.index] > REJOIN_WINDOW_S
            self.trouble_t[c.index] = t
            de_lado = c.heading is None or t - self.sideways_t.get(c.index, -1e9) < SIDEWAYS_RECENT_S
            if old is not None and old[2] > 0 and c.speed < (1 - SPIN_DROP) * old[2] and first and de_lado:
                return "rodou"
            return "fora" if off_track else "lento"
        tt = self.trouble_t.get(c.index)
        if tt is not None and 0.5 < t - tt < REJOIN_WINDOW_S and old is not None and c.speed > old[2] + 2.0:
            del self.trouble_t[c.index]
            return "voltando"
        return None

    def _my_pit_exit(self, ctx: RaceContext, t: float) -> Message | None:
        f, p = ctx.frame, ctx.player
        exit_d = self.pit_exit_by_track.get(f.session.track_id)
        if p.pit_mode is not PitMode.EXITING:
            self.my_exit_warned = False
            return None
        if exit_d is None or getattr(self, "my_exit_warned", False) or f.car.speed < 8.0 or p.lap_distance is None:
            return None
        length = f.session.track_length
        my_eta = ((exit_d - p.lap_distance) % length) / max(f.car.speed, 10.0)
        if my_eta > PIT_MERGE_LOOK_S:
            return None
        for c in f.cars:
            if c.is_player or c.pit_mode is not PitMode.NONE or c.lap_distance is None or (c.speed or 0) < 20.0:
                continue
            his_eta = ((exit_d - c.lap_distance) % length) / c.speed
            if c.speed < f.car.speed * 1.3 or his_eta < my_eta - 0.5:
                continue
            if his_eta < length / 2 / c.speed and abs(his_eta - my_eta) <= PIT_MERGE_WINDOW_S:
                self.my_exit_warned = True
                return self.msg(ctx, "box", "perigo_minha_saida", Priority.EMERGENCIA, level=1, ttl=4)
        return None

    def _pit_merge(self, ctx: RaceContext, t: float) -> Message | None:
        f, p = ctx.frame, ctx.player
        exit_d = self.pit_exit_by_track.get(f.session.track_id)
        if p.pit_mode is not PitMode.NONE:
            self.my_pit_t = t
        if exit_d is None or p.pit_mode is not PitMode.NONE or f.session.phase is not SessionPhase.GREEN:
            return None
        if t - getattr(self, "my_pit_t", -1e9) < MY_EXIT_GRACE_S:
            return None
        length = f.session.track_length
        me_to_exit = (exit_d - p.lap_distance) % length
        my_eta = me_to_exit / max(f.car.speed, 10.0)
        if my_eta > PIT_MERGE_LOOK_S:
            return None
        for c in f.cars:
            if c.is_player or c.pit_mode is not PitMode.EXITING or c.lap_distance is None or c.index in self.pit_warned:
                continue
            if (c.speed or 0.0) < PIT_MOVING_MIN or not c.lap_distance:
                continue
            his_eta = ((exit_d - c.lap_distance) % length) / max(c.speed or 0.0, 8.0)
            if his_eta > length / 2 / 8.0:
                continue
            if abs(his_eta - my_eta) <= PIT_MERGE_WINDOW_S:
                self.pit_warned.add(c.index)
                if t - getattr(self, "pit_merge_t", -1e9) < PIT_MERGE_REPEAT_S:
                    return None
                self.pit_merge_t = t
                return self.msg(ctx, "box", "perigo_saindo_box", Priority.EMERGENCIA, level=1, ttl=4)
        return None
