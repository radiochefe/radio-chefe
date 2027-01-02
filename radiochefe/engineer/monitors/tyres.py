from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from radiochefe.config.rules import GameRules
from radiochefe.engineer import setup_pneus as SP
from radiochefe.engineer.car_parts import CORNERS_M, car_type
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.engineer.monitors.weather import CHUVA_PASSOU_C, CHUVA_QUENTE_C, media_de_chuva, pneu_de_chuva
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase
from radiochefe.tracks.names import com_artigo, do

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
SETUP_SESSOES = (SessionKind.PRACTICE, SessionKind.TIME_ATTACK)
SETUP_VOLTAS_TA = 4
SETUP_GUARDA = 6
SETUP_SEGUIU_C = 1.5
COR_VALE_S = 10.0
COR_MIN_LEITURAS = 8
FRIO_S = 40.0
FRIO_CERTEZA = 1.5
ABAIXO_FRACAO = 0.7
DIF_LADOS_C = 10.0
PARES = (((0, 2), "os dois da esquerda", "both left tyres"), ((1, 3), "os dois da direita", "both right tyres"))
EIXOS = (((0, 1), "os dois dianteiros", "both fronts"), ((2, 3), "os dois traseiros", "both rears"))
DIF_VIDA = 10
DIF_DIZ_QUAL = 6
PNEU_FRIO_S = 3.0
CHEGA_BEM = 55
GANHO_CLARO = 1.2
KPA_PER_PSI = 6.89476
RETA_S, RETA_MS = 3.0, 40.0
SOLTO, PISOU = 0.03, 0.3
MESMA_FREADA_M = 120.0
ATE_A_CURVA_M = 450.0


def libras(kpa: float) -> str:
    psi = kpa / KPA_PER_PSI
    inteiro, frac = int(psi), psi - int(psi)
    if frac >= 0.75:
        inteiro, frac = inteiro + 1, 0.0
    if 0.25 <= frac < 0.75:
        return L(f"{N.extenso(inteiro)} libras e meia", f"{N.extenso(inteiro)} and a half psi")
    return L(f"{N.extenso(inteiro)} libras", f"{N.extenso(inteiro)} psi")


@dataclass
class Freada:
    d: float
    nome: str
    frente: deque = field(default_factory=lambda: deque(maxlen=3))
    tras: deque = field(default_factory=lambda: deque(maxlen=3))


PISTA_FRIA_C, PISTA_QUENTE_C = 15.0, 45.0
SUBINDO_JANELA_S, SUBINDO_MIN_S, SUBINDO_C = 180.0, 45.0, 1.5


def pista_fria(ctx: RaceContext) -> bool:
    c = ctx.frame.weather.track_c if ctx.frame is not None else None
    return c is not None and c <= PISTA_FRIA_C


def graus_da_pista(ctx: RaceContext) -> str:
    w = ctx.frame.weather
    pista = N.extenso(round(w.track_c or 0.0))
    if w.air_c is None:
        return L(f"a pista está a {pista} graus", f"the track is at {pista} degrees")
    ar = N.extenso(round(w.air_c))
    return L(f"a pista está a {pista} graus e o ar a {ar}", f"the track is at {pista} degrees and the air at {ar}")


class TyresBrakesMonitor(Monitor):
    name = "pneus"

    def __init__(self, phrases, rules: GameRules | None = None) -> None:
        super().__init__(phrases)
        self.rules = rules or GameRules(jogo="?")
        self.pit_assist = None
        self.trechos = None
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
        self._medias: list[tuple[float, float]] = []
        self._gap_hist: list[tuple[float, float]] = []
        self.still_cold_said = False
        self.hot_laps = [0] * 4
        self.hot_said_lap = -99
        self.brake_hot_laps = [0] * 4
        self.brake_said_lap = -99
        self.fim_dito: tuple[str, int] | None = None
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
        self.frio_desde: float | None = None
        self.frio_said_lap = -99
        self._cor_abaixo, self.voltas_abaixo = 0, 0
        self.freadas: list[Freada] = []
        self.solto_desde: float | None = None
        self._freio_antes: tuple[float, float] | None = None
        self.voltas_fora = 0
        self.chegada_dita: set[str] = set()
        self._imo = [[0.0, 0.0, 0.0] for _ in range(4)]
        self._imo_n = 0
        self.setup_voltas: list[list[tuple[float, float, float]]] = []
        self.setup_dito = False
        self.setup_antes: list[tuple[float, float, float]] | None = None
        self.setup_travado = False
        self.setup_passou_box = False
        self.setup_conselho: SP.Conselho | None = None
        self.setup_pedido: str | None = None

    def _receber_cor(self, ctx: RaceContext, t: float, conta: bool) -> None:
        nova, self.cor_nova = self.cor_nova, None
        if nova is None:
            return
        nova = tuple(m - 360 if m > 300 else m for m in nova)
        self._cores = [*self._cores[-2:], (t, nova)]
        ctx.cor_hud = (t, nova)
        if conta:
            self._cor_n += 1
            self._cor_abaixo += max(nova) > COR_NO_PONTO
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
        if cores is None and chuva is not None and chuva >= CHUVA_PASSOU_C:
            return "quentes" if chuva >= CHUVA_QUENTE_C else "esquentando"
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
        precisa = mandatory or (fuel_laps is not None and remaining is not None and fuel_laps < remaining)
        if precisa and remaining is not None and ctx.stops_done == 0:
            metade = (ctx.laps_completed + remaining) / 2 - ctx.laps_completed
            if metade >= 1:
                return metade if fuel_laps is None else min(metade, fuel_laps)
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
        self._receber_cor(ctx, t, on_track and green and car.speed > 15)
        if not on_track:
            self._medias = []
        elif all(x is not None for x in temps) and (not self._medias or t - self._medias[-1][0] >= 5.0):
            self._medias = [x for x in self._medias if t - x[0] <= SUBINDO_JANELA_S] + [(t, sum(temps) / 4)]  # type: ignore[arg-type]

        if self.prev_pit is not None and self.prev_pit is not PitMode.NONE and on_track:
            self.warm_watch_t = t
            self.still_cold_said = False
            self._gap_hist = []
            self.freadas, self.voltas_fora = [], 0
            if f.session.kind is not SessionKind.RACE:
                self.chegada_dita = set()
            self.setup_voltas, self.setup_dito = [], False
            self.setup_passou_box = self.setup_antes is not None
        elif (self.prev_pit is PitMode.NONE and p.pit_mode is not PitMode.NONE
              and f.session.kind in SETUP_SESSOES and not self.setup_dito and not self.setup_travado):
            out.append(self._setup_no_box(ctx))
        self.prev_pit = p.pit_mode

        if on_track and car.speed > 15 and green and all(x is not None for x in temps):
            self._sum = [s + x for s, x in zip(self._sum, temps, strict=False)]
            self._n += 1
            self._peaks = [pk if b is None else b if pk is None else max(pk, b)
                           for pk, b in zip(self._peaks, car.brakes_temp_c, strict=False)]
            self._pressures = [ty.pressure_kpa for ty in car.tyres] if all(ty.pressure_kpa for ty in car.tyres) \
                else self._pressures
            if all(None not in (ty.temp_inner_c, ty.temp_mid_c, ty.temp_outer_c) for ty in car.tyres):
                for soma, ty in zip(self._imo, car.tyres, strict=False):
                    soma[0] += ty.temp_inner_c  # type: ignore[operator]
                    soma[1] += ty.temp_mid_c  # type: ignore[operator]
                    soma[2] += ty.temp_outer_c  # type: ignore[operator]
                self._imo_n += 1

        self._chegada(ctx, on_track and green)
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
                out.append(self._frio(ctx, frase, Priority.ALTA, 15))
            elif gap is not None and gap <= ponto:
                self.warm_watch_t = None
                quali = f.session.kind is SessionKind.QUALIFY
                out.append(self.msg(ctx, "temp", "pneus_no_ponto_molhado" if molhada else "pneus_no_ponto", Priority.ALTA,
                                    level=2 if quali else 3, ttl=15))

        if not (on_track and green and car.speed > 15 and self.warm_watch_t is None and ctx.laps_completed >= 1
                and self.temp_state(ctx) == "frios"
                and (cores is not None or (self.coldest_gap(ctx) or 0.0) > FRIO_CERTEZA * self.cold_limit(ctx))):
            self.frio_desde = None
        elif self.frio_desde is None:
            self.frio_desde = t
        elif t - self.frio_desde >= FRIO_S and ctx.laps_completed - self.frio_said_lap >= HOT_REPEAT_LAPS:
            self.frio_said_lap = ctx.laps_completed
            out.append(self._frio(ctx, "pneus_frios_molhado" if molhada else "pneus_esfriaram", Priority.NORMAL, 20))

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
                self.fim_dito = None
            if isinstance(e, ev.LapCompleted):
                out.extend(self._lap(ctx, e))
            elif isinstance(e, ev.SafetyCarChanged) and not e.active:
                out.append(self._restart(ctx))
        return out

    def _chegada(self, ctx: RaceContext, vale: bool) -> None:
        f, p = ctx.frame, ctx.player
        car, b, length = f.car, f.car.brakes_temp_c, f.session.track_length
        if not vale or not length or p.lap_distance is None or len(b) < 4 or any(x is None for x in b):
            self.solto_desde = None
            return
        if car.brake < SOLTO:
            self.solto_desde = f.t if self.solto_desde is None else self.solto_desde
            self._freio_antes = ((b[0] + b[1]) / 2, (b[2] + b[3]) / 2)
            return
        if car.brake < PISOU or self.solto_desde is None:
            return
        reta, self.solto_desde = f.t - self.solto_desde, None
        if reta < RETA_S or car.speed < RETA_MS or self.voltas_fora < 1 or self._freio_antes is None:
            return
        d = p.lap_distance
        lugar = next((x for x in self.freadas if abs((d - x.d + length / 2) % length - length / 2) <= MESMA_FREADA_M), None)
        if lugar is None:
            perto = [((a - d) % length, nome) for nome, a, _b in (self.trechos(ctx) if self.trechos else [])]
            ate, nome = min(perto, default=(length, ""))
            lugar = Freada(d, nome if ate <= ATE_A_CURVA_M else "")
            self.freadas.append(lugar)
        lugar.frente.append(self._freio_antes[0])
        lugar.tras.append(self._freio_antes[1])
        lim = self.brake_limits(ctx)
        ctx.anotar("freio_quente" if max(self._freio_antes) > lim.chegada_quente else
                   "freio_frio" if self._freio_antes[0] < lim.chegada_fria else "freio_bom")

    def chegada(self, ctx: RaceContext, passagens: int = 1) -> tuple[str, float, str] | None:
        lim = self.brake_limits(ctx)
        lugares = [x for x in self.freadas if len(x.frente) >= passagens]
        if not lugares:
            return None
        quentes, frios = [], []
        for x in lugares:
            mais = [max(a, b) for a, b in zip(x.frente, x.tras, strict=True)][-passagens:]
            frente = list(x.frente)[-passagens:]
            if min(mais) > lim.chegada_quente:
                quentes.append((sum(mais) / len(mais), x))
            elif max(frente) < lim.chegada_fria:
                frios.append((sum(frente) / len(frente), x))
        if not quentes and not frios:
            return "boa", sum(x.frente[-1] for x in lugares) / len(lugares), ""
        graus, x = max(quentes, key=lambda q: q[0]) if quentes else min(frios, key=lambda q: q[0])
        onde = L("no fim da reta", "at the end of the straight")
        if x.nome:
            onde = L(f"na freada {do(x.nome)}", f"braking into {com_artigo(x.nome)}")
        return "quente" if quentes else "fria", graus, onde

    def conselho_duto(self, ctx: RaceContext, estado: str) -> str:
        if ctx.frame is None or ctx.frame.session.kind not in SETUP_SESSOES:
            return ""
        if estado == "quente":
            return L("No setup, abre um pouco o duto de freio.", "In the setup, open the brake ducts a little.")
        if self.temp_state(ctx) in ("quentes", "esquentando"):
            return L("No setup dá para fechar um pouco o duto de freio, mas vai aos poucos: os pneus já estão quentes e isso "
                     "esquenta mais ainda.", "In the setup you can close the brake ducts a little, but go easy: the tyres are "
                     "already hot and that heats them even more.")
        return L("No setup, fecha um pouco o duto de freio. Só cuidado que isso esquenta o pneu também.",
                 "In the setup, close the brake ducts a little. Just be careful, that heats the tyres too.")

    def _aviso_chegada(self, ctx: RaceContext) -> Message | None:
        c = self.chegada(ctx, passagens=2)
        if c is None or c[0] == "boa" or c[0] in self.chegada_dita or (c[0] == "fria" and self.sem_referencia(ctx)):
            return None
        self.chegada_dita.add(c[0])
        return self.msg(ctx, "freio", "freios_chegam_frios" if c[0] == "fria" else "freios_chegam_quentes", Priority.NORMAL,
                        level=3, ttl=120, onde=c[2], graus=N.extenso(round(c[1], -1)), duto=self.conselho_duto(ctx, c[0]))

    def _warming_soon(self, gap: float, ponto: float) -> bool:
        if len(self._gap_hist) < 2:
            return False
        (t0, g0), (t1, g1) = self._gap_hist[0], self._gap_hist[-1]
        if t1 - t0 < WARM_RATE_WINDOW_S / 2:
            return False
        rate = (g0 - g1) / (t1 - t0)
        return rate > 0 and (gap - ponto) / rate <= WARM_SOON_S

    def analise_setup(self, todos: bool = True, so: str | None = None) -> str | None:
        if len(self.setup_voltas) < SP.VOLTAS_MIN:
            return None
        conselhos = [c for c in SP.analisar(self.setup_voltas) if so is None or c.tipo == so]
        if not conselhos:
            if so == "cambagem":
                return L("Cambagem boa nos quatro pneus.", "Camber looks right on all four tyres.")
            return L("Cambagem e pressão dentro do normal nas suas voltas boas.",
                     "Camber and pressures look right on your good laps.")
        falar = conselhos[:3] if todos else conselhos[:1]
        txt = " ".join(SP.texto(c) for c in falar)
        txt += SP.explicacao_lado(SP.lado_mais_quente(self.setup_voltas), conselhos)
        if len(conselhos) > len(falar):
            txt += L(" Tem mais ajuste: pergunta o acerto do carro que eu falo.", " There's more: ask me about the setup.")
        return txt

    def falta_para_setup(self) -> str:
        falta = SP.VOLTAS_MIN - len(self.setup_voltas)
        if self.warm_watch_t is not None:
            return L(f"Primeiro esquenta os pneus, depois mais {N.extenso(falta, feminino=True)} voltas no ritmo e eu te digo.",
                     f"Get the tyres warm first, then {N.extenso(falta)} more laps at pace and I'll tell you.")
        if falta == 1:
            return L("Dá mais uma volta no ritmo que eu te digo.", "Give me one more lap at pace and I'll tell you.")
        return L(f"Dá mais {N.extenso(falta, feminino=True)} voltas no ritmo, com o pneu quente, que eu te digo.",
                 f"Give me {N.extenso(falta)} more laps at pace with warm tyres and I'll tell you.")

    def _mexeu_no_carro(self, ctx: RaceContext) -> None:
        c, antes = self.setup_conselho, self.setup_antes
        if c is None or antes is None or not self.setup_passou_box or len(self.setup_voltas) < SP.VOLTAS_MIN:
            return
        agora = SP.media_das_voltas(self.setup_voltas)
        def quanto(r: int) -> float:
            a, b = agora[r], antes[r]
            if c.tipo == "cambagem":
                return (a[0] - a[2]) - (b[0] - b[2])
            return (a[1] - (a[0] + a[2]) / 2) - (b[1] - (b[0] + b[2]) / 2)
        para_baixo = c.sentido in ("menos", "tirar")
        seguiu = any((quanto(r) <= -SETUP_SEGUIU_C) if para_baixo else (quanto(r) >= SETUP_SEGUIU_C) for r in c.rodas)
        self.setup_travado = not seguiu
        self.setup_antes, self.setup_conselho, self.setup_passou_box = None, None, False

    def _setup_no_box(self, ctx: RaceContext) -> Message | None:
        txt = self.analise_setup(todos=False)
        if txt is None:
            return None
        self.setup_dito = True
        conselhos = SP.analisar(self.setup_voltas)
        if conselhos:
            self.setup_antes, self.setup_conselho = SP.media_das_voltas(self.setup_voltas), conselhos[0]
            self.setup_passou_box = False
        return self.msg(ctx, "setup", "setup_dica", Priority.NORMAL, level=3, ttl=40, texto=txt)

    def last_lap_pressures(self) -> list[float] | None:
        return self._pressures

    def frio_sozinho(self, ctx: RaceContext) -> str | None:
        f = ctx.frame
        if f is None or len(f.car.tyres or ()) != 4 or any(w.temp_c is None for w in f.car.tyres):
            return None
        temps = [w.temp_c for w in f.car.tyres]
        cores, normal, folga = self.cores(ctx), self.normal(ctx), self.cold_limit(ctx)
        bom = [cores[i] <= COR_NO_PONTO if cores else self.sem_referencia(ctx) or normal[i] - temps[i] <= folga for i in range(4)]
        dif = [temps[i ^ 1] - temps[i] for i in range(4)]
        for i in range(4):
            if (cores[i] <= COR_NO_PONTO if cores else temps[i ^ 1] - normal[i ^ 1] > folga):
                dif[i] = 0.0
        for par, pt, en in PARES:
            if min(dif[i] for i in par) >= DIF_LADOS_C * 0.6 and sum(dif[i] for i in par) / 2 >= DIF_LADOS_C \
                    and all(bom[i ^ 1] for i in par):
                return L(f"{pt[0].upper() + pt[1:]} estão bem mais frios que os do outro lado. Deve ser o traçado da pista.",
                         f"{en[0].upper() + en[1:]} are a lot colder than the other side. It's probably the track layout.")
        i = max(range(4), key=lambda k: dif[k])
        if dif[i] < DIF_LADOS_C or not all(bom[j] for j in range(4) if j != i):
            return None
        return L(f"Só o {SP.RODAS_PT[i]} está mais frio, os outros três estão melhores. Deve ser o traçado da pista, "
                 "que usa menos ele. Não precisa forçar mais por causa disso.",
                 f"Only the {SP.RODAS_EN[i]} is colder, the other three are better. It's probably the track layout, "
                 "which works it less. No need to push harder because of that.")

    @staticmethod
    def vidas(ctx: RaceContext) -> list[int] | None:
        ty = ctx.frame.car.tyres if ctx.frame else ()
        if len(ty or ()) != 4 or any(w.wear is None for w in ty):
            return None
        return [max(0, round((1 - w.wear) * 100)) for w in ty]

    def quente_sozinho(self, ctx: RaceContext) -> str | None:
        temps = [w.temp_c for w in ctx.frame.car.tyres] if ctx.frame else []
        if len(temps) != 4 or any(x is None for x in temps):
            return None
        cores = self.cores(ctx)
        if cores is not None:
            quentes = [i for i in range(4) if cores[i] < COR_QUENTE]
        elif self.sem_referencia(ctx) or not self.normal_is_own(ctx):
            return None
        else:
            quentes = [i for i, n in enumerate(self.normal(ctx)) if temps[i] > n + self.rules.pneus.quente_acima_do_normal]
        if len(quentes) == 1:
            return L(f"Só o {SP.RODAS_PT[quentes[0]]} está quente demais, os outros três não.",
                     f"Only the {SP.RODAS_EN[quentes[0]]} is too hot, the other three aren't.")
        if len(quentes) == 2:
            pt, en = self._dois(quentes)
            return L(f"Só {pt} estão quentes demais, os outros dois não.", f"Only {en} are too hot, the other two aren't.")
        return None

    @staticmethod
    def _dois(rodas: list[int]) -> tuple[str, str]:
        par = tuple(sorted(rodas))
        for p, pt, en in (*PARES, *EIXOS):
            if p == par:
                return pt, en
        return (f"o {SP.RODAS_PT[par[0]]} e o {SP.RODAS_PT[par[1]]}", f"the {SP.RODAS_EN[par[0]]} and the {SP.RODAS_EN[par[1]]}")

    def piores(self, ctx: RaceContext) -> tuple[list[int], list[int], int] | None:
        v = self.vidas(ctx)
        if v is None:
            return None
        ordem = sorted(range(4), key=lambda k: v[k])
        salto, k = max((v[ordem[k]] - v[ordem[k - 1]], k) for k in (1, 2))
        return (sorted(ordem[:k]), v, v[ordem[k]]) if salto >= DIF_VIDA else None

    def destoam(self, ctx: RaceContext) -> str | None:
        p = self.piores(ctx)
        if p is None:
            return None
        rodas, v, outros = p
        if len(rodas) == 1:
            i = rodas[0]
            return L(f"o {SP.RODAS_PT[i]} está bem mais gasto, com {N.extenso(v[i])} por cento de vida; os outros três, com "
                     f"{N.extenso(outros)}", f"the {SP.RODAS_EN[i]} is much more worn, at {N.extenso(v[i])} percent life; the "
                     f"other three, at {N.extenso(outros)}")
        pt, en = self._dois(rodas)
        a, b = sorted(rodas, key=lambda k: v[k])
        if v[b] - v[a] < DIF_DIZ_QUAL:
            quanto = L(f"com {N.extenso(v[a])} por cento de vida", f"at {N.extenso(v[a])} percent life")
        else:
            quanto = L(f"o {SP.RODAS_PT[a]} com {N.extenso(v[a])} por cento de vida e o {SP.RODAS_PT[b]} com {N.extenso(v[b])}",
                       f"the {SP.RODAS_EN[a]} at {N.extenso(v[a])} percent life and the {SP.RODAS_EN[b]} at {N.extenso(v[b])}")
        return L(f"{pt} estão bem mais gastos, {quanto}; os outros dois, com {N.extenso(outros)}",
                 f"{en} are much more worn, {quanto}; the other two, at {N.extenso(outros)}")

    def vida_falada(self, ctx: RaceContext) -> str:
        v = self.vidas(ctx)
        if v is None:
            return ""
        if dif := self.destoam(ctx):
            return f". {dif[0].upper()}{dif[1:]}"
        pct = L(f", com {N.extenso(min(v))} por cento de vida", f", with {N.extenso(min(v))} percent life")
        if max(v) - min(v) < DIF_DIZ_QUAL:
            return pct
        i = v.index(min(v))
        return pct + L(f" no mais gasto, o {SP.RODAS_PT[i]}", f" on the most worn one, the {SP.RODAS_EN[i]}")

    @staticmethod
    def graus_falados(ctx: RaceContext) -> str:
        t = [w.temp_c for w in ctx.frame.car.tyres]
        partes = []
        for k, (pt, um, en, one) in enumerate((("dianteiros", "dianteiro", "fronts", "front"),
                                              ("traseiros", "traseiro", "rears", "rear"))):
            a, b = t[2 * k], t[2 * k + 1]
            g = L(" graus", " degrees") if k == 0 else ""
            if abs(a - b) >= DIF_LADOS_C:
                partes.append(L(f"{um} esquerdo a {N.extenso(round(a))}{g} e direito a {N.extenso(round(b))}",
                                f"{one} left at {N.extenso(round(a))}{g} and right at {N.extenso(round(b))}"))
            else:
                partes.append(L(f"{pt} a {N.extenso(round((a + b) / 2))}{g}", f"{en} at {N.extenso(round((a + b) / 2))}{g}"))
        return ", ".join(partes)

    def _chegam_com(self, ctx: RaceContext, voltas: float) -> int | None:
        fim = (ctx.tyre_wear_max() or 0.0) + (ctx.tyre_wear_per_lap() or 0.0) * voltas
        return round((1 - fim) * 100) if fim <= 0.95 else None

    def parar_so_pelo_pneu(self, ctx: RaceContext, voltas: float) -> bool | None:
        pa = self.pit_assist
        if pa is None or pa.strategy is None:
            return None
        custo = pa.strategy.stop_loss(ctx)[0] + PNEU_FRIO_S
        return pa.ganho_da_melhor_troca(ctx, ctx.tyre_wear_max() or 0.0, voltas) > custo * GANHO_CLARO

    def _restart(self, ctx: RaceContext) -> Message | None:
        if self.temp_state(ctx) != "frios":
            return None
        self.frio_said_lap = ctx.laps_completed
        parou = bool(ctx.minhas_paradas) and ctx.laps_completed - ctx.minhas_paradas[-1] <= 2
        return self.msg(ctx, "temp", "relargada_pneus_frios_parou" if parou else "relargada_pneus_frios", Priority.ALTA,
                        level=2, ttl=10)

    def esquentando_aos_poucos(self) -> bool:
        m = self._medias
        if len(m) < 6 or m[-1][0] - m[0][0] < SUBINDO_MIN_S:
            return False
        n = len(m) // 3
        return sum(x for _t, x in m[-n:]) / n - sum(x for _t, x in m[:n]) / n >= SUBINDO_C

    def _frio(self, ctx: RaceContext, frase: str, prio: Priority, ttl: float) -> Message | None:
        if frase in ("pneus_abaixo_do_ponto", "pneus_esfriaram", "pneus_ainda_frios") and (qual := self.frio_sozinho(ctx)):
            m = self.msg(ctx, "temp", frase, prio, level=3, ttl=ttl)
            if m is not None:
                m.text = qual
            return m
        if not pista_fria(ctx) or frase == "pneus_frios_molhado":
            return self.msg(ctx, "temp", frase, prio, level=3, ttl=ttl)
        ritmo = (L("Está esquentando aos poucos, continua nesse ritmo.", "They're warming up slowly, keep this pace.")
                 if self.esquentando_aos_poucos() else
                 L("Mantém o ritmo e cuidado nas freadas.", "Keep your pace and be careful under braking."))
        frase = "pneus_abaixo_pista_fria" if frase == "pneus_abaixo_do_ponto" else "pneus_frios_pista_fria"
        return self.msg(ctx, "temp", frase, prio, level=3, ttl=ttl, pista=graus_da_pista(ctx), ritmo=ritmo)

    def _quente(self, ctx: RaceContext, quentes: list[int], pior: int) -> Message | None:
        m = self._quente_msg(ctx, quentes, pior)
        c = ctx.frame.weather.track_c if ctx.frame else None
        if m is not None and c is not None and c >= PISTA_QUENTE_C:
            m.text += L(f" A pista está a {N.extenso(round(c))} graus: com esse calor ele demora mais a esfriar.",
                        f" The track is at {N.extenso(round(c))} degrees: in this heat it takes longer to cool down.")
        return m

    def _quente_msg(self, ctx: RaceContext, quentes: list[int], pior: int) -> Message | None:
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
        cor_abaixo, self._cor_abaixo = self._cor_abaixo, 0
        self._cor_n, self._cor_quente = 0, [0] * 4
        self.voltas_fora = 0 if e.pit else self.voltas_fora + 1
        self.last_lap_temps, self.last_lap_peaks = temps, peaks
        imo = [tuple(x / self._imo_n for x in s) for s in self._imo] if self._imo_n >= MIN_SAMPLES_LAP else None
        self._imo, self._imo_n = [[0.0, 0.0, 0.0] for _ in range(4)], 0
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

        ritmo = min((lap.time for lap in ctx.laps if lap.time and not lap.pit and lap.green), default=None)
        if (seca and imo is not None and e.time and ritmo and e.time <= ritmo * GOOD_LAP_PCT and not e.first
                and self.warm_watch_t is None and not pneu_de_chuva(p.tyre_compound)):
            self.setup_voltas = [*self.setup_voltas, imo][-SETUP_GUARDA:]   # type: ignore[list-item]
            self._mexeu_no_carro(ctx)
            if self.setup_pedido and len(self.setup_voltas) >= SP.VOLTAS_MIN:
                so = "cambagem" if self.setup_pedido == "cambagem" else None
                self.setup_pedido = None
                out.append(self.msg(ctx, "setup", "setup_dica", Priority.ALTA, level=1, ttl=40,
                                    texto=self.analise_setup(so=so)))
            if (f.session.kind is SessionKind.TIME_ATTACK and not self.setup_dito
                    and len(self.setup_voltas) >= SETUP_VOLTAS_TA and SP.analisar(self.setup_voltas)):
                out.append(self._setup_no_box(ctx))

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

        abaixo = cor_n >= COR_MIN_LEITURAS and cor_abaixo / cor_n >= ABAIXO_FRACAO
        self.voltas_abaixo = self.voltas_abaixo + 1 if abaixo else 0
        if self.voltas_abaixo >= 2 and seca and not e.first and self.warm_watch_t is None \
                and e.number - self.frio_said_lap >= HOT_REPEAT_LAPS:
            self.frio_said_lap = e.number
            out.append(self._frio(ctx, "pneus_abaixo_do_ponto", Priority.NORMAL, 30))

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
                                    graus=N.extenso(round(max(peaks))), duto=self.conselho_duto(ctx, "quente")))
            elif (chegada := self._aviso_chegada(ctx)) is not None:
                self.brake_said_lap = e.number
                out.append(chegada)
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
                prio, level = (Priority.NORMAL, 3) if m > 50 else (Priority.ALTA, 2)
                if quais := self.destoam(ctx):
                    out.append(self.msg(ctx, "desgaste", "vida_destoa", prio, level=level, ttl=30, quais=quais,
                                        Quais=quais[0].upper() + quais[1:]))
                else:
                    frase = "vida_boa" if m >= 75 else "vida_caindo" if m > 50 else "vida_50" if m == 50 else "vida_baixa"
                    resta = ctx.laps_remaining() if f.session.kind is SessionKind.RACE and self.stint_left(ctx) is None else None
                    if m < 50 and resta is not None and self.parar_so_pelo_pneu(ctx, resta) is False:
                        frase = "vida_baixa_fica"
                    out.append(self.msg(ctx, "desgaste", frase, prio, level=level, ttl=30, vida=N.extenso(m)))
        if f.session.kind is not SessionKind.RACE or ctx.race_start_t is None:
            return out
        life, remaining = self.wear_life(ctx), ctx.laps_remaining()
        if life is None or remaining is None:
            return out
        stint = self.stint_left(ctx)
        if stint is not None:
            remaining = min(remaining, stint)
        fim = self._chegam_com(ctx, remaining)
        if life < remaining - 0.5 and not (fim is not None and fim >= CHEGA_BEM):
            if self.wear_life_said is None or life <= self.wear_life_said - WEAR_REPEAT_DROP:
                self.wear_life_said = life
                self.wear_ok_said = True
                frase = "pneus_nao_chegam_parada" if stint is not None else "pneus_nao_chegam"
                parar = None
                if fim is not None:
                    parar = self.parar_so_pelo_pneu(ctx, remaining) if stint is None else None
                    frase = ("pneus_gastos_na_parada" if stint is not None else "pneus_gastos_vale_parar" if parar
                             else "pneus_gastos_no_fim" if parar is False else frase)
                out.append(self.msg(ctx, "desgaste", frase, Priority.ALTA, level=2, ttl=30, fim=N.extenso(fim or 0),
                                    voltas=N.voltas(max(life, 1)), pct=N.extenso(round((wear or 0) * 100))))
                if fim is not None and frase.startswith("pneus_gastos"):
                    if self.fim_dito is not None and self.fim_dito[0] == frase and fim > self.fim_dito[1] - DIF_VIDA:
                        out.pop()
                    else:
                        self.fim_dito = (frase, fim)
        elif not self.wear_ok_said and not troca and stint is None and remaining >= 5 and life >= remaining + 3 \
                and len(ctx.tyre_set_laps()) >= 5:
            self.wear_ok_said = True
            out.append(self.msg(ctx, "desgaste", "pneus_vao_ate_o_fim", Priority.NORMAL, level=3, ttl=30,
                                pct=N.extenso(round((wear or 0) * 100))))
        return out
