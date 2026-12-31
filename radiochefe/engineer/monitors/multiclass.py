from __future__ import annotations

import re
from dataclasses import dataclass
from dataclasses import field as dc_field

from radiochefe.config.rules import MulticlassRule
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import CarState, PitMode, SessionKind, SessionPhase, class_family

AVISADO_S = 90.0
POLL_S = 4.0
CONFIRM_S = 6.0
RECHECK_S = 30.0
COOLDOWN = {("lento", 1): 15.0, ("lento", 2): 15.0, ("rapido", 1): 15.0, ("rapido", 2): 15.0}
MIN_SPEED = 5.0
NA_CHUVA = 1.25
EARLY_MAX_M = 1500.0
EARLY_CATCH_S = 60.0
EARLY_COOLDOWN_S = 180.0
PASSED_GRACE_S = 45.0
ME_PASSOU_S = 60.0
LENTO_KMH = 60.0
RECUPERANDO_S = 20.0
PASS_WINDOW_M = 60.0
SIMILAR_PCT = 0.01
GERAL_JUNTO_S = 60.0
GERAL_REPETE_S = 180.0
GERAL_MAX = 2
CONVOY_SPREAD_M = 400.0
SESSIONS = (SessionKind.RACE, SessionKind.PRACTICE, SessionKind.QUALIFY)
RITMO_TIPICO = [("hypercar", 1.00), ("lmdh", 1.00), ("lmh", 1.00), ("lmp1", 1.00), ("lmp2", 1.04), ("lmp3", 1.11),
                ("gte", 1.12), ("gt3", 1.13), ("gt4", 1.22), ("tcr", 1.25)]


def ritmo_tipico(cls: str) -> float | None:
    c = (cls or "").lower()
    return next((r for k, r in RITMO_TIPICO if k in c), None)


def race_min_laps(track_length: float) -> int:
    if track_length < 1600:
        return 5
    if track_length < 2500:
        return 4
    if track_length < 4500:
        return 3
    return 2


@dataclass
class Side:
    cars: list[tuple[float, CarState]] = dc_field(default_factory=list)
    leader: bool = False
    fighting: bool = False

    @property
    def n(self) -> int:
        return len(self.cars)

    @property
    def names(self) -> set[str]:
        return {c.name for _, c in self.cars}

    def closest(self) -> tuple[float, CarState] | None:
        return min(self.cars, key=lambda x: abs(x[0])) if self.cars else None

    def classes(self) -> list[str]:
        out: list[str] = []
        for _, c in sorted(self.cars, key=lambda x: abs(x[0])):
            if c.race_class not in out:
                out.append(c.race_class)
        return out


@dataclass
class Approach:
    side: str
    car_class: str
    dist: float
    catch_s: float
    n: int

class MulticlassMonitor(Monitor):
    name = "multiclasse"

    def __init__(self, phrases, rule: MulticlassRule | None = None, class_names: dict[str, str] | None = None) -> None:
        super().__init__(phrases)
        self.rule = rule or MulticlassRule()
        self.class_names = class_names or {}
        self.reset()

    def reset(self) -> None:
        self.next_check = -1e9
        self.pending: tuple[Side, Side] | None = None
        self.last_t: dict[tuple[str, int], float] = {}
        self.last_names: dict[str, dict[str, float]] = {"rapido": {}, "lento": {}}
        self.caught_by: set[str] = set()
        self.caught: set[str] = set()
        self.on_track_since: float | None = None
        self.early_t: dict[tuple[str, str], float] = {}
        self.next_early = -1e9
        self.approaches: list[Approach] = []
        self.geral: list[tuple[float, CarState]] = []
        self.geral_antes: set[int] = set()
        self.geral_t: dict[int, float] = {}
        self.geral_dito_t = -1e9
        self._frame = None
        self.was_ahead: dict[int, bool] = {}
        self.passed_t: dict[int, float] = {}
        self._sep_antes: dict[int, float] = {}
        self.me_passou_t: dict[int, float] = {}
        self.lento_t = -1e9

    def label(self, cls: str, f=None) -> str:
        base = field.class_label(cls, self.class_names)
        f = f if f is not None else self._frame
        others = [c for c in field.classes(f) if c != class_family(cls)] if f is not None else []
        if not any(field.class_label(o, self.class_names) == base for o in others):
            return base
        gen = re.compile(r"_?Gen(\d+)$", re.IGNORECASE)
        m = gen.search(cls)
        numero = int(m.group(1)) if m else 1 if any(gen.search(o) and gen.sub("", o) == cls for o in others) else None
        if numero:
            return L(f"{base} geração {N.extenso(numero)}", f"{base} generation {N.extenso(numero)}")
        car = next((c for c in field.competitors(f) if c.race_class == cls and c.car_name), None)
        return car.car_name if car else cls.replace("_", " ")

    def scan(self, ctx: RaceContext) -> tuple[Side, Side] | None:
        f, p = ctx.frame, ctx.player
        self._frame = f
        length = f.session.track_length
        bests = field.class_best_laps(field.competitors(f))
        mine = bests.get(p.race_class)
        if p.best_lap:
            mine = min(mine or p.best_lap, p.best_lap)
        if not length:
            return None
        meu_tipico = ritmo_tipico(p.race_class)
        if not mine:
            if meu_tipico is None:
                return None
            mine = length / 45.0
        for c in field.competitors(f):
            if c.race_class not in bests and meu_tipico and ritmo_tipico(c.race_class):
                bests[c.race_class] = mine * ritmo_tipico(c.race_class) / meu_tipico
        my_speed = length / mine
        molhado = NA_CHUVA if (f.weather.rain or 0.0) >= 0.28 else 1.0
        r = self.rule
        faster, slower = Side(), Side()
        far: dict[tuple[str, str], list[tuple[float, float]]] = {}
        geral: list[tuple[float, CarState]] = []
        far_geral: set[str] = set()
        for c in field.competitors(f):
            if c.is_player or c.race_class == p.race_class or not field.running(c):
                continue
            best = bests.get(c.race_class)
            if not best or c.pit_mode is not PitMode.NONE or not c.lap_distance or (c.speed or 0) < MIN_SPEED:
                continue
            if abs(best - mine) < SIMILAR_PCT * mine:
                continue
            if not self._really_different(ctx, c, best < mine):
                continue
            sep = p.lap_distance - c.lap_distance
            if sep > length / 2:
                sep -= length
            elif sep < -length / 2:
                sep += length
            dv = length / best - my_speed
            if best < mine:
                zone = max(r.zona_minima_m, r.aviso_mais_rapido_s * dv + 10.0)
                if r.perto_m < sep < zone:
                    faster.cars.append((sep, c))
                elif zone <= sep <= EARLY_MAX_M and dv > 0:
                    far.setdefault(("rapido", c.race_class), []).append((sep, sep / dv * molhado))
            else:
                zone = min(-r.zona_minima_m, r.aviso_mais_lento_s * dv - 10.0)
                passou_ha = f.t - self.me_passou_t.get(c.index, -1e9)
                if passou_ha < ME_PASSOU_S or f.t - self.lento_t < RECUPERANDO_S:
                    continue
                disputa = self._a_frente_no_geral(ctx, c)
                if zone < sep < -r.perto_m:
                    (geral if disputa else slower.cars).append((sep, c))
                elif -EARLY_MAX_M <= sep <= zone and dv < 0 and c.index not in self.me_passou_t:
                    far.setdefault(("lento", c.race_class), []).append((-sep, sep / dv * molhado))
                    if disputa:
                        far_geral.add(c.race_class)
        if len(geral) > GERAL_MAX:
            slower.cars += geral
            geral = []
        self.geral = sorted(geral, key=lambda x: -x[0])
        for side in (faster, slower):
            seps = sorted(s for s, _ in side.cars)
            side.fighting = any(b - a < r.brigando_m for a, b in zip(seps, seps[1:], strict=False))
            side.leader = any(field.class_position(f, c) == 1 for _, c in side.cars)
        self.approaches = []
        for (side_key, cls), items in far.items():
            if side_key == "lento" and len(items) == 1 and cls in far_geral:
                continue
            dist, catch = min(items)
            n = sum(1 for d, _ in items if d - dist <= CONVOY_SPREAD_M)
            self.approaches.append(Approach(side_key, cls, dist, catch, n))
        return faster, slower

    @staticmethod
    def _a_frente_no_geral(ctx: RaceContext, c: CarState) -> bool:
        p = ctx.player
        if ctx.frame.session.kind is not SessionKind.RACE or not c.position or not p.position or c.position > p.position:
            return False
        dele, meu = ctx.progress(c), ctx.progress(p)
        return dele is not None and meu is not None and 0 < dele - meu < 0.5

    def _geral(self, ctx: RaceContext, t: float) -> Message | None:
        antes, self.geral_antes = self.geral_antes, {c.index for _, c in self.geral}
        novos = [(s, c) for s, c in self.geral
                 if c.index in antes and t - self.geral_t.get(c.index, -1e9) > GERAL_REPETE_S]
        if not novos:
            return None
        sep, car = novos[0]
        for _, c in self.geral:
            self.geral_t[c.index] = t
        f, p = ctx.frame, ctx.player
        length = f.session.track_length
        colado = any(abs((c.lap_distance - car.lap_distance + length / 2) % length - length / 2) < self.rule.brigando_m
                     and 0 < (c.lap_distance - p.lap_distance) % length < length / 2
                     for c in field.class_cars(f, p.race_class)
                     if not c.is_player and c.lap_distance and c.pit_mode is PitMode.NONE and field.running(c))
        if not colado and t - self.geral_dito_t < GERAL_JUNTO_S:
            return None
        self.geral_dito_t = t
        m = self.msg(ctx, "geral", "multi_geral_disputa" if colado else "multi_geral_frente", Priority.ALTA, level=2, ttl=10,
                     classe=self.label(car.race_class), nossa=self.label(p.race_class),
                     gap=N.segundos(-sep / max(f.car.speed, 1.0)))
        if m is not None:
            idx = car.index
            m.still_valid = lambda: not self._still_behind(ctx, idx)
        return m

    def _really_different(self, ctx: RaceContext, c: CarState, faster_class: bool) -> bool:
        t = ctx.frame.t
        if faster_class and t - self.passed_t.get(c.index, -1e9) < PASSED_GRACE_S:
            return False
        mine, his = ctx.my_pace(), ctx.car_pace(c)
        if not mine or not his:
            return True
        return his < mine * (1 - SIMILAR_PCT) if faster_class else his > mine * (1 + SIMILAR_PCT)

    def _track_passes(self, ctx: RaceContext) -> None:
        f, p = ctx.frame, ctx.player
        length = f.session.track_length
        for c in field.competitors(f):
            if c.is_player or c.race_class == p.race_class or c.lap_distance is None or not p.lap_distance:
                continue
            ahead = (c.lap_distance - p.lap_distance) % length
            was = self.was_ahead.get(c.index)
            now_ahead = ahead < PASS_WINDOW_M
            now_behind = length - ahead < PASS_WINDOW_M
            if was and now_behind:
                self.passed_t[c.index] = f.t
            if now_ahead:
                self.was_ahead[c.index] = True
            elif not now_behind:
                self.was_ahead[c.index] = False

    def _track_me_passaram(self, ctx: RaceContext) -> None:
        f, p = ctx.frame, ctx.player
        length = f.session.track_length
        if p.pit_mode is not PitMode.NONE or not f.in_car or not length or not p.lap_distance:
            self._sep_antes = {}
            return
        if f.car.speed * 3.6 < LENTO_KMH:
            self.lento_t = f.t
        for c in field.competitors(f):
            if c.is_player or c.race_class == p.race_class or not c.lap_distance or c.pit_mode is not PitMode.NONE:
                self._sep_antes.pop(c.index, None)
                continue
            sep = (p.lap_distance - c.lap_distance + length / 2) % length - length / 2
            antes = self._sep_antes.get(c.index)
            if antes is not None and antes > 0 >= sep and antes - sep < length / 4:
                self.me_passou_t[c.index] = f.t
            elif antes is not None and antes < 0 <= sep and sep - antes < length / 4:
                self.me_passou_t.pop(c.index, None)
            self._sep_antes[c.index] = sep

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or ctx.over or f.session.kind not in SESSIONS:
            return []
        t = f.t
        if f.session.phase is SessionPhase.GREEN:
            self._track_me_passaram(ctx)
        on_track = (p.pit_mode is PitMode.NONE and f.in_car and f.car.speed >= MIN_SPEED and bool(p.lap_distance))
        if not on_track:
            self.on_track_since = None
            return []
        if self.on_track_since is None:
            self.on_track_since = t
        if f.session.track_length:
            self._track_passes(ctx)
        if not field.is_multiclass(f) or f.session.phase is not SessionPhase.GREEN or not f.session.track_length:
            return []
        if f.flags.full_course_yellow:
            self.pending, self.next_check = None, t + POLL_S
            self.last_names = {"rapido": {}, "lento": {}}
            return []
        if f.session.kind is SessionKind.RACE:
            if ctx.laps_completed < race_min_laps(f.session.track_length):
                return []
        elif t - self.on_track_since < 30.0:
            return []
        out: list[Message | None] = []
        if f.session.kind is SessionKind.RACE and t >= self.next_early:
            self.next_early = t + POLL_S
            if self.scan(ctx) is not None:
                out += [self._geral(ctx, t), self._early(ctx, t)]
        if t < self.next_check:
            return out
        found = self.scan(ctx)
        if found is None or (found[0].n == 0 and found[1].n == 0):
            self.next_check, self.pending = t + POLL_S, None
            return out
        if self.pending is None:
            self.pending, self.next_check = found, t + CONFIRM_S
            return out
        prev, self.pending = self.pending, None
        self.next_check = t + RECHECK_S
        return out + [self._faster(ctx, found[0], prev[0], t), self._slower(ctx, found[1], prev[1], t)]

    def _early(self, ctx: RaceContext, t: float) -> Message | None:
        restam, ritmo = ctx.laps_remaining(), ctx.my_pace() or ctx.fastest_lap_time()
        acaba = restam * ritmo if restam is not None and ritmo else float("inf")
        cands = [a for a in self.approaches if a.catch_s <= min(EARLY_CATCH_S, acaba)
                 and t - self.early_t.get((a.side, a.car_class), -1e9) > EARLY_COOLDOWN_S
                 and t - max(self.last_t.get((a.side, 1), -1e9), self.last_t.get((a.side, 2), -1e9)) > RECHECK_S]
        if not cands:
            return None
        a = min(cands, key=lambda x: x.catch_s)
        self.early_t[(a.side, a.car_class)] = t
        f, p = ctx.frame, ctx.player
        bests = field.class_best_laps(field.competitors(f))
        mine = min(x for x in (bests.get(p.race_class), p.best_lap) if x)
        gap = N.segundos(a.dist / (f.session.track_length / mine))
        catch = N.segundos(max(5.0, round(a.catch_s / 5.0) * 5.0))
        if a.side == "lento":
            frase, level = ("multi_comboio_frente" if a.n > 1 else "multi_lento_longe"), 3
        else:
            frase, level = ("multi_comboio_atras" if a.n > 1 else "multi_rapido_longe"), 2
        return self.msg(ctx, f"longe.{a.side}", frase, Priority.ALTA, level=level, ttl=15,
                        classe=self.label(a.car_class), n=N.extenso(a.n), gap=gap, catch=catch)

    def classes_text(self, side: Side) -> str:
        partes = []
        for cls in side.classes():
            k = sum(1 for _, c in side.cars if c.race_class == cls)
            partes.append(f"{N.extenso(k)} {self.label(cls)}")
        return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + L(" e ", " and ") + partes[-1]

    def _can(self, side_key: str, now: Side, prev: Side, t: float) -> bool:
        if now.n == 0 or prev.n == 0:
            return False
        recentes = {n for n, quando in self.last_names[side_key].items() if t - quando < AVISADO_S}
        if not (now.names - recentes):
            return False
        many = 2 if now.n > 1 else 1
        urgent = now.leader or (now.fighting and many == 2)
        return urgent or t - self.last_t.get((side_key, many), -1e9) > COOLDOWN[(side_key, many)]

    def _faster(self, ctx: RaceContext, now: Side, prev: Side, t: float) -> Message | None:
        if not self._can("rapido", now, prev, t):
            return None
        race = ctx.frame.session.kind is SessionKind.RACE
        sep, car = now.closest()
        classe = self.label(car.race_class)
        gap = N.segundos(sep / max(car.speed or 1.0, 1.0))
        mixed = len(now.classes()) > 1
        if race and car.race_class not in self.caught_by and not mixed:
            frase = "multi_chegando_classe"
        elif mixed:
            frase = "multi_rapidos_mistos"
        elif now.n > 1:
            frase = "multi_rapidos_brigando" if now.fighting and race else "multi_rapidos_atras"
        else:
            frase = "multi_rapido_lider" if now.leader and race else "multi_rapido_atras"
        if race:
            self.caught_by.update(now.classes())
        self.last_t[("rapido", 2 if now.n > 1 else 1)] = t
        self.last_names["rapido"].update({n: t for n in now.names})
        m = self.msg(ctx, "rapido", frase, Priority.ALTA, level=2, ttl=8, classe=classe, gap=gap,
                     n=N.extenso(now.n), classes=self.classes_text(now))
        if m is not None:
            idx = car.index
            m.still_valid = lambda: self._still_behind(ctx, idx)
        return m

    def _still_behind(self, ctx: RaceContext, idx: int) -> bool:
        f, p = ctx.frame, ctx.player
        c = next((x for x in f.cars if x.index == idx), None) if f else None
        if c is None or p is None or c.lap_distance is None or p.lap_distance is None:
            return False
        length = f.session.track_length or 1.0
        sep = (p.lap_distance - c.lap_distance) % length
        return 0 < sep < length / 2

    def _slower(self, ctx: RaceContext, now: Side, prev: Side, t: float) -> Message | None:
        if not self._can("lento", now, prev, t):
            return None
        race = ctx.frame.session.kind is SessionKind.RACE
        sep, car = now.closest()
        classe = self.label(car.race_class)
        gap = N.segundos(-sep / max(ctx.frame.car.speed, 1.0))
        mixed = len(now.classes()) > 1
        if race and car.race_class not in self.caught and not mixed and now.n > 1:
            frase = "multi_alcancando_classe"
        elif mixed:
            frase = "multi_lentos_mistos"
        elif now.n > 1:
            frase = "multi_lentos_brigando" if now.fighting and race else "multi_lentos_frente"
        else:
            frase = "multi_lento_lider" if now.leader and race else "multi_lento_frente"
        if not race and frase in ("multi_lentos_frente", "multi_lentos_mistos"):
            frase += "_treino"
        if race:
            self.caught.update(now.classes())
        self.last_t[("lento", 2 if now.n > 1 else 1)] = t
        self.last_names["lento"].update({n: t for n in now.names})
        return self.msg(ctx, "lento", frase, Priority.ALTA, level=3, ttl=10, classe=classe, gap=gap,
                        n=N.extenso(now.n), classes=self.classes_text(now))

    def class_of(self, ctx: RaceContext, car: CarState | None) -> str:
        p = ctx.player
        if car is None or p is None:
            return ""
        if car.race_class == p.race_class:
            return L("da nossa classe", "from our class")
        bests = field.class_best_laps(field.competitors(ctx.frame))
        a, b = bests.get(car.race_class), bests.get(p.race_class)
        if not a or not b:
            rel = ""
        elif abs(a - b) < SIMILAR_PCT * b:
            rel = L(", com o mesmo ritmo que nós", ", same pace as us")
        else:
            rel = L(", mais rápido que nós", ", faster than us") if a < b else L(", mais lento que nós", ", slower than us")
        return L(f"um {self.label(car.race_class, ctx.frame)}{rel}", f"a {self.label(car.race_class, ctx.frame)}{rel}")
