from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass

from radiochefe import idioma
from radiochefe.engineer.car_parts import pneu_depois_da_gasolina
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.engineer.monitors.fuel import folga, frase_do_tanque, half_distance, voltas_por_tanque
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field, weather_plan
from radiochefe.state.race_context import GAP_MINIMO_S, RACE_PACE_FACTOR, SC_ECONOMIA, SC_MS, RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase

LANE_LOSS_RANGE = (3.0, 60.0)
LANCADA_FUEL_LAPS = 0.2
FORMATION_FUEL_LAPS = 0.6
DESISTE_L = 1.5
REFUEL_MARGIN_S = 0.0
BIN_M = 20.0
DEFAULT_LANE_LOSS_S = 22.0
SC_LOSS_FACTOR = 0.5
PERTO_NA_SAIDA_S = 2.0
POR_POUCO_S = 1.5
SC_MIN_LAPS_LEFT = 2.0
VOLTA_CHEGOU_S, VOLTA_PERTO_S, VOLTA_REARMA_S = 5.0, 30.0, 60.0
SC_ATRASA_S = 60.0
SC_REPEAT_S = 60.0
SC_JA_ENTRANDO_S = 12.0
SC_NEW_AFTER_S = 30.0
SC_BAD_LUCK_LAPS = 1.5
RIVAL_EXIT_NEAR_S = 4.0
UNDERCUT_LOSS_PCT = 0.01
LADO_A_LADO_S = 0.3
UNDERCUT_STUCK_GAP_S = 1.5
UNDERCUT_NEAR_GAP_S = 3.0
UNDERCUT_NEAR_PACE = 1.004
STUCK_LAPS = 1.5
STUCK_TOLERANCE_LAPS = 0.1
SLOW_TRAFFIC_CARS, SLOW_TRAFFIC_S = 2, 6.0
COMBOIO_CARROS, COMBOIO_VOLTAS = 4, 2.4
PRESOS_MAX = 2
PISTA_LIVRE_VOLTAS = 2.0
UNDERCUT_MIN_LEFT = 5.0
UNDERCUT_REPEAT_LAPS = 6
EXIT_TRAFFIC_S = 12.0
SLOWER_CLASS = 1.02
DRY_TANK_LAPS = 0.5
OVERCUT_NEAR_S = 3.0
OVERCUT_MAX_WEAR = 0.30
DECIDIR_S = 12.0
SAIRAM_JUNTOS_S = 5.0
TANQUE_NO_FIM_VOLTAS = 0.6
SAIDA_EXTRA_S = 3.0
TRANSITO_SAIDA_S = 6.0
TRANSITO_LENTO_S = 0.4
RITMO_PLAUSIVEL = 0.06
JUNTOS_S = 1.5
AVISOS_PARADA_MAX = 4
MY_EXIT_REPORT_S = 8.0


@dataclass
class _Visit:
    enter_t: float
    enter_d: float
    stopped_s: float = 0.0
    last_t: float = 0.0
    was_stopped: bool = False
    garage: bool = False


def _maiuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def _uns(s: float) -> str:
    if s < 1.0:
        return L("menos de um segundo", "less than a second")
    n = round(s)
    return (L("cerca de um segundo", "about one second") if n == 1 else
            L(f"uns {N.extenso(n)} segundos", f"about {N.extenso(n)} seconds"))


PARADO_RIVAL_S = (5.0, 75.0)
SC_SOBRA_VOLTAS = 0.3
PARADA_DUPLA_S = 3.0
SC_FIRME_S = 10.0
SC_OLHA_S = 5.0
CONSERTA_CALADO_S = 200.0
CONSERTO_S = 15.0
SUSPENSAO_TORTA = 0.02
RITMO_INCERTO = 0.015
UNDERCUT_TANQUE, UNDERCUT_DESGASTE = 0.4, 0.25
RIVAL_FOLGA_VOLTAS = 0.5
RIVAL_CERTEZA_VOLTAS = 1.0
RIVAL_CHEGA_VOLTAS = 1.0
RIVAL_GASTA = 0.92
SLICK_PAGA_VOLTAS = 5
SEM_PARAR_VOLTAS = 12
CHUVA_MOLHA_S = 180.0


def uns_litros(n: int) -> str:
    if n <= 1:
        return L("um litro", "about one litre")
    return L(f"uns {N.extenso(n)} litros", f"about {N.extenso(n)} litres")


def minimo_meio(use: float, laps: int, formation: float) -> int:
    return math.ceil(use * (half_distance(laps) + formation + 1))


def _vezes_en(n: int) -> str:
    return "once" if n == 1 else "twice" if n == 2 else f"{N.extenso(n)} times"


def com_parada(rules) -> bool:
    return bool(rules.mandatory_pit) and rules.refuel_allowed is not False


class StrategyMonitor(Monitor):
    name = "estrategia"

    def __init__(self, phrases, hazards=None, fuel=None, pit_assist=None, damage=None) -> None:
        self.saiu_dito_t = -1e9
        self.na_frente_na_saida: list[tuple[int, float]] = []
        self.economia = None
        super().__init__(phrases)
        self.damage = damage
        self.hazards = hazards
        self.fuel = fuel
        self.pit_assist = pit_assist
        self.weather = None
        self.multiclass = None
        self.reset()

    def reset(self) -> None:
        self._com_clima = False
        self.visits: dict[int, _Visit] = {}
        self.parados: list[float] = []
        self.litros_postos = 0.0
        self.tanque_rival: dict[int, tuple[float, float]] = {}
        self.prev_pit: dict[int, PitMode] = {}
        self.sc_said_t = -1e9
        self.contagem: int | None = None
        self.sc_olhou_t = -1e9
        self.sc_vale_desde: float | None = None
        self.sc_disse_nao = False
        self.volta_dita = False
        self.sc_saiu = False
        self.sc_chamou = False
        self.desistiu_da_parada = False
        self.marcada: int | None = None
        self.sc_off_t: float | None = None
        self.exit_report_t: float | None = None
        self.undercut_lap = -99
        self.transito_dito = False
        self.perto: tuple[int, float, float] | None = None
        self.preso: tuple[int, float, float] | None = None
        self.damage_stop_said = False
        self.conserta_t: float | None = None
        self._short: str | None = None
        self.overcut_said: set[int] = set()
        self.dizer_saida = False
        self.saida_ruim: bool | None = None
        self.saida_lap, self.avisos_parada = -99, 0
        self.plano_dito = False
        self.my_exit_t: float | None = None

    def track_time(self, ctx: RaceContext, d0: float, d1: float) -> float | None:
        f = ctx.frame
        length = f.session.track_length
        dist = (d1 - d0) % length
        bins = self.hazards._bins(ctx) if self.hazards is not None else None
        if bins:
            total, known_m, x = 0.0, 0.0, 0.0
            while x < dist:
                v = self.hazards._bin_of(bins, (d0 + x) % length).normal_speed()
                step = min(BIN_M, dist - x)
                if v:
                    total += step / v
                    known_m += step
                x += BIN_M
            if dist > 0 and known_m >= 0.7 * dist:
                return total * dist / known_m
        best = ctx.player.best_lap if ctx.player else None
        return dist / (length / best) if best else None

    def _learn_lane(self, ctx: RaceContext, c, t: float) -> None:
        i = c.index
        prev = self.prev_pit.get(i, c.pit_mode)
        self.prev_pit[i] = c.pit_mode
        v = self.visits.get(i)
        if prev is PitMode.NONE and c.pit_mode is PitMode.ENTERING and c.lap_distance is not None:
            self.visits[i] = _Visit(t, c.lap_distance, last_t=t)
            return
        if v is None:
            return
        if c.pit_mode is PitMode.GARAGE:
            v.garage = True
        if v.was_stopped:
            v.stopped_s += t - v.last_t
        v.was_stopped = c.pit_mode is PitMode.STOPPED or (c.pit_mode is not PitMode.NONE and (c.speed or 0) < 0.5)
        v.last_t = t
        if prev is not PitMode.NONE and c.pit_mode is PitMode.NONE:
            del self.visits[i]
            self._abasteceu(ctx, c, v.stopped_s)
            if (ctx.frame.session.kind is SessionKind.RACE and not c.is_player and not v.garage and ctx.player is not None
                    and c.race_class == ctx.player.race_class and PARADO_RIVAL_S[0] <= v.stopped_s <= PARADO_RIVAL_S[1]):
                self.parados.append(v.stopped_s)
            if v.garage or c.lap_distance is None:
                return
            on_track = self.track_time(ctx, v.enter_d, c.lap_distance)
            if on_track is None:
                return
            loss = (t - v.enter_t - v.stopped_s) - on_track
            if LANE_LOSS_RANGE[0] <= loss <= LANE_LOSS_RANGE[1]:
                vals = ctx.pit_lane_loss_by_track.setdefault(ctx.pit_lane_key(), [])
                vals.append(loss)
                del vals[:-12]
                ctx.save_learned()

    def stop_seconds(self, ctx: RaceContext) -> float:
        pa = self.pit_assist
        if pa is None:
            return 15.0
        litros = pa._refill(ctx)
        return self._parado(ctx, litros or 0.0, pa.tyre_change_s(ctx))

    def _parado(self, ctx: RaceContext, litros: float, pneus_s: float) -> float:
        classe = ctx.player.car_class if ctx.player else ""
        taxa = ctx.refuel_rate(self.pit_assist.pit.refuel(classe)) if self.pit_assist is not None else 2.5
        fuel_s = litros / taxa if litros > 0 else 0.0
        return fuel_s + pneus_s if pneu_depois_da_gasolina(classe) else max(fuel_s, pneus_s)

    def stop_loss(self, ctx: RaceContext) -> tuple[float, bool]:
        lane = ctx.pit_lane_loss()
        return (lane if lane is not None else DEFAULT_LANE_LOSS_S) + self.stop_seconds(ctx), lane is not None

    def exit_prediction(self, ctx: RaceContext, loss: float):
        f, p = ctx.frame, ctx.player
        mine, lap = ctx.progress(p), ctx.my_pace() or ctx.fastest_lap_time()
        if mine is None or not lap:
            return None
        loss += self._conserto_s(ctx)
        daqui = (ctx.laps_to_next_pit_entry() or 0.0) + loss / lap
        after = []
        for c in field.class_cars(f, p.car_class):
            if c.is_player or not field.running(c) or ctx.progress(c) is None:
                continue
            gap = (ctx.progress(c) - mine) * lap
            dele = ctx.car_pace(c)
            ritmo = (dele - lap) * daqui if dele and abs(dele - lap) <= RITMO_PLAUSIVEL * lap else 0.0
            after.append((gap + loss + SAIDA_EXTRA_S - ritmo, c))
        ahead = [x for x in after if x[0] > 0]
        self.na_frente_na_saida = [(c.index, s) for s, c in ahead]
        behind = [x for x in after if x[0] <= 0]
        pos = 1 + len(ahead)
        front = min(ahead, key=lambda x: x[0]) if ahead else None
        back = max(behind, key=lambda x: x[0]) if behind else None
        return pos, front, (back[1], -back[0]) if back else None

    def _vao_parar_logo(self, ctx: RaceContext, daqui: float) -> set[int]:
        use, cap = self._gasto_dos_outros(ctx), ctx.frame.car.fuel_capacity_l
        if not use or not cap or not self.todos_param(ctx):
            return set()
        out = set()
        for c in field.class_cars(ctx.frame, ctx.player.car_class):
            onde, voltas = ctx.progress(c), ctx.rival_stops.get(c.index)
            if c.is_player or onde is None or not self.stops_left(ctx, c):
                continue
            if onde + daqui - (voltas[-1] if voltas else 0) >= cap / use - TANQUE_NO_FIM_VOLTAS:
                out.add(c.index)
        return out

    def _saida_com_paradas(self, ctx: RaceContext, loss: float) -> str:
        pred, lap = self.exit_prediction(ctx, loss), ctx.my_pace() or ctx.fastest_lap_time()
        if pred is None or not lap:
            return ""
        logo = self._vao_parar_logo(ctx, (ctx.laps_to_next_pit_entry() or 0.0) + loss / lap)
        n = sum(1 for c, s in self.na_frente_na_saida if c in logo and s < self.rival_loss(ctx))
        if not n:
            return ""
        pos, classe = pred[0], L(" da classe", " in class") if ctx.multiclass() else ""
        if n == 1:
            return L(f"contando a parada dos rivais, você volta em pê {N.extenso(pos - 1)}{classe}. Por uns instantes pode ser pê"
                     f" {N.extenso(pos)}: um dos que ficam na frente está no fim do tanque",
                     f"counting the rivals' stops, you rejoin P {N.extenso(pos - 1)}{classe}. For a moment it may be P"
                     f" {N.extenso(pos)}: one of the cars ahead is at the end of his tank")
        return L(f"contando a parada dos rivais, você volta em pê {N.extenso(pos - n)}{classe}. Por uns instantes pode ser mais"
                 f" atrás: {N.extenso(n)} dos que ficam na frente estão no fim do tanque",
                 f"counting the rivals' stops, you rejoin P {N.extenso(pos - n)}{classe}. For a moment it may be further"
                 f" back: {N.extenso(n)} of the cars ahead are at the end of their tanks")

    def posicoes_de_mais_uma_parada(self, ctx: RaceContext) -> int:
        f, p = ctx.frame, ctx.player
        mine, lap = ctx.progress(p), ctx.my_pace() or ctx.fastest_lap_time()
        if mine is None or not lap:
            return 0
        minha, deles, quantas = self.stop_loss(ctx)[0], self.rival_loss(ctx), self.stops_left(ctx, p)
        atras = [(mine - ctx.progress(c)) * lap + self.stops_left(ctx, c) * deles - quantas * minha
                 for c in field.class_cars(f, p.car_class)
                 if not c.is_player and field.running(c) and ctx.progress(c) is not None]
        return sum(1 for g in atras if 0 <= g < minha)

    def rivais_param(self, ctx: RaceContext) -> int | None:
        if not self.todos_param(ctx):
            return None
        total = [self.paradas_feitas(ctx, c) + self.stops_left(ctx, c) for c in field.class_cars(ctx.frame, ctx.player.car_class)
                 if not c.is_player and field.running(c)]
        return statistics.mode(total) if total else None

    def transito_na_saida(self, ctx: RaceContext, loss: float) -> list[tuple[float, float, object]]:
        f, p = ctx.frame, ctx.player
        mine, lap, to_entry = ctx.progress(p), ctx.my_pace(), ctx.laps_to_next_pit_entry()
        if mine is None or not lap or to_entry is None:
            return []
        daqui, out = to_entry * lap + loss + self._conserto_s(ctx) + SAIDA_EXTRA_S, []
        for c in field.class_cars(f, p.car_class):
            dele, pos = ctx.car_pace(c), ctx.progress(c)
            if c.is_player or c.pit_mode is not PitMode.NONE or not field.running(c) or not dele or pos is None:
                continue
            a_frente = ((pos + daqui / dele) - (mine + to_entry)) % 1.0 * lap
            if a_frente <= TRANSITO_SAIDA_S and dele - lap >= TRANSITO_LENTO_S:
                out.append((a_frente, dele - lap, c))
        return sorted(out, key=lambda x: x[0])

    def _transito_texto(self, ctx: RaceContext, loss: float, citado=None) -> str:
        lentos = self.transito_na_saida(ctx, loss)
        if not lentos:
            return ""
        (g1, d1, a), nome = lentos[0], field.spoken_name
        n1 = nome(a.name) or L("um carro", "a car")
        if len(lentos) > 1 and lentos[1][0] - g1 <= JUNTOS_S:
            n2, d = nome(lentos[1][2].name) or L("outro", "another"), min(d1, lentos[1][1])
            return L(f"{n1} e {n2} estão juntos ali, uns {N.segundos(d)} por volta mais lentos que você: dá para ficar preso"
                     " atrás dos dois", f"{n1} and {n2} are together there, about {N.segundos(d)} a lap slower than you:"
                     " you could get stuck behind them")
        if citado is not None and citado.index == a.index:
            quem = L("Ele anda", "They're")
        else:
            quem = L(f"{n1} vai estar logo à frente, andando", f"{n1} will be just ahead,")
        return L(f"{quem} uns {N.segundos(d1)} por volta mais lento: você chega rápido, mas passar de pneu frio pode custar"
                 " tempo", f"{quem} about {N.segundos(d1)} a lap slower: you'll catch up fast, but passing on cold tyres could"
                 " cost time")

    def indo_consertar(self, ctx: RaceContext) -> bool:
        f, p = ctx.frame, ctx.player
        return (self.conserta_t is not None and f is not None and p is not None
                and (f.car.pit_requested or p.pit_mode is not PitMode.NONE or f.t - self.conserta_t < CONSERTA_CALADO_S))

    @staticmethod
    def _conserto_demora(ctx: RaceContext) -> bool:
        d = ctx.frame.car.damage
        return any((x or 0.0) >= 0.03 for x in d.suspension) or (d.engine or 0.0) >= 0.05 or (d.aero or 0.0) >= 0.3

    def exit_text(self, ctx: RaceContext, loss: float, curto: bool = False, so_perto: bool = False) -> str:
        if self._conserto_s(ctx) or self._conserto_demora(ctx):
            return ""
        pred = self.exit_prediction(ctx, loss)
        if pred is None:
            return ""
        if self.weather is not None and self.weather.todos_vao_parar(ctx):
            return L("a sua posição depende de quem mais parar por causa da chuva",
                     "your position depends on who else stops because of the rain")
        if com_paradas := self._saida_com_paradas(ctx, loss):
            return com_paradas
        pos, front, back = pred
        classe = L(" da classe", " in class") if ctx.multiclass() else ""
        qual = N.extenso(pos)
        if back is not None and back[1] < POR_POUCO_S:
            qual += L(" ou ", " or ") + N.extenso(pos + 1)
        partes = [L(f"você volta em pê {qual}{classe}", f"you rejoin in P {qual}{classe}")]
        if front is not None and front[0] < PERTO_NA_SAIDA_S:
            nome = ctx.nome_de(front[1])
            if not nome:
                partes.append(L("bem perto do da frente", "close behind the car ahead")
                              if front[0] >= LADO_A_LADO_S else L("colado no da frente", "right behind the car ahead"))
            else:
                partes.append(L(f"bem perto de {nome}, atrás dele", f"close behind {nome}")
                              if front[0] >= LADO_A_LADO_S else L(f"colado em {nome}", f"right behind {nome}"))
        elif so_perto and not self.transito_na_saida(ctx, loss):
            partes.append(L("com pista livre", "with clear track"))
        if back is not None and back[1] < PERTO_NA_SAIDA_S:
            nome = ctx.nome_de(back[0]) or L("o de trás", "another car")
            partes.append(L(f"com {nome} logo atrás", f"with {nome} close behind")
                          if back[1] >= LADO_A_LADO_S else L(f"com {nome} colado atrás", f"with {nome} right behind you"))
        texto = ", ".join(partes)
        if curto:
            return texto
        transito = self._transito_texto(ctx, loss, front[1] if front is not None and front[0] < PERTO_NA_SAIDA_S else None)
        return texto + (f". {transito}" if transito else "")

    def exit_traffic(self, ctx: RaceContext, loss: float) -> str:
        f, p = ctx.frame, ctx.player
        mine, lap, to_entry = ctx.progress(p), ctx.my_pace() or ctx.fastest_lap_time(), ctx.laps_to_next_pit_entry()
        if not ctx.multiclass() or mine is None or not lap or to_entry is None:
            return ""
        saida_s = to_entry * lap + loss + self._conserto_s(ctx) + SAIDA_EXTRA_S
        frente: dict[str, int] = {}
        for c in field.competitors(f):
            if c.is_player or c.race_class == p.race_class or c.pit_mode is not PitMode.NONE or not field.running(c):
                continue
            dele, pos = ctx.car_pace(c) or c.best_lap, ctx.progress(c)
            if not dele or pos is None or dele < lap * SLOWER_CLASS:
                continue
            a_frente = ((pos + saida_s / dele) - (mine + to_entry)) % 1.0 * lap
            if a_frente <= EXIT_TRAFFIC_S:
                frente[c.race_class] = frente.get(c.race_class, 0) + 1
        if not frente:
            return ""
        cls, n = max(frente.items(), key=lambda x: x[1])
        nome = self.multiclass.label(cls, f) if self.multiclass is not None else field.class_label(cls)
        if n == 1:
            return L(f"Vai sair do box com um {nome} logo à frente para passar.",
                     f"You'll come out with a {nome} car just ahead to pass.")
        return L(f"Mas vai sair do box no trânsito dos {nome}: {N.extenso(n)} carros logo à frente. Perde tempo para passar.",
                 f"But you'll come out in {nome} traffic: {N.extenso(n)} cars just ahead. Passing them costs time.")

    def da_para_segurar(self, ctx: RaceContext) -> bool:
        f, p = ctx.frame, ctx.player
        if (f is None or p is None or f.session.kind is not SessionKind.RACE or ctx.race_start_t is None or ctx.over
                or self.fuel is None or self.weather is None or not self.weather.de_slick(ctx) or not self.needs_stop(ctx)):
            return False
        ultima, agora = self._latest_box_lap(ctx), self.fuel.next_entry_lap(ctx)
        return ultima is not None and agora is not None and ultima > agora

    def chuva_na_parada(self, ctx: RaceContext) -> str | None:
        w = self.weather
        if w is None or not w.de_slick(ctx):
            return None
        if w.level in ("chuva", "forte"):
            return "chovendo"
        if weather_plan.so_chuva_fina(ctx):
            return None
        if w.chegando or w.level == "garoa":
            return "chegando"
        return "pode" if ctx.session_rules.weather_progression and weather_plan.vem_chuva(ctx) is not False else None

    def parada_na_chuva(self, ctx: RaceContext) -> str:
        if weather_plan.de_pneu_de_chuva(ctx):
            return self._parada_ao_secar(ctx)
        ultima, chuva, atual = self._latest_box_lap(ctx), self.chuva_na_parada(ctx), ctx.laps_completed + 1
        if chuva is None:
            return ""
        ja = self.fuel.antecipada if self.fuel is not None else None
        if ja is not None and ja >= atual:
            return L(f"box {N.na_volta(ja, atual)}, põe pneu de chuva, ", f"box {N.na_volta(ja, atual)}, fit wets, ")
        chega = ""
        if chuva == "pode":
            vem = next((x for x in weather_plan.faltam(ctx) if x.clima in weather_plan.MOLHA), None)
            ritmo = ctx.my_pace() or ctx.fastest_lap_time()
            if vem is None or ultima is None or not ritmo:
                return ""
            if (vem.volta or ctx.laps_completed + (vem.em_s or 0.0) / ritmo) > ultima:
                return ""
            if vem.em_s is not None and (m := round(vem.em_s / 60)) >= 2:
                chega = L(f"ela deve chegar em uns {N.extenso(m)} minutos. S",
                          f"it should arrive in about {N.extenso(m)} minutes. H")
        teto = (L(f", no máximo {N.na_volta(ultima, atual)}", f", {N.na_volta(ultima, atual)} at the latest")
                if ultima is not None and ultima > atual else "")
        if chuva == "chovendo":
            return L(f"para quando o slick começar a escorregar{teto}, põe pneu de chuva, ",
                     f"stop when the slicks start to slide{teto}, fit wets, ")
        return chega + L(f"{'' if chega else 's'}egura de slick até a pista molhar{teto}. Aí para, põe pneu de chuva, ",
                         f"{'' if chega else 'h'}old on with slicks until the track gets wet{teto}. Then stop, fit wets, ")

    def espera_secar(self, ctx: RaceContext) -> bool:
        w, f = self.weather, ctx.frame
        if (w is None or f is None or f.session.kind is not SessionKind.RACE or not weather_plan.de_pneu_de_chuva(ctx)
                or weather_plan.chove_ate_o_fim(ctx)):
            return False
        return w.molhou

    def _parada_ao_secar(self, ctx: RaceContext) -> str:
        ultima, atual, w = self._latest_box_lap(ctx), ctx.laps_completed + 1, self.weather
        if w is None or not self.espera_secar(ctx) or ultima is None or ultima <= atual:
            return ""
        teto = L(f", no máximo {N.na_volta(ultima, atual)}", f", {N.na_volta(ultima, atual)} at the latest")
        if weather_plan.chove_de_novo(ctx):
            return L(f"segue de pneu de chuva, que vem mais chuva, e para{teto}, ",
                     f"stay on wets, more rain is coming, and stop{teto}, ")
        if w.secando:
            return L(f"para quando sentir a aderência voltando{teto}, põe slick, ",
                     f"stop when you feel the grip coming back{teto}, fit slicks, ")
        if w.level != "seco" and not any(x.clima not in weather_plan.CHOVE for x in weather_plan.faltam(ctx)):
            return L(f"segue de pneu de chuva e para{teto}. Se a pista secar antes, a parada é a do slick: ",
                     f"stay on wets and stop{teto}. If the track dries sooner, that's the stop for slicks: ")
        return L(f"segura de pneu de chuva até a pista secar{teto}. Aí para, põe slick se ela já estiver seca, ",
                 f"hold on with wets until the track dries{teto}. Then stop, fit slicks if it's dry by then, ")

    def junta_com(self, ctx: RaceContext) -> str:
        if not weather_plan.de_pneu_de_chuva(ctx):
            return L("a chuva", "the rain")
        return L("a troca de pneu", "the tyre change")

    def clima_manda(self, ctx: RaceContext) -> bool:
        chuva = self.chuva_na_parada(ctx)
        return (chuva in ("chegando", "chovendo") or self.espera_secar(ctx)
                or chuva == "pode" and bool(self.parada_na_chuva(ctx)))

    def _chuva_texto(self, ctx: RaceContext) -> str:
        return {
            "chovendo": L(" Com essa chuva, parando já põe o pneu de chuva.", " In this rain, fit wets when you stop."),
            "chegando": L(" Cuidado com a chuva: parando agora de slick, pode precisar de uma parada a mais para o pneu de"
                          " chuva.", " Watch the rain: stopping now for slicks could mean an extra stop for wets."),
            "pode": L(" O clima muda nesta corrida: se chover depois da parada, seria uma parada a mais.",
                      " The weather changes in this race: if it rains after the stop, that's an extra stop."),
        }.get(self.chuva_na_parada(ctx) or "", "")

    def needs_stop(self, ctx: RaceContext) -> str | None:
        p = ctx.player
        rules = ctx.session_rules
        use = (self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)) if self.fuel is not None else None
        if rules.mandatory_pit and p is not None and not ctx.stopped_before_join(use) and (
                p.index not in ctx.cars_stopped or not ctx.mandatory_tyres_done(rules.min_tyres)):
            return "obrigatoria"
        if self.fuel is not None:
            short = self.fuel.real_short(ctx, use) if use else None
            if short is not None and short > 0:
                return "combustivel"
        return None

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
            elif isinstance(e, ev.PitExited) and e.fuel_added:
                self.litros_postos = e.fuel_added
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not f.session.track_length:
            return out
        t = f.t
        for c in field.competitors(f):
            was = self.prev_pit.get(c.index, c.pit_mode)
            self._learn_lane(ctx, c, t)
            if (f.session.kind is SessionKind.RACE and not c.is_player and was is not PitMode.NONE
                    and c.pit_mode is PitMode.NONE and not ctx.over):
                out.append(self._rival_exit(ctx, c))
        if f.session.kind is not SessionKind.RACE or ctx.over:
            return out
        ctx.sc_previsto = self._sc_deve_poupar(ctx)
        self._acompanha_preso(ctx)
        vale_no_sc = self._segue_valendo_no_sc(ctx)
        if f.flags.full_course_yellow:
            self.sc_saiu = True
        for e in events:
            if isinstance(e, ev.SafetyCarChanged) and not e.active:
                self.sc_off_t = t
                self.sc_chamou = self.sc_disse_nao = False
            elif isinstance(e, ev.SafetyCarChanged) and e.active:
                new_sc = self.sc_said_t < 0 or (self.sc_off_t is not None and t - self.sc_off_t > SC_NEW_AFTER_S
                                                and self.sc_off_t > self.sc_said_t)
                if new_sc and t - self.sc_said_t > SC_REPEAT_S:
                    out.append(self._safety_car(ctx))
                self.sc_off_t = None
            elif isinstance(e, ev.PitExited):
                self.exit_report_t = t
                self.conserta_t = None
                self.my_exit_t = t
                self.contagem = self.marcada = None
                self.desistiu_da_parada = False
                self.sc_chamou = False
            elif isinstance(e, ev.DamageRepaired):
                self.damage_stop_said = False
            elif isinstance(e, ev.LapCompleted):
                if vale_no_sc and self._da_tempo_no_sc(ctx, self._entrada_no_sc(ctx)[1]):
                    out.append(self._safety_car(ctx))
                    self.sc_olhou_t = t
                elif self.sc_chamou:
                    out.append(self._ainda_no_sc(ctx))
                espera = self.fuel is not None and self.fuel.esperando_o_sc(ctx)
                if not espera:
                    out.append(self._undercut(ctx, e))
                if not espera and self.undercut_lap != e.number:
                    out.append(self._antes_do_transito(ctx, e))
                if self.economia is not None and self.economia.ativa and self.economia.paradas == 0:
                    return [m for m in out if m]
                aviso = self._ficou_na_pista(ctx, e) or self._aviso_da_parada(ctx, e)
                if aviso:
                    self.contagem = 0
                out.append(aviso or self._contagem_da_parada(ctx, e))
        if vale_no_sc and self.sc_disse_nao and t - self.sc_olhou_t >= SC_OLHA_S:
            self.sc_olhou_t = t
            if self._da_tempo_no_sc(ctx, self._entrada_no_sc(ctx)[1]):
                out.append(self._safety_car(ctx))
        out.append(self._quase_uma_volta(ctx))
        if not self.damage_stop_said and p.pit_mode is PitMode.NONE:
            out.append(self._damage_stop(ctx))
        if self.exit_report_t is not None and t - self.exit_report_t >= MY_EXIT_REPORT_S:
            self.exit_report_t = None
            out.append(self._my_exit(ctx))
        return out

    def _safety_car(self, ctx: RaceContext) -> Message | None:
        p = ctx.player
        left = ctx.laps_remaining()
        if p.pit_mode is not PitMode.NONE or left is None:
            return None
        self.sc_disse_nao = False
        if ctx.acaba_no_sc() and self.fuel is not None and (self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)) \
                and self.chega_sem_parar(ctx):
            return self._desiste_da_parada(ctx) or self._fica_ate_o_fim(ctx)
        if left < SC_MIN_LAPS_LEFT:
            return self._desiste_da_parada(ctx)
        self.sc_said_t = ctx.frame.t
        falta, ritmo = ctx.laps_to_next_pit_entry(), ctx.my_pace() or ctx.fastest_lap_time()
        ordem = self.fuel is not None and self.fuel.box_warned and self.fuel.last_box_until == 0
        if (ordem or ctx.frame.car.pit_requested) and falta is not None and ritmo and falta * ritmo < SC_JA_ENTRANDO_S:
            return None
        loss, _measured = self.stop_loss(ctx)
        sc_loss = self.sc_loss(ctx, loss)
        ganho = round(loss) - round(sc_loss)
        motivos, parar = [], False
        clima = self._sc_e_chuva(ctx, left) or self._sc_com_clima(ctx, loss, sc_loss)
        if clima is not None:
            return clima
        entrada, ate_o_box = self._entrada_no_sc(ctx)
        if entrada is not None and entrada > ctx.laps_completed + 1 and not self._da_tempo_no_sc(ctx, ate_o_box):
            return None
        if self.needs_stop(ctx) == "obrigatoria":
            motivos.append(L("a parada obrigatória ainda não foi feita", "the mandatory stop hasn't been done yet"))
            parar = True
        fuel = self._fuel_view(ctx, left)
        if fuel == "enche_e_chega":
            motivos.append(L("o combustível não chega, e parando agora vamos até o fim sem parar de novo",
                             "the fuel won't make it, and stopping now gets us to the end without stopping again"))
            parar = True
        elif fuel == "enche_e_economiza":
            motivos.append(L("o combustível não chega, mas enchendo o tanque agora dá para ir até o fim economizando um pouco",
                             "the fuel won't make it, but filling up now we can get to the end by saving a little"))
            parar = True
        elif fuel == "nao_chega_nem_enchendo":
            motivos.append(L("o combustível não chega; mesmo enchendo vai precisar de mais uma parada, mas essa sai barata",
                             "the fuel won't make it; even filling up we'll need one more stop, but this one is cheap"))
            parar = True
        tyres = self._tyre_view(ctx, left, sc_loss)
        if tyres[0] == "trocar":
            motivos.append(tyres[1])
            parar = True
        paradas = self._paradas_sc(ctx, left)
        if parar and tyres[0] != "trocar" and paradas is not None and paradas[1] > paradas[0]:
            volta = self._latest_box_lap(ctx)
            quando = f", {N.na_volta(volta, ctx.laps_completed + 1)}" if volta else ""
            texto = L(f"Safety car. Melhor não parar agora: parando aqui o combustível ainda não chega e você teria"
                      f" que parar de novo. Segura a posição e faz uma parada só, na hora certa{quando}.",
                      f"Safety car. Better not to stop now: stopping here the fuel still won't make it and you'd"
                      f" have to stop again. Hold your position and make just one stop, at the right time{quando}.")
            self.sc_disse_nao = True
            return self.msg(ctx, "sc", "sc_estrategia", Priority.ALTA, level=2, ttl=45, texto=texto)
        azar = self._sc_bad_luck(ctx, sc_loss)
        if azar:
            return self.msg(ctx, "sc", "sc_azar", Priority.ALTA, level=2, ttl=30, texto=azar)
        custo = L(f"Com o pelotão devagar a parada custa uns {N.extenso(round(sc_loss))} segundos em vez de "
                  f"{N.extenso(round(loss))}: ganhamos uns {N.extenso(round(ganho))}.",
                  f"With the pack slowed down the stop costs about {N.extenso(round(sc_loss))} seconds instead of "
                  f"{N.extenso(round(loss))}: we gain about {N.extenso(round(ganho))}.")
        if parar:
            quando = N.na_volta(entrada or ctx.laps_completed + 1, ctx.laps_completed + 1)
            poe = self._litros_no_sc(ctx, entrada)
            self.sc_chamou = True
            if fuel == "enche_e_economiza" and len(motivos) == 1:
                texto = (L(f"Safety car! Vale parar agora: enchendo o tanque dá para ir até o fim economizando um pouco, e a"
                           f" parada custa uns {N.extenso(round(sc_loss))} segundos em vez de {N.extenso(round(loss))}."
                           f" Chama o box {quando}{poe}.",
                           f"Safety car! Worth stopping now: with a full tank we can get to the end by saving a little, and the"
                           f" stop costs about {N.extenso(round(sc_loss))} seconds instead of {N.extenso(round(loss))}."
                           f" Call the box {quando}{poe}.") + self._de_slick(ctx))
                return self.msg(ctx, "sc", "sc_estrategia", Priority.ALTA, level=2, ttl=45, texto=texto)
            texto = (L("Safety car! Vale parar agora: ", "Safety car! Worth stopping now: ") + "; ".join(motivos) + ". "
                     + custo + L(f" Chama o box {quando}{poe}.", f" Call the box {quando}{poe}.")
                     + self._de_slick(ctx))
            return self.msg(ctx, "sc", "sc_estrategia", Priority.ALTA, level=2, ttl=45, texto=texto)
        if fuel is None and not tyres[1]:
            return None
        partes = []
        if fuel == "chega":
            partes.append(L("o combustível dá até o fim", "the fuel makes it to the end"))
        if tyres[1]:
            partes.append(tyres[1])
        porque = (": " + L(" e ", " and ").join(partes)) if partes else ""
        texto = L(f"Safety car. Não precisa parar{porque}. Fica na pista, parar agora custaria uns "
                  f"{N.extenso(round(sc_loss))} segundos.",
                  f"Safety car. No need to stop{porque}. Stay out, stopping now would cost about "
                  f"{N.extenso(round(sc_loss))} seconds.")
        return self.msg(ctx, "sc", "sc_estrategia", Priority.ALTA, level=2, ttl=45, texto=texto)

    def _entrada_no_sc(self, ctx: RaceContext) -> tuple[int | None, float | None]:
        entrada, ate = self.fuel.next_entry_lap(ctx) if self.fuel else None, ctx.laps_to_next_pit_entry()
        ritmo = ctx.my_pace() or ctx.fastest_lap_time()
        abre = ctx.sc_abre_em()
        if ate is not None and ritmo and abre is not None and ate * ritmo < abre:
            return entrada + 1 if entrada is not None else None, ate + 1.0
        return entrada, ate

    @staticmethod
    def _da_tempo_no_sc(ctx: RaceContext, ate: float | None) -> bool:
        sobra = SC_SOBRA_VOLTAS if ctx.frame.flags.safety_car_phase else 0.0
        return (ate or 0.0) + sobra <= ctx.voltas_de_sc()

    def sc_esperado(self, ctx: RaceContext) -> tuple[int, int | None] | None:
        r, f = ctx.session_rules, ctx.frame
        if not r.scheduled_sc or not r.sc_momento or r.sc_momento < 0 or self.sc_saiu or f is None:
            return None
        s = f.session
        if s.kind is not SessionKind.RACE or ctx.race_start_t is None:
            return None
        if s.laps_total:
            volta = max(math.ceil(s.laps_total * r.sc_momento / 100), 1)
            if (minha := ctx.quando_o_lider(volta - 1)) is not None:
                volta = min(volta, math.floor(minha) + 1)
            return (volta, None) if volta > ctx.laps_completed else None
        ritmo = ctx.my_pace() or ctx.fastest_lap_time()
        if not s.time_total or s.time_remaining is None or not ritmo:
            return None
        na_hora = s.time_total * r.sc_momento / 100
        falta = na_hora - (s.time_total - s.time_remaining)
        if falta <= -SC_ATRASA_S:
            return None
        falta = max(falta, 0.0)
        return ctx.laps_completed + 1 + int((ctx.lap_fraction() or 0.0) + falta / ritmo), round(na_hora / 60)

    def _lider_da_classe(self, ctx: RaceContext) -> float | None:
        p, meu = ctx.player, ctx.progress(ctx.player) if ctx.player else None
        carros = [c for c in field.class_cars(ctx.frame, p.car_class) if c.position and field.running(c)] if p else []
        lider = min(carros, key=lambda c: c.position or 999, default=None)
        dele = ctx.progress(lider) if lider is not None else None
        if lider is None or lider.is_player or lider.pit_mode is not PitMode.NONE or dele is None or meu is None:
            return None
        return dele - meu if 0.0 < dele - meu < 1.0 else None

    def _volta_nao_volta(self, ctx: RaceContext) -> bool:
        r = ctx.session_rules
        return bool(r.scheduled_sc) and not self.sc_saiu and not ctx.frame.flags.full_course_yellow

    def _quase_uma_volta(self, ctx: RaceContext) -> Message | None:
        p, ritmo, restam = ctx.player, ctx.my_pace(), ctx.laps_remaining()
        if (not ritmo or restam is None or restam < 2.0 or ctx.laps_completed < 3 or p is None or p.pit_mode is not PitMode.NONE
                or not self._volta_nao_volta(ctx) or (na_frente := self._lider_da_classe(ctx)) is None):
            return None
        atras = (1.0 - na_frente) * ritmo
        if atras > VOLTA_REARMA_S:
            self.volta_dita = False
        if self.volta_dita or not VOLTA_CHEGOU_S <= atras <= VOLTA_PERTO_S:
            return None
        self.volta_dita = True
        return self.msg(ctx, "volta", "quase_uma_volta", Priority.ALTA, level=2, ttl=30, segundos=N.segundos(round(atras)))

    def toma_volta(self, ctx: RaceContext, loss: float) -> str:
        na_frente, ritmo = self._lider_da_classe(ctx), ctx.my_pace() or ctx.fastest_lap_time()
        if na_frente is None or not ritmo or not self._volta_nao_volta(ctx) or na_frente + loss / ritmo < 1.0:
            return ""
        return L(" Cuidado: parando agora, o líder da classe te dá uma volta, e aqui ela não se recupera.",
                 " Careful: stopping now, the class leader laps you, and here you don't get that lap back.")

    def _sc_deve_poupar(self, ctx: RaceContext) -> float:
        lider, esperado = ctx.leader(), self.sc_esperado(ctx)
        restam = ctx.laps_remaining()
        if esperado is None or lider is None or restam is None or ctx.choveu or ctx.frame.flags.full_course_yellow:
            return 0.0
        if esperado[0] + 1 >= ctx.laps_completed + ctx.lap_fraction() + restam:
            return 0.0
        ritmo = ctx.car_pace(lider) or ctx.fastest_lap_time()
        tempo = ctx._tempo_do_sc(ritmo) if ritmo and not ctx.frame.session.laps_total else 0.0
        parte = ctx.economia_sc_por_carro.get(ctx._car_base(ctx.player.car_name or ""), SC_ECONOMIA) if ctx.player else 0.0
        return min(tempo, 1.0) + parte

    def poe_no_sc(self, ctx: RaceContext, entra: int, use: float) -> str:
        cap, litros, restam = ctx.frame.car.fuel_capacity_l, self.fuel.litres_short(ctx, use), ctx.laps_remaining()
        if litros is None or restam is None or litros < 1.0:
            return L("cumprir a parada", "make the stop")
        ate = entra - ctx.laps_completed - ctx.lap_fraction()
        return self._poe_uns(litros, cap, use, (ctx.frame.car.fuel_l or 0.0) - use * ate)

    @staticmethod
    def _poe_uns(litros: float, cap: float | None, use: float, no_box: float) -> str:
        if cap and litros > cap - max(no_box, 0.0) + 0.5:
            return L("encher o tanque", "fill the tank")
        return L("colocar ", "put in ") + uns_litros(max(math.ceil(litros), 1))

    def plano_no_sc(self, ctx: RaceContext) -> str:
        esperado, restam = self.sc_esperado(ctx), ctx.laps_remaining()
        if esperado is None or restam is None or self.fuel is None or not self.needs_stop(ctx):
            return ""
        volta, ultima = esperado[0], self._latest_box_lap(ctx)
        if ultima is not None and volta > ultima:
            return ""
        if self.clima_manda(ctx):
            return ""
        v = N.extenso(volta, True)
        cap, use = ctx.frame.car.fuel_capacity_l, self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)
        depois = restam + ctx.laps_completed + (ctx.lap_fraction() or 0.0) - volta - 1
        faz = self._no_tanque_cheio(cap, use, depois) if ctx.session_rules.refuel_allowed is not False else None
        if faz is None:
            return L(f" O safety car programado deve sair lá pela volta {v}: na hora eu digo se vale parar nele.",
                     f" The scheduled safety car should come out around lap {N.extenso(volta)}: I'll tell you then if it's worth"
                     " stopping under it.")
        poe = self.poe_no_sc(ctx, volta + 1, use or 0.0)
        return L(f" Mas o safety car deve sair lá pela volta {v}: saindo, a ideia é parar nele, que custa menos tempo, e {poe}"
                 f" para ir até o fim{faz}. Na hora eu confirmo.",
                 f" But the safety car should come out around lap {N.extenso(volta)}: if it does, the idea is to stop under it,"
                 f" which costs less time, and {poe} to go to the end{faz}. I'll confirm then.")

    def _no_tanque_cheio(self, cap: float | None, use: float | None, voltas: float) -> str | None:
        if not cap or not use or self.fuel is None or voltas <= 0:
            return None
        falta = use * (voltas + 0.3) - cap
        if falta <= 0:
            return ""
        r = self.fuel.rule
        if falta <= r.economia_maxima_voltas * use and 100 * falta / voltas / use <= r.economia_maxima_pct:
            return L(", economizando um pouco", ", saving a little")
        return None

    def resposta_no_sc(self, ctx: RaceContext) -> str | None:
        ate, left = self._entrada_no_sc(ctx)[1], ctx.laps_remaining()
        if (not self.sc_chamou or not ctx.frame.flags.full_course_yellow or left is None or ate is None
                or not self._da_tempo_no_sc(ctx, ate) or not self.needs_stop(ctx)):
            return None
        entrada = self._entrada_no_sc(ctx)[0] or ctx.laps_completed + 1
        quando, poe = N.na_volta(entrada, ctx.laps_completed + 1), self._litros_no_sc(ctx, entrada)
        return L(f"Aproveita o safety car: chama o box {quando}{poe}.", f"Use the safety car: call the box {quando}{poe}.") \
            + self._por_que_no_sc(self._fuel_view(ctx, left))

    @staticmethod
    def _por_que_no_sc(visao: str | None) -> str:
        return {"enche_e_chega": L(" Assim a gente vai até o fim sem parar de novo.",
                                   " That gets us to the end without stopping again."),
                "enche_e_economiza": L(" Assim a gente vai até o fim sem parar de novo, economizando um pouco.",
                                       " That gets us to the end without stopping again, saving a little.")}.get(visao or "", "")

    def _de_slick(self, ctx: RaceContext) -> str:
        w = self.weather
        if w is None or not w.de_slick(ctx) or not weather_plan.so_chuva_fina(ctx) or not weather_plan.clima_mudando(ctx):
            return ""
        return L(" É só chuva fina: segue de slick.", " It's only light rain: stay on slicks.")

    def chega_sem_parar(self, ctx: RaceContext) -> bool:
        faltam, litros = ctx.laps_remaining(), ctx.frame.car.fuel_l
        use = (self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)) if self.fuel is not None else None
        return (bool(use) and faltam is not None and litros is not None and self.needs_stop(ctx) != "obrigatoria"
                and litros >= use * (faltam - ctx.economia_do_sc()) + min(DESISTE_L, 0.3 * use))

    def _desiste_da_parada(self, ctx: RaceContext) -> Message | None:
        if self.fuel is None or not self.fuel.box_warned or not self.chega_sem_parar(ctx):
            return None
        self.sc_said_t = ctx.frame.t
        self.fuel.last_box_until = None
        self.desistiu_da_parada = True
        cancela = L(" Cancela o pedido de box.", " Cancel the pit request.") if ctx.frame.car.pit_requested else ""
        return self.msg(ctx, "sc", "sc_estrategia", Priority.ALTA, level=1, ttl=45, texto=L(
            "Safety car: não precisa mais parar. Com a volta lenta, o combustível dá até o fim. Fica na pista.",
            "Safety car: no need to stop anymore. With the slow lap, the fuel makes it to the end. Stay out.") + cancela)

    def _ainda_no_sc(self, ctx: RaceContext) -> Message | None:
        f, p = ctx.frame, ctx.player
        ate_o_box = ctx.laps_to_next_pit_entry()
        if (not f.flags.full_course_yellow or p.pit_mode is not PitMode.NONE or f.car.pit_requested or ate_o_box is None
                or not self._da_tempo_no_sc(ctx, ate_o_box) or not self.needs_stop(ctx)):
            return None
        poe = self._litros_no_sc(ctx, ctx.laps_completed + 1)
        left = ctx.laps_remaining()
        visao = self._fuel_view(ctx, left) if left is not None else None
        texto = L(f"O safety car continua na pista: vale parar agora. Chama o box nesta volta{poe}.",
                  f"The safety car is still out: it's worth stopping now. Call the box this lap{poe}."
                   ) + self._por_que_no_sc(visao)
        return self.so_nesta_volta(ctx, self.msg(ctx, "sc", "sc_estrategia", Priority.ALTA, level=1, ttl=40, texto=texto))

    def _litros_no_sc(self, ctx: RaceContext, entrada: int | None) -> str:
        if self.fuel is None:
            return ""
        self.fuel.box_no_sc = entrada
        left = ctx.laps_remaining()
        if left is not None and self._fuel_view(ctx, left) == "enche_e_economiza":
            return L(" e enche o tanque", " and fill the tank")
        use = self.fuel.per_lap(ctx)
        falta = self.fuel.litres_short(ctx, use) if use and ctx.session_rules.refuel_allowed is not False else None
        if falta is None or falta < 1.0 or self.fuel.reaches_end(ctx, use):
            return ""
        return L(" e coloca ", " and put in ") + self.fuel.abastecer_txt(ctx, use, falta, agora=True)

    def _fica_ate_o_fim(self, ctx: RaceContext) -> Message:
        self.sc_said_t = ctx.frame.t
        cancela = L(" Cancela o pedido de box.", " Cancel the pit request.") if ctx.frame.car.pit_requested else ""
        return self.msg(ctx, "sc", "sc_estrategia", Priority.ALTA, level=2, ttl=45, texto=L(
            "Safety car, e a corrida deve acabar atrás dele. Fica na pista: o combustível dá, e quem parar não recupera a"
            " posição.", "Safety car, and the race should finish behind it. Stay out: the fuel makes it, and whoever stops"
            " won't get the position back.") + cancela)

    def _sc_e_chuva(self, ctx: RaceContext, left: float) -> Message | None:
        w, use = self.weather, (self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)) if self.fuel is not None else None
        cap, tem, ritmo = ctx.frame.car.fuel_capacity_l, ctx.frame.car.fuel_l, ctx.my_pace() or ctx.fastest_lap_time()
        if (w is None or not w.de_slick(ctx) or w.level in ("chuva", "forte") or not use or not cap or tem is None or not ritmo
                or self.pit_assist is None or ctx.session_rules.refuel_allowed is False or not self.needs_stop(ctx)):
            return None
        chuva = next((x for x in weather_plan.faltam(ctx) if x.clima in weather_plan.MOLHA), None)
        entrada, ate = self._entrada_no_sc(ctx)
        if chuva is None or chuva.em_s is None or ate is None or weather_plan.vem_chuva(ctx) is not True:
            return None
        lentas = ctx.voltas_de_sc()
        ate_a_relargada = lentas * ctx.frame.session.track_length / SC_MS if ctx.frame.session.track_length else 0.0
        if not self._da_tempo_no_sc(ctx, ate) or chuva.em_s <= ate_a_relargada:
            return None
        no_box = max(tem - use * ate, 0.0)
        ate_o_fim = use * (self._depois_do_box(ctx, left) + 0.3)
        falta = ate_o_fim - no_box
        if falta <= 0:
            return None
        poe = min(falta, cap - no_box)
        resto = max(falta - poe, 0.0)
        pneus = self.pit_assist.tyre_change_s(ctx)
        if resto > cap:
            return None
        poupa = self._parado(ctx, min(falta, cap), pneus) - self._parado(ctx, resto, pneus)
        lane = ctx.pit_lane_loss()
        custa = self.sc_loss(ctx, (DEFAULT_LANE_LOSS_S if lane is None else lane) + self._parado(ctx, poe, 0.0))
        ganho = round(poupa - custa)
        if ganho < PARADA_DUPLA_S:
            return None
        self.fuel.box_no_sc = entrada
        self.sc_chamou = True
        quando = N.na_volta(entrada or ctx.laps_completed + 1, ctx.laps_completed + 1)
        fechado = L(" O box ainda está fechado: nesta volta não dá.", " The pits are still closed: not this lap.") \
            if (entrada or 0) > ctx.laps_completed + 1 else ""
        na_chuva = (L("a parada é só para o pneu", "that stop is just for tyres") if resto < 1.0 else
                    L("a parada é para o pneu e um resto de gasolina", "that stop is for tyres and a splash of fuel"))
        encher = poe >= cap - no_box - 1.0
        poe_txt = L("enche o tanque", "fill the tank") if encher else L(f"coloca {N.litros(math.ceil(poe))}",
                                                                      f"put in {N.litros(math.ceil(poe))}")
        return self.msg(ctx, "sc", "sc_estrategia", Priority.ALTA, level=2, ttl=45, texto=L(
            f"Safety car! Vale parar nele.{fechado} Chama o box {quando} e {poe_txt}, sem trocar os pneus. Quando a chuva vier,"
            f" {na_chuva}: ganhamos uns {N.extenso(ganho)} segundos.",
            f"Safety car! Worth stopping behind it.{fechado} Call the box {quando} and {poe_txt}, no tyres. When the rain comes,"
            f" {na_chuva}: we gain about {N.extenso(ganho)} seconds."))

    def _sc_com_clima(self, ctx: RaceContext, loss: float, sc_loss: float) -> Message | None:
        w = self.weather
        if w is None:
            return None
        custa = L(f"a parada custa uns {N.extenso(round(sc_loss))} segundos em vez de {N.extenso(round(loss))}",
                  f"the stop costs about {N.extenso(round(sc_loss))} seconds instead of {N.extenso(round(loss))}")
        chuva = self.chuva_na_parada(ctx)
        if chuva == "chovendo":
            texto = L(f"Safety car, e está chovendo: boa hora para o pneu de chuva, {custa}. Se a pista já está molhada, chama"
                      " o box.", f"Safety car, and it's raining: good time for wets, {custa}. If the track is already wet, call"
                      " the box.")
        elif chuva == "chegando" and self.da_para_segurar(ctx):
            texto = L("Safety car, mas a chuva está chegando. Eu seguraria a parada, para já pôr o pneu de chuva nela: parando"
                      " agora de slick, pode precisar de outra. A escolha é sua.",
                      "Safety car, but the rain is coming. I'd hold the stop and fit wets then: stopping now for slicks could"
                      " mean another one. It's up to you.")
        elif w.vale_slick(ctx):
            texto = L(f"Safety car. O pneu de chuva está esquentando e {custa}: se o traçado já está secando, é boa hora para o"
                      " slick. Olha a pista e decide.",
                      f"Safety car. The wets are heating up and {custa}: if the racing line is drying, it's a good time for"
                      " slicks. Look at the track and decide.")
        else:
            return None
        return self.msg(ctx, "sc", "sc_estrategia", Priority.ALTA, level=2, ttl=45, texto=texto)

    def _agora_vale_no_sc(self, ctx: RaceContext) -> bool:
        left = ctx.laps_remaining()
        paradas = self._paradas_sc(ctx, left) if left is not None else None
        return paradas is not None and paradas[1] <= paradas[0]

    def _segue_valendo_no_sc(self, ctx: RaceContext) -> bool:
        t = ctx.frame.t
        if not self.sc_disse_nao or not ctx.frame.flags.full_course_yellow or not self._agora_vale_no_sc(ctx):
            self.sc_vale_desde = None
            return False
        if self.sc_vale_desde is None:
            self.sc_vale_desde = t
        return t - self.sc_vale_desde >= SC_FIRME_S

    def _paradas_sc(self, ctx: RaceContext, left: float) -> tuple[int, int] | None:
        if self.fuel is None or ctx.session_rules.refuel_allowed is False:
            return None
        use = self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)
        short = self.fuel.real_short(ctx, use) if use else None
        cap = ctx.frame.car.fuel_capacity_l
        if short is None or not cap or not use:
            return None
        plano = max(math.ceil(short / cap) if short > 0 else 0, 1 if self.needs_stop(ctx) == "obrigatoria" else 0)
        if self._enche_e_economiza(ctx, left):
            return plano, 1
        agora = 1 + math.ceil(max(use * (self._depois_do_box(ctx, left) + 0.3) - cap, 0.0) / cap)
        return plano, agora

    def _depois_do_box(self, ctx: RaceContext, left: float) -> float:
        ate = self._entrada_no_sc(ctx)[1] or 0.0
        lentas = ctx.voltas_de_sc()
        economia = ctx.economia_do_sc() * max(lentas - ate, 0.0) / lentas if lentas else 0.0
        return min(left, self._voltas_com_a_parada(ctx, left)) - ate - economia

    def _voltas_com_a_parada(self, ctx: RaceContext, left: float) -> float:
        s, p, lider = ctx.frame.session, ctx.player, ctx.leader()
        if (s.laps_total or not s.time_remaining or ctx.leader_target_laps is not None or lider is None or ctx.joined_late
                or lider.car_class != p.car_class):
            return left
        prog, meu, ritmo = ctx.progress(lider), ctx.progress(p), ctx.car_pace(lider) or ctx.fastest_lap_time()
        if prog is None or meu is None or not ritmo:
            return left
        perda = 0.0 if lider.index in ctx.cars_stopped else self.sc_loss(ctx, self.stop_loss(ctx)[0])
        ainda = max((s.time_remaining - perda) / ritmo - ctx.sc_do_lider(ritmo), 0.0)
        return max(math.floor(prog + ainda) + 1 + (s.extra_laps_after_time or 0) - meu, 0.0)

    def _enche_e_economiza(self, ctx: RaceContext, left: float) -> bool:
        cap, use = ctx.frame.car.fuel_capacity_l, self.fuel.per_lap(ctx, media=True) if self.fuel else None
        if not cap or not use or ctx.session_rules.refuel_allowed is False:
            return False
        voltas = self._depois_do_box(ctx, left)
        falta = use * voltas - cap
        regra = self.fuel.rule
        return (voltas > 0 and falta <= regra.economia_maxima_voltas * use
                and 100 * falta / voltas / use <= regra.economia_maxima_pct)

    def _fuel_view(self, ctx: RaceContext, left: float) -> str | None:
        if self.fuel is None:
            return None
        f = ctx.frame
        use = self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)
        short = self.fuel.real_short(ctx, use) if use else None
        if short is None:
            return None
        if short <= 0:
            return "chega"
        if ctx.session_rules.refuel_allowed is False:
            return None
        cap = f.car.fuel_capacity_l
        if cap and use * (self._depois_do_box(ctx, left) + 0.3) <= cap:
            return "enche_e_chega"
        if self._enche_e_economiza(ctx, left):
            return "enche_e_economiza"
        return "nao_chega_nem_enchendo"

    def _tyre_view(self, ctx: RaceContext, left: float, sc_loss: float) -> tuple[str | None, str]:
        pa = self.pit_assist
        wear = ctx.tyre_wear_max()
        if pa is None or wear is None:
            return None, ""
        vida = N.extenso(round((1 - wear) * 100))
        rate = ctx.tyre_wear_per_lap() or 0.0
        fim = wear + rate * left
        gain = pa._new_tyre_gain(ctx, wear, left)
        if fim > pa.tyre_limit:
            return "trocar", L(f"os pneus estão com {vida} por cento de vida e não aguentam até o fim",
                               f"the tyres are at {vida} percent life and won't last to the end")
        if gain > sc_loss:
            return "trocar", L(f"pneus novos devolvem uns {N.extenso(round(gain))} segundos até o fim, mais do que a "
                               "parada custa agora", f"new tyres give back about {N.extenso(round(gain))} seconds by "
                               "the end, more than the stop costs now")
        if wear >= 0.15:
            return None, L(f"os pneus, com {vida} por cento de vida, aguentam; trocar devolveria só uns "
                           f"{N.extenso(round(gain))} segundos", f"the tyres, at {vida} percent life, will last; "
                           f"changing would only give back about {N.extenso(round(gain))} seconds")
        return None, L(f"os pneus estão bons, com {vida} por cento de vida", f"the tyres are good, at {vida} percent life")

    def sc_loss(self, ctx: RaceContext, loss: float) -> float:
        f = ctx.frame
        tid = f.session.track_id
        entry = getattr(self.hazards, "pit_entry_by_track", {}).get(tid) if self.hazards else None
        exit_ = getattr(self.hazards, "pit_exit_by_track", {}).get(tid) if self.hazards else None
        seg = self.track_time(ctx, entry, exit_) if entry is not None and exit_ is not None else None
        return max((loss - (seg or 0.0)) * SC_LOSS_FACTOR, 3.0)

    def _rival_exit(self, ctx: RaceContext, c) -> Message | None:
        f, p = ctx.frame, ctx.player
        if (c.race_class != p.race_class or p.pit_mode is not PitMode.NONE or c.lap_distance is None
                or self.exit_report_t is not None or 0 <= f.t - self.saiu_dito_t < SAIRAM_JUNTOS_S):
            return None
        length, speed = f.session.track_length, max(f.car.speed, 20.0)
        ahead_m = (c.lap_distance - p.lap_distance) % length
        behind_m = (p.lap_distance - c.lap_distance) % length
        nome = ctx.nome_de(c) or L("um rival da sua classe", "a rival from your class")
        if min(ahead_m, behind_m) / speed <= RIVAL_EXIT_NEAR_S:
            self.saiu_dito_t = f.t
        if ahead_m / speed <= RIVAL_EXIT_NEAR_S:
            return self.msg(ctx, f"saida.{c.index}", "rival_saiu_box_frente", Priority.NORMAL, level=3, ttl=10,
                            piloto=nome, gap=N.segundos(ahead_m / speed))
        if behind_m / speed <= RIVAL_EXIT_NEAR_S:
            return self.msg(ctx, f"saida.{c.index}", "rival_saiu_box_tras", Priority.NORMAL, level=3, ttl=10,
                            piloto=nome, gap=N.segundos(behind_m / speed))
        return None

    def _conserto_s(self, ctx: RaceContext) -> float:
        return CONSERTO_S if any((x or 0.0) >= SUSPENSAO_TORTA for x in ctx.frame.car.damage.suspension) else 0.0

    def _my_exit(self, ctx: RaceContext) -> Message | None:
        p = ctx.player
        pos = ctx.class_position()
        if pos is None or p.pit_mode is not PitMode.NONE:
            return None
        classe = L(" da classe", " in class") if ctx.multiclass() else ""
        ahead, behind = ctx.gaps()
        front, back = ctx.class_neighbor(-1), ctx.class_neighbor(+1)
        partes = []
        if front is not None and ahead is not None and GAP_MINIMO_S <= ahead < 30:
            nome, s = ctx.nome_de(front), N.segundos(ahead)
            partes.append(L(f"{nome} a {s} à frente", f"{nome} {s} ahead") if nome else
                          L(f"o carro da frente a {s}", f"the car ahead by {s}"))
        if back is not None and behind is not None and GAP_MINIMO_S <= behind < 30:
            nome, s = ctx.nome_de(back), N.segundos(behind)
            partes.append(L(f"{nome} a {s} atrás", f"{nome} {s} behind") if nome else
                          L(f"o de trás a {s}", f"the car behind by {s}"))
        perto = (" " + ", ".join(partes) + ".") if partes else ""
        virtual = self.virtual_position(ctx)
        if virtual is not None and virtual < pos:
            perto += L(f" Mas virtualmente somos pê {N.extenso(virtual)}: os da frente ainda vão parar.",
                       f" But virtually we're P {N.extenso(virtual)}: the cars ahead still have to stop.")
        return self.msg(ctx, "voltou", "voltamos_do_box", Priority.NORMAL, level=3, ttl=20,
                        pos=N.extenso(pos), classe=classe, perto=perto)

    def stops_left(self, ctx: RaceContext, car) -> int:
        rules = ctx.session_rules
        if car.is_player:
            if not self.needs_stop(ctx):
                return 0
            if ctx.stops_done and self._fecha_economizando(ctx):
                return 0
            if self._uma_a_menos():
                return self.economia.paradas
            w = self.stop_window(ctx)
            return max(w[3], 1) if w is not None else 1
        if ctx.joined_late:
            return 0
        obrigatoria = 1 if rules.mandatory_pit and car.index not in ctx.cars_stopped else 0
        chuva = int(self.weather is not None and (ctx.laps_remaining() or 0.0) > 2 and self.weather.falta_por_chuva(ctx, car))
        return max(obrigatoria, chuva, self._paradas_do_tanque(ctx, car) if self.todos_param(ctx) else 0)

    def _paradas_do_tanque(self, ctx: RaceContext, car) -> int:
        f, use = ctx.frame, self._gasto_dos_outros(ctx)
        cap, falta = f.car.fuel_capacity_l, ctx.laps_remaining()
        if not use or not cap or falta is None:
            return 0
        total = ctx.laps_completed + ctx.lap_fraction() + falta
        certo = self._nem_com_o_tanque_cheio(ctx, car)
        tanque = self.tanque_rival.get(car.index)
        if tanque is not None and self._sabe_a_taxa(ctx):
            volta, litros = tanque
            resta = (total - volta) * use - litros
            return max(math.ceil(resta / cap) if resta > RIVAL_CHEGA_VOLTAS * use else 0, certo)
        voltas = ctx.rival_stops.get(car.index)
        if voltas:
            falta_l = (total - voltas[-1]) * use - cap
            return max(math.ceil(falta_l / cap) if falta_l > 0 else int(falta_l > -RIVAL_FOLGA_VOLTAS * use), certo)
        folga = RIVAL_FOLGA_VOLTAS * use
        precisa = math.ceil((total * use + folga - cap) / max(cap - folga, 1.0)) if total * use > cap else 0
        fez = self.paradas_feitas(ctx, car)
        return max(precisa - fez, certo, 0)

    def _gasto_dos_outros(self, ctx: RaceContext) -> float | None:
        use = self.fuel.per_lap(ctx, media=True) if self.fuel else None
        if use:
            use = max(use, self.fuel.consumo_no_alto(ctx) or 0.0)
        if use and self.economia is not None and self.economia.ativa:
            use = max(use, self.economia.normal)
        return use

    def paradas_feitas(self, ctx: RaceContext, car) -> int:
        return max(len(ctx.rival_stops.get(car.index, ())), 1 if car.index in ctx.cars_stopped else 0)

    def _nem_com_o_tanque_cheio(self, ctx: RaceContext, car) -> int:
        use, cap, falta = self._gasto_dos_outros(ctx), ctx.frame.car.fuel_capacity_l, ctx.laps_remaining()
        voltas = ctx.rival_stops.get(car.index)
        if not use or not cap or falta is None or not voltas or ctx.session_rules.refuel_allowed is False:
            return 0
        resta = (ctx.laps_completed + ctx.lap_fraction() + falta - voltas[-1]) * use - cap
        return math.ceil(resta / cap) if resta > RIVAL_CERTEZA_VOLTAS * use else 0

    def sabe_quem_para(self, ctx: RaceContext) -> bool:
        return (not ctx.joined_late and self._gasto_dos_outros(ctx) is not None and ctx.laps_remaining() is not None
                and not ctx.sem_consumo())

    def paradas_do_rival(self, ctx: RaceContext, car, curto: bool = False) -> str:
        fez, voltas = self.paradas_feitas(ctx, car), ctx.rival_stops.get(car.index, [])
        sabe = self.sabe_quem_para(ctx)
        falta = self.stops_left(ctx, car) if sabe else 0
        if not fez:
            if ctx.joined_late:
                return L("não parou desde que eu liguei", "hasn't stopped since I came on")
            if ctx.session_rules.mandatory_pit and falta <= 1:
                return L("ainda não parou, e falta a parada obrigatória", "hasn't stopped yet and still owes the mandatory stop")
            if falta:
                return L(f"ainda não parou, e deve parar {N.quantidade(falta, 'vez', 'vezes', True)}",
                         f"hasn't stopped yet, and should stop {_vezes_en(falta)}")
            return L("ainda não parou", "hasn't stopped yet")
        n = N.extenso(voltas[-1], True) if voltas else ""
        if fez == 1:
            texto = L("parou uma vez" + (f", na volta {n}" if n else ""),
                      "has stopped once" + (f", on lap {N.extenso(voltas[-1])}" if voltas else ""))
        else:
            texto = L(f"já parou {N.extenso(fez, True)} vezes" + (f", a última na volta {n}" if n else ""),
                      f"has stopped {_vezes_en(fez)}" + (f", the last one on lap {N.extenso(voltas[-1])}" if voltas else ""))
        if not sabe:
            return texto
        if falta and self._nem_com_o_tanque_cheio(ctx, car):
            mais = L("de novo" if falta == 1 else f"mais {N.extenso(falta, True)} vezes",
                     "again" if falta == 1 else f"{_vezes_en(falta)} more")
            return texto + (L(f", e vai ter que parar {mais}", f", and will have to stop {mais}") if curto else
                            L(f". Nem com o tanque cheio chega ao fim: vai ter que parar {mais}",
                              f". Even a full tank won't get him to the end: he'll have to stop {mais}"))
        if falta:
            return texto + L(", e deve precisar parar de novo", ", and should need another stop")
        return texto + (L(", e deve ir até o fim", ", and should go to the end") if fez == 1 else
                        L(", e não deve parar mais", ", and shouldn't stop again"))

    def _sabe_a_taxa(self, ctx: RaceContext) -> bool:
        return bool(ctx.player and ctx.refuel_rates_by_class.get(ctx.player.car_class))

    def _abasteceu(self, ctx: RaceContext, c, parado_s: float) -> None:
        f, use = ctx.frame, (self.fuel.per_lap(ctx, media=True) if self.fuel else None)
        cap, p = f.car.fuel_capacity_l, ctx.player
        if (f.session.kind is not SessionKind.RACE or not use or not cap or p is None or c.is_player
                or c.race_class != p.race_class or not self._sabe_a_taxa(ctx) or parado_s < 1.0):
            return
        volta, antes = self.tanque_rival.get(c.index, (0.0, cap))
        agora = c.laps_completed + (c.lap_distance or 0.0) / (f.session.track_length or 1e9)
        sobrou = max(antes - (agora - volta) * use, 0.0)
        self.tanque_rival[c.index] = (agora, min(sobrou + parado_s * ctx.refuel_rate(2.5), cap))

    def parada_nesta_volta(self, ctx: RaceContext) -> bool:
        f, p = ctx.frame, ctx.player
        if (f is None or p is None or self.fuel is None or f.session.kind is not SessionKind.RACE or ctx.over
                or p.pit_mode is not PitMode.NONE or f.flags.full_course_yellow):
            return False
        if f.car.pit_requested:
            return True
        agora, last = self.fuel.next_entry_lap(ctx), self._latest_box_lap(ctx)
        return agora is not None and last is not None and last <= agora and self.needs_stop(ctx) == "combustivel"

    def todos_param(self, ctx: RaceContext) -> bool:
        f, use, falta = ctx.frame, self._gasto_dos_outros(ctx), ctx.laps_remaining()
        if (f is None or f.session.kind is not SessionKind.RACE or ctx.joined_late or not use or falta is None
                or not f.car.fuel_capacity_l or ctx.session_rules.refuel_allowed is False):
            return False
        total = ctx.laps_completed + ctx.lap_fraction() + falta
        return f.car.fuel_capacity_l < use * RIVAL_GASTA * total

    def _sc_bad_luck(self, ctx: RaceContext, sc_loss: float) -> str | None:
        p, f = ctx.player, ctx.frame
        lap = ctx.my_pace() or ctx.fastest_lap_time()
        if self.my_exit_t is None or not lap or f.t - self.my_exit_t > SC_BAD_LUCK_LAPS * lap:
            return None
        if self.needs_stop(ctx):
            return None
        pend = [c for c in field.class_cars(f, p.car_class)
                if not c.is_player and field.running(c) and self.stops_left(ctx, c)]
        if not pend:
            return None
        return L(f"que azar: a gente acabou de parar e entrou o safety car. Quem ainda tem a parada vai perder só"
                 f" uns {N.extenso(round(sc_loss))} segundos. Não precisa parar de novo; agora é colar no pelotão e"
                 f" atacar na relargada.",
                 f"bad luck: we've just stopped and the safety car came out. Whoever still has to stop will only lose"
                 f" about {N.extenso(round(sc_loss))} seconds. No need to stop again; now stick with the pack and"
                 f" attack on the restart.")

    def rival_loss(self, ctx: RaceContext) -> float:
        lane = ctx.pit_lane_loss()
        loss = (lane if lane is not None else DEFAULT_LANE_LOSS_S) + self._parado_do_rival(ctx)
        f = ctx.frame
        if f is not None and f.flags.full_course_yellow:
            return self.sc_loss(ctx, loss)
        return loss

    def _parado_do_rival(self, ctx: RaceContext) -> float:
        if len(self.parados) >= 2:
            return statistics.median(self.parados)
        previsto = self.stop_seconds(ctx)
        if not self.litros_postos or self.pit_assist is None:
            return previsto
        return max(previsto, self._parado(ctx, self.litros_postos, self.pit_assist.tyre_change_s(ctx)))

    def _fecha_economizando(self, ctx: RaceContext) -> bool:
        if self.fuel is None or self.needs_stop(ctx) != "combustivel":
            return False
        use = self.fuel.per_lap(ctx)
        falta, restam = (self.fuel.real_short(ctx, use) if use else None), ctx.laps_remaining()
        return (falta is not None and use is not None and restam is not None
                and 100 * falta / max(restam - 0.5, 1.0) / use <= self.fuel.rule.economia_maxima_pct)

    def _virtual_scan(self, ctx: RaceContext):
        f, p = ctx.frame, ctx.player
        mine, lap = ctx.progress(p), ctx.my_pace() or ctx.fastest_lap_time()
        if mine is None or not lap or not (ctx.session_rules.mandatory_pit or self.todos_param(ctx)):
            return None
        my_loss, rloss = self.stop_loss(ctx)[0], self.rival_loss(ctx)
        my_stops = self.stops_left(ctx, p)
        ahead, pend, pending = 0, [], 0
        for c in field.class_cars(f, p.car_class):
            if c.is_player or not field.running(c) or ctx.progress(c) is None:
                continue
            n = self.stops_left(ctx, c)
            pending += n
            raw = (ctx.progress(c) - mine) * lap
            gap = raw - n * rloss + my_stops * my_loss
            if (box := self.visits.get(c.index)) is not None:
                gap -= max(rloss - (f.t - box.enter_t), 0.0)
            ahead += gap > 0
            if n and raw > 0:
                pend.append((c, gap))
        return ahead, pend, pending, my_stops, rloss

    def virtual_detail(self, ctx: RaceContext):
        scan = self._virtual_scan(ctx)
        if scan is None:
            return None
        ahead, pend, _pending, _mine, rloss = scan
        return ahead + 1, pend, rloss

    def como_termina(self, ctx: RaceContext) -> dict[str, float]:
        if self.virtual_position(ctx) is None:
            return {}
        f, eu = ctx.frame, ctx.player
        minha, deles = self.stop_loss(ctx)[0] * self.stops_left(ctx, eu), self.rival_loss(ctx)
        lap, meu = ctx.my_pace() or ctx.fastest_lap_time(), ctx.progress(eu)
        return {c.name: 0.0 if c.is_player else (onde - meu) * lap - self.stops_left(ctx, c) * deles + minha
                for c in field.class_cars(f, eu.car_class)
                if c.name and (c.is_player or field.running(c)) and (onde := ctx.progress(c)) is not None}

    def virtual_text(self, ctx: RaceContext) -> str:
        pos = ctx.class_position()
        classe = L(" na classe", " in class") if ctx.multiclass() else ""
        det = self.virtual_detail(ctx)
        if det is None or pos is None:
            return L(f"Pê {N.extenso(pos or 0)}{classe}. Ainda sem dado para a posição virtual.",
                     f"P {N.extenso(pos or 0)}{classe}. No data yet for the virtual position.")
        v, pend, rloss = det
        if self.stops_left(ctx, ctx.player):
            return L(f"Na pista somos pê {N.extenso(pos)}{classe}; virtualmente, pê {N.extenso(v)}, contando as"
                     f" paradas que ainda faltam, as nossas e as dos outros.",
                     f"On track we're P {N.extenso(pos)}{classe}; virtually, P {N.extenso(v)}, counting the"
                     f" stops still to come, ours and everyone else's.")
        if not pend and v < pos:
            return L(f"Na pista, pê {N.extenso(pos)}{classe}. Contando quem está no box agora, pê {N.extenso(v)}.",
                     f"On track, P {N.extenso(pos)}{classe}. Counting who's in the pits right now, P {N.extenso(v)}.")
        if not pend and pos == 1:
            return L(f"Pê um{classe}, e contando as paradas também.", f"P one{classe}, and counting the stops too.")
        if not pend:
            return L(f"Pê {N.extenso(pos)}{classe}, e é isso mesmo: todo mundo da frente já fez a parada.",
                     f"P {N.extenso(pos)}{classe}, and that's the real one: everyone ahead has already stopped.")
        sc = ctx.frame.flags.full_course_yellow
        quem = (L(f"{N.extenso(len(pend))} da frente ainda têm", f"{N.extenso(len(pend))} cars ahead still have")
                if len(pend) > 1 else L("o da frente ainda tem", "the car ahead still has"))
        quem = quem[0].upper() + quem[1:]
        n = N.extenso(round(rloss))
        custo = L(f"perde{'m' if len(pend) > 1 else ''} {'só ' if sc else ''}uns {n} segundos",
                  f"it costs {'them' if len(pend) > 1 else 'him'} {'only ' if sc else ''}about {n} seconds")
        if sc:
            custo = L("com o safety car, ", "with the safety car, ") + custo
        ja = [c.index in ctx.cars_stopped for c, _ in pend]
        qual = (L(" a parada obrigatória", " the mandatory stop to make") if ctx.session_rules.mandatory_pit and not any(ja)
                else L(" que parar por causa da chuva", " to stop because of the rain")
                if self.weather is not None and any(self.weather.falta_por_chuva(ctx, c) for c, _ in pend)
                else L(" que parar por combustível", " to stop for fuel") if all(ja) else L(" que parar", " to stop"))
        partes = [L(f"Na pista, pê {N.extenso(pos)}{classe}. {quem}{qual}: {custo}.",
                    f"On track, P {N.extenso(pos)}{classe}. {quem}{qual}: {custo}.")]
        if v < pos:
            partes.append(L(f"Depois disso, você fica em pê {N.extenso(v)}{classe}.",
                            f"After that, you'll be P {N.extenso(v)}{classe}."))
        else:
            partes.append(L(f"Mesmo assim, seguimos pê {N.extenso(v)}{classe}.", f"Even so, we stay P {N.extenso(v)}{classe}."))
        partes.append(self._quem_volta_na_frente(ctx, pend))
        return " ".join(partes)

    def _quem_volta_na_frente(self, ctx: RaceContext, pend: list) -> str:
        ficam = sorted((g, c.position or 0, c) for c, g in pend if g > 0)
        atras = sorted((-g, c.position or 0, c) for c, g in pend if g <= 0)
        todos = L("Os dois", "Both") if len(pend) == 2 else L("Todos", "They all")
        if not ficam:
            g, _, c = atras[0]
            if len(atras) == 1:
                return L(f"{_maiuscula(self._nome(ctx, c))} volta atrás de você, por {_uns(g)}.",
                         f"{_maiuscula(self._nome(ctx, c))} rejoins behind you, by {_uns(g)}.")
            return L(f"{todos} voltam atrás de você, o mais perto a {_uns(g)}.",
                     f"{todos} rejoin behind you, the closest one by {_uns(g)}.")
        g, _, c = ficam[0]
        if len(ficam) == 1:
            nome = self._nome(ctx, c)
            return (L(f"Desses, só {nome} volta na sua frente, por {_uns(g)}.",
                      f"Of those, only {nome} rejoins ahead of you, by {_uns(g)}.") if atras else
                    L(f"{_maiuscula(nome)} volta na sua frente, por {_uns(g)}.",
                      f"{_maiuscula(nome)} rejoins ahead of you, by {_uns(g)}."))
        quantos = N.extenso(len(ficam))
        return (L(f"Desses, {quantos} voltam na sua frente, o mais perto a {_uns(g)}.",
                  f"Of those, {quantos} rejoin ahead of you, the closest one by {_uns(g)}.") if atras else
                L(f"{todos} voltam na sua frente, o mais perto a {_uns(g)}.",
                  f"{todos} rejoin ahead of you, the closest one by {_uns(g)}."))

    @staticmethod
    def _nome(ctx: RaceContext, c) -> str:
        nome = ctx.nome_de(c)
        return nome or L(f"o pê {N.extenso(c.position or 0)}", f"P {N.extenso(c.position or 0)}")

    def virtual_position(self, ctx: RaceContext) -> int | None:
        scan = self._virtual_scan(ctx)
        if scan is None:
            return None
        ahead, _pend, pending, my_stops, _rloss = scan
        if not pending and not my_stops:
            return None
        return ahead + 1

    def stop_window(self, ctx: RaceContext):
        f = ctx.frame
        use = self.fuel.per_lap(ctx) if self.fuel else None
        left = ctx.laps_remaining()
        cap, fuel = f.car.fuel_capacity_l, f.car.fuel_l
        to_entry = ctx.laps_to_next_pit_entry()
        first_lap = self.fuel.next_entry_lap(ctx) if self.fuel else None
        latest = self._latest_box_lap(ctx)
        if not use or left is None or not cap or fuel is None or to_entry is None or first_lap is None:
            return None
        reserve = self.fuel.reserve_laps(ctx)
        refill = cap - use * DRY_TANK_LAPS
        total = use * (left + reserve)
        stops = max(1, math.ceil(max(total - fuel, 0.0) / refill)) if total > fuel else 1
        after = stops - 1
        for k in range(0, int(left) + 1):
            gone = to_entry + k
            at_stop = fuel - use * gone
            if at_stop < use * 0.3:
                return None
            need = use * max(left - gone + reserve, 0.0)
            if need <= cap + after * refill:
                add = cap - at_stop if after else max(need - at_stop, 0.0)
                return first_lap + k, max(add, 0.0), latest, stops
        return None

    def _undercut_text(self, ctx: RaceContext) -> str | None:
        w = self.stop_window(ctx)
        if w is None:
            return None
        earliest, add, latest, stops = w
        now = self.fuel.next_entry_lap(ctx)
        mais = (L(f" São {N.extenso(stops, True)} paradas até o fim, e só na última não precisa encher o tanque.",
                  f" It's {N.extenso(stops)} stops to the end, and only the last one doesn't need a full tank.")
                if stops > 1 else "")
        if latest is not None and latest <= (now or 0):
            return L(f"a parada já é nesta volta, o combustível não dá mais uma.{mais}",
                     f"the stop is this lap anyway, the fuel won't do another one.{mais}")
        if latest is not None and earliest >= latest:
            return L(f"não dá para adiantar: para chegar ao fim com o que cabe no tanque, tem que secar o tanque e"
                     f" parar {N.na_volta(latest, ctx.laps_completed + 1)}.{mais}",
                     f"we can't stop earlier: to reach the end with what fits in the tank, you have to run it dry and"
                     f" stop {N.na_volta(latest, ctx.laps_completed + 1)}.{mais}").strip()
        if latest is not None and latest - earliest <= 1:
            return L(f"quase não dá para adiantar: no máximo uma volta antes, na volta {N.extenso(earliest)}; o"
                     f" melhor é secar o tanque e parar na {N.extenso(latest)}.{mais}",
                     f"we can barely stop earlier: one lap at most, on lap {N.extenso(earliest)}; best is to run the"
                     f" tank dry and stop on lap {N.extenso(latest)}.{mais}").strip()
        quando = (L("já dá para parar nesta volta", "we can already stop this lap") if earliest <= now else
                  L(f"o mais cedo que dá é parar {N.no_fim_da_volta(earliest, ctx.laps_completed + 1)}",
                    f"the earliest we can stop is {N.no_fim_da_volta(earliest, ctx.laps_completed + 1)}"))
        if stops > 1:
            return L(f"{quando}, enchendo o tanque. Mesmo assim ainda são {N.extenso(stops, True)} paradas até o fim.",
                     f"{quando}, filling the tank. It's still {N.extenso(stops)} stops to the end.")
        texto = L(f"{quando}, colocando {uns_litros(round(add))}: chega até o fim sem uma"
                  " parada a mais", f"{quando}, putting in {uns_litros(round(add))}: that"
                  " gets us to the end without an extra stop")
        if earliest > now:
            texto += L("; antes disso o tanque não comporta o que falta", "; before that the tank can't hold what's needed")
        return texto + "." + mais

    def _acompanha_preso(self, ctx: RaceContext) -> None:
        onde, front, ahead = ctx.progress(ctx.player), ctx.class_neighbor(-1), ctx.gaps()[0]
        if onde is None or front is None or ctx.player.pit_mode is not PitMode.NONE:
            self.preso = self.perto = None
            return

        def segue(antes, limite):
            if antes is not None and (antes[0] != front.index or onde - antes[2] > STUCK_TOLERANCE_LAPS):
                antes = None
            return (front.index, antes[1] if antes else onde, onde) if ahead is not None and ahead < limite else antes

        self.preso = segue(self.preso, UNDERCUT_STUCK_GAP_S)
        self.perto = segue(self.perto, UNDERCUT_NEAR_GAP_S)

    def preso_na_classe(self) -> bool:
        return self.preso is not None and self.preso[2] - self.preso[1] >= STUCK_LAPS

    @staticmethod
    def lentos_a_frente(ctx: RaceContext) -> list[tuple[float, float, object]]:
        f, p = ctx.frame, ctx.player
        mine, lap = ctx.progress(p), ctx.my_pace() or ctx.fastest_lap_time()
        if not ctx.multiclass() or mine is None or not lap:
            return []
        out = []
        for c in field.competitors(f):
            if c.race_class == p.race_class or c.pit_mode is not PitMode.NONE or not field.running(c):
                continue
            dele, pos = ctx.car_pace(c) or c.best_lap, ctx.progress(c)
            if dele and pos is not None and dele >= lap * SLOWER_CLASS:
                out.append(((pos - mine) % 1.0 * lap, dele - lap, c))
        return sorted(out, key=lambda x: x[0])

    def _classe_lenta_a_frente(self, ctx: RaceContext) -> bool:
        return sum(1 for a, _d, _c in self.lentos_a_frente(ctx) if a <= SLOW_TRAFFIC_S) >= SLOW_TRAFFIC_CARS

    def _antes_do_transito(self, ctx: RaceContext, e) -> Message | None:
        f, p = ctx.frame, ctx.player
        if (self.transito_dito or e.pit or ctx.laps_completed < 2 or p.pit_mode is not PitMode.NONE or ctx.joined_late
                or f.session.phase is not SessionPhase.GREEN or f.flags.full_course_yellow or f.car.pit_requested
                or self.damage_stop_said or self._uma_a_menos() or not self.needs_stop(ctx)
                or self.clima_manda(ctx) or ctx.laps_to_next_pit_entry() is None):
            return None
        lentos = self.lentos_a_frente(ctx)
        chegam = [x for x in lentos if x[0] / x[1] <= COMBOIO_VOLTAS]
        if len(chegam) < COMBOIO_CARROS:
            return None
        agora, last, w = self.fuel.next_entry_lap(ctx) if self.fuel else None, self._latest_box_lap(ctx), self.stop_window(ctx)
        if agora is None or last is None or last - agora < 2 or w is None or w[0] > agora:
            return None
        use = self.fuel.per_lap(ctx)
        if not use or w[3] > (total := self.fuel.paradas_ate_o_fim(ctx, use)):
            return None
        loss = self.stop_loss(ctx)[0]
        if self.exit_traffic(ctx, loss):
            return None
        lap, fora = ctx.my_pace() or ctx.fastest_lap_time(), loss + SAIDA_EXTRA_S
        livres = min(((a + fora) % lap / d for a, d, _c in lentos), default=0.0)
        saida = self.exit_text(ctx, loss, curto=True, so_perto=True)
        presos = len([x for x in self.transito_na_saida(ctx, loss) if x[0] <= TRANSITO_SAIDA_S])
        if livres < PISTA_LIVRE_VOLTAS or not saida or presos > PRESOS_MAX:
            return None
        self.transito_dito, self.undercut_lap = True, e.number
        cls = max({x[2].race_class for x in chegam}, key=lambda k: sum(1 for x in chegam if x[2].race_class == k))
        nome = self.multiclass.label(cls, f) if self.multiclass is not None else field.class_label(cls)
        n = sum(1 for x in chegam if x[2].race_class == cls)
        k = math.floor(livres)
        curto = L(f"Possibilidade: parar nesta volta, antes do trânsito dos {nome}. A escolha é sua.",
                  f"An option: stop this lap, before the {nome} traffic. It's up to you.")
        mais = ("" if not presos else L(", com um da sua classe mais lento logo à frente", ", with a slower car of your class"
                " just ahead") if presos == 1 else L(f", com {N.extenso(presos)} da sua classe mais lentos logo à frente",
                                                    f", with {N.extenso(presos)} slower cars of your class just ahead"))
        quando = (L("na próxima volta", "next lap") if min(x[0] / x[1] for x in chegam) <= 1.4
                  else L("em umas duas voltas", "in about two laps"))
        fecha = (L("Não cria parada a mais, e o combustível dá até o fim.", "It doesn't add a stop, and the fuel makes the end.")
                 if total <= 1 else L("Não cria parada a mais: a próxima continua normal, e o combustível dá até o fim.",
                                      "It doesn't add a stop: the next one stays as planned, and the fuel makes the end."))
        texto = L(f"Vamos alcançar {N.extenso(n)} {nome} {quando}. Parando nesta volta, antes desse trânsito, seriam umas"
                  f" {N.extenso(k, True)} voltas sem {nome} pela frente. Em troca, {saida}{mais}. {fecha} A escolha é sua.",
                  f"We'll catch {N.extenso(n)} {nome} cars {quando}. Stopping this lap, before that traffic, would give about"
                  f" {N.extenso(k)} laps clear of {nome} cars. In exchange, {saida}{mais}. {fecha} It's up to you.")
        m = self.msg(ctx, "antes_do_transito", "sc_estrategia", Priority.ALTA, level=3, ttl=45, texto=texto)
        if m is not None:
            m.short_text = curto
            m.still_valid = lambda: ctx.player is not None and ctx.player.pit_mode is PitMode.NONE
        return m

    def _undercut(self, ctx: RaceContext, e) -> Message | None:
        f, p = ctx.frame, ctx.player
        left = ctx.laps_remaining()
        if (e.number - self.undercut_lap < UNDERCUT_REPEAT_LAPS or ctx.laps_completed < 3 or left is None
                or left < UNDERCUT_MIN_LEFT or p.pit_mode is not PitMode.NONE or f.flags.full_course_yellow):
            return None
        if not self.needs_stop(ctx) or self.clima_manda(ctx):
            return None
        use = self.fuel.per_lap(ctx) if self.fuel else None
        if use and self.needs_stop(ctx) == "combustivel" and self.fuel.reaches_line(ctx, use):
            return None
        pendentes = sum(1 for c in field.class_cars(f, p.car_class)
                        if not c.is_player and ctx.class_position(c) and ctx.class_position(c) < (ctx.class_position() or 0)
                        and self.stops_left(ctx, c))
        if not pendentes:
            return None
        if self._uma_a_menos() or any(lap.eco for lap in ctx.laps[-2:]):
            return None
        recent = [lap.time for lap in ctx.laps if lap.time and not lap.pit and lap.green and lap.valid][-2:]
        desde = ctx.damaged_since_lap
        best = min((lap.time for lap in ctx.laps if lap.time and not lap.pit and lap.valid and not lap.first
                    and (desde is None or lap.number >= desde)), default=None)
        if len(recent) < 2 or not best:
            return None
        perda = min(recent) - best
        if perda < UNDERCUT_LOSS_PCT * best:
            return self._undercut_possivel(ctx, e)
        na_classe = self.preso_na_classe()
        if not na_classe and not self._classe_lenta_a_frente(ctx):
            return None
        w = self.stop_window(ctx)
        if w is None or (w[2] is not None and w[0] >= w[2]):
            return None
        self.undercut_lap = e.number
        front = ctx.class_neighbor(-1)
        if front is not None and na_classe:
            nome = ctx.nome_de(front)
            preso = L(f" preso atrás {'de ' + nome if nome else 'do carro da frente'}",
                      f" stuck behind {nome or 'the car ahead'}")
        else:
            preso = L(" no trânsito", " in traffic")
        loss = self.stop_loss(ctx)[0]
        saida = self.exit_text(ctx, loss)
        transito = self.exit_traffic(ctx, loss)
        texto = (L(f"Opção de undercut: você está perdendo uns {N.segundos(perda)} por volta{preso}. ",
                   f"Undercut option: you're losing about {N.segundos(perda)} a lap{preso}. ")
                 + self._undercut_text(ctx)
                 + (L(f" Na saída, {saida}.", f" On exit, {saida}.") if saida else "")
                 + (f" {transito}" if transito else "")
                 + L(f" Dos que estão na sua frente, {N.extenso(pendentes)} ainda vão parar: com pista livre e o seu"
                     " ritmo, dá para sair na frente deles.", f" Of the cars ahead of you, {N.extenso(pendentes)}"
                     " still have to stop: with clear track and your pace, you can come out ahead of them.")
                 + self._chuva_texto(ctx)
                 + L(" Se quiser, chama o box.", " If you want, call the box."))
        return self.msg(ctx, "undercut", "sc_estrategia", Priority.ALTA, level=2, ttl=40, texto=texto)

    def _undercut_possivel(self, ctx: RaceContext, e) -> Message | None:
        front, ahead = ctx.class_neighbor(-1), ctx.gaps()[0]
        if self._uma_a_menos() or front is not None and self._fora_da_briga(ctx, front):
            return None
        if (self.perto is None or self.perto[2] - self.perto[1] < STUCK_LAPS or front is None or ahead is None
                or front.index != self.perto[0] or not self.stops_left(ctx, front) or front.pit_mode is not PitMode.NONE):
            return None
        meu, dele = ctx.my_pace(), ctx.car_pace(front)
        if not meu or not dele or meu > dele * UNDERCUT_NEAR_PACE:
            return None
        cap, wear = ctx.frame.car.fuel_capacity_l, ctx.tyre_wear_max()
        if cap and (ctx.frame.car.fuel_l or 0.0) > UNDERCUT_TANQUE * cap and (wear or 0.0) < UNDERCUT_DESGASTE:
            return None
        w = self.stop_window(ctx)
        if w is None or (w[2] is not None and w[0] >= w[2]):
            return None
        self.undercut_lap = e.number
        nome = ctx.nome_de(front)
        nome = L(f"em {nome}", nome) if nome else L("no da frente", "the car ahead")
        agora = self.fuel.next_entry_lap(ctx)
        quando = (L("já dá para parar nesta volta", "we can already stop this lap") if w[0] <= agora else
                  L(f"dá para parar a partir da volta {N.extenso(w[0])}", f"we can stop from lap {N.extenso(w[0])}"))
        loss = self.stop_loss(ctx)[0]
        saida, transito = self.exit_text(ctx, loss), self.exit_traffic(ctx, loss)
        curto = L(f"Possibilidade de undercut {nome}: ele está a {N.segundos(ahead)} e ainda vai parar.",
                  f"Possible undercut on {nome}: he's {N.segundos(ahead)} ahead and still has to stop.")
        texto = (curto + " " + quando[0].upper() + quando[1:] + "."
                 + (L(f" Na saída, {saida}.", f" On exit, {saida}.") if saida else "") + (f" {transito}" if transito else "")
                 + L(" A escolha é sua.", " It's up to you."))
        m = self.msg(ctx, "undercut", "sc_estrategia", Priority.ALTA, level=3, ttl=45, texto=texto)
        if m is not None:
            m.short_text = curto + L(" A escolha é sua.", " It's up to you.")
            idx = front.index
            m.still_valid = lambda: ((c := ctx.class_neighbor(-1)) is not None and c.index == idx
                                     and c.pit_mode is PitMode.NONE and ctx.player.pit_mode is PitMode.NONE)
        return m

    def _latest_box_lap(self, ctx: RaceContext) -> int | None:
        use = self.fuel.per_lap(ctx) if self.fuel else None
        last, left = (self.fuel.box_lap(ctx, use) if use else None), ctx.laps_remaining()
        if last is None or left is None:
            return last
        return min(last, max(math.ceil(ctx.laps_completed + ctx.lap_fraction() + left - 0.05) - 1, 1))

    def _uma_a_menos(self) -> bool:
        return self.economia is not None and self.economia.plano_de_uma_a_menos

    def _fora_da_briga(self, ctx: RaceContext, c) -> bool:
        if self.economia is not None and self.economia.ativa and self.economia.paradas == 0:
            return True
        return ctx.stops_done > sum(1 for v in ctx.rival_stops.get(c.index, ()) if ctx.laps_completed + 1 - v > 1.5)

    def opcoes_rival_parou(self, ctx: RaceContext, c) -> str:
        f, p = ctx.frame, ctx.player
        if (c.race_class != p.race_class or c.index in self.overcut_said or p.pit_mode is not PitMode.NONE
                or f.flags.full_course_yellow or not self.needs_stop(ctx) or c.lap_distance is None or ctx.over
                or self.clima_manda(ctx) or self._fora_da_briga(ctx, c)):
            return ""
        length, speed = f.session.track_length, max(f.car.speed, 20.0)
        ahead = (c.lap_distance - p.lap_distance) % length / speed
        behind = (p.lap_distance - c.lap_distance) % length / speed
        if min(ahead, behind) > OVERCUT_NEAR_S:
            return ""
        last, entra, to_entry = self._latest_box_lap(ctx), self.fuel.next_entry_lap(ctx), ctx.laps_to_next_pit_entry()
        if last is None or entra is None or to_entry is None:
            return ""
        if to_entry * (ctx.my_pace() or ctx.fastest_lap_time() or 90.0) < DECIDIR_S:
            entra += 1
        w, wear = self.stop_window(ctx), ctx.tyre_wear_max()
        if last <= entra:
            return ""
        parar = w is not None and w[0] <= entra <= last
        if self._uma_a_menos():
            self.overcut_said.add(c.index)
            return L(f"A gente segue no plano, {self.economia._quantas(self.economia.paradas)}.",
                     f"We stick to the plan, {self.economia._quantas(self.economia.paradas)}.")
        ficar = last - entra >= 1 and (wear is None or wear <= OVERCUT_MAX_WEAR)
        if not parar and not ficar:
            return ""
        self.overcut_said.add(c.index)
        self.dizer_saida = parar
        ate = N.extenso(last, True)
        a = L("parar na próxima passagem pelo box, para tentar evitar o undercut",
              "stop next time past the pits, to try to cover the undercut")
        b = L(f"ficar na pista e parar mais tarde, até a volta {ate}, com pneu mais novo para atacar no final",
              f"stay out and stop later, by lap {N.extenso(last)}, with newer tyres to attack at the end")
        if parar and ficar:
            return L(f"Duas possibilidades: {a}, ou {b}. A escolha é sua.", f"Two options: {a}, or {b}. It's up to you.")
        return L(f"Uma possibilidade é {a if parar else b}. A escolha é sua.",
                 f"One option is to {a if parar else b}. It's up to you.")

    def _contagem_da_parada(self, ctx: RaceContext, e) -> Message | None:
        f, p = ctx.frame, ctx.player
        if (e.pit or p.pit_mode is not PitMode.NONE or f.flags.full_course_yellow or f.car.pit_requested or ctx.joined_late
                or f.session.phase is not SessionPhase.GREEN or self.fuel is None or not self.needs_stop(ctx)
                or self.fuel.esperando_o_sc(ctx) or self.clima_manda(ctx)):
            return None
        use, atual = self.fuel.per_lap(ctx), ctx.laps_completed + 1
        plano = self.fuel.planned_box_lap(ctx, use) if use else None
        if plano is None or f.t - self.fuel.last_box_call_t < 30.0:
            return None
        falta = plano - atual
        no_limite = plano == self.fuel.box_lap(ctx, use) and not self.fuel.reaches_line(ctx, use)
        ja_da = self.needs_stop(ctx) == "combustivel" and self.fuel.reaches_line(ctx, use)
        if not 0 <= falta <= 2 or no_limite or ja_da or (self.contagem is not None and falta >= self.contagem):
            return None
        self.contagem = falta
        if falta == 0:
            self.marcada = plano
        quando = N.na_volta(plano, atual)
        return self.so_nesta_volta(ctx, self.msg(ctx, "contagem", "sc_estrategia", Priority.ALTA, level=2, ttl=30,
                                                 texto=L(f"A gente para {quando}.", f"We stop {quando}.")))

    def _ficou_na_pista(self, ctx: RaceContext, e) -> Message | None:
        f, p = ctx.frame, ctx.player
        if (e.pit or p.pit_mode is not PitMode.NONE or f.flags.full_course_yellow or f.car.pit_requested or ctx.joined_late
                or f.session.phase is not SessionPhase.GREEN or self.fuel is None):
            return None
        marcada = self.marcada
        ultima, agora = self._latest_box_lap(ctx), self.fuel.next_entry_lap(ctx)
        if not self.needs_stop(ctx) or ultima is None or agora is None or marcada is None or marcada > e.number:
            return None
        use = self.fuel.per_lap(ctx)
        if use and not self.fuel.reaches_line(ctx, use) and ultima <= agora + 2:
            self.marcada = None
            return None
        if ultima <= agora:
            return None
        if self.clima_manda(ctx):
            return None
        self.marcada = None
        loss = self.stop_loss(ctx)[0]
        saida = self.exit_text(ctx, loss, curto=True, so_perto=True)
        self.saida_ruim, self.saida_lap = bool(self.transito_na_saida(ctx, loss)) or bool(self.exit_traffic(ctx, loss)), e.number
        quando = N.na_volta(ultima, ctx.laps_completed + 1)
        ate = "a" + quando.removeprefix("na") if quando.startswith("na ") else quando
        texto = L(f"Ficamos na pista. Dá para parar até {ate}.", f"We stayed out. The last chance to stop is {quando}.")
        if saida:
            texto += L(f" Se parar nesta volta, {saida}.", f" If we stop this lap, {saida}.")
        return self.so_nesta_volta(ctx, self.msg(ctx, "ficou", "sc_estrategia", Priority.ALTA, level=2, ttl=40, texto=texto))

    def _aviso_da_parada(self, ctx: RaceContext, e) -> Message | None:
        f, p = ctx.frame, ctx.player
        forcar, self.dizer_saida = self.dizer_saida, False
        if (e.pit or ctx.laps_completed < 2 or p.pit_mode is not PitMode.NONE or f.flags.full_course_yellow or ctx.joined_late
                or f.session.phase is not SessionPhase.GREEN or f.car.pit_requested or self.damage_stop_said
                or self.fuel is not None and self.fuel.esperando_o_sc(ctx)
                or self.undercut_lap == e.number or self.avisos_parada >= AVISOS_PARADA_MAX or not self.needs_stop(ctx)
                or self.clima_manda(ctx)):
            return None
        use = self.fuel.per_lap(ctx) if self.fuel else None
        agora, last = self.fuel.next_entry_lap(ctx) if self.fuel else None, self._latest_box_lap(ctx)
        w = self.stop_window(ctx)
        if (not use or agora is None or last is None or agora > last or w is None or w[0] > agora
                or self.needs_stop(ctx) == "combustivel" and self.fuel.reaches_line(ctx, use)):
            return None
        loss = self.stop_loss(ctx)[0]
        saida = self.exit_text(ctx, loss, so_perto=True)
        if not saida:
            return None
        cls = self.exit_traffic(ctx, loss)
        ruim = bool(self.transito_na_saida(ctx, loss)) or bool(cls)
        certa = not self.fuel.reaches_end(ctx, use)
        plano = last if certa else self.fuel.planned_box_lap(ctx, use)
        do_plano = (agora == plano and not self.plano_dito) or (agora == last and self.saida_lap < agora - 1)
        mudou = self.saida_ruim is not None and ruim != self.saida_ruim and e.number - self.saida_lap >= 2
        if not (forcar or do_plano or mudou):
            return None
        if do_plano:
            abre = L("Se a parada for nesta volta, ", "If we stop this lap, ")
        elif mudou and not ruim:
            abre = L("Agora a saída do box está mais livre: se parar nesta volta, ",
                     "The pit exit is clearer now: if we stop this lap, ")
        else:
            abre = L("Se parar nesta volta, ", "If we stop this lap, ")
        self.saida_ruim, self.saida_lap = ruim, e.number
        self.plano_dito = self.plano_dito or agora == plano
        self.avisos_parada += 1
        if agora == plano:
            self.marcada = agora
        decide = L(" A escolha é sua.", " It's up to you.")
        if certa and agora >= last:
            abre, decide = L("Na saída do box, ", "At the pit exit, "), ""
        texto = abre + saida + "." + (f" {cls}" if cls else "") + (self.toma_volta(ctx, loss) if decide else "") + decide
        m = self.msg(ctx, "saida_prevista", "sc_estrategia", Priority.ALTA, level=2 if certa else 3, ttl=45, texto=texto)
        if m is not None:
            m.short_text = abre + self.exit_text(ctx, loss, curto=True, so_perto=True) + "."
            if not decide:
                m.text = m.short_text
            m.still_valid = lambda: ctx.player is not None and ctx.player.pit_mode is PitMode.NONE
        return m

    def _damage_stop(self, ctx: RaceContext) -> Message | None:
        dmg = self.damage
        if dmg is None or ctx.over:
            return None
        if dmg.pending_report_t is not None:
            return None
        if ctx.frame.session.phase is not SessionPhase.GREEN:
            return None
        if ctx.player is None or ctx.player.pit_mode is not PitMode.NONE:
            return None
        if not (dmg.severe_reason(ctx) or dmg.box_reason(ctx)):
            return None
        if dmg.late_no_stop(ctx) or (dmg.segue_dito and not dmg.roda_solta(ctx)):
            return None
        left = ctx.laps_remaining()
        if left is not None and left <= 1.0:
            return None
        self.damage_stop_said, self.conserta_t = True, ctx.frame.t
        texto = self.texto_do_conserto(ctx)
        if self.economia is not None and self.economia.esquece_no_box():
            texto += L(" Esquece a economia: mapa alto e ritmo forte até o fim.",
                       " Forget the saving: high map and push to the end.")
        m = self.msg(ctx, "dano_box", "sc_estrategia", Priority.ALTA, level=1, ttl=40, texto=texto)
        if m is not None:
            m.still_valid = lambda: ctx.player is not None and ctx.player.pit_mode is PitMode.NONE
        return m

    def texto_do_conserto(self, ctx: RaceContext) -> str:
        dmg = self.damage
        w = self.stop_window(ctx)
        now = self.fuel.next_entry_lap(ctx) if self.fuel else None
        rules = ctx.session_rules
        tipo = self.pit_assist.troca_de_tipo(ctx) if self.pit_assist is not None else None
        troca = {"slick": "põe slick", "chuva": "põe pneu de chuva"}.get(tipo or "", "troca os pneus")
        change = {"slick": "fit slicks", "chuva": "fit wets"}.get(tipo or "", "change tyres")
        molhada = self.pit_assist is not None and self.pit_assist.segue_de_chuva(ctx)
        if molhada:
            troca, change = "segue de pneu de chuva", "stay on wets"
        elif tipo is None and self.espera_secar(ctx):
            troca, change = "segue de pneu de chuva", "stay on wets"
        elif self.pit_assist is not None and self.pit_assist.deixa_os_pneus(ctx):
            troca, change = "segue com esses pneus", "keep these tyres"
        simples = L(f"Box nesta volta: conserta o carro e {troca}.", f"Box this lap: repair the car and {change}.")
        if w is None or now is None:
            texto = simples
        elif w[0] <= now and w[1] < 1.5:
            obrig = (L(" Já é a obrigatória.", " It counts as the mandatory stop.")
                     if self.needs_stop(ctx) == "obrigatoria" else "")
            texto = L(f"Box nesta volta: conserta e {troca}. Combustível não precisa, já chega ao fim.{obrig}",
                      f"Box this lap: repair and {change}. No fuel needed, we make the end.{obrig}")
        elif w[0] <= now:
            add = round((self.pit_assist.litros_da_parada(ctx) if self.pit_assist is not None else 0.0) or w[1])
            obrig = (L(", e já é a obrigatória", ", and it counts as the mandatory stop")
                     if self.needs_stop(ctx) == "obrigatoria" else "")
            vem_seca = tipo is None and self.espera_secar(ctx)
            vem_chuva = tipo != "chuva" and not weather_plan.de_pneu_de_chuva(ctx) and any(
                x.clima in weather_plan.MOLHA for x in weather_plan.faltam(ctx))
            if vem_seca or vem_chuva:
                fim = (L("Com isso o combustível dá até o fim. Se a pista secar e o slick valer, a outra parada é só para o pneu",
                         "That's fuel to the end. If the track dries and slicks are worth it, the other stop is just for tyres")
                       if vem_seca else
                       L("Com isso o combustível dá até o fim. Se a pista molhar, a outra parada é só para o pneu de chuva",
                         "That's fuel to the end. If the track gets wet, the other stop is just for wets"))
            else:
                fim = L("Com isso vamos até o fim, sem parar de novo", "That gets us to the end without stopping again")
            texto = L(f"Box nesta volta: conserta, {troca} e coloca {N.litros(add)}. {fim}{obrig}.",
                      f"Box this lap: repair, {change} and put in {N.litros(add)}. {fim}{obrig}.")
        else:
            texto = L(f"Box nesta volta: conserta, {troca} e enche o tanque. ",
                      f"Box this lap: repair, {change} and fill the tank. ") + self._depois_de_encher(ctx, now)
        if not self.needs_stop(ctx) and (w is None or w[1] < 1):
            if self.pit_assist is not None and not molhada and not self.pit_assist.vale_trocar_pneus(ctx):
                texto = L("Box nesta volta só para consertar. Pneus e combustível não precisa.",
                          "Box this lap just to repair. No tyres or fuel needed.")
            else:
                texto = L(f"Box nesta volta: conserta e {troca}. Combustível não precisa.",
                          f"Box this lap to repair and {change}. No fuel needed.")
        if rules.refuel_allowed is False:
            texto = simples
        if tipo == "slick":
            texto += L(" A pista está secando. Se ainda sentir ela molhada, fica de pneu de chuva.",
                       " The track is drying. If it still feels wet, stay on wets.")
        elif molhada:
            if "outra parada" not in texto and "other stop" not in texto:
                texto += L(" A pista ainda deve estar molhada. Se já sentir aderência, o slick passa a valer.",
                           " The track should still be wet. If you already feel the grip, slicks become an option.")
            if dmg is not None and not dmg.severe_reason(ctx):
                texto += L(" Se o carro estiver guiável, dá para segurar até secar e fazer tudo numa parada só.",
                           " If the car is driveable, you can hold on until it dries and do it all in one stop.")
        return texto

    def _depois_de_encher(self, ctx: RaceContext, agora: int) -> str:
        use = self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx) if self.fuel else None
        cap, falta = ctx.frame.car.fuel_capacity_l, ctx.laps_remaining()
        if use and cap and falta is not None:
            dura = cap / use - folga(use)
            total = math.ceil(ctx.laps_completed + ctx.lap_fraction() + falta - 0.05)
            primeira, ultima = max(math.ceil(total - dura), agora + 1), agora + math.floor(dura)
            if primeira <= ultima:
                volta = N.extenso((primeira + ultima) // 2)
                return L(f"Mesmo assim vai precisar de mais uma parada, lá pela volta {volta}.",
                         f"We'll still need one more stop, around lap {volta}.")
        return L("Mesmo assim ainda vai precisar parar de novo.", "We'll still need to stop again.")

    def options_text(self, ctx: RaceContext) -> str:
        f, p = ctx.frame, ctx.player
        if f is None or p is None or f.session.kind is not SessionKind.RACE or ctx.race_start_t is None:
            return self.race_plan(ctx) or L("Ainda não tenho dados para montar as opções.",
                                            "I don't have enough data to put the options together yet.")
        if not self.needs_stop(ctx):
            if ctx.sem_consumo():
                return L("Não precisamos parar: o combustível não gasta nesta sala.",
                         "No stop needed: fuel doesn't burn in this room.")
            if self.fuel is not None and not (self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)):
                return L("Ainda estou medindo o consumo. Na próxima volta te passo as opções.",
                         "Still measuring the consumption. Next lap I'll give you the options.")
            if ctx.session_rules.mandatory_pit or p.index in ctx.cars_stopped:
                return L("Não precisamos mais parar: o combustível dá até o fim.",
                         "We don't need to stop again: the fuel makes the end.")
            return L("Não precisamos parar: o combustível dá até o fim.", "No stop needed: the fuel makes the end.")
        loss, w = self.stop_loss(ctx)[0], self.stop_window(ctx)
        last, atual = w[2] if w else self._latest_box_lap(ctx), ctx.laps_completed + 1
        partes = []
        if w is None:
            use = self.fuel.per_lap(ctx) if self.fuel else None
            n = max(self.fuel.paradas_ate_o_fim(ctx, use), 2) if use else 2
            partes.append(L(f"Com uma parada só não chega ao fim, nem enchendo o tanque: ainda são {N.extenso(n, True)}.",
                            f"One stop won't get us to the end, not even filling the tank: it's still {N.extenso(n)}."))
        else:
            under = self._undercut_text(ctx) or ""
            partes.append(L(f"Undercut: {under}", f"Undercut: {under}") + self._chuva_texto(ctx))
            if w[0] <= (self.fuel.next_entry_lap(ctx) or 0):
                saida, transito = self.exit_text(ctx, loss, curto=True), self.exit_traffic(ctx, loss)
                if saida:
                    partes.append(saida[0].upper() + saida[1:] + ".")
                if transito:
                    partes.append(transito)
        if last and (w is None or w[0] < last):
            partes.append(L(f"Overcut: dá para ficar na pista e parar {N.na_volta(last, atual)}.",
                            f"Overcut: we can stay out and stop {N.na_volta(last, atual)}."))
            if self.chuva_na_parada(ctx) == "chegando" and self.da_para_segurar(ctx):
                partes.append(L("Com a chuva chegando, eu seguraria: você para uma vez só, já com o pneu certo.",
                                "With rain on the way, I'd hold on: one stop only, straight onto the right tyres."))
        return " ".join(partes)

    def race_plan(self, ctx: RaceContext) -> str | None:
        full = self._race_plan_full(ctx)
        clima = weather_plan.estrategia_do_clima(ctx, bool(ctx.session_rules.mandatory_pit)) if full else ""
        if self._com_clima:
            clima = ""
        elif full and (passos := weather_plan.plano(ctx)) and passos[0].clima in weather_plan.MOLHA \
                and not weather_plan.trocas_de_pneu(ctx) and not any(x.clima == "aleatorio" for x in passos):
            clima = L("Larga de pneu de chuva e fica nele.", "Start on wets and stay on them.")
            if any(x.clima not in weather_plan.CHOVE for x in passos):
                clima += L(" A chuva para um pouco no meio, mas volta: não deve dar tempo de a pista secar.",
                           " The rain stops for a bit in the middle, but it comes back: the track shouldn't have time to dry.")
        elif full and any(x.clima == "aleatorio" for x in weather_plan.plano(ctx)):
            clima = L("O clima é aleatório: se a pista mudar, a parada passa a ser a da troca de pneu, e eu refaço a conta na"
                      " hora.",
                      "The weather is random: if the track changes, the stop moves to the tyre change, and I'll redo the numbers"
                      " then.")
        if full is not None and ctx.frame.session.kind is SessionKind.RACE:
            full = self._short or full
        return f"{full} {clima}" if clima else full

    def _race_plan_full(self, ctx: RaceContext) -> str | None:
        f, p = ctx.frame, ctx.player
        if f is None or p is None or self.fuel is None:
            return None
        use = self.fuel.per_lap(ctx)
        ref = ctx.reference() or {}
        best = (ref.get("best_lap") or p.best_lap or ctx.fastest_lap_time()
                or ctx.ritmo_by_track_car.get((f.session.track_id, p.car_name)))
        cap = f.car.fuel_capacity_l
        if not use or not best or not cap:
            return None
        pace = best * RACE_PACE_FACTOR
        chuva, (consumo_c, ritmo_c) = ctx.chuva_na_conta(), ctx.na_chuva()
        laps_seco, _ = self._race_length(ctx, pace)
        laps, mins = self._race_length(ctx, pace / (1 - chuva + chuva / ritmo_c))
        if not laps or not laps_seco:
            return None
        self._short, self._com_clima = None, False
        rules = ctx.session_rules
        formation = (LANCADA_FUEL_LAPS if rules.rolling_start and rules.formation_lap is False
                     else FORMATION_FUEL_LAPS if (rules.formation_lap or rules.rolling_start) else 0.0)
        reserve = self.fuel.reserve_laps(ctx)
        need_seco = use * (laps_seco + formation + reserve)
        need = use * (laps * (1 - chuva * (1 - consumo_c)) + formation + reserve)
        cabe_mais = not com_parada(rules) and bool(mins) and self._volta_a_mais(ctx, pace) and need_seco + use <= cap
        if cabe_mais:
            need, need_seco = need + use, need_seco + use
        com_chuva = (L(" Já contei a chuva da previsão: menos voltas e menos consumo.", " That already counts the forecast"
                       " rain: fewer laps and lower consumption.") if need_seco - need >= 1 else "")
        dur = L(f"{N.extenso(mins)} minutos", f"{N.extenso(mins)} minute") if mins else N.voltas(laps)
        if mins and f.session.kind is not SessionKind.RACE and rules.duration:
            from radiochefe.vision.session_rules import duration_spoken
            dur = duration_spoken(rules.duration) or dur
        est = ctx.fuel_from_other_tracks()
        estimado = est is not None and abs(use - est) < 1e-6 and ctx.fuel_estimated
        gasto = (L(f"Gastando uns {N.consumo(use)} por volta, pela estimativa do consumo deste carro nas outras"
                   " pistas (acerto depois de duas voltas)", f"Using about {N.consumo(use)} a lap, estimated from this"
                   " car's consumption at other tracks (I'll correct it after two laps)") if estimado
                 else L(f"Gastando {N.consumo(use)} por volta", f"Using {N.consumo(use)} a lap"))
        cheio, litros = N.extenso(round(need)), N.extenso(round(cap))
        if idioma.ingles():
            head = (f"Plan for the {dur} race: at your qualifying pace, about {N.extenso(laps)} laps"
                    + (", plus the formation lap" if formation else "")
                    + f". {gasto}, we need about {cheio} litres and the tank holds {litros}.")
        else:
            head = (f"Plano para a corrida de {dur}: no seu ritmo da classificação, umas {N.extenso(laps, True)} voltas"
                    + (", mais a de apresentação" if formation else "")
                    + f". {gasto}, precisamos de uns {cheio} litros e o tanque leva {litros}.")
        head += com_chuva
        if cabe_mais:
            head += L(" Já contei uma volta a mais, que pode caber no tempo.", " That already counts one extra lap, which may fit"
                      " in the time.")
        larga = N.extenso(math.ceil(need))
        if rules.refuel_allowed is False:
            if need <= cap:
                self._short = L(f"Estratégia: sem reabastecimento, larga com {larga} litros.",
                                f"Strategy: no refuelling, start with {larga} litres.")
                return head + L(f" Sem reabastecimento: larga com {larga} litros.", f" No refuelling: start with {larga} litres.")
            return head + L(" Sem reabastecimento e não chega nem com o tanque cheio: vai ter que economizar.",
                            " No refuelling and a full tank isn't enough: you'll have to save fuel.")
        mandatory = bool(rules.mandatory_pit)
        fuel_stops = math.ceil(max(need - cap, 0.0) / cap) if need > cap else 0
        stops = max(fuel_stops, 1 if mandatory else 0)
        rate = ctx.refuel_rate(self.pit_assist.pit.refuel(p.car_class)) if self.pit_assist else 2.5
        tyre_s = self.pit_assist.tyre_change_s(ctx) if self.pit_assist else 15.0
        free = max(tyre_s - REFUEL_MARGIN_S, 0.0) * rate
        if trocas := weather_plan.trocas_de_pneu(ctx):
            junta = stops == 1 and trocas[0][0] == "chuva" and self._ate_onde(
                ctx, laps, pace, cap, use, reserve, formation, mins)[1] == "chuva"
            if not junta:
                if stops > 1:
                    stops = max(stops, math.ceil((laps - max(math.floor(cap / use - formation - folga(use)), 1))
                                                 / voltas_por_tanque(cap, use)))
                so_chuva = use * (laps * consumo_c + formation + reserve)
                corpo = self._plano_pelo_clima(ctx, trocas, stops, laps, pace, cap, use, need, free, formation, mins, so_chuva)
                if stops == 1 and need_seco <= cap:
                    corpo += L(f" Se não for abastecer na parada, larga com {N.extenso(math.ceil(need_seco))}.",
                               f" If you won't refuel at the stop, start with {N.extenso(math.ceil(need_seco))}.")
                self._com_clima = True
                self._short = L("Estratégia: ", "Strategy: ") + corpo[0].lower() + corpo[1:]
                return f"{head} {corpo}"
        if stops == 0:
            if rules.mandatory_pit is None:
                aviso = L(" Só que ainda não li na tela se tem parada obrigatória: se tiver, para na metade da prova.",
                          " But I haven't read on screen yet whether there's a mandatory stop: if there is, stop at"
                          " half distance.")
                self._short = L(f"Estratégia: pelo combustível dá sem parar, larga com {larga} litros.",
                                f"Strategy: fuel-wise it's no stop, start with {larga} litres.") + aviso
                return head + L(f" Pelo combustível dá sem parar: larga com {larga} litros.",
                                f" Fuel-wise we can do it without stopping: start with {larga} litres.") + aviso
            self._short = L(f"Estratégia: sem parar, larga com {larga} litros.", f"Strategy: no stop, start with {larga} litres.")
            return head + L(f" Dá sem parar: larga com {larga} litros.",
                            f" We can do it without stopping: start with {larga} litres.")
        if stops == 1:
            alvo, evento = self._ate_onde(ctx, laps, pace, cap, use, reserve, formation, mins)
            if evento == "sc_aleatorio":
                minimo = math.ceil(need)
            elif alvo is not None:
                minimo = (math.ceil(use * (alvo + 1 + formation + folga(use))) if evento == "sc" else
                          max(math.ceil(use * (alvo + formation + 1)), minimo_meio(use, laps, formation)))
            else:
                minimo = minimo_meio(use, laps, formation)
            start = int(min(math.floor(cap), max(math.ceil(need - free), minimo)))
            add = max(math.ceil(need - start), 0)
            last = math.floor((start - use * (formation + 1)) / use)
            earliest = math.ceil(laps + reserve - cap / use)
            volta = max(min(max(half_distance(laps), earliest), last), 1)
            janela = L(f"para na volta {N.extenso(volta, True)}", f"stop on lap {N.extenso(volta)}")
            por_que = (L("que já é a obrigatória", "which is also the mandatory one") if mandatory and fuel_stops
                       else L("a obrigatória", "the mandatory one") if mandatory else L("pelo combustível", "for fuel"))
            poe = (L(", sem precisar abastecer", ", no fuel needed") if add < 1 else
                   L(", colocando ", ", putting in ") + (uns_litros(1) if add == 1 else
                                                          L(f"uns {N.extenso(add)}", f"about {N.extenso(add)}")))
            texto = L(f" Uma parada, {por_que}: larga com {N.extenso(start)} litros e {janela}{poe}.",
                      f" One stop, {por_que}: start with {N.extenso(start)} litres and {janela}{poe}.")
            pneus = L(" com os pneus", " with the tyres") if mandatory and rules.min_tyres else ""
            poe = (L(", sem precisar abastecer", ", no fuel needed") if add < 1 else
                   L(", coloca ", ", put in ") + (uns_litros(1) if add == 1 else
                                                  L(f"uns {N.extenso(add)}", f"about {N.extenso(add)}")))
            self._short = L(f"Estratégia: larga com {N.extenso(start)} litros; {janela}{poe}{pneus} e chega até o fim.",
                            f"Strategy: start with {N.extenso(start)} litres; {janela}{poe}{pneus} and make it to the end.")
            if evento:
                corpo = self._plano_do_evento(ctx, evento, alvo, laps, start, add, last, mandatory,
                                              start < use * ((alvo or 0) + 1 + formation + folga(use)) - 0.5)
                texto, self._short = f" {corpo}", L("Estratégia: ", "Strategy: ") + corpo[0].lower() + corpo[1:]
                self._com_clima = evento == "chuva"
            elif rules.scheduled_sc:
                sc = self._sc_no_plano(rules.sc_momento, laps, cap, use, start, reserve, formation, pace, mins)
                texto, self._short = texto + sc, self._short + sc
            if mandatory and rules.min_tyres and not evento:
                if add <= free + 1:
                    texto += L(f" O combustível entra durante a troca dos pneus: a troca leva uns"
                               f" {N.extenso(round(tyre_s))} segundos e os {N.extenso(add)} litros, uns"
                               f" {N.extenso(round(add / rate))}.", f" The fuel goes in during the tyre change: the"
                               f" change takes about {N.extenso(round(tyre_s))} seconds and the {N.extenso(add)}"
                               f" litres about {N.extenso(round(add / rate))}.")
                else:
                    texto += L(" Os pneus trocam junto, enquanto abastece.", " The tyres get changed while refuelling.")
            if add > 0 and need_seco <= cap:
                larga = N.extenso(math.ceil(need_seco))
                com_folga = (L(", já com folga se não chover", ", with margin in case it stays dry")
                         if math.ceil(need_seco) > math.ceil(need) else "")
                sem = L(f" Se não for abastecer na parada, larga com {larga}{com_folga}.",
                        f" If you won't refuel at the stop, start with {larga}{com_folga}.")
                texto += sem
                self._short += sem
            return head + texto
        por_tanque = voltas_por_tanque(cap, use)
        first_stop = max(math.floor(cap / use - formation - folga(use)), 1)
        stops = max(stops, math.ceil((laps - first_stop) / por_tanque))
        justa = not mins and math.ceil((laps - first_stop + 1) / por_tanque) > stops
        self._short = L(f"Estratégia: {N.extenso(stops, True)} paradas. Larga com o tanque cheio e para"
                        f" lá pela volta {N.extenso(first_stop)}.", f"Strategy: {N.extenso(stops)} stops. Start"
                        f" with a full tank and stop around lap {N.extenso(first_stop)}.")
        enche = (L(" Na primeira, enche o tanque. Na segunda, só o necessário para chegar no fim: na hora eu te digo quantos"
                   " litros.", " On the first one, fill the tank. On the second, just what we need to make the end: I'll tell you"
                   " how many litres then.") if stops == 2 else
                 L(" Enche o tanque em todas, menos na última: nela, só o necessário para chegar no fim, e na hora eu te digo"
                   " quantos litros.", " Fill the tank at every stop but the last: there, just what we need to make the end, and"
                   " I'll tell you how many litres then."))
        if rules.scheduled_sc:
            volta_sc = max(math.ceil(laps * (rules.sc_momento or 0) / 100), 1) if (rules.sc_momento or 0) > 0 else None
            enche += (L(f" O safety car programado deve sair lá pela volta {N.extenso(volta_sc, True)}: na hora eu digo se vale"
                        " parar nele.", f" The scheduled safety car should come out around lap {N.extenso(volta_sc)}: I'll tell"
                        " you then if it's worth stopping under it.") if volta_sc else
                      L(" Tem safety car programado: quando ele sair, eu digo se vale parar nele.",
                        " There's a scheduled safety car: when it comes out, I'll tell you if it's worth stopping."))
        enche = frase_do_tanque(por_tanque, justa) + enche
        self._short += enche
        return head + L(f" São {N.extenso(stops, True)} paradas: larga com o tanque cheio e a primeira parada fica lá pela"
                        f" volta {N.extenso(first_stop)}.", f" It's {N.extenso(stops)} stops: start with a full tank"
                        f" and the first stop is around lap {N.extenso(first_stop)}.") + enche

    @staticmethod
    def _volta_do_sc(momento: int, laps: int, pace: float, mins: int | None) -> int:
        return int(mins * 60 * momento / 100 / pace) + 1 if mins else max(math.ceil(laps * momento / 100), 1)

    def _sc_no_plano(self, momento: int | None, laps: int, cap: float, use: float, start: int, reserve: float,
                     formation: float, pace: float, mins: int | None) -> str:
        if not momento or momento < 0:
            return L(" Tem safety car programado: se ele sair perto disso, para nele.",
                     " There's a scheduled safety car: if it comes out around then, stop under it.")
        volta = self._volta_do_sc(momento, laps, pace, mins)
        faz = self._no_tanque_cheio(cap, use, laps - volta - 1)
        if faz is None:
            return L(f" O safety car deve sair lá pela volta {N.extenso(volta, True)}: na hora eu digo se vale parar nele.",
                     f" The safety car should come out around lap {N.extenso(volta)}: I'll tell you then if it's worth stopping.")
        poe = self._poe_uns(use * (laps + formation + reserve) - start, cap, use, start - use * (volta + 1 + formation))
        return L(f" Mas o safety car deve sair lá pela volta {N.extenso(volta, True)}: saindo, a ideia é parar nele, que custa"
                 f" menos tempo, e {poe} para ir até o fim{faz}. Na hora eu confirmo.",
                 f" But the safety car should come out around lap {N.extenso(volta)}: if it does, the idea is to stop under it,"
                 f" which costs less time, and {poe} to go to the end{faz}. I'll confirm then.")

    def _ate_onde(self, ctx: RaceContext, laps: int, pace: float, cap: float, use: float,
                  reserve: float, formation: float = 0.0, mins: int | None = None) -> tuple[int | None, str]:
        chuva, _ = weather_plan.trocas(ctx)
        momento = ctx.session_rules.sc_momento if ctx.session_rules.scheduled_sc else None
        cedo = math.ceil(laps + reserve - cap / use)
        if chuva is not None:
            volta = chuva.volta or math.ceil(((chuva.em_s or 0.0) + CHUVA_MOLHA_S) / pace)
            if cedo <= volta < laps and use * (volta + 2) <= cap:
                return volta, "chuva"
            return None, ""
        if momento == -1:
            return None, "sc_aleatorio"
        if momento:
            volta = self._volta_do_sc(momento, laps, pace, mins)
            falta = use * (volta + 1 + formation + folga(use)) - cap
            poupa = self.economia._poupa(ctx) if self.economia is not None else 0.0
            if cedo <= volta + 1 < laps - 1 and falta <= 0.5 * poupa * use * volta:
                return volta, "sc"
        return None, ""

    @staticmethod
    def _depois_da_troca(trocas: list) -> str:
        out = ""
        for tipo, x in trocas:
            q = weather_plan.quando(x)
            out += (L(f" Depois a chuva deve parar{q}, e a pista demora para secar: quando secar, se ainda valer, é outra parada,"
                      " para o slick.", f" Then the rain should stop{q}, and the track takes a while to dry: when it does, if"
                      " it's still worth it, that's another stop, for slicks.") if tipo == "slick" else
                    L(f" Depois a chuva deve voltar{q}: se a pista molhar, é outra parada, para o pneu de chuva.",
                      f" Then the rain should be back{q}: if the track gets wet, that's another stop, for wets."))
        return out

    def _plano_pelo_clima(self, ctx: RaceContext, trocas: list, stops: int, laps: int, pace: float, cap: float, use: float,
                          need: float, free: float, formation: float, mins: int | None, so_chuva: float) -> str:
        rules = ctx.session_rules
        tipo, x = trocas[0]
        quando, tanque = weather_plan.quando(x), N.extenso(math.floor(cap))
        para_seco = tipo == "slick"
        vira = (x.em_s or 0.0) / pace if x.em_s is not None else float(x.volta or 0)
        demora = (weather_plan.SECA_PLANO_S if para_seco else CHUVA_MOLHA_S) / pace
        alvo = math.ceil(vira + demora)
        pneu = L("pneu de chuva", "wets") if para_seco else L("slick", "slicks")
        ja_parou = para_seco and x.em_s == 0.0
        chega = (L(" A pista larga molhada, mas sem chuva, e demora para secar.",
                   " The track starts wet but with no rain, and takes a while to dry.") if ja_parou else
                 L(f" A chuva deve parar{quando}, mas a pista demora para secar.",
                   f" The rain should stop{quando}, but the track takes a while to dry.") if para_seco else
                 L(f" A chuva deve chegar{quando}.", f" The rain should come{quando}."))
        poe = L("põe slick", "fit slicks") if para_seco else L("põe pneu de chuva", "fit wets")
        virou = L("secar", "dries") if para_seco else L("molhar", "gets wet")
        cumpre = L(", e já cumpre a obrigatória", ", and that's the mandatory stop done") if rules.mandatory_pit else ""
        resto = self._depois_da_troca(trocas[1:])
        nem_seca = para_seco and len(trocas) == 1 and alvo >= laps - SLICK_PAGA_VOLTAS
        sc = ""
        if rules.scheduled_sc:
            sc = L(" Tem safety car programado: se ele sair com a pista já pedindo a troca, para nele.",
                   " There's a scheduled safety car: if it comes out when the track already calls for the change, stop under it.")
        if stops == 0:
            if nem_seca:
                so = L(" Pode nem dar tempo de secar: aí vai com ele até o fim, sem parar.",
                       " It may not dry in time: then stay on them to the end, no stop.")
            elif para_seco:
                so = L(" Quando secar, para só para pôr slick, se as voltas que faltarem pagarem a parada.",
                       " When it does, stop just for slicks, if the laps left pay for the stop.")
            else:
                so = L(" Quando a pista molhar, para só para pôr pneu de chuva.",
                       " When the track gets wet, stop just to fit wets.")
            if rules.mandatory_pit is None:
                so += L(" Ainda não li na tela se tem parada obrigatória: se tiver, aproveita a troca para cumprir.",
                        " I haven't read on screen yet whether there's a mandatory stop: if there is, use the change for it.")
            larga = N.extenso(math.ceil(need))
            return L(f"Larga de {pneu} com {larga} litros, que dá até o fim.",
                     f"Start on {pneu} with {larga} litres, enough to the end.") + chega + so + resto + sc
        if stops == 1:
            cheio = use * (alvo + formation + 1)
            start = int(min(math.floor(cap), math.ceil(need), max(math.ceil(need - free), math.ceil(cheio),
                                                                  minimo_meio(use, laps, formation))))
            add = max(math.ceil(need - start), 0)
            last = max(min(math.floor((start - use * (formation + 1)) / use), laps), 1)
            falta = math.ceil(need - use * (alvo + formation) - cap)
            abre = L(f"Larga de {pneu} com {N.extenso(start)} litros, dá até a volta {N.extenso(last, True)}.",
                     f"Start on {pneu} with {N.extenso(start)} litres, enough to lap {N.extenso(last)}.")
            if add < 1:
                abre = L(f"Larga de {pneu} com {N.extenso(start)} litros, que dá até o fim.",
                         f"Start on {pneu} with {N.extenso(start)} litres, enough to the end.")
            if not para_seco and last < alvo:
                return abre + L(f" A chuva só deve chegar depois,{quando}: se ela não vier antes, para no limite do combustível e"
                                f" coloca {uns_litros(add)}, o suficiente para chegar ao fim. Quando a pista molhar, é outra"
                                " parada, só para o pneu de chuva.", f" The rain should only come later,{quando}: if it isn't"
                                f" here by then, stop at the fuel limit and put in {uns_litros(add)}, enough for the end. When"
                                " the track gets wet, that's another stop, just for wets.") + resto + sc
            if falta > 0 and not para_seco:
                return abre + chega + L(f" Quando a pista molhar, para, põe pneu de chuva e enche o tanque{cumpre}. Mais adiante"
                                        f" ainda falta uma parada curta, de {uns_litros(falta)}.", f" When the track gets wet,"
                                        f" stop, fit wets and fill the tank{cumpre}. Later there's still a short stop to do, for"
                                        f" {uns_litros(falta)}.") + resto + sc
            coloca = (L(f" e coloca {uns_litros(add)}, o suficiente para chegar ao fim",
                        f" and put in {uns_litros(add)}, enough to make the end") if add else
                      L(", sem precisar abastecer", ", no fuel needed"))
            corpo = abre + chega + L(f" Uma parada só: quando a pista {virou}, para, {poe}{coloca}{cumpre}.",
                                     f" One stop only: when the track {virou}, stop, {poe}{coloca}{cumpre}.")
            if nem_seca:
                corpo += L(" Pode nem dar tempo de secar: aí segue de pneu de chuva e para só pelo combustível."
                           if not cumpre else " Pode nem dar tempo de secar: aí segue de pneu de chuva depois da parada.",
                           " It may not dry in time: then stay on wets after the stop.")
            sem_parar = math.ceil(so_chuva)
            if para_seco and len(trocas) == 1 and not rules.mandatory_pit and sem_parar <= cap \
                    and laps - alvo <= SEM_PARAR_VOLTAS:
                corpo += L(f" A outra opção é largar com {N.extenso(sem_parar)} litros e ir de pneu de chuva até o fim, sem"
                           " parar.", f" The other option is to start with {N.extenso(sem_parar)} litres and stay on wets to the"
                           " end, no stop.")
            return corpo + resto + sc
        primeira = max(math.floor(cap / use - formation - folga(use)), 1)
        junta = (L(" O slick entra na parada em que a pista já estiver seca, sem parada a mais.",
                   " Slicks go on at the stop where the track is already dry, with no extra stop.") if para_seco else
                 L(" Se a pista molhar antes de uma parada, antecipa essa parada: põe pneu de chuva e já abastece.",
                   " If the track gets wet before a stop, bring that stop forward: fit wets and refuel at once."))
        return (L(f"{N.extenso(stops, True).capitalize()} paradas pelo combustível. Larga de {pneu} com o tanque cheio, {tanque}"
                  f" litros: dá até a volta {N.extenso(primeira, True)}.", f"{N.extenso(stops).capitalize()} stops for fuel."
                  f" Start on {pneu} with a full tank, {tanque} litres: enough to lap {N.extenso(primeira)}.")
                + chega + junta + resto + sc)

    @staticmethod
    def _plano_do_evento(ctx: RaceContext, evento: str, alvo: int | None, laps: int, start: int, add: int, last: int,
                         mandatory: bool, justo: bool = False) -> str:
        larga, volta = N.extenso(start), N.extenso(min(last, laps), True)
        mais = L(f" e {uns_litros(add)}", f" and {uns_litros(add)}") if add else ""
        cumpre = L(", e já cumpre a obrigatória", ", and that's the mandatory stop done") if mandatory else ""
        ate = (L("dá até o fim", "enough to the end") if last >= laps or not add
               else L(f"dá até a volta {volta}", f"enough to lap {N.extenso(min(last, laps))}"))
        if evento == "chuva":
            chuva, seca = weather_plan.trocas(ctx)
            assert chuva is not None
            quando = weather_plan.quando(chuva)
            chega = (L(f"A chuva deve chegar antes,{quando}", f"The rain should come before that,{quando}") if add
                     else L(f"A chuva deve chegar{quando}", f"The rain should come{quando}"))
            volta_slick = StrategyMonitor._depois_da_troca([("slick", seca)]) if seca else ""
            return L(f"Larga de slick com {larga} litros, {ate}. {chega}: aí você para, põe pneu de chuva{mais}{cumpre}."
                     f"{volta_slick}", f"Start on slicks with {larga} litres, {ate}. {chega}: then you stop, fit wets{mais}"
                     f"{cumpre}.{volta_slick}")
        if evento == "sc":
            v = N.extenso(alvo or 0, True)
            coloca = L(f", coloca {uns_litros(add)}", f", put in {uns_litros(add)}") if add else ""
            poupa = (L(" Talvez a gente precise economizar um pouco no caminho: na hora eu te aviso.",
                       " We may need to save a little on the way: I'll let you know.") if justo else "")
            return L(f"Larga com {larga} litros. O safety car programado deve sair lá pela volta {v}: segura até lá, para com"
                     f" ele na pista{coloca} e troca os pneus{cumpre}.{poupa}", f"Start with {larga} litres. The scheduled safety"
                     f" car should come out around lap {N.extenso(alvo or 0)}: hold on until then, stop under it{coloca} and"
                     f" change tyres{cumpre}.{poupa}")
        faz = (L(f"põe pneus{mais}", f"fit tyres{mais}") if add
               else L("só troca os pneus", "just change tyres"))
        return L(f"O safety car programado é aleatório: larga com {larga} litros, {ate}, e segura a parada o quanto der para"
                 f" pegar ele. Aí você {faz}{cumpre}.", f"The scheduled safety car is random: start with {larga} litres,"
                 f" {ate}, and hold the stop as long as you can to catch it. Then {faz}{cumpre}.")

    def _volta_a_mais(self, ctx: RaceContext, pace: float) -> bool:
        from radiochefe.vision.session_rules import parse_duration

        s = ctx.frame.session
        total = s.time_total if s.kind is SessionKind.RACE else 60 * (parse_duration(ctx.session_rules.duration)[0] or 0)
        voltas = (total or 0.0) / pace
        return voltas > 0 and math.ceil(voltas) - voltas <= min(RITMO_INCERTO * voltas, 0.5)

    def _race_length(self, ctx: RaceContext, pace: float) -> tuple[int | None, int | None]:
        from radiochefe.vision.session_rules import parse_duration

        s = ctx.frame.session
        if s.kind is SessionKind.RACE and (s.time_total or s.laps_total):
            if s.laps_total:
                return s.laps_total, None
            return math.ceil(s.time_total / pace) + (s.extra_laps_after_time or 0), round(s.time_total / 60)
        mins, laps, by_time = parse_duration(ctx.session_rules.duration)
        if laps:
            return laps, None
        if mins:
            extra = re.search(r"\+\s*(\d+)\s*(?:volta|lap)", (ctx.session_rules.duration or "").lower())
            return math.ceil(mins * 60 / pace) + (int(extra.group(1)) if extra else 0), mins
        return None, None

    def answer_stop_now(self, ctx: RaceContext) -> str:
        loss, measured = self.stop_loss(ctx)
        lane = ctx.pit_lane_loss()
        parado = self.stop_seconds(ctx)
        texto = self.exit_text(ctx, loss)
        if not texto:
            return L("Ainda não tenho o seu ritmo para calcular onde você volta. Depois de umas voltas eu te passo.",
                     "I don't have your pace yet to work out where you rejoin. I'll tell you after a few laps.")
        if measured:
            custo = L(f"A parada custa uns {N.extenso(round(loss))} segundos: {N.extenso(round(lane))} no pit lane "
                      f"e {N.extenso(round(parado))} parado.", f"The stop costs about {N.extenso(round(loss))} seconds:"
                      f" {N.extenso(round(lane))} in the pit lane and {N.extenso(round(parado))} stationary.")
        else:
            custo = L(f"Estimativa, ainda sem medir o box desta pista: a parada custa uns {N.extenso(round(loss))} "
                      "segundos.", f"Estimate, without measuring this track's pit lane yet: the stop costs about"
                      f" {N.extenso(round(loss))} seconds.")
        return custo + L(f" Se parar agora, {texto}.", f" If you stop now, {texto}.") + self.toma_volta(ctx, loss)
