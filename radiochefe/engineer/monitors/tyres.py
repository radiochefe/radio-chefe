from __future__ import annotations

import math

import numpy as np

from radiochefe.config.rules import GameRules
from radiochefe.engineer.car_parts import CORNERS_M, car_type
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.engineer.monitors.weather import CHUVA_PASSOU_C, CHUVA_QUENTE_C, media_de_chuva, pneu_de_chuva
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase

WARM_RATE_WINDOW_S = 20.0
WARM_SOON_S = 60.0
BASELINE_LAPS = 8
GOOD_LAP_PCT = 1.03
MIN_SAMPLES_LAP = 40
WARM_TIMEOUT_S = 420.0
STILL_COLD_S = 90.0
WEAR_MIN_LAPS = 3
WEAR_REPEAT_DROP = 3
HOT_REPEAT_LAPS = 5
MOLHADA_S = 900.0
CHUVA_MIN = 0.02
COR_FRIA, COR_NO_PONTO, COR_QUENTE, COR_TORRANDO = 165.0, 140.0, 75.0, 35.0
COR_ESQUENTANDO = 100.0
AMARELO_S = 20.0
COR_VALE_S = 10.0
COR_MIN_LEITURAS = 8
KPA_PER_PSI = 6.89476


def libras(kpa: float) -> str:
    psi = kpa / KPA_PER_PSI
    inteiro, frac = int(psi), psi - int(psi)
    if frac >= 0.75:
        inteiro, frac = inteiro + 1, 0.0
    if 0.25 <= frac < 0.75:
        return L(f"{N.extenso(inteiro)} libras e meia", f"{N.extenso(inteiro)} and a half psi")
    return L(f"{N.extenso(inteiro)} libras", f"{N.extenso(inteiro)} psi")


class TyresBrakesMonitor(Monitor):
    name = "pneus"

    def __init__(self, phrases, rules: GameRules | None = None) -> None:
        super().__init__(phrases)
        self.rules = rules or GameRules(jogo="?")
        self.lap_temps_by_car_track: dict[tuple[str, str], list[list[float]]] = {}
        self.reset()

    def reset(self) -> None:
        self._sum = [0.0] * 4
        self._n = 0
        self._peaks = [0.0] * 4
        self._pressures: list[float] | None = None
        self.last_lap_temps: list[float] | None = None
        self.last_lap_peaks: list[float] | None = None
        self.warm_watch_t: float | None = None
        self._gap_hist: list[tuple[float, float]] = []
        self.still_cold_said = False
        self.hot_laps = [0] * 4
        self.hot_said_lap = -99
        self.brake_hot_laps = [0] * 4
        self.brake_said_lap = -99
        self.wear_life_said: float | None = None
        self.wear_ok_said = False
        self.life_said: set[int] = set()
        self.prev_pit: PitMode | None = None
        self.cor_nova: tuple[float, ...] | None = None
        self._cores: list[tuple[float, tuple[float, ...]]] = []
        self._cor_n, self._cor_quente = 0, [0] * 4
        self._por_cor = False
        self.amarelo_desde: float | None = None
        self.chuva_t = -1e9
        self.laps_on_track = 0

    def _receber_cor(self, t: float, conta: bool) -> None:
        nova, self.cor_nova = self.cor_nova, None
        if nova is None:
            return
        nova = tuple(m - 360 if m > 300 else m for m in nova)
        self._cores = [*self._cores[-2:], (t, nova)]
        if conta:
            self._cor_n += 1
            self._cor_quente = [n + (m < COR_QUENTE) for n, m in zip(self._cor_quente, nova, strict=True)]

    def cores(self, ctx: RaceContext) -> list[float] | None:
        f = ctx.frame
        if f is None or not self._cores or f.t - self._cores[-1][0] > COR_VALE_S:
            return None
        rec = [c for t, c in self._cores if f.t - t <= COR_VALE_S]
        return [float(x) for x in np.median(np.array(rec), axis=0)]

    def baseline(self, ctx: RaceContext) -> list[float] | None:
        f, p = ctx.frame, ctx.player
        laps = self.lap_temps_by_car_track.get((f.session.track_id, p.car_name)) if f and p else None
        if not laps:
            return None
        return [float(x) for x in np.median(np.array(laps[-BASELINE_LAPS:]), axis=0)]

    def normal(self, ctx: RaceContext) -> list[float]:
        b = self.baseline(ctx)
        if b:
            return b
        p, r = ctx.player, self.rules.pneus
        own = self._own_key(ctx)
        if own in ctx.tyre_normal_by_class:
            return list(ctx.tyre_normal_by_class[own])
        cls = p.car_class if p else ""
        if cls in ctx.tyre_normal_by_class:
            return list(ctx.tyre_normal_by_class[cls])
        if cls in r.temp_normal_por_classe:
            return [r.temp_normal_por_classe[cls]] * 4
        kind = car_type(p.car_class, p.car_name, self.rules.tipos_de_carro) if p else "carro"
        return [r.temp_normal_por_tipo.get(kind, r.temp_normal_padrao)] * 4

    @staticmethod
    def _own_key(ctx: RaceContext) -> str:
        f, p = ctx.frame, ctx.player
        return f"{f.session.track_id}|{p.car_name}" if f and p and p.car_name else ""

    def normal_is_own(self, ctx: RaceContext) -> bool:
        return bool(self.baseline(ctx)) or self._own_key(ctx) in ctx.tyre_normal_by_class

    def normal_mean(self, ctx: RaceContext) -> float:
        return sum(self.normal(ctx)) / 4

    def cold_limit(self, ctx: RaceContext) -> float:
        r = self.rules.pneus
        return max(r.frio_abaixo_do_normal, r.frio_pct * self.normal_mean(ctx))

    def warm_limit(self, ctx: RaceContext) -> float:
        r = self.rules.pneus
        return max(r.no_ponto_abaixo_do_normal, r.no_ponto_pct * self.normal_mean(ctx))

    def current_mean(self, ctx: RaceContext) -> float | None:
        temps = [t.temp_c for t in ctx.frame.car.tyres if t.temp_c is not None]
        return sum(temps) / len(temps) if len(temps) == 4 else None

    def coldest_gap(self, ctx: RaceContext) -> float | None:
        temps = [t.temp_c for t in ctx.frame.car.tyres]
        if len(temps) != 4 or any(x is None for x in temps):
            return None
        return max(n - x for n, x in zip(self.normal(ctx), temps, strict=True))

    def sem_referencia(self, ctx: RaceContext) -> bool:
        f, p = ctx.frame, ctx.player
        if f is None or p is None:
            return True
        return (bool(pneu_de_chuva(p.tyre_compound)) or (f.weather.rain or 0.0) > CHUVA_MIN
                or (f.weather.track_wetness or 0.0) >= 0.15 or f.t - self.chuva_t < MOLHADA_S)

    def temp_state(self, ctx: RaceContext) -> str:
        cores, chuva = self.cores(ctx), media_de_chuva(ctx)
        if chuva is not None and chuva >= CHUVA_PASSOU_C:
            return "quentes" if chuva >= CHUVA_QUENTE_C or (cores and min(cores) < COR_QUENTE) else "esquentando"
        if cores is not None:
            return ("quentes" if min(cores) < COR_QUENTE else "frios" if max(cores) > COR_FRIA
                    else "quase" if max(cores) > COR_NO_PONTO else "esquentando" if min(cores) < COR_ESQUENTANDO
                    else "no ponto")
        cur = self.current_mean(ctx)
        if cur is None or self.sem_referencia(ctx):
            return ""
        r, normal = self.rules.pneus, self.normal_mean(ctx)
        if (self.coldest_gap(ctx) or 0.0) > self.cold_limit(ctx):
            return "frios" if self.normal_is_own(ctx) else ""
        if cur > normal + r.quente_acima_do_normal:
            return "quentes"
        return "no ponto"

    def brake_limits(self, ctx: RaceContext):
        p = ctx.player
        kind = car_type(p.car_class, p.car_name, self.rules.tipos_de_carro) if p else "carro"
        tipo = next((t for t, kinds in self.rules.tipos_de_freio.items() if kind in kinds), "ferro")
        return self.rules.freios.get(tipo) or self.rules.freios.get("ferro")

    def wear_life(self, ctx: RaceContext) -> float | None:
        laps = [lap for lap in ctx.tyre_set_laps() if lap.wear is not None]
        wear_now = ctx.tyre_wear_max()
        if len(laps) < WEAR_MIN_LAPS or wear_now is None:
            return None
        x = np.arange(1, len(laps) + 1, dtype=float)
        y = np.array([lap.wear for lap in laps]) - ctx.tyre_set_wear0
        limit = self.rules.pneus.desgaste_limite - ctx.tyre_set_wear0
        if y[-1] <= 0:
            return 999.0
        a = 0.0
        if len(laps) >= 5:
            a, b, c = (float(v) for v in np.polyfit(x, y, 2))
        if a <= 0:
            a = 0.0
            b, c = (float(v) for v in np.polyfit(x, y, 1))
        if b <= 0 and a <= 0:
            return 999.0
        if a > 0:
            disc = b * b - 4 * a * (c - limit)
            target = (-b + math.sqrt(max(disc, 0.0))) / (2 * a)
        else:
            target = (limit - c) / b
        return max(target - x[-1], 0.0)

    def stint_left(self, ctx: RaceContext) -> float | None:
        f = ctx.frame
        remaining = ctx.laps_remaining()
        use = ctx.known_fuel_per_lap()
        fuel_laps = f.car.fuel_l / use if use and f.car.fuel_l is not None else None
        mandatory = bool(ctx.session_rules.mandatory_pit) and ctx.stops_done == 0
        if fuel_laps is not None and remaining is not None and fuel_laps < remaining:
            return fuel_laps
        if mandatory and remaining is not None:
            return remaining / 2
        return None

    def pressures_text(self, pressures) -> str:
        fr = (pressures[0] + pressures[1]) / 2
        tr = (pressures[2] + pressures[3]) / 2
        return L(f"dianteiras {libras(fr)}, traseiras {libras(tr)}", f"fronts {libras(fr)}, rears {libras(tr)}")

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not f.car.tyres or not f.in_car:
            return out
        t, car = f.t, f.car
        if (f.weather.rain or 0.0) > CHUVA_MIN:
            self.chuva_t = t
        on_track = p.pit_mode is PitMode.NONE
        green = f.session.phase is SessionPhase.GREEN and not f.flags.full_course_yellow
        temps = [ty.temp_c for ty in car.tyres]
        self._receber_cor(t, on_track and green and car.speed > 15)

        if self.prev_pit is not None and self.prev_pit is not PitMode.NONE and on_track:
            self.warm_watch_t = t
            self.still_cold_said = False
            self._gap_hist = []
        self.prev_pit = p.pit_mode

        if on_track and car.speed > 15 and green and all(x is not None for x in temps):
            self._sum = [s + x for s, x in zip(self._sum, temps, strict=False)]
            self._n += 1
            self._peaks = [pk if b is None else b if pk is None else max(pk, b)
                           for pk, b in zip(self._peaks, car.brakes_temp_c, strict=False)]
            self._pressures = [ty.pressure_kpa for ty in car.tyres] if all(ty.pressure_kpa for ty in car.tyres) \
                else self._pressures

        cores, molhada = self.cores(ctx), self.sem_referencia(ctx)
        if self.warm_watch_t is not None and t - self.warm_watch_t > WARM_TIMEOUT_S:
            self.warm_watch_t = None
        if (self.warm_watch_t is not None and on_track and car.speed > 15 and green
                and (cores is not None or not molhada)):
            if (cores is not None) != self._por_cor:
                self._por_cor, self._gap_hist = cores is not None, []
            gap = max(cores) - COR_NO_PONTO if cores is not None else self.coldest_gap(ctx)
            frio, ponto = ((COR_FRIA - COR_NO_PONTO, 0.0) if cores is not None
                           else (self.cold_limit(ctx), self.warm_limit(ctx)))
            if gap is not None:
                self._gap_hist.append((t, gap))
                self._gap_hist = [x for x in self._gap_hist if t - x[0] <= WARM_RATE_WINDOW_S]
            if (gap is not None and not self.still_cold_said and t - self.warm_watch_t > STILL_COLD_S
                    and gap > frio and not self._warming_soon(gap, ponto)
                    and (cores is not None or self.normal_is_own(ctx))):
                self.still_cold_said = True
                frase = "pneus_frios_molhado" if molhada else "pneus_ainda_frios"
                out.append(self.msg(ctx, "temp", frase, Priority.ALTA, level=3, ttl=15))
            elif gap is not None and gap <= ponto:
                self.warm_watch_t = None
                quali = f.session.kind is SessionKind.QUALIFY
                out.append(self.msg(ctx, "temp", "pneus_no_ponto_molhado" if molhada else "pneus_no_ponto", Priority.ALTA,
                                    level=2 if quali else 3, ttl=15))

        if cores is None or not on_track or not green or min(cores) >= COR_QUENTE:
            self.amarelo_desde = None
        elif self.amarelo_desde is None:
            self.amarelo_desde = t
        limite = COR_QUENTE if self.amarelo_desde is not None and t - self.amarelo_desde >= AMARELO_S else COR_TORRANDO
        if cores is not None and on_track and green and min(cores) < limite and not pneu_de_chuva(p.tyre_compound) \
                and len(self._cores) >= 3 and ctx.laps_completed - self.hot_said_lap >= HOT_REPEAT_LAPS:
            self.hot_said_lap = ctx.laps_completed
            out.append(self._quente(ctx, [i for i, c in enumerate(cores) if c < limite],
                                    min(range(4), key=lambda k: cores[k])))

        for e in events:
            if isinstance(e, ev.PitExited) and e.tyres_changed:
                self.wear_life_said, self.wear_ok_said, self.life_said = None, False, set()
            if isinstance(e, ev.LapCompleted):
                out.extend(self._lap(ctx, e))
            elif isinstance(e, ev.SafetyCarChanged) and not e.active:
                out.append(self._restart(ctx))
        return out

    def _warming_soon(self, gap: float, ponto: float) -> bool:
        if len(self._gap_hist) < 2:
            return False
        (t0, g0), (t1, g1) = self._gap_hist[0], self._gap_hist[-1]
        if t1 - t0 < WARM_RATE_WINDOW_S / 2:
            return False
        rate = (g0 - g1) / (t1 - t0)
        return rate > 0 and (gap - ponto) / rate <= WARM_SOON_S

    def last_lap_pressures(self) -> list[float] | None:
        return self._pressures

    def _restart(self, ctx: RaceContext) -> Message | None:
        if self.temp_state(ctx) != "frios":
            return None
        return self.msg(ctx, "temp", "relargada_pneus_frios", Priority.ALTA, level=2, ttl=10)

    def _quente(self, ctx: RaceContext, quentes: list[int], pior: int) -> Message | None:
        if len(quentes) == 4:
            return self.msg(ctx, "temp", "pneus_todos_quentes", Priority.NORMAL, level=3, ttl=30)
        return self.msg(ctx, "temp", "pneu_quente", Priority.NORMAL, level=3, ttl=30, pneu=CORNERS_M[pior])

    def _lap(self, ctx: RaceContext, e: ev.LapCompleted) -> list[Message | None]:
        out: list[Message | None] = []
        f, p = ctx.frame, ctx.player
        temps = [s / self._n for s in self._sum] if self._n >= MIN_SAMPLES_LAP else None
        peaks = self._peaks if self._n >= MIN_SAMPLES_LAP else None
        self._sum, self._n, self._peaks = [0.0] * 4, 0, [0.0] * 4
        cor_n, cor_quente = self._cor_n, self._cor_quente
        self._cor_n, self._cor_quente = 0, [0] * 4
        self.last_lap_temps, self.last_lap_peaks = temps, peaks
        if e.pit or not e.green or temps is None:
            return out
        self.laps_on_track += 1
        r = self.rules.pneus

        best = min((lap.time for lap in ctx.laps if lap.time and not lap.pit and lap.green and lap.valid),
                   default=None)
        seca = not self.sem_referencia(ctx)
        if seca and e.valid and e.time and best and e.time <= best * GOOD_LAP_PCT and not e.first:
            base_before = self.baseline(ctx)
            key = (f.session.track_id, p.car_name)
            self.lap_temps_by_car_track.setdefault(key, []).append(temps)
            del self.lap_temps_by_car_track[key][:-3 * BASELINE_LAPS]
            if p.car_class and len(self.lap_temps_by_car_track[key]) >= 2:
                ctx.tyre_normal_by_class[p.car_class] = self.baseline(ctx)
                ctx.tyre_normal_by_class[self._own_key(ctx)] = self.baseline(ctx)
                ctx.save_learned()
        else:
            base_before = self.baseline(ctx)

        over: list[float] | None = None
        if cor_n >= COR_MIN_LEITURAS:
            over, demais = [q / cor_n for q in cor_quente], 0.499
        elif base_before and seca:
            over, demais = [tmp - b for tmp, b in zip(temps, base_before, strict=False)], r.quente_acima_do_normal
        if over is not None:
            self.hot_laps = [n + 1 if o > demais else 0 for n, o in zip(self.hot_laps, over, strict=False)]
            hot = [i for i, n in enumerate(self.hot_laps) if n >= 2]
            if hot and e.number - self.hot_said_lap >= HOT_REPEAT_LAPS:
                self.hot_said_lap = e.number
                out.append(self._quente(ctx, hot, max(hot, key=lambda k: over[k])))

        if peaks:
            lim = self.brake_limits(ctx)
            self.brake_hot_laps = [n + 1 if pk > lim.quente else 0 for n, pk in zip(self.brake_hot_laps, peaks, strict=False)]
            cooking = [i for i, pk in enumerate(peaks) if pk > lim.superaquecido]
            hot = [i for i, n in enumerate(self.brake_hot_laps) if n >= 2]
            if (cooking or hot) and e.number - self.brake_said_lap >= HOT_REPEAT_LAPS:
                self.brake_said_lap = e.number
                lado = (L("dianteiros", "front") if any(i < 2 for i in (cooking or hot)) else L("traseiros", "rear"))
                frase = "freios_superaquecendo" if cooking else "freios_quentes"
                out.append(self.msg(ctx, "freio", frase, Priority.ALTA if cooking else Priority.NORMAL,
                                    level=2 if cooking else 3, ttl=30, lado=lado,
                                    graus=N.extenso(round(max(peaks)))))
            elif e.number >= 3 and max(peaks) < lim.frio and e.number - self.brake_said_lap >= HOT_REPEAT_LAPS:
                self.brake_said_lap = e.number
                out.append(self.msg(ctx, "freio", "freios_frios", Priority.NORMAL, level=3, ttl=30))

        out.extend(self._wear(ctx, e))
        return out

    def _wear(self, ctx: RaceContext, e: ev.LapCompleted) -> list[Message | None]:
        f = ctx.frame
        r = self.rules.pneus
        wear = ctx.tyre_wear_max()
        out: list[Message | None] = []
        troca = (f.session.kind is SessionKind.RACE and bool(ctx.session_rules.mandatory_pit)
                 and bool(ctx.session_rules.min_tyres) and ctx.stops_done == 0)
        if wear is not None:
            vida = (1 - wear) * 100
            marcos = [m for m in sorted(r.avisos_vida, reverse=True) if vida <= m and m not in self.life_said
                      and not (troca and m > 50)]
            if marcos:
                m = marcos[-1]
                self.life_said.update(x for x in r.avisos_vida if x >= m)
                frase = "vida_boa" if m >= 75 else "vida_caindo" if m > 50 else "vida_50" if m == 50 else "vida_baixa"
                prio, level = (Priority.NORMAL, 3) if m > 50 else (Priority.ALTA, 2)
                out.append(self.msg(ctx, "desgaste", frase, prio, level=level, ttl=30, vida=N.extenso(m)))
        if f.session.kind is not SessionKind.RACE or ctx.race_start_t is None:
            return out
        life, remaining = self.wear_life(ctx), ctx.laps_remaining()
        if life is None or remaining is None:
            return out
        stint = self.stint_left(ctx)
        if stint is not None:
            remaining = min(remaining, stint)
        if life < remaining - 0.5:
            if self.wear_life_said is None or life <= self.wear_life_said - WEAR_REPEAT_DROP:
                self.wear_life_said = life
                self.wear_ok_said = True
                frase = "pneus_nao_chegam_parada" if stint is not None else "pneus_nao_chegam"
                out.append(self.msg(ctx, "desgaste", frase, Priority.ALTA, level=2, ttl=30,
                                    voltas=N.voltas(max(life, 1)), pct=N.extenso(round((wear or 0) * 100))))
        elif not self.wear_ok_said and not troca and stint is None and remaining >= 5 and life >= remaining + 3 \
                and len(ctx.tyre_set_laps()) >= 5:
            self.wear_ok_said = True
            out.append(self.msg(ctx, "desgaste", "pneus_vao_ate_o_fim", Priority.NORMAL, level=3, ttl=30,
                                pct=N.extenso(round((wear or 0) * 100))))
        return out
