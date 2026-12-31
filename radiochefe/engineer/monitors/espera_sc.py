from __future__ import annotations

import math
from dataclasses import dataclass

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import weather_plan
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind

CEDO_VOLTAS = 4
SOBRA_VOLTAS = 2
ANDAMENTO_VOLTAS = 2
MARGEM = 0.15
RESOLVIDO = 0.02
RESTAM_DEPOIS = 2


@dataclass(slots=True)
class Espera:
    sai: int
    entra: int
    falta: float
    use: float
    voltas: float


class EsperaSCMonitor(Monitor):
    name = "combustivel"

    def __init__(self, phrases, fuel=None, strategy=None) -> None:
        super().__init__(phrases)
        self.fuel, self.strategy = fuel, strategy
        self.reset()

    def reset(self) -> None:
        self.mandou = False
        self.andamento = 0
        self.contou = False
        self.sem_caber = 0

    def espera(self, ctx: RaceContext) -> Espera | None:
        f, p, st, fuel = ctx.frame, ctx.player, self.strategy, self.fuel
        if (f is None or p is None or st is None or fuel is None or f.session.kind is not SessionKind.RACE or ctx.over
                or ctx.joined_late or ctx.race_start_t is None or f.flags.full_course_yellow or p.pit_mode is not PitMode.NONE
                or ctx.session_rules.refuel_allowed is False or ctx.choveu or ctx.chuva_na_conta() > 0
                or weather_plan.clima_mudando(ctx) or st.indo_consertar(ctx)):
            return None
        esperado = st.sc_esperado(ctx)
        use, tanque, cap = fuel.consumo_cheio(ctx), f.car.fuel_l, f.car.fuel_capacity_l
        restam, ate_o_box, primeira = ctx.laps_remaining(), ctx.laps_to_next_pit_entry(), fuel.next_entry_lap(ctx)
        if (esperado is None or not use or tanque is None or not cap or restam is None or ate_o_box is None or primeira is None
                or not st.needs_stop(ctx)):
            return None
        sai, entra = esperado[0], max(esperado[0] + 1, primeira)
        total = math.ceil(ctx.laps_completed + ctx.lap_fraction() + restam - 0.05)
        if total - entra < RESTAM_DEPOIS or st._no_tanque_cheio(cap, use, total - entra) is None:
            return None
        from radiochefe.engineer.monitors.fuel import folga
        voltas = ate_o_box + entra - primeira
        falta = use * (voltas + folga(use) + MARGEM) - tanque
        poupa = self._poupa(ctx) * use
        if falta > RESOLVIDO * use and falta > poupa * max(voltas - (0.0 if self.mandou else 1.0), 0.0):
            return None
        gasto, por_volta = ctx.tyre_wear_max(), ctx.tyre_wear_per_lap()
        limite = st.pit_assist.tyre_limit if st.pit_assist is not None else 0.5
        if gasto is not None and por_volta and gasto + por_volta * voltas > limite:
            return None
        return Espera(sai, entra, falta, use, voltas)

    def _poupa(self, ctx: RaceContext) -> float:
        return self.fuel.economia._poupa(ctx) if self.fuel.economia is not None else 0.10

    def _litros_por_volta(self, ctx: RaceContext, e: Espera) -> float:
        medido = self.fuel.consumo_no_mapa(ctx) if self.fuel.mapa_baixo() else []
        return max(e.use - sum(medido) / len(medido), 0.02 * e.use) if medido else self._poupa(ctx) * e.use

    def voltas_no_baixo(self, ctx: RaceContext, e: Espera) -> int:
        return max(math.ceil(e.falta / self._litros_por_volta(ctx, e) - 0.05), 1)

    def precisa(self, e: Espera) -> bool:
        return e.falta > RESOLVIDO * e.use

    def _hora(self, ctx: RaceContext, e: Espera) -> bool:
        return ctx.laps_completed >= CEDO_VOLTAS and self.voltas_no_baixo(ctx, e) + SOBRA_VOLTAS >= e.voltas - 1.0

    def texto(self, ctx: RaceContext) -> str:
        e = self.espera(ctx)
        if e is None:
            return ""
        self.contou = True
        v, ve = N.extenso(e.sai, True), N.extenso(e.sai)
        poe = self.strategy.poe_no_sc(ctx, e.entra, e.use)
        fecha = L(f" Paramos com ele na pista, que custa menos tempo, para {poe}. Na hora eu confirmo.",
                  f" We stop while it's out, which costs less time, to {poe}. I'll confirm then.")
        if not self.precisa(e):
            mapa = L(", no mapa alto mesmo", ", even on the high map") if self.fuel.fora_do_alto() else ""
            return L(f"O safety car deve sair lá pela volta {v}, e o tanque chega até ele{mapa}: a ideia é segurar a parada.",
                     f"The safety car should come out around lap {ve}, and the tank gets us there{mapa}: the idea is to hold the"
                     " stop.") + fecha
        n = N.quantidade(self.voltas_no_baixo(ctx, e), *L(("volta", "voltas"), ("lap", "laps")), True)
        if self.mandou or self._hora(ctx, e):
            self._mandado(ctx)
            fica = L("continua com o mapa no baixo", "keep the map on low") if self.fuel.mapa_baixo() else \
                L("coloca o mapa no baixo", "put the map on low")
            return L(f"O safety car deve sair lá pela volta {v}. Para o tanque chegar até ele, {fica} por umas {n}.",
                     f"The safety car should come out around lap {ve}. To get the tank there, {fica} for about {n}.") + fecha
        return L(f"O safety car deve sair lá pela volta {v}, e parar com ele na pista custa menos tempo. Talvez a gente"
                 " precise economizar um pouco mais para a frente, para chegar até lá. Por enquanto não: mapa no alto, e eu"
                 " te aviso.", f"The safety car should come out around lap {ve}, and stopping while it's out costs less time. We"
                 " may need to save a little later on to get there. Not for now: high map, and I'll let you know.")

    def _mandado(self, ctx: RaceContext) -> None:
        self.mandou, self.andamento = True, ctx.laps_completed
        eco = self.fuel.economia
        if eco is not None and not self.fuel.mapa_baixo():
            eco.pediu_baixo = True

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        if any(isinstance(e, ev.SessionReset) for e in events):
            self.reset()
        f = ctx.frame
        if f is None or self.fuel is None or f.session.kind is not SessionKind.RACE:
            return []
        if f.flags.full_course_yellow or any(isinstance(e, ev.PitExited) for e in events):
            self.reset()
            return []
        if not any(isinstance(e, ev.LapCompleted) for e in events) or not (self.contou or self.mandou):
            return []
        e = self.espera(ctx)
        if e is None:
            return self._acabou(ctx)
        self.sem_caber = 0
        falta = self.precisa(e)
        if not self.mandou:
            if not falta or not self._hora(ctx, e):
                return []
            baixo, n = self.fuel.mapa_baixo(), self.voltas_no_baixo(ctx, e)
            self._mandado(ctx)
            fala = "espera_sc_agora_ja_baixo" if baixo else "espera_sc_agora"
            return [self.msg(ctx, "fim", fala, Priority.ALTA, level=2, ttl=60,
                             voltas=N.voltas(n), sai=N.extenso(e.sai, True))]
        if not falta:
            self.mandou = False
            alto = self.fuel.fora_do_alto()
            if alto and self.fuel.economia is not None:
                self.fuel.economia.pede_alto(ctx)
            return [self.msg(ctx, "fim", "espera_sc_pronto" if alto else "espera_sc_pronto_ja_alto", Priority.ALTA, level=2,
                             ttl=60, sai=N.extenso(e.sai, True))]
        if ctx.laps_completed - self.andamento < ANDAMENTO_VOLTAS or e.voltas < 1.0:
            return []
        self.andamento = ctx.laps_completed
        baixo = self.fuel.mapa_baixo()
        if not baixo and self.fuel.economia is not None:
            self.fuel.economia.pediu_baixo = True
        return [self.msg(ctx, "fim", "espera_sc_andamento" if baixo else "espera_sc_volta_baixo", Priority.ALTA, level=2, ttl=45,
                         voltas=N.voltas(self.voltas_no_baixo(ctx, e)), sai=N.extenso(e.sai, True))]

    def _acabou(self, ctx: RaceContext) -> list[Message | None]:
        st, fuel = self.strategy, self.fuel
        ainda = st.sc_esperado(ctx) is not None and st.needs_stop(ctx) and not ctx.choveu and not st.indo_consertar(ctx)
        use = fuel.consumo_cheio(ctx)
        plano = fuel.planned_box_lap(ctx, use) if use else None
        agora = plano is not None and plano <= ctx.laps_completed + 1
        self.sem_caber += 1
        if ainda and not agora and self.sem_caber < 2:
            return []
        self.reset()
        if not ainda or agora:
            return []
        litros = fuel.litres_short(ctx, use) if use else None
        if plano is None or litros is None or litros < 1.0:
            return []
        fuel.disse_do_sc, fuel.plano_dito, fuel.warned_short_at_lap = True, True, ctx.laps_completed
        return [self.msg(ctx, "fim", "espera_sc_nao_da", Priority.ALTA, level=2, ttl=60,
                         quando=N.na_volta(plano, ctx.laps_completed + 1), abastecer=fuel.abastecer_txt(ctx, use, litros))]
