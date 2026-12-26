from __future__ import annotations

import math
import statistics
from dataclasses import dataclass

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field, weather_plan
from radiochefe.state.race_context import PISTA_GRANDE_M, RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind

POUPA_PCT = 0.10
CUSTO_POR_VOLTA_POUPADA = 0.08
CUSTO_PISTA_GRANDE = 0.16
TIRA_ATE_VOLTAS = 3.5
GANHO_MINIMO_S = 10.0
FOLGA_VOLTAS = 0.6
CHEGA_NO_BOX_VOLTAS = 0.25
FOLGA_KM = 2.6
LIDER_FOLGADO_S = 15.0
CEDO_VOLTAS = 4
ADIA_MIN_VOLTAS = 12
NAO_POUPOU_PCT = 0.02
RAPIDO_S = 0.5
RAPIDO_MAX_S = 6.0
CHEGANDO_S = 2.0
COLADO_FIRME_S = 12.0
CURTA_VOLTAS = 2
MEDE_VOLTAS = 4
DISPUTA_VOLTAS = 2
MAIS_LENTO_S = 0.3
LEMBRA_RELATOS = 2
MEDIA_VELHA_VOLTAS = 5
RELARGADA_VOLTAS = 2
SC_CONFERE_S = 10.0
PERTO_DO_FIM = 3.5


@dataclass(slots=True)
class Conta:
    paradas: int
    falta: float
    por_volta: float
    voltas: float
    normal: float
    ganho_s: float = 0.0


def folga_no_fim(track_length_m: float | None) -> float:
    return min(FOLGA_VOLTAS, FOLGA_KM * 1000 / track_length_m) if track_length_m else FOLGA_VOLTAS


class EconomiaMonitor(Monitor):
    name = "economia"

    def __init__(self, phrases, fuel=None, strategy=None, pit_assist=None) -> None:
        super().__init__(phrases)
        self.fuel, self.strategy, self.pit_assist = fuel, strategy, pit_assist
        self.reset()

    def reset(self) -> None:
        self.paradas: int | None = None
        self.normal = 0.0
        self.tira_parada = False
        self.comeca: int | None = None
        self.dito_volta = 0
        self.sem_poupar = 0
        self.resolvida = False
        self.falhou = False
        self.recusada = False
        self.deixou: set[int] = set()
        self.taxa: float | None = None
        self.colado: tuple[int, float] | None = None
        self.disputa_volta = -99
        self.ritmo: float | None = None
        self.acabou_volta: int | None = None
        self.curta: bool | None = None
        self.desde = 0
        self.sc_desde: float | None = None

    @property
    def ativa(self) -> bool:
        return self.paradas is not None

    def ja(self, ctx: RaceContext) -> bool:
        comecou = self.comeca is None or ctx.laps_completed + 1 >= self.comeca
        return self.ativa and not self.resolvida and self.sem_poupar < LEMBRA_RELATOS and comecou

    def piso(self, ctx: RaceContext) -> float:
        if self.ativa:
            return self.normal if ctx.frame.flags.full_course_yellow else 0.0
        recente = self.acabou_volta is not None and ctx.laps_completed < self.acabou_volta + MEDIA_VELHA_VOLTAS
        return self.normal if recente else 0.0

    def _restam(self, ctx: RaceContext) -> float | None:
        restam = ctx.laps_remaining()
        return None if restam is None else max(restam - ctx.economia_do_sc(), 0.0)

    def _util(self, ctx: RaceContext, use: float) -> float:
        from radiochefe.engineer.monitors.fuel import folga
        return (ctx.frame.car.fuel_capacity_l or 0.0) - use * (folga(use) + CHEGA_NO_BOX_VOLTAS)

    def _falta(self, ctx: RaceContext, use: float, paradas: int) -> float | None:
        restam, fuel = self._restam(ctx), ctx.frame.car.fuel_l
        if restam is None or fuel is None:
            return None
        return use * (restam + folga_no_fim(ctx.frame.session.track_length)) - fuel - paradas * self._util(ctx, use)

    def conta(self, ctx: RaceContext) -> Conta | None:
        if self.paradas is None:
            return None
        restam, falta = self._restam(ctx), self._falta(ctx, self.normal, self.paradas)
        if restam is None or falta is None:
            return None
        return Conta(self.paradas, falta, falta / max(restam - 0.5, 1.0), restam, self.normal)

    def tirar_parada(self, ctx: RaceContext) -> Conta | None:
        f = ctx.frame
        use = self.fuel.per_lap(ctx) if self.fuel else None
        if (f is None or not use or not f.car.fuel_capacity_l or f.session.kind is not SessionKind.RACE or self.recusada
                or ctx.session_rules.refuel_allowed is False or f.flags.full_course_yellow or ctx.damaged_since_lap is not None
                or ctx.choveu or ctx.chuva_na_conta() > 0 or weather_plan.clima_mudando(ctx)):
            return None
        util = self._util(ctx, use)
        precisa = self._falta(ctx, use, 0)
        restam = self._restam(ctx)
        if precisa is None or restam is None or util <= 0 or precisa <= util:
            return None
        paradas = math.ceil(precisa / util) - 1
        falta = precisa - paradas * util
        if falta > TIRA_ATE_VOLTAS * use or falta / max(restam - 0.5, 1.0) / use > self._poupa(ctx):
            return None
        ganho = self._ganho(ctx, falta, use)
        if ganho is None or ganho < GANHO_MINIMO_S or not self._pneus_aguentam(ctx, restam, paradas):
            return None
        return Conta(paradas, falta, falta / max(restam - 0.5, 1.0), restam, use, ganho)

    def _ganho(self, ctx: RaceContext, falta: float, use: float) -> float | None:
        volta = ctx.my_pace() or ctx.fastest_lap_time() or 90.0
        if self.strategy is None:
            return None
        lane = ctx.pit_lane_loss()
        from radiochefe.engineer.monitors.strategy import DEFAULT_LANE_LOSS_S
        parada = (lane if lane is not None else DEFAULT_LANE_LOSS_S) + self.strategy._parado(ctx, falta, 0.0)
        medido = self.custo_por_litro(ctx)
        if medido is not None:
            return parada - medido * falta
        return parada - self._custo(ctx) * falta / use * volta

    @staticmethod
    def _grande(ctx: RaceContext) -> bool:
        return (ctx.frame.session.track_length or 0.0) >= PISTA_GRANDE_M

    def _custo(self, ctx: RaceContext) -> float:
        medido = ctx.mapa_baixo_deste_carro()[1]
        if medido is not None:
            return max(medido, 0.03)
        return CUSTO_PISTA_GRANDE if self._grande(ctx) else CUSTO_POR_VOLTA_POUPADA

    @staticmethod
    def _poupa(ctx: RaceContext) -> float:
        medido = ctx.mapa_baixo_deste_carro()[0]
        return min(max(0.8 * medido, 0.05), 0.15) if medido is not None else POUPA_PCT

    def custo_por_litro(self, ctx: RaceContext) -> float | None:
        if not self.tira_parada or not self.ritmo:
            return None
        voltas = [lap for lap in ctx.laps if lap.number > self.desde and lap.time and lap.fuel_used and not lap.pit and lap.green
                  and lap.valid and not lap.stopped and self.normal - lap.fuel_used >= NAO_POUPOU_PCT * self.normal]
        if len(voltas) < (MEDE_VOLTAS // 2 if self._grande(ctx) else MEDE_VOLTAS):
            return None
        perde = statistics.median(lap.time for lap in voltas) - self.ritmo
        poupa = sum(self.normal - lap.fuel_used for lap in voltas) / len(voltas)
        return max(perde, 0.0) / poupa

    def _pneus_aguentam(self, ctx: RaceContext, restam: float, paradas: int) -> bool:
        gasto, por_volta = ctx.tyre_wear_max(), ctx.tyre_wear_per_lap()
        limite = self.pit_assist.tyre_limit if self.pit_assist is not None else 0.5
        if gasto is None or not por_volta:
            return True
        use, fuel = self.fuel.per_lap(ctx, media=True), ctx.frame.car.fuel_l or 0.0
        primeiro = min(fuel / use, restam) if use else restam
        depois = (restam - primeiro) / paradas
        return gasto + por_volta * primeiro <= limite and por_volta * depois <= limite

    def _quando_comecar(self, ctx: RaceContext, falta: float, use: float) -> tuple[int | None, int]:
        restam = self._restam(ctx) or 0.0
        voltas = max(math.ceil(falta / (self._poupa(ctx) * use)), 2)
        if restam < ADIA_MIN_VOLTAS or restam < 2 * voltas:
            return None, voltas
        return ctx.laps_completed + 1 + math.floor((restam - voltas) / 2), voltas

    def para_chegar(self, ctx: RaceContext, falta: float, use: float) -> Message | None:
        self._liga(ctx, 0, use, tira=False)
        falta = max(self._falta(ctx, use, 0) or falta, falta)
        self.comeca, voltas = self._quando_comecar(ctx, falta, use)
        atras = ctx.gaps()[1]
        if ctx.class_position() == 1 and atras is not None and atras >= LIDER_FOLGADO_S:
            self.comeca = None
            return self.msg(ctx, "fim", "economia_lider", Priority.ALTA, level=2, ttl=60, litros=N.litros(falta),
                            vantagem=N.segundos(round(atras)), voltas=N.voltas(voltas))
        if self.comeca is None:
            return None
        return self.msg(ctx, "fim", "economia_mais_tarde", Priority.ALTA, level=2, ttl=60, litros=N.litros(falta),
                        quando=N.na_volta(self.comeca, ctx.laps_completed + 1), voltas=N.voltas(voltas))

    def _liga(self, ctx: RaceContext, paradas: int, use: float, tira: bool) -> None:
        self.paradas, self.tira_parada = paradas, tira
        self.normal = max(use, self.normal, self.fuel.per_lap(ctx) or 0.0)
        self.comeca, self.dito_volta, self.sem_poupar = None, ctx.laps_completed, 0
        self.resolvida = self.falhou = False
        self.deixou, self.taxa = set(), None
        self.desde, self.curta = ctx.laps_completed, None
        self.ritmo = ctx.my_pace()

    def desliga(self, volta: int | None = None) -> None:
        if volta is not None and self.ativa:
            self.acabou_volta = volta
        self.paradas, self.comeca, self.tira_parada, self.resolvida = None, None, False, False

    def no_limite(self, ctx: RaceContext, use: float) -> None:
        if (ctx.laps_remaining() or 0.0) >= 2.0:
            self._liga(ctx, 0, use, tira=False)

    def depois_da_parada(self, ctx: RaceContext) -> Message | None:
        c = self.conta(ctx)
        self.recusada = True
        if c is None or c.falta <= 0:
            self.desliga(ctx.laps_completed)
            return None
        depois = self.para_chegar(ctx, c.falta, self.normal)
        return depois or self.msg(ctx, "fim", "economia_depois_da_parada", Priority.ALTA, level=2, ttl=60,
                                  litros=N.litros(c.falta), por_volta=N.litros_por_volta(c.por_volta))

    def litros(self, ctx: RaceContext) -> float | None:
        return self._falta(ctx, self.normal, 0) if self.paradas else None

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        if any(isinstance(e, ev.SessionReset) for e in events):
            self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or f.session.kind is not SessionKind.RACE or ctx.over or ctx.race_start_t is None:
            return []
        if any(isinstance(e, ev.PitExited) and e.fuel_added for e in events):
            self.falhou = False
            self.paradas = self.paradas - 1 if self.paradas else self.paradas
        if p.pit_mode is not PitMode.NONE:
            return []
        if self.ativa and (ctx.choveu or ctx.damaged_since_lap is not None):
            self.desliga()
            self.normal = 0.0
        out: list[Message | None] = [self._safety_car(ctx)]
        if any(isinstance(e, ev.LapCompleted) for e in events) and not f.flags.full_course_yellow:
            out.append(self._andamento(ctx) if self.ativa else self._sugere(ctx))
        if self.ja(ctx) and not any(out):
            out.append(self._nao_defende(ctx))
        return [m for m in out if m]

    def _safety_car(self, ctx: RaceContext) -> Message | None:
        t = ctx.frame.t
        if not ctx.frame.flags.full_course_yellow:
            if self.sc_desde is not None and self.ativa and not self.resolvida:
                self.comeca = max(self.comeca or 0, ctx.laps_completed + 1 + RELARGADA_VOLTAS)
                self.dito_volta = ctx.laps_completed
            self.sc_desde = None
            return None
        self.sc_desde = t if self.sc_desde is None else self.sc_desde
        c = self.conta(ctx)
        if c is None or self.resolvida or t - self.sc_desde < SC_CONFERE_S or c.falta > -0.1 * c.normal:
            return None
        mandou = self.strategy is not None and self.strategy.sc_chamou and not self.paradas
        if self.paradas:
            self.resolvida = True
        else:
            self.desliga(ctx.laps_completed)
            self.fuel.agora_chega_dito(ctx)
            if mandou:
                self.strategy.sc_chamou = False
                self.fuel.box_no_sc = None
        return self.msg(ctx, "fim", "economia_sc_cancela" if mandou else "economia_sc_resolve", Priority.ALTA, level=2, ttl=60)

    def _sugere(self, ctx: RaceContext) -> Message | None:
        cedo = CEDO_VOLTAS // 2 if self._grande(ctx) else CEDO_VOLTAS
        if ctx.laps_completed < cedo or (c := self.tirar_parada(ctx)) is None:
            return None
        if (ctx.frame.car.fuel_l or 0.0) < 1.5 * c.normal:
            return None
        self._liga(ctx, c.paradas, c.normal, tira=True)
        mapa = not self.fuel.mapa_baixo()
        return self.msg(ctx, "fim", "economia_tira_parada" if mapa else "economia_tira_parada_ja_baixo", Priority.ALTA, level=2,
                        ttl=60, litros=N.litros(c.falta), por_volta=N.litros_por_volta(c.por_volta),
                        ganho=N.segundos(round(c.ganho_s)), paradas=self._quantas(c.paradas))

    @staticmethod
    def _quantas(n: int) -> str:
        return L("uma parada só", "just one stop") if n == 1 else L(f"{N.extenso(n, True)} paradas", f"{N.extenso(n)} stops")

    def _objetivo(self) -> str:
        return L("tirar a parada", "drop the stop") if self.tira_parada and self.paradas else L("chegar ao fim", "make the end")

    def _poupado(self, ctx: RaceContext) -> tuple[float, int]:
        voltas = [lap for lap in ctx.laps if lap.number > self.dito_volta and lap.fuel_used and not lap.pit and lap.green
                  and not lap.first and not lap.stopped]
        return sum(self.normal - lap.fuel_used for lap in voltas), len(voltas)

    def _andamento(self, ctx: RaceContext) -> Message | None:
        c = self.conta(ctx)
        if c is None or c.voltas < 0.5:
            return None
        volta = ctx.laps_completed
        if c.falta <= -0.1 * c.normal:
            poupou, _ = self._poupado(ctx)
            era_ja = self.ja(ctx) and poupou > 0
            if self.paradas:
                self.resolvida = True
                return self.msg(ctx, "fim", "economia_pronta_uma_parada", Priority.ALTA, level=2, ttl=60,
                                paradas=self._quantas(self.paradas)) if era_ja else None
            self.desliga(volta)
            self.fuel.agora_chega_dito(ctx)
            perto = any(g is not None and g < CHEGANDO_S for g in ctx.gaps())
            frase = "economia_pronta_disputa" if perto else "economia_pronta"
            return self.msg(ctx, "fim", frase, Priority.ALTA, level=2, ttl=60) if era_ja else None
        if self.resolvida:
            self.dito_volta = volta
            if c.falta < 0.3 * c.normal:
                return None
            self.resolvida = False
        if self.comeca is not None:
            if volta + 1 < self.comeca:
                self.dito_volta = volta
                return None
            self.comeca, self.dito_volta = None, volta
            _, voltas = self._quando_comecar(ctx, c.falta, c.normal)
            self.curta = voltas <= CURTA_VOLTAS
            return self.msg(ctx, "fim", "economia_agora" if not self.fuel.mapa_baixo() else "economia_agora_ja_baixo",
                            Priority.ALTA, level=2, ttl=60, litros=N.litros(c.falta), voltas=N.voltas(voltas))
        impossivel = c.por_volta > 1.25 * self._poupa(ctx) * c.normal
        if self.tira_parada and self.paradas and impossivel:
            return self._nao_tira(ctx, "economia_deixa" if self.sem_poupar else "economia_nao_tira")
        if not self.paradas and ctx.session_rules.refuel_allowed is not False and self._nao_chega(ctx, c):
            self.desliga(volta)
            self.falhou = True
            return None
        if self.curta is None:
            self.curta = self._quando_comecar(ctx, c.falta, c.normal)[1] <= CURTA_VOLTAS
        toda_volta = self.curta or self._grande(ctx)
        poupou, voltas = self._poupado(ctx)
        if voltas < (1 if toda_volta else 2) or c.voltas < 1.0:
            return None
        self.dito_volta = volta
        por_volta = self.taxa = poupou / voltas
        if por_volta < NAO_POUPOU_PCT * c.normal:
            self.sem_poupar += 1
            if self.sem_poupar > (1 if self.tira_parada and self.paradas else LEMBRA_RELATOS):
                return None
            if self.tira_parada and self.paradas:
                return self.msg(ctx, "fim", "economia_ainda_da", Priority.ALTA, level=2, ttl=45,
                                por_volta=N.litros_por_volta(c.por_volta), paradas=self._quantas(self.paradas))
            return self.msg(ctx, "fim", "economia_nao_comecou", Priority.ALTA, level=2, ttl=45, litros=N.litros(c.falta),
                            por_volta=N.litros_por_volta(c.por_volta))
        self.sem_poupar = 0
        if self.tira_parada and self.paradas and self.custo_por_litro(ctx) is not None:
            resta = self._ganho(ctx, c.falta, c.normal)
            if resta is not None and resta < 0:
                return self._nao_tira(ctx, "economia_nao_compensa")
        nestas = L("nesta volta", "this lap") if voltas == 1 else L(f"nas últimas {N.extenso(voltas, True)} voltas",
                                                                     f"in the last {N.extenso(voltas)} laps")
        bom = por_volta >= 0.9 * c.por_volta
        return self.msg(ctx, "fim", "economia_no_caminho" if bom else "economia_pouca", Priority.ALTA, level=2, ttl=45,
                        poupou=N.consumo(poupou), nestas=nestas, falta=N.litros(c.falta), objetivo=self._objetivo(),
                        por_volta=N.litros_por_volta(c.por_volta))

    def _nao_chega(self, ctx: RaceContext, c: Conta) -> bool:
        falta = c.falta - folga_no_fim(ctx.frame.session.track_length) * c.normal
        if falta <= 0:
            return False
        if self.taxa is not None and c.voltas <= PERTO_DO_FIM and falta > max(self.taxa, 0.0) * c.voltas:
            return True
        return falta / max(c.voltas, 0.5) > self._poupa(ctx) * c.normal

    def cuida(self, ctx: RaceContext) -> bool:
        c = self.conta(ctx) if self.paradas == 0 else None
        return c is not None and self.sem_poupar < LEMBRA_RELATOS and not self._nao_chega(ctx, c)

    def _nao_tira(self, ctx: RaceContext, frase: str) -> Message | None:
        n = (self.paradas or 0) + 1
        self.desliga(ctx.laps_completed)
        self.recusada = True
        return self.msg(ctx, "fim", frase, Priority.ALTA, level=2, ttl=60, paradas=self._quantas(n))

    def mais_rapido(self, ctx: RaceContext, c) -> float | None:
        dele, meus = ctx.car_pace(c), [x for x in (ctx.my_pace(), self.ritmo) if x]
        if not dele or not meus:
            return None
        delta = min(meus) - dele
        return delta if RAPIDO_S <= delta <= RAPIDO_MAX_S else None

    def _nao_defende(self, ctx: RaceContext) -> Message | None:
        atras = ctx.gaps()[1]
        c = ctx.class_neighbor(+1)
        if (atras is None or atras > CHEGANDO_S or c is None or c.index in self.deixou or c.pit_mode is not PitMode.NONE
                or ctx.frame.flags.full_course_yellow or (ctx.laps_remaining() or 0.0) < 1.0):
            self.colado = None
            return None
        t = ctx.frame.t
        if self.colado is None or self.colado[0] != c.index:
            self.colado = (c.index, t)
        if t - self.colado[1] < COLADO_FIRME_S or ctx.laps_completed - self.disputa_volta < DISPUTA_VOLTAS:
            return None
        delta = self.mais_rapido(ctx, c)
        nome = field.spoken_name(c.name) or L("O de trás", "The car behind")
        dele, meu = ctx.car_pace(c), ctx.my_pace()
        if delta is None and (dele is None or meu is None or dele - meu > MAIS_LENTO_S):
            return None
        self.deixou.add(c.index)
        self.disputa_volta = ctx.laps_completed
        para = self.strategy is not None and self.strategy.stops_left(ctx, c) > (self.paradas or 0)
        if delta is None:
            m = self.msg(ctx, "disputa", "economia_defende", Priority.ALTA, level=2, ttl=15, quem=nome)
        else:
            m = self.msg(ctx, "disputa", "economia_deixa_passar_para" if para else "economia_deixa_passar", Priority.ALTA,
                         level=2, ttl=15, quem=nome, delta=N.segundos(delta))
        if m is not None:
            idx = c.index
            m.na_disputa = True
            m.still_valid = lambda: self.ativa and (v := ctx.class_neighbor(+1)) is not None and v.index == idx
        return m

    def resposta(self, ctx: RaceContext) -> str:
        c = self.conta(ctx)
        if c is not None and self.paradas and (self.resolvida or c.falta <= -0.1 * c.normal):
            return L(f" Já poupamos o bastante para fazer {self._quantas(self.paradas)}.",
                     f" We've saved enough for {self._quantas(self.paradas)}.")
        if c is not None and self.paradas == 0 and c.falta <= -0.1 * c.normal:
            return L(" Já poupamos o bastante, pode andar no ritmo.", " We've saved enough, you can run your pace.")
        if c is not None and c.falta > -0.1 * c.normal:
            falta, por_volta = N.litros(c.falta), N.litros_por_volta(c.por_volta)
            if self.comeca is not None:
                quando = N.na_volta(self.comeca, ctx.laps_completed + 1)
                return L(f" Falta poupar {falta}, mas não agora: anda no ritmo e a gente economiza {quando}.",
                         f" We need to save {falta}, but not now: run your pace and we save {quando}.")
            if self.sem_poupar and self.paradas:
                return L(f" Economizando {por_volta} por volta, ainda dá para fazer {self._quantas(self.paradas)}.",
                         f" Saving {por_volta} a lap, we can still do it with {self._quantas(self.paradas)}.")
            return L(f" Continua economizando: falta poupar {falta} para {self._objetivo()}, {por_volta} por volta.",
                     f" Keep saving: {falta} still to save to {self._objetivo()}, {por_volta} a lap.")
        if c is None and ctx.laps_completed >= 2 and (s := self.tirar_parada(ctx)) is not None:
            return L(f" Economizando {N.litros_por_volta(s.por_volta)} por volta, dá para fazer {self._quantas(s.paradas)}, e a"
                     f" gente ganha uns {N.segundos(round(s.ganho_s))}.",
                     f" Saving {N.litros_por_volta(s.por_volta)} a lap, we can do it with {self._quantas(s.paradas)}, and gain"
                     f" about {N.segundos(round(s.ganho_s))}.")
        if c is None and ctx.laps_completed >= 2 and (litros := self._quase_da(ctx)) is not None:
            return L(f" Tirar uma parada não dá: teria que poupar {N.litros_por_volta(litros)} por volta.",
                     f" Dropping a stop won't work: we'd have to save {N.litros_por_volta(litros)} a lap.")
        return ""

    def _quase_da(self, ctx: RaceContext) -> float | None:
        use, restam = self.fuel.per_lap(ctx) if self.fuel else None, self._restam(ctx)
        if (not use or restam is None or restam < 3 or not ctx.frame.car.fuel_capacity_l or self.recusada or ctx.choveu
                or ctx.session_rules.refuel_allowed is False or ctx.frame.flags.full_course_yellow):
            return None
        util, precisa = self._util(ctx, use), self._falta(ctx, use, 0)
        if util <= 0 or precisa is None or precisa <= util:
            return None
        por_volta = (precisa - (math.ceil(precisa / util) - 1) * util) / max(restam - 0.5, 1.0)
        limite = self._poupa(ctx) * use
        return por_volta if limite < por_volta <= 1.6 * limite else None
