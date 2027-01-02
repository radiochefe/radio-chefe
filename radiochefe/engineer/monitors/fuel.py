from __future__ import annotations

import math
from collections.abc import Callable
from itertools import pairwise
from statistics import median

from radiochefe.config.rules import FuelRule
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.engineer.monitors.damage import LIGHT_AERO, LIGHT_SUSP
from radiochefe.engineer.monitors.economia import EconomiaMonitor
from radiochefe.engineer.monitors.espera_sc import EsperaSCMonitor
from radiochefe.engineer.retas import Volta, VoltaGravada, custo_nas_retas
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.speech_out.phrases import Phrases
from radiochefe.state import events as ev
from radiochefe.state import weather_plan
from radiochefe.state.race_context import MAPA_ALTO, PISTA_GRANDE_M, RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase

SAFETY_MARGIN_LAPS = 0.3
FOLGA_MAXIMA_L = 2.5
MEIO_TANQUE_ATE = 0.35
CEDO_VOLTAS = 4
REPEAT_SHORT_EVERY_LAPS = 8
PLAN_CHANGE_LAPS = 2.5
CONSUMO_MINIMO_L = 0.001
SECO_L = 0.02
ANTECIPA_VOLTAS = 2
ANTECIPA_TEMPO_S = 12.0
SC_ASSENTA_S = 3.0
LEMBRETE_BOX_S = 20.0
MUDOU_VOLTAS, MUDOU_L = 1.3, 4.0
MENU_VOLTAS = 2
MENU_IGUAL_L = 2.0
MENU_GAP_S = 45.0
MUDOU_FIRME_S, MUDOU_GAP_S, DEPOIS_DO_SC_S = 5.0, 45.0, 150.0
LINHA_ASSENTA = 0.05
GASTO_POR_UM_FIO = 1.10
QUIET_AFTER_BOX_CALL_S = 90.0
MAP_HOLD_S = 8.0
MAP_EFFECT = 0.7
REFUEL_EXTRA_LAPS = 2.0
LIDER_ALONGA_VOLTAS = 2
LIDER_PNEU_MAX = 0.4
MAP_LOW_LEVEL = 0.925
RETAS_POR_MAPA = 6
RETAS_VOLTAS = 24
TROCA_PERTO_VOLTAS = 3
TROCOU_NO_COMECO = 0.15
WOT_SHARE = 0.8


def percentile(values: list[float], pct: float) -> float:
    vals = sorted(values)
    gap = 100.0 / len(vals)
    for i, v in enumerate(vals):
        if (i + 1) * gap > pct:
            return v
    return vals[-1]


def folga(use: float) -> float:
    return min(SAFETY_MARGIN_LAPS, FOLGA_MAXIMA_L / use) if use > 0 else SAFETY_MARGIN_LAPS


def voltas_por_tanque(cap: float, use: float) -> int:
    return max(math.floor(cap / use - folga(use)), 1)


def frase_do_tanque(por_tanque: int, sem_folga: bool) -> str:
    if por_tanque < 2:
        return ""
    texto = L(f" Cada tanque cheio dá {N.voltas(por_tanque)}", f" Each full tank does {N.voltas(por_tanque)}")
    return texto + (L(", e a conta é justa: parar antes custa uma parada a mais.",
                      ", and it's an exact fit: stopping early costs an extra stop.") if sem_folga else ".")


def window_size(track_length_m: float | None) -> int:
    km = (track_length_m or 4000) / 1000
    if km < 2:
        return 5
    if km < 3:
        return 4
    if km < 5:
        return 3
    if km < 7:
        return 2
    return 1


def half_distance(total: int) -> int:
    return max((total + 1) // 2, 1)


class FuelMonitor(Monitor):
    name = "combustivel"

    def __init__(self, phrases: Phrases, rule: FuelRule | None = None) -> None:
        super().__init__(phrases)
        self.rule = rule or FuelRule()
        self.chuva_vai_chamar: Callable[[RaceContext], bool] = lambda _ctx: False
        self.sem_consumo_dito = False
        self.economia: EconomiaMonitor | None = None
        self.espera: EsperaSCMonitor | None = None
        self.reset()

    def reset(self) -> None:
        self.litros_ditos: float | None = None
        self.litros_ditos_t = -1e9
        self.sc_visto_t = -1e9
        self.sc_antes, self.sc_mudou_t = False, -1e9
        self.lider_alonga = False
        self.antecipada: int | None = None
        self.plano_contado: int | None = None
        self.box_no_sc: int | None = None
        self.mudou_desde: float | None = None
        self.treino_volta: int | None = None
        self.treino_lembrou = False
        self.acabou = False
        self.warned_short_at_lap: int | None = None
        self.last_short_litres: float | None = None
        self.said_half_distance = False
        self.said_half_tank = False
        self.last_box_until: int | None = None
        self.box_warned = False
        self.last_box_call_t = -1e9
        self.said_empty = False
        self.last_fuel: float | None = None
        self.pending_refuel_review = False
        self.said_full_tank_short = False
        self.chega_dito_volta: int | None = None
        self.said_tight = False
        self.disse_do_sc = False
        self.tem_sc_dito = False
        self.plano_dito = False
        self.economizando = False
        self.map_change_lap: int | None = None
        self.map_ratio: float | None = None
        self._map_step = 1.0
        self._map_before: float | None = 1.0
        self._cap_level: float | None = None
        self._cap_cand: float | None = None
        self._cap_cand_t = 0.0
        self._map_pr_ref: float | None = None
        self._map_change_t: float | None = None
        self._map_msg: Message | None = None
        self.encheu = False
        self.menu_volta = -1
        self.menu_dito = 0
        self.box_anunciado: int | None = None
        self._voltas_no_mapa: list[tuple[int, str, float, float]] = []
        self._mapa_invalidas: set[int] = set()
        self._retas = VoltaGravada()
        self._voltas_retas: dict[int, Volta] = {}
        self._mapa_desde = 0
        self._mapa_medido = False
        self._consumos: list[tuple[int, float, float, bool]] = []
        self._poupou_no_mapa = 0.0
        self._poupou_dito = 0.0
        self._eco_contou = False
        self._mapa_visto_dito = False
        self._mapa_calado = False

    def per_lap(self, ctx: RaceContext, media: bool = False) -> float | None:
        piso = self.economia.piso(ctx) if self.economia is not None else 0.0
        if piso:
            return max(piso, self._per_lap(ctx, media) or 0.0)
        return self._per_lap(ctx, media)

    def _per_lap(self, ctx: RaceContext, media: bool) -> float | None:
        good = self._good_laps(ctx)
        if not good:
            return ctx.known_fuel_per_lap() if ctx.medido_na_sala() else None
        if self.map_change_lap is not None:
            after = [lap for lap in good if lap.number > self.map_change_lap]
            if after:
                return self._p75(ctx, after, media)
            if medido := self.consumo_no_mapa(ctx):
                return sum(medido) / len(medido) if media else percentile(medido, self.rule.percentil)
            base = self._p75(ctx, good, media)
            est = base * (1 - WOT_SHARE * (1 - self._map_step))
            return base - 0.5 * (base - est) if est < base else est
        return self._p75(ctx, good, media)

    def consumo_no_mapa(self, ctx: RaceContext) -> list[float]:
        if self._cap_level is None:
            return []
        molhado = bool(ctx.laps and ctx.laps[-1].wet)
        return [x for _, nivel, x, m in self._consumos if abs(nivel - self._cap_level) < 0.04 and m == molhado][-5:]

    def consumo_no_alto(self, ctx: RaceContext) -> float | None:
        topo, litros = self._no_mais_forte(ctx)
        if self._cap_level is None or topo < self._cap_level + 0.04:
            return None
        return litros

    def _no_mais_forte(self, ctx: RaceContext) -> tuple[float, float | None]:
        molhado = bool(ctx.laps and ctx.laps[-1].wet)
        voltas = [(nivel, x) for _, nivel, x, m in self._consumos if m == molhado]
        topo = max((nivel for nivel, _ in voltas), default=0.0)
        return topo, median([x for nivel, x in voltas if topo - nivel < 0.04][-5:]) if voltas else None

    def consumo_de_agora(self, ctx: RaceContext) -> float | None:
        use = self.per_lap(ctx) or self.provisional_per_lap(ctx)
        return self.consumo_cheio(ctx) if use and (not self.mapa_baixo() or ctx.lap_pit) and self.per_lap(ctx) else use

    def consumo_cheio(self, ctx: RaceContext) -> float | None:
        use = self.per_lap(ctx)
        return max(use, self._no_mais_forte(ctx)[1] or 0.0) if use else use

    def esperando_o_sc(self, ctx: RaceContext) -> bool:
        return self.espera is not None and self.espera.espera(ctx) is not None

    def no_alto(self) -> bool:
        return self._cap_level is not None and self._cap_level >= MAPA_ALTO

    @staticmethod
    def _good_laps(ctx: RaceContext) -> list:
        boas = [lap for lap in ctx.laps if lap.fuel_used and lap.fuel_used > CONSUMO_MINIMO_L and not lap.pit and lap.green
                and not lap.first and not lap.stopped]
        return [lap for lap in boas if not ctx.volta_calma(lap)] or boas

    def _p75(self, ctx: RaceContext, laps: list, media: bool = False) -> float:
        n = window_size(ctx.frame.session.track_length)
        from radiochefe.state.race_context import sem_extremos

        vals = sem_extremos([lap.fuel_used for lap in laps[-n:]]) or [lap.fuel_used for lap in laps[-n:]]
        return sum(vals) / len(vals) if media else percentile(vals, self.rule.percentil)

    def watch_map(self, ctx: RaceContext) -> None:
        f = ctx.frame
        self._refine_map(ctx)
        ctx.mapa_nivel = self._cap_level
        cap = ctx.throttle_cap()
        if cap is None:
            return
        level = cap
        if self._cap_level is None:
            self._cap_level = level
            return
        if abs(level - self._cap_level) < 0.04:
            self._cap_cand = None
            return
        if self._cap_cand is None or abs(level - self._cap_cand) >= 0.03:
            self._cap_cand, self._cap_cand_t = level, ctx.wot_seconds
            return
        if ctx.wot_seconds - self._cap_cand_t < MAP_HOLD_S:
            return
        old, self._cap_level, self._cap_cand = self._cap_level, level, None
        if ctx.laps_completed < 1 and f.session.kind is SessionKind.RACE:
            return
        since = self.map_change_lap or 0
        vals = sorted(lap.wot_per_rev for lap in ctx.laps if lap.wot_per_rev and not lap.first and lap.number > since)
        self._map_pr_ref = vals[len(vals) // 2] if vals else None
        self._map_change_t = f.t
        step = 1 - MAP_EFFECT * (1 - level / old)
        self._map_before = self.map_ratio if self.map_change_lap is not None else 1.0
        self._map_step = step
        self.map_ratio = (self._map_before or 1.0) * step
        self.map_change_lap = ctx.laps_completed + 1
        self._mapa_calado = False
        self._mapa_desde = ctx.laps_completed + (0 if (ctx.lap_fraction() or 0.0) <= TROCOU_NO_COMECO else 1)
        nome = (L("alto", "high") if level >= MAPA_ALTO else L("médio", "medium") if level >= 0.925
                else L("baixo", "low"))
        if self.economia is not None and level > old and self.economia.pediu_alto is not None:
            if level >= MAPA_ALTO:
                self.economia.pediu_alto = None
            self._map_msg = None
            return
        if self.economia is not None and level < old and self.economia.pediu_baixo:
            self.economia.pediu_baixo = False
            self._map_msg = None
            return
        if f.flags.full_course_yellow and f.session.kind is SessionKind.RACE:
            self._map_msg = None
            return
        eco = self.economia.mapa_mudou(ctx, nome, level < MAP_LOW_LEVEL) if self.economia is not None else None
        if eco is None and self.economia is not None and self.economia.ja(ctx):
            self._map_msg = None
            return
        if eco is None and f.session.kind is SessionKind.RACE:
            ja, self._mapa_visto_dito = self._mapa_visto_dito, True
            if ja:
                self._map_msg = None
                return
        self._map_msg = eco or self._mapa_visto(ctx, nome, level > old)

    def _litros_txt(self, x: float) -> str:
        return N.litros_por_volta(x) if x < 0.95 else N.litros(x)

    def _no_mapa(self, ctx: RaceContext) -> tuple[float | None, list[float]]:
        molhado = bool(ctx.laps and ctx.laps[-1].wet)
        agora = [x for n, _, x, m in self._consumos if n > self._mapa_desde and m == molhado]
        antes = [(nivel, x) for n, nivel, x, m in self._consumos if n <= self._mapa_desde and m == molhado]
        topo = max((nivel for nivel, _ in antes), default=0.0)
        if topo < (self._cap_level or 1.0) + 0.04:
            return None, agora
        return median([x for nivel, x in antes if topo - nivel < 0.04][-5:]), agora

    def _passo_do_mapa(self, ctx: RaceContext) -> int:
        return 1 if (ctx.frame.session.track_length or 0.0) >= PISTA_GRANDE_M else 2

    def _mapa_visto(self, ctx: RaceContext, nome: str, subiu: bool) -> Message | None:
        if subiu:
            novo = self._poupou_no_mapa != self._poupou_dito and not self._eco_contou
            poupou, self._poupou_no_mapa, self._eco_contou = self._poupou_no_mapa if novo else 0.0, 0.0, False
            total = L(f" No mapa mais baixo a gente poupou {self._litros_txt(poupou)}.",
                      f" On the lower map we saved {self._litros_txt(poupou)}.") if poupou >= 0.1 else ""
            return self.msg(ctx, "mapa", "mapa_combustivel_subiu", Priority.ALTA, level=2, ttl=20, mapa=nome, total=total)
        tem = any(nivel >= (self._cap_level or 1.0) + 0.04 for _, nivel, _, _ in self._consumos)
        quando = (L("na próxima volta", "next lap") if self._passo_do_mapa(ctx) == 1 else L("em duas voltas", "in two laps"))
        numeros = L(f" {quando[0].upper()}{quando[1:]} eu te digo quanto estamos poupando.",
                    f" {quando[0].upper()}{quando[1:]} I'll tell you how much we're saving.") if tem else ""
        return self.msg(ctx, "mapa", "mapa_combustivel", Priority.ALTA, level=2, ttl=20, mapa=nome, numeros=numeros)

    def conta_mapa(self, ctx: RaceContext) -> Message | None:
        lap = ctx.laps[-1] if ctx.laps else None
        if lap is None or self._cap_level is None:
            return None
        if lap.fuel_used and lap.fuel_used > CONSUMO_MINIMO_L and not (lap.pit or lap.first or lap.stopped) and lap.green \
                and (lap.number > self._mapa_desde):
            self._consumos.append((lap.number, self._cap_level, lap.fuel_used, bool(lap.wet)))
        else:
            return None
        normal, agora = self._no_mapa(ctx)
        if normal is None or not agora:
            return None
        self._poupou_no_mapa = max(sum(normal - x for x in agora), 0.0)
        if self.espera is not None and self.espera.mandou:
            return None
        eco = self.economia
        self._eco_contou = self._eco_contou or self.economizando or eco is not None and (eco.ativa or eco.resolvida)
        if self._mapa_calado or self.economizando or eco is not None and (eco.ativa or eco.resolvida):
            return None
        if len(agora) % self._passo_do_mapa(ctx):
            return None
        nome = L("baixo", "low") if self.mapa_baixo() else L("médio", "medium")
        por_volta = self._poupou_no_mapa / len(agora)
        pct = round(100 * por_volta / normal)
        if pct < 2:
            self._mapa_calado = True
            return self.msg(ctx, "mapa", "mapa_nao_poupa", Priority.NORMAL, level=2, ttl=40, mapa=nome)
        situacao = self._mapa_situacao(ctx, normal, median(agora))
        total = self._litros_txt(self._poupou_no_mapa)
        self._poupou_dito = self._poupou_no_mapa
        if len(agora) == self._passo_do_mapa(ctx):
            return self.msg(ctx, "mapa", "mapa_medido", Priority.NORMAL, level=2, ttl=40, mapa=nome, pct=N.extenso(pct),
                            por_volta=self._litros_txt(por_volta), situacao=situacao)
        return self.msg(ctx, "mapa", "mapa_andamento", Priority.NORMAL, level=2, ttl=40, mapa=nome, total=total,
                        voltas=N.voltas(len(agora)), situacao=situacao)

    def _mapa_situacao(self, ctx: RaceContext, normal: float, agora: float) -> str:
        fuel = ctx.frame.car.fuel_l
        if ctx.frame.session.kind is not SessionKind.RACE or ctx.race_start_t is None or fuel is None:
            return ""
        falta = self.real_short(ctx, normal)
        if falta is None:
            return ""
        if self.espera is not None and (e := self.espera.espera(ctx)) is not None and not self.espera.precisa(e):
            self._mapa_calado = True
            return L(f" O tanque já chega no safety car, lá pela volta {N.extenso(e.sai, True)}: pode voltar para o mapa alto.",
                     f" The tank gets us to the safety car, around lap {N.extenso(e.sai)}: you can go back to the high map.")
        if falta <= 0:
            self._mapa_calado = True
            if self.economia is not None:
                self.economia.pede_alto(ctx)
            return L(" Já dá para voltar ao mapa alto e chegar até o fim.",
                     " We can go back to the high map and still make the end.")
        if (self.real_short(ctx, agora) or 0.0) <= 0:
            return L(" Continuando assim, o combustível chega até o fim.", " Keep this up and the fuel makes it to the end.")
        return L(f" O tanque dá para mais {N.voltas(fuel / agora)}.", f" The tank is good for {N.voltas(fuel / agora)} more.")

    def _dano_leve(self, ctx: RaceContext) -> bool:
        d = ctx.frame.car.damage
        return (d.aero or 0.0) < LIGHT_AERO and max((x or 0.0 for x in d.suspension), default=0.0) < LIGHT_SUSP

    def aprende_mapa(self, ctx: RaceContext, volta: Volta | None = None) -> None:
        lap = ctx.laps[-1] if ctx.laps else None
        if (lap is None or self._cap_level is None or not lap.time or not lap.fuel_used or lap.pit or lap.first or lap.stopped
                or lap.wet or lap.damaged and not self._dano_leve(ctx) or not lap.green
                or lap.number <= self._mapa_desde):
            return
        if not lap.valid and (not self._voltas_no_mapa or lap.time > 1.02 * median(x[3] for x in self._voltas_no_mapa)):
            return
        mapa = "baixo" if self.mapa_baixo() else "alto" if self._cap_level >= 0.98 else "medio"
        self._voltas_no_mapa.append((lap.number, mapa, lap.fuel_used, lap.time))
        self._voltas_retas[lap.number] = volta or []
        if not lap.valid:
            self._mapa_invalidas.add(lap.number)
        for velha in sorted(self._voltas_retas)[:-RETAS_VOLTAS]:
            del self._voltas_retas[velha]
        baixo, alto, medio = ([(x, t) for _, m, x, t in self._voltas_no_mapa if m == qual] for qual in ("baixo", "alto", "medio"))
        normal, usado = (alto, "alto") if len(alto) >= len(medio) else (medio, "medio")
        precisa = 2 if (ctx.frame.session.track_length or 0.0) >= PISTA_GRANDE_M else 3
        no_alto, no_baixo = ([self._voltas_retas[n] for n, m, _, _ in self._voltas_no_mapa
                              if m == qual and self._voltas_retas.get(n)][-RETAS_POR_MAPA:] for qual in (usado, "baixo"))
        nas_retas = custo_nas_retas(no_alto, no_baixo, ctx.frame.session.track_length or 0.0)
        if min(len(baixo), len(normal)) < (precisa if nas_retas is None else 2):
            return
        poupa = 1.0 - median(x for x, _ in baixo) / median(x for x, _ in normal)
        if not -0.02 <= poupa <= 0.35:
            return
        poupa = max(poupa, 0.0)
        validas = [x for x in self._voltas_no_mapa if x[0] not in self._mapa_invalidas]
        trocas = [(a, b) if a[1] == "baixo" else (b, a) for a, b in pairwise(validas)
                  if {a[1], b[1]} == {"baixo", usado} and b[0] - a[0] <= TROCA_PERTO_VOLTAS]
        perde = (median(b[3] / n[3] for b, n in trocas) if trocas
                 else median(t for _, t in baixo) / median(t for _, t in normal)) - 1.0
        por_volta_poupada = max(poupa, 0.03)
        perto = trocas or nas_retas is None
        custos = [perde / por_volta_poupada] if perto else []
        if nas_retas is not None:
            custos.append(nas_retas / median(t for _, t in normal) / por_volta_poupada)
        custos = [max(c, 0.0) for c in custos if -0.05 <= c <= 0.6]
        if not custos:
            return
        custo = sum(custos) / len(custos)
        medidas = ctx.mapa_baixo_por_carro.setdefault(ctx._fuel_key(), [])
        if self._mapa_medido and medidas:
            medidas.pop()
        self._mapa_medido = True
        medidas.append([poupa, custo])
        del medidas[:-8]
        ctx.save_learned()

    def mapa_baixo(self) -> bool:
        return self._cap_level is not None and self._cap_level < MAP_LOW_LEVEL

    def fora_do_alto(self) -> bool:
        return self._cap_level is not None and self._cap_level < MAPA_ALTO

    def _antes_do_verde(self, ctx: RaceContext, events: list[ev.Event]) -> Message | None:
        if ctx.frame.session.kind is not SessionKind.RACE or not self.mapa_baixo():
            return None
        relarga = any(isinstance(e, ev.SafetyCarChanged) and e.active and e.phase == "resume" for e in events)
        if not relarga and not any(isinstance(e, ev.GridReady) for e in events):
            return None
        restam = ctx.laps_remaining()
        if self.economia is not None and self.economia.ja(ctx) and restam is not None and restam < 5:
            return None
        return self.msg(ctx, "mapa_verde", "mapa_baixo_antes_do_verde", Priority.ALTA, level=2, ttl=20,
                        largada=L("relargada", "restart") if relarga else L("largada", "start"),
                        depois=L(". Depois a gente economiza", ". We'll save later")
                        if self.economia is not None and self.economia.ativa and not self.economia.resolvida else "")

    def _refine_map(self, ctx: RaceContext) -> None:
        if self._map_change_t is None or self._map_pr_ref is None or ctx.frame.t - self._map_change_t < 40:
            return
        recent = ctx.recent_wot_per_rev()
        if recent is None:
            return
        measured = recent / self._map_pr_ref
        if 0.8 < measured < 1.2:
            self._map_step = measured
            self.map_ratio = (self._map_before or 1.0) * measured
        self._map_change_t = None

    def provisional_per_lap(self, ctx: RaceContext) -> float | None:
        first = [lap for lap in ctx.laps if lap.first and lap.fuel_used and lap.fuel_used > CONSUMO_MINIMO_L]
        fuel = ctx.frame.car.fuel_l if ctx.frame else None
        if not first or fuel is None:
            return None
        use = first[0].fuel_used
        return use if fuel < 2.5 * use else None

    def reserve_laps(self, ctx: RaceContext) -> float:
        r = self.rule
        reserva = min(r.reserva_voltas + r.reserva_por_volta * (ctx.laps_remaining() or 0.0), r.reserva_maxima)
        if not ctx.choveu and ctx.chuva_na_conta() > 0:
            return max(reserva, r.reserva_chuva_prevista)
        if ctx.volta_duvidosa() and (ctx.laps_remaining() or 0.0) > 2.0:
            return min(reserva, r.reserva_volta_duvidosa)
        return max(reserva, r.reserva_voltas_chuva) if ctx.choveu else reserva

    def litres_short(self, ctx: RaceContext, use: float) -> float | None:
        remaining = ctx.laps_remaining()
        fuel = ctx.frame.car.fuel_l
        if remaining is None or fuel is None:
            return None
        good = [lap.fuel_used for lap in ctx.laps if lap.fuel_used and not lap.pit and lap.green and not lap.first]
        use_refill = max([use, good[-1]] if good else [use])
        if (self.real_short(ctx, use) or 0.0) > 0:
            use_refill = max(use_refill, self.consumo_cheio(ctx) or 0.0)
        seco = not (ctx.laps and ctx.laps[-1].wet)
        desconto = ctx.chuva_na_conta() * (1 - ctx.na_chuva()[0]) if seco else 0.0
        voltas = (remaining - ctx.economia_do_sc()) * (1 - desconto)
        litros = use_refill * (voltas + self.reserve_laps(ctx)) - fuel
        if self.economia is not None and (normal := self.economia.litros(ctx)) is not None:
            return max(litros, normal)
        return litros

    def real_short(self, ctx: RaceContext, use: float) -> float | None:
        remaining = ctx.laps_remaining()
        fuel = ctx.frame.car.fuel_l
        if remaining is None or fuel is None:
            return None
        return use * (remaining - ctx.economia_do_sc() + folga(use)) - fuel

    def paradas_ate_o_fim(self, ctx: RaceContext, use: float) -> int:
        return self._paradas(ctx, use)[0]

    def _paradas(self, ctx: RaceContext, use: float) -> tuple[int, bool]:
        cap, remaining, prox = ctx.frame.car.fuel_capacity_l, ctx.laps_remaining(), self.planned_box_lap(ctx, use)
        if not cap or remaining is None or prox is None or use <= 0:
            return 1, False
        depois = math.ceil(ctx.laps_completed + ctx.lap_fraction() + remaining - ctx.economia_do_sc() - 0.05) - prox
        k = voltas_por_tanque(cap, use)
        n = max(math.ceil(depois / k), 1)
        return n, math.ceil((depois + 1) / k) > n

    def conta_do_tanque(self, ctx: RaceContext, use: float) -> str:
        cap = ctx.frame.car.fuel_capacity_l
        if not cap or use <= 0:
            return ""
        n, justa = self._paradas(ctx, use)
        proxima, limite = self.next_entry_lap(ctx), self.planned_box_lap(ctx, use)
        da_para_adiantar = proxima is not None and limite is not None and proxima < limite
        return frase_do_tanque(voltas_por_tanque(cap, use),
                               justa and da_para_adiantar and n > 1 and bool(ctx.frame.session.laps_total))

    def abastecer_txt(self, ctx: RaceContext, use: float, litros: float, agora: bool = False, margem: bool = False,
                      so_esta: bool = False) -> str:
        litros = math.ceil(litros)
        self.litros_ditos, self.litros_ditos_t = litros, ctx.frame.t
        fuel, cap = ctx.frame.car.fuel_l, ctx.frame.car.fuel_capacity_l
        certo = N.litros(litros) + (L(", já com margem", ", with margin") if margem else "")
        if not cap or fuel is None:
            return certo
        no_box = fuel
        if not agora:
            volta = self.planned_box_lap(ctx, use)
            if volta is not None:
                no_box = max(fuel - use * max(volta - ctx.laps_completed - ctx.lap_fraction(), 0.0), 0.0)
        espaco = cap - no_box
        if litros <= espaco + 0.5:
            return certo
        falta = (self.real_short(ctx, self.per_lap(ctx, media=True) or use) or 0.0) - espaco
        texto = L("até encher o tanque", "a full tank")
        if falta > 0.5:
            falta = max(falta, litros - espaco)
        if falta > 0.5 and self.economia is not None and self.economia.ativa and not self.economia.sem_poupar:
            texto += L(", e o resto a gente economiza", ", and we save the rest")
        elif falta > 0.5 and (self.economia is None or self.economia.tirar_parada(ctx) is None):
            outras = self.paradas_ate_o_fim(ctx, use) - 1
            if so_esta:
                pass
            elif outras > 1:
                texto += L(f", e depois mais {N.extenso(outras, True)} paradas", f", and then {N.extenso(outras)} more stops")
            else:
                texto += L(f", e depois mais uma parada, de uns {N.litros(falta)}",
                           f", and then one more stop, for about {N.litros(falta)}")
        return texto

    @staticmethod
    def obrigatoria_pendente(ctx: RaceContext) -> bool:
        p = ctx.player
        return bool(ctx.session_rules.mandatory_pit) and p is not None and p.index not in ctx.cars_stopped

    def reaches_line(self, ctx: RaceContext, use: float) -> bool:
        remaining = ctx.laps_remaining()
        fuel = ctx.frame.car.fuel_l
        return remaining is not None and fuel is not None and fuel >= use * remaining

    def reaches_end(self, ctx: RaceContext, use: float) -> bool:
        remaining = ctx.laps_remaining()
        fuel = ctx.frame.car.fuel_l
        return remaining is not None and fuel is not None and fuel >= use * (remaining + folga(use))

    def laps_left_at_next_pit_entry(self, ctx: RaceContext, use: float) -> float | None:
        to_entry = ctx.laps_to_next_pit_entry()
        fuel = ctx.frame.car.fuel_l
        if to_entry is None or fuel is None:
            return None
        return fuel / use - to_entry

    def sem_outra_volta(self, ctx: RaceContext) -> bool:
        use = self.per_lap(ctx)
        if (not use or ctx.session_rules.refuel_allowed is False or self.reaches_end(ctx, use) or self.reaches_line(ctx, use)
                or self.economia is not None and self.economia.cuida(ctx)):
            return False
        return self.box_lap(ctx, use) == ctx.laps_completed + 1 == self.next_entry_lap(ctx)

    def next_entry_lap(self, ctx: RaceContext) -> int | None:
        entry, _ = ctx.pit_entry_distance()
        p = ctx.player
        if entry is None or p is None or p.lap_distance is None:
            return None
        current = ctx.laps_completed + 1
        return current if p.lap_distance < entry else current + 1

    def box_lap(self, ctx: RaceContext, use: float) -> int | None:
        left = self.laps_left_at_next_pit_entry(ctx, use)
        entry_lap = self.next_entry_lap(ctx)
        if left is None or entry_lap is None:
            return None
        if entry_lap == self.antecipada:
            return entry_lap
        skips = max(0, math.floor(left - folga(use)))
        return entry_lap + skips

    def antecipar(self, ctx: RaceContext, voltas: int | None = ANTECIPA_VOLTAS) -> str | None:
        f, use, falta = ctx.frame, self.per_lap(ctx), ctx.laps_to_next_pit_entry()
        volta = ctx.my_pace() or ctx.avg_lap_time() or ctx.fastest_lap_time()
        if (not use or falta is None or not volta or falta * volta < ANTECIPA_TEMPO_S or f.car.fuel_l is None
                or not f.car.fuel_capacity_l or self.reaches_end(ctx, use) or self.reaches_line(ctx, use)):
            return None
        entra, limite, litros = self.next_entry_lap(ctx), self.box_lap(ctx, use), self.litres_short(ctx, use)
        if entra is None or limite is None or litros is None or not 1 <= limite - entra <= (voltas or limite):
            return None
        if litros > f.car.fuel_capacity_l - max(f.car.fuel_l - use * falta, 0.0) + 0.5:
            return None
        self.antecipada, self.last_box_until, self.box_warned = entra, 0, True
        self.last_box_call_t = f.t
        return self.abastecer_txt(ctx, use, litros)

    def planned_box_lap(self, ctx: RaceContext, use: float) -> int | None:
        latest, first = self.box_lap(ctx, use), self.next_entry_lap(ctx)
        remaining, to_entry = ctx.laps_remaining(), ctx.laps_to_next_pit_entry()
        fuel, cap, p = ctx.frame.car.fuel_l, ctx.frame.car.fuel_capacity_l, ctx.player
        if latest is None or first is None or remaining is None or to_entry is None or fuel is None or p is None:
            return latest
        total = math.ceil(ctx.laps_completed + ctx.lap_fraction() + remaining - 0.05)
        latest = max(min(latest, total - 1), first)
        if self.espera is not None and (e := self.espera.espera(ctx)) is not None:
            return max(min(e.entra, latest), first)
        if self.box_warned and self.last_box_until:
            return latest
        if not cap or p.index in ctx.cars_stopped or ctx.joined_late or weather_plan.clima_mudando(ctx):
            return latest
        reserve = self.reserve_laps(ctx)
        if use * (remaining + reserve) - fuel > cap - use * (folga(use) + 0.5):
            return latest
        sobra_do_tanque = use * (remaining - to_entry + reserve) - cap
        earliest = first + max(math.ceil(sobra_do_tanque / use), 0)
        meio = half_distance(total)
        if first <= meio - 2:
            self.lider_alonga = ctx.class_position() == 1 and (ctx.tyre_wear_max() or 0.0) < LIDER_PNEU_MAX
        return min(max(meio + (LIDER_ALONGA_VOLTAS if self.lider_alonga else 0), earliest), latest)

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message]:
        out: list[Message | None] = []
        refueled = False
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
            elif isinstance(e, ev.PitExited) and e.fuel_added:
                refueled = True
        f = ctx.frame
        if f is None or f.car.fuel_l is None or ctx.over or ctx.player is None:
            return []
        if f.session.kind is SessionKind.TIME_ATTACK:
            return []
        if ctx.sem_consumo():
            self.plano_contado = None
            entrou = f.session.kind is SessionKind.RACE and any(isinstance(e, ev.PitEntered) for e in events)
            if self.sem_consumo_dito or not entrou:
                return []
            self.sem_consumo_dito = True
            m = self.msg(ctx, "fim", "sem_consumo", Priority.ALTA, level=2, ttl=60)
            return [m] if m else []
        self.sem_consumo_dito = False
        fuel = f.car.fuel_l
        self.watch_map(ctx)
        if any(isinstance(e, ev.LapCompleted) for e in events):
            self.aprende_mapa(ctx, self._retas.fecha())
            medido = self.conta_mapa(ctx)
            self._map_msg = self._map_msg or medido
        self._retas.ponto(ctx.player.lap_distance, f.car.speed, f.car.throttle)
        aviso_mapa, self._map_msg = self._antes_do_verde(ctx, events) or self._map_msg, None
        if self.last_fuel is not None and fuel > self.last_fuel + 0.5:
            refueled = True
        secou = self.last_fuel is not None and fuel <= SECO_L < self.last_fuel
        self.last_fuel = fuel
        if refueled:
            self.acabou = False
            self.treino_volta = None
            self.last_box_until = None
            self.box_warned = False
            self.plano_contado = None
            self.said_empty = False
            self.said_full_tank_short = False

        on_track = ctx.player.pit_mode is PitMode.NONE
        if aviso_mapa is not None:
            out.append(aviso_mapa)
        if refueled:
            self.pending_refuel_review = True
            self.encheu = bool(f.car.fuel_capacity_l) and fuel >= 0.97 * f.car.fuel_capacity_l
        if not on_track:
            return [m for m in out if m]
        if self.acabou:
            return [m for m in out if m]
        if secou and f.in_car:
            self.acabou = True
            corrida = f.session.kind is SessionKind.RACE
            m = self.msg(ctx, "acabou", "acabou_na_corrida" if corrida else "acabou", Priority.EMERGENCIA, level=1, ttl=15)
            return [m] if m else []
        refueled = self.pending_refuel_review
        self.pending_refuel_review = False

        use = self.per_lap(ctx)
        provisional = False
        if not use:
            use = self.provisional_per_lap(ctx)
            provisional = True
        if not use:
            return [m for m in out if m]
        is_race = f.session.kind is SessionKind.RACE and ctx.race_start_t is not None

        refuel_allowed = ctx.session_rules.refuel_allowed is not False
        if self._box_calls(ctx, use, fuel, is_race, refuel_allowed, out):
            return [m for m in out if m]
        self._plan(ctx, events, use, provisional, is_race, refuel_allowed, refueled, out)
        if is_race and refuel_allowed and not any(out):
            out.append(self._litros_mudaram(ctx, use) or self._menu_do_box(ctx, use))
        return [m for m in out if m]

    def _menu_do_box(self, ctx: RaceContext, use: float) -> Message | None:
        f, paradas = ctx.frame, ctx.minhas_paradas
        if (not paradas or self.menu_dito >= len(paradas) or ctx.laps_completed < paradas[-1] + MENU_VOLTAS
                or ctx.laps_completed <= self.menu_volta or f.car.pit_requested or f.flags.full_course_yellow
                or ctx.drive_through_pending()
                or ctx.choveu or (f.weather.rain or 0.0) > 0.0
                or self.esperando_o_sc(ctx) or f.t - self.litros_ditos_t < MENU_GAP_S
                or self.economia is not None and self.economia.ativa
                or self.reaches_end(ctx, use) or self.reaches_line(ctx, use)):
            return None
        litros, volta, fuel = self.litres_short(ctx, use), self.planned_box_lap(ctx, use), f.car.fuel_l
        if litros is None or litros <= 1.0 or volta is None or fuel is None:
            return None
        if volta <= ctx.laps_completed + 1:
            return None
        cap, n = f.car.fuel_capacity_l, len(paradas)
        no_box = max(fuel - use * (volta - ctx.laps_completed - ctx.lap_fraction()), 0.0)
        cheio = bool(cap) and litros > cap - no_box + 0.5
        if cheio and self.encheu:
            return None
        litros = math.ceil(litros)
        if self.litros_ditos is not None and 0 < self.litros_ditos - litros <= MENU_IGUAL_L:
            litros = math.ceil(self.litros_ditos)
        self.menu_volta, falta = ctx.laps_completed, self.real_short(ctx, use)
        m = self.msg(ctx, "menu", "menu_do_box", Priority.NORMAL, level=2, ttl=150, volta=N.extenso(volta, True),
                     litros=L("o tanque cheio", "a full tank") if cheio else N.litros(litros))
        if m is None:
            return None

        def falou() -> None:
            self.menu_dito = n
            self.litros_ditos, self.litros_ditos_t = litros, ctx.frame.t
            self.said_half_distance = True
            self.warned_short_at_lap, self.last_short_litres = ctx.laps_completed, falta
        m.ao_falar = falou
        m.still_valid = lambda: not ctx.frame.car.pit_requested and len(ctx.minhas_paradas) == n
        return m

    def _litros_mudaram(self, ctx: RaceContext, use: float) -> Message | None:
        t = ctx.frame.t
        if ctx.frame.flags.full_course_yellow:
            self.sc_visto_t = t
        litros = self.litres_short(ctx, use)
        poupando = self.economia is not None and self.economia.ativa and not self.economia.falhou
        if (t - self.sc_visto_t > DEPOIS_DO_SC_S or poupando or self.litros_ditos is None or litros is None or litros <= 0
                or t - self.litros_ditos_t < MUDOU_GAP_S
                or not (self.obrigatoria_pendente(ctx) or not self.reaches_line(ctx, use))
                or abs(litros - self.litros_ditos) < max(MUDOU_L, MUDOU_VOLTAS * use)):
            self.mudou_desde = None
            return None
        self.mudou_desde = t if self.mudou_desde is None else self.mudou_desde
        if t - self.mudou_desde < MUDOU_FIRME_S:
            return None
        self.mudou_desde = None
        return self.msg(ctx, "mudou", "litros_mudaram", Priority.ALTA, level=2, ttl=40,
                        abastecer=self.abastecer_txt(ctx, use, litros))

    def _box_calls(self, ctx: RaceContext, use: float, fuel: float, is_race: bool, refuel_allowed: bool,
                   out: list[Message | None]) -> bool:
        f = ctx.frame
        if f.flags.full_course_yellow is not self.sc_antes:
            self.sc_antes, self.sc_mudou_t = f.flags.full_course_yellow, f.t
        driving = f.in_car and f.car.speed > 5.0 and f.session.phase is SessionPhase.GREEN
        left = ctx.laps_remaining() if is_race else None
        reaches_line = left is not None and fuel >= use * left
        if not is_race and driving and self._fim_do_tanque_no_treino(ctx, use, fuel, out):
            return True
        if not self.said_empty and fuel / use < 0.5 and driving and not reaches_line:
            self.said_empty = True
            ate = ctx.laps_to_next_pit_entry()
            vindo = f.car.pit_requested or self.box_anunciado == ctx.laps_completed + 1
            if vindo and ate is not None and fuel / use > ate:
                return False
            self.last_box_call_t = f.t
            out.append(self.msg(ctx, "box", "acabando", Priority.EMERGENCIA, level=1, ttl=10))

        if self.box_no_sc is not None:
            ate_o_box = ctx.laps_to_next_pit_entry()
            if f.flags.full_course_yellow and (ctx.laps_completed + 1 <= self.box_no_sc or (
                    ate_o_box is not None and ate_o_box <= ctx.voltas_de_sc())):
                return True
            self.box_no_sc = None

        if self.economia is not None and self.economia.cuida(ctx):
            return False
        if is_race and refuel_allowed and not self.reaches_end(ctx, use) and not self.reaches_line(ctx, use):
            box_lap, lap = self.box_lap(ctx, use), ctx.laps_completed + 1
            if self.antecipada is not None and lap > self.antecipada:
                self.antecipada = self.last_box_until = None
            if self._contagem_fala(ctx, use, lap, box_lap):
                return False
            if box_lap is not None and box_lap > lap and self.esperando_o_sc(ctx):
                return False
            if box_lap is not None:
                until = box_lap - lap
                if until > 0 and (f.t - self.sc_mudou_t < SC_ASSENTA_S or f.flags.safety_car_phase == "resume"):
                    return False
                if until <= 2 and (self.last_box_until is None or until < self.last_box_until):
                    if until > 0 and ctx.lap_fraction() > 1 - LINHA_ASSENTA:
                        return True
                    if (until > 0 and ctx.lap_fraction() < LINHA_ASSENTA
                            and (self.box_lap(ctx, use * GASTO_POR_UM_FIO) or 0) < box_lap):
                        return True
                    recent = f.t - self.last_box_call_t < 60.0
                    self.last_box_until = until
                    if until == 1 and self.box_warned and recent:
                        return True
                    self.last_box_call_t = f.t
                    antes = len(out)
                    if until <= 0:
                        out.append(self.msg(ctx, "box", "box_nessa_volta", Priority.EMERGENCIA, level=1, ttl=40))
                    elif until == 1 and self.box_warned:
                        out.append(self.msg(ctx, "box", "box_ultima_chance", Priority.ALTA, level=1, ttl=40,
                                            no_fim=N.no_fim_da_volta(box_lap, lap)))
                    else:
                        short = self.litres_short(ctx, use)
                        if short is not None and short > 0.3:
                            out.append(self.msg(ctx, "box", "box_na_volta_com_litros", Priority.ALTA, level=1,
                                                ttl=40, no_fim=N.no_fim_da_volta(box_lap, lap),
                                                abastecer=self.abastecer_txt(ctx, use, short, margem=True)))
                        else:
                            out.append(self.msg(ctx, "box", "box_na_volta", Priority.ALTA, level=1, ttl=40,
                                                no_fim=N.no_fim_da_volta(box_lap, lap)))
                        self.warned_short_at_lap = ctx.laps_completed
                        self.last_short_litres = short
                    self.box_warned = True
                    for m in out[antes:]:
                        self.so_nesta_volta(ctx, m)

        return False

    def _contagem_fala(self, ctx: RaceContext, use: float, lap: int, box_lap: int | None) -> bool:
        if ctx.frame.flags.full_course_yellow or ctx.joined_late or box_lap is None:
            return False
        if self.plano_contado is None:
            plano = self.planned_box_lap(ctx, use)
            if plano is not None and lap <= plano < box_lap and plano - lap <= 2:
                self.plano_contado = plano
        return self.plano_contado is not None and lap <= self.plano_contado < box_lap

    def _fim_do_tanque_no_treino(self, ctx: RaceContext, use: float, fuel: float, out: list[Message | None]) -> bool:
        f = ctx.frame
        volta = ctx.my_pace() or ctx.avg_lap_time() or ctx.fastest_lap_time()
        ate_a_linha = 1.0 - ctx.lap_fraction()
        if fuel < use * ate_a_linha or fuel >= use * (ate_a_linha + 1.0):
            return False
        if f.session.kind not in (SessionKind.PRACTICE, SessionKind.QUALIFY) or not volta:
            return False
        resta = f.session.time_remaining
        if not f.session.test_day and (resta is None or resta <= volta * ate_a_linha):
            return True
        if self.treino_volta != ctx.laps_completed:
            self.treino_volta, self.treino_lembrou = ctx.laps_completed, ate_a_linha < 0.4
            out.append(self.msg(ctx, "box", "treino_so_esta_volta", Priority.ALTA, level=1, ttl=40))
        entrada = ctx.laps_to_next_pit_entry()
        if not self.treino_lembrou and entrada is not None and entrada < ate_a_linha and entrada * volta <= LEMBRETE_BOX_S:
            self.treino_lembrou = True
            out.append(self.msg(ctx, "box", "treino_box_agora", Priority.ALTA, level=1, ttl=12))
        return True

    def _plan(self, ctx: RaceContext, events: list[ev.Event], use: float, provisional: bool, is_race: bool,
              refuel_allowed: bool, refueled: bool, out: list[Message | None]) -> None:
        f = ctx.frame
        lap_done = any(isinstance(e, ev.LapCompleted) for e in events)
        if provisional or not is_race or not (lap_done or refueled):
            return
        recent_box_call = f.t - self.last_box_call_t < QUIET_AFTER_BOX_CALL_S
        refill = self.litres_short(ctx, use)
        short = self.real_short(ctx, use)
        remaining = ctx.laps_remaining()
        if short is None or refill is None or remaining is None:
            return
        lap = ctx.laps_completed
        pendente = refuel_allowed and self.obrigatoria_pendente(ctx)

        mapa = not self.mapa_baixo()
        cedo = ctx.laps_completed < CEDO_VOLTAS and remaining > 3 * CEDO_VOLTAS
        use_m = self.per_lap(ctx, media=True) or use
        eco = self.economia
        if eco is not None and eco.ativa:
            if refueled and eco.paradas == 0:
                quis_parar = eco.sem_poupar > 0 and refuel_allowed and not eco.disse_no_box
                if not quis_parar and not (refuel_allowed and self._economia_nao_da(ctx, eco.normal, remaining)):
                    out.append(eco.depois_da_parada(ctx))
                    if not eco.ativa:
                        return
                else:
                    eco.desliga(ctx.laps_completed)
                    eco.falhou = True
                    use = use_m = max(use, eco.normal)
                    short = self.real_short(ctx, use) or short
                    refill = self.litres_short(ctx, use) or refill
            if not eco.ativa:
                pass
            elif not (eco.paradas == 0 and refuel_allowed and self._economia_nao_da(ctx, use_m, remaining)):
                if not recent_box_call:
                    self._milestones(ctx, use, short, refill, remaining, lap, lap_done, refuel_allowed, out)
                return
        if self._conta_com_o_sc(ctx, use, out):
            return
        if short > 0.0 and self.reaches_line(ctx, use_m) and not pendente:
            if refueled and ctx.choveu:
                return
            if not self.said_tight and not recent_box_call and not cedo:
                self.said_tight = True
                self.warned_short_at_lap = lap if ctx.choveu else self.warned_short_at_lap
                no_sc = f.flags.full_course_yellow and eco is not None and remaining > 6
                out.append(self.msg(ctx, "fim", "no_limite_no_sc" if no_sc else "no_limite_mapa" if mapa else "no_limite",
                                    Priority.ALTA, level=2, ttl=60))
                if eco is not None:
                    eco.no_limite(ctx, use_m)
        elif short > 0.0:
            due = self.warned_short_at_lap is None or lap - self.warned_short_at_lap >= REPEAT_SHORT_EVERY_LAPS
            falta = max(use_m * remaining - (f.car.fuel_l or 0.0), 0.1)
            per_lap_saving = falta / max(remaining - 0.5, 1.0)
            falhou = eco is not None and eco.falhou
            parar = pendente or refuel_allowed and (falhou or self._economia_nao_da(ctx, use_m, remaining))
            mudanca = PLAN_CHANGE_LAPS * use if self.plano_dito and parar else use
            changed = self.last_short_litres is None or abs(short - self.last_short_litres) > max(3.0, mudanca)
            nao_deu = self.economizando and parar
            cap = f.car.fuel_capacity_l
            if cedo and refuel_allowed and (not parar or pendente and (not cap or refill <= cap / 2)):
                return
            if (changed or due or nao_deu or refueled) and not recent_box_call and not self.chuva_vai_chamar(ctx):
                nao_comecou = eco is not None and eco.ativa and not eco.ja(ctx)
                nao_deu = nao_deu and not nao_comecou
                if eco is not None and parar:
                    eco.desliga(ctx.laps_completed)
                depois = eco.para_chegar(ctx, falta, use_m) if eco is not None and not parar else None
                if eco is not None and (c := eco.conta(ctx)) is not None:
                    falta, per_lap_saving = max(c.falta, falta), max(c.por_volta, per_lap_saving)
                if depois is not None:
                    out.append(depois)
                elif not refuel_allowed:
                    out.append(self.msg(ctx, "fim", "nao_chega_sem_reabastecer", Priority.ALTA, level=2, ttl=60,
                                        litros=N.litros(short), por_volta=N.litros_por_volta(per_lap_saving)))
                elif parar:
                    add = math.ceil(refill)
                    room = (cap - use * (folga(use) + 0.5)) if cap else None
                    paradas = self.paradas_ate_o_fim(ctx, use)
                    if room is not None and add > room and paradas > 1:
                        if not self.said_full_tank_short:
                            self.said_full_tank_short = True
                            out.append(self.msg(ctx, "fim", "nao_chega_nem_tanque_cheio", Priority.ALTA, level=2,
                                                ttl=60, paradas=N.extenso(paradas, True),
                                                tanque=self.conta_do_tanque(ctx, use)))
                    else:
                        chave = "economia_poupa_pouco" if nao_deu and eco is not None and eco.poupa_pouco else \
                            "economia_nao_deu" if nao_deu else "na_obrigatoria" if pendente else "nao_chega_precisa_parar"
                        if not pendente and self.esperando_o_sc(ctx):
                            if not self.disse_do_sc and self.espera is not None and (plano := self.espera.texto(ctx)):
                                out.append(self.msg(ctx, "fim", "nao_chega_espera_sc", Priority.ALTA, level=2, ttl=60,
                                                    plano=plano))
                            self.disse_do_sc = self.plano_dito = self.said_half_distance = self.said_half_tank = True
                            self.economizando, self.warned_short_at_lap, self.last_short_litres = False, lap, short
                            return
                        no_sc = eco.strategy.plano_no_sc(ctx) if eco is not None and eco.strategy is not None else ""
                        if no_sc and self.disse_do_sc:
                            self.plano_dito, self.warned_short_at_lap, self.last_short_litres = True, lap, short
                            return
                        self.disse_do_sc = bool(no_sc)
                        abastecer = self.abastecer_txt(ctx, use, refill)
                        if chave == "nao_chega_precisa_parar" and abastecer.startswith(L("até", "a full")):
                            chave = "nao_chega_enche"
                        quando = N.na_volta(self.planned_box_lap(ctx, use) or lap + 1, ctx.laps_completed + 1)
                        espera = ""
                        if (not no_sc and chave.startswith(("nao_chega", "na_obrig")) and paradas <= 1
                                and eco is not None and eco.strategy):
                            espera = eco.strategy.parada_na_chuva(ctx)
                        if espera:
                            chave, quando = "nao_chega_com_chuva", espera
                        out.append(self.msg(ctx, "fim", chave,
                                            Priority.ALTA, level=2, ttl=60, litros=N.litros(max(short, 0.5)),
                                            abastecer=abastecer, sc=no_sc, quando=quando,
                                            com=eco.strategy.junta_com(ctx) if espera and eco is not None else ""))
                elif mapa:
                    so_mapa = 100 * per_lap_saving / use_m <= 100 * WOT_SHARE * MAP_EFFECT * (1 - 0.9)
                    out.append(self.msg(ctx, "fim", "nao_chega_mapa" if so_mapa else "nao_chega_mapa_e_aliviar",
                                        Priority.ALTA, level=2, ttl=60, litros=N.litros(falta),
                                        por_volta=N.litros_por_volta(per_lap_saving)))
                else:
                    out.append(self.msg(ctx, "fim", "nao_chega_ao_fim", Priority.ALTA, level=2, ttl=60,
                                        litros=N.litros(falta), por_volta=N.litros_por_volta(per_lap_saving)))
                self.economizando = refuel_allowed and not parar
                self.plano_dito = refuel_allowed and parar
                self.warned_short_at_lap = lap
                self.last_short_litres = short
        elif self.warned_short_at_lap is not None and short < -0.3 * use:
            if refueled:
                if -refill > REFUEL_EXTRA_LAPS * use:
                    out.append(self.msg(ctx, "fim", "reabastecido_sobra", Priority.ALTA, level=2, ttl=60,
                                        litros=N.litros(math.floor(-refill))))
                elif not self._conta_com_o_sc(ctx, self.consumo_cheio(ctx) or use, out):
                    out.append(self.msg(ctx, "fim", "reabastecido_chega", Priority.ALTA, level=2, ttl=60))
            else:
                out.append(self.msg(ctx, "fim", "agora_chega", Priority.NORMAL, level=3, ttl=60))
            self.warned_short_at_lap = None
            self.last_short_litres = None
            self.economizando = self.plano_dito = False

        if recent_box_call:
            return

        self._milestones(ctx, use, short, refill, remaining, lap, lap_done, refuel_allowed, out)

    def so_com_o_sc(self, ctx: RaceContext, use: float) -> bool:
        short = self.real_short(ctx, use)
        return (ctx.sc_previsto > 0 and not ctx.frame.flags.full_course_yellow and short is not None
                and short <= 0 < short + use * ctx.sc_previsto)

    def _conta_com_o_sc(self, ctx: RaceContext, use: float, out: list[Message | None]) -> bool:
        if not self.so_com_o_sc(ctx, use) or self.obrigatoria_pendente(ctx) or self.economia is not None and self.economia.ativa:
            return False
        esperado = self.espera.strategy.sc_esperado(ctx) if self.espera is not None else None
        if esperado is None:
            return False
        if not self.tem_sc_dito:
            self.tem_sc_dito = self.said_half_distance = True
            out.append(self.msg(ctx, "fim", "nao_chega_mas_tem_sc", Priority.ALTA, level=2, ttl=60,
                                sai=N.extenso(esperado[0], True)))
        return True

    def _economia_nao_da(self, ctx: RaceContext, use_m: float, remaining: float) -> bool:
        falta = max(use_m * remaining - (ctx.frame.car.fuel_l or 0.0), 0.1)
        return (100 * falta / max(remaining - 0.5, 1.0) / use_m > self.rule.economia_maxima_pct
                or falta > self.rule.economia_maxima_voltas * use_m)

    def agora_chega_dito(self, ctx: RaceContext) -> None:
        self.warned_short_at_lap = self.last_short_litres = None
        self.economizando = self.plano_dito = False
        self.said_tight = True
        self.chega_dito_volta = ctx.laps_completed

    def _milestones(self, ctx: RaceContext, use: float, short: float, refill: float, remaining: float, lap: int,
                    lap_done: bool, refuel_allowed: bool, out: list[Message | None]) -> None:
        f = ctx.frame
        fuel = f.car.fuel_l or 0.0
        vai_parar = short > 0.3 and refill > 0 and refuel_allowed and not self.economizando and not self.said_tight

        total = min(f.session.laps_total or 1e9, math.ceil(lap + remaining) if f.session.laps_total else lap + remaining)
        if (not self.said_half_distance and lap_done and total / 2 <= lap < total / 2 + 1
                and total >= 4 and remaining >= 1.5):
            self.said_half_distance = True
            if vai_parar:
                out.append(self.msg(ctx, "metade", "metade_da_prova_parar", Priority.NORMAL, level=3, ttl=60,
                                    abastecer=self.abastecer_txt(ctx, use, refill)))
            elif short > 0.3:
                out.append(self.msg(ctx, "metade", "metade_da_prova_nao_chega", Priority.NORMAL, level=3, ttl=60,
                                    litros=N.litros(short)))
            elif (self.economia is None or not self.economia.ja(ctx)) and self.chega_dito_volta != lap and not any(
                    m and m.key == "combustivel.fim" for m in out):
                out.append(self.msg(ctx, "metade", "metade_da_prova_chega", Priority.NORMAL, level=3, ttl=60))

        cap, start = f.car.fuel_capacity_l, ctx.fuel_at_race_start
        if not self.said_half_tank and cap and start and start > 0.6 * cap and fuel <= 0.5 * cap:
            self.said_half_tank = True
            if fuel < MEIO_TANQUE_ATE * cap:
                return
            if short <= 0 and not vai_parar and (ctx.laps_remaining() or 0) <= 2:
                return
            frase = ("meio_tanque_parar" if vai_parar else "meio_tanque_nao_chega" if short > 0.3
                     else "meio_tanque_chega")
            out.append(self.msg(ctx, "meio_tanque", frase, Priority.NORMAL, level=3, ttl=60,
                                litros=N.litros(max(short, 0)), abastecer=self.abastecer_txt(ctx, use, max(refill, 0))))
