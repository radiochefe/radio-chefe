from __future__ import annotations

import math
import statistics
from dataclasses import dataclass

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import weather_plan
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
CHUVA_POUPA = 0.4
RELARGADA_VOLTAS = 2
SC_CONFERE_S = 10.0
PERTO_DO_FIM = 3.5
LEMBRA_ALTO_VOLTAS = 1.0
LEMBRA_ALTO_RESTAM = 0.8
PEDIDO_VALE_S = 240.0
NADA_POUPADO = 0.35
ESQUECE_ESPERA_S = 12.0
VEREDITO_VOLTAS = 2
ALIVIA_MAIS = 1.3
FECHA_FOLGADA = 0.8
SAIDA_VOLTAS = 3
SEGUNDO_TRECHO_FOLGA = 0.85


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
        self.damage = None
        self.reset()

    def reset(self) -> None:
        self.paradas: int | None = None
        self.normal = 0.0
        self.tira_parada = False
        self.comeca: int | None = None
        self.dito_volta = 0
        self.sem_poupar = 0
        self.toleradas = 0
        self.resolvida = False
        self.esquece_t: float | None = None
        self.poupa_pouco = False
        self.veredito = False
        self.falhou = False
        self.recusada = False
        self.deixou: set[int] = set()
        self.so_folga = False
        self.taxa: float | None = None
        self.colado: tuple[int, float] | None = None
        self.disputa_volta = -99
        self.ritmo: float | None = None
        self.acabou_volta: int | None = None
        self.curta: bool | None = None
        self.desde = 0
        self.relargou: int | None = None
        self.sc_desde: float | None = None
        self.total = 0.0
        self.poupou = 0.0
        self.pediu_alto: float | None = None
        self.pediu_baixo = False
        self.disse_mapa_baixo = False
        self.antes_da_parada = 0.0
        self.box_volta: int | None = None
        self.falou_no_box = False
        self.tanque_na_entrada: float | None = None
        self.disse_no_box = False
        self.fim_previsto: float | None = None

    @property
    def ativa(self) -> bool:
        return self.paradas is not None

    def ja(self, ctx: RaceContext) -> bool:
        comecou = self.comeca is None or ctx.laps_completed + 1 >= self.comeca
        return self.ativa and not self.resolvida and self.sem_poupar < LEMBRA_RELATOS and comecou

    def esquece_no_box(self) -> bool:
        era, self.esquece_t = self.esquece_t is not None, None
        return era

    def _dano_manda_parar(self, ctx: RaceContext) -> bool:
        d = self.damage
        return d is not None and d.box_reason(ctx) is not None and d.late_no_stop(ctx) is None

    def _mede(self, ctx: RaceContext, c: Conta) -> None:
        fim = ctx.laps_completed + ctx.lap_fraction() + c.voltas
        if self.fim_previsto is not None and abs(fim - self.fim_previsto) >= 0.5:
            self.total += (fim - self.fim_previsto) * c.normal
        if self.fim_previsto is None or abs(fim - self.fim_previsto) >= 0.5:
            self.fim_previsto = fim
        self.poupou = max(self.total - c.falta, 0.0)

    @staticmethod
    def _dos(poupou: float, total: float) -> str:
        meios = round(2 * poupou)
        if total >= 10:
            meios = 2 * round(poupou)
        meios = max(min(meios, round(2 * total) - 1), 1)
        if total < 1.75:
            return L(("meio litro" if meios == 1 else "um litro") + f" de {N.litros(total)}",
                     ("half a litre" if meios == 1 else "one litre") + f" of {N.litros(total)}")
        inteiro, meio = divmod(meios, 2)
        if not inteiro:
            return L(f"meio litro dos {N.litros(total)}", f"half a litre of the {N.litros(total)}")
        return L(N.extenso(inteiro) + (" e meio" if meio else "") + f" dos {N.litros(total)}",
                 N.extenso(inteiro) + (" and a half" if meio else "") + f" of the {N.litros(total)}")

    def mapa_mudou(self, ctx: RaceContext, nome: str, baixo: bool) -> Message | None:
        c = self.conta(ctx) if self.ja(ctx) or self.sem_poupar and self.comeca is None else None
        if c is None or self.resolvida or c.falta <= 0.1 * c.normal or c.voltas < 1.0:
            return None
        if not baixo or self.disse_mapa_baixo:
            self.pediu_baixo = False
            return None
        self.disse_mapa_baixo, self.pediu_baixo = True, False
        return self.msg(ctx, "mapa", "economia_mapa_baixo", Priority.ALTA, level=2, ttl=20,
                        cada=L("a cada volta", "every lap") if self.curta or self._grande(ctx) else
                        L("a cada duas voltas", "every two laps"))

    @property
    def plano_de_uma_a_menos(self) -> bool:
        return self.ativa and self.tira_parada and bool(self.paradas)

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
                or ctx.session_rules.refuel_allowed is False or f.flags.full_course_yellow or self._dano_manda_parar(ctx)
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
        return min(max(0.8 * medido, 0.01), 0.15) if medido is not None else POUPA_PCT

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
        if ctx.choveu:
            return None
        self._liga(ctx, 0, use, tira=False)
        falta = max(self._falta(ctx, use, 0) or falta, falta)
        self.comeca, voltas = self._quando_comecar(ctx, falta, use)
        restam = self._restam(ctx) or 0.0
        if (self.comeca is None and self.relargou is not None and ctx.laps_completed - self.relargou <= 1
                and falta / max(restam - RELARGADA_VOLTAS - 0.5, 1.0) <= 1.25 * self._poupa(ctx) * use):
            self.comeca, voltas = ctx.laps_completed + 1 + RELARGADA_VOLTAS, min(voltas, math.ceil(restam) - RELARGADA_VOLTAS)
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
        self.normal = max(use, self.normal, self.fuel.per_lap(ctx) or 0.0, self.fuel.consumo_no_alto(ctx) or 0.0)
        self.comeca, self.dito_volta, self.sem_poupar = None, ctx.laps_completed, 0
        self.resolvida = self.falhou = self.poupa_pouco = self.veredito = False
        self.deixou, self.taxa, self.so_folga = set(), None, False
        self.desde, self.curta = ctx.laps_completed, None
        self.ritmo = ctx.my_pace()
        self.total, self.poupou, self.fim_previsto = max(self._falta(ctx, self.normal, paradas) or 0.0, 0.0), 0.0, None

    def _depois_da_que_fica(self, ctx: RaceContext, c: Conta) -> tuple[int, float, float] | None:
        colado = any(g is not None and g < CHEGANDO_S for g in ctx.gaps())
        if not colado or c.paradas != 1 or ctx.mapa_baixo_deste_carro()[0] is None:
            return None
        box = self.fuel.box_lap(ctx, c.normal)
        if box is None:
            return None
        primeiro = box - ctx.laps_completed
        depois = c.voltas - primeiro
        if primeiro < 2 or depois < 4:
            return None
        por_volta = c.falta / (depois - 0.5)
        if por_volta > SEGUNDO_TRECHO_FOLGA * self._poupa(ctx) * c.normal:
            return None
        return box + 1, depois, por_volta

    def desliga(self, volta: int | None = None) -> None:
        if volta is not None and self.ativa:
            self.acabou_volta = volta
        self.paradas, self.comeca, self.tira_parada, self.resolvida = None, None, False, False

    def no_limite(self, ctx: RaceContext, use: float) -> None:
        if (ctx.laps_remaining() or 0.0) >= 2.0 and not ctx.choveu:
            self._liga(ctx, 0, use, tira=False)
            self.so_folga = True

    def depois_da_parada(self, ctx: RaceContext) -> Message | None:
        c = self.conta(ctx)
        self.recusada = True
        antes, desde, ja, ritmo = self.poupou, self.desde, self.comeca is None, self.ritmo
        self.antes_da_parada += max(antes, 0.0) if ja or self.resolvida else 0.0
        prometida, self.box_volta = self.box_volta, None
        chega_dito, self.disse_no_box = self.disse_no_box, False
        if c is None:
            self.desliga(ctx.laps_completed)
            return None
        if c.falta <= 0.1 * c.normal and chega_dito:
            self.liberou(ctx)
            return None
        if c.falta <= 0.1 * c.normal:
            return self._chega(ctx, c, "economia_chega_depois_da_parada")
        depois = self.para_chegar(ctx, c.falta, self.normal)
        if prometida is not None and prometida > ctx.laps_completed + 1:
            self.comeca = prometida
            return None
        if ja and antes > 0:
            self.total, self.desde, self.ritmo = c.falta + antes, desde, ritmo
        return depois or self.msg(ctx, "fim", "economia_depois_da_parada", Priority.ALTA, level=2, ttl=60,
                                  litros=N.litros(c.falta), por_volta=N.litros_por_volta(c.por_volta))

    def _sobra(self, ctx: RaceContext, c: Conta) -> float:
        return (ctx.frame.car.fuel_l or 0.0) - c.normal * c.voltas

    def _chega(self, ctx: RaceContext, c: Conta, frase: str) -> Message | None:
        self.liberou(ctx)
        return self.msg(ctx, "fim", frase, Priority.ALTA, level=2, ttl=60, sobra=N.litros(self._sobra(ctx, c)))

    def liberou(self, ctx: RaceContext) -> None:
        self.desliga(ctx.laps_completed)
        self.fuel.agora_chega_dito(ctx)
        self.pede_alto(ctx)

    def _litros_por_volta_no_baixo(self, ctx: RaceContext, c: Conta) -> float:
        baixas = self.fuel.consumo_no_mapa(ctx) if self.fuel is not None and self.fuel.mapa_baixo() else []
        if baixas and (medido := c.normal - statistics.median(baixas)) > NAO_POUPOU_PCT * c.normal:
            return medido
        taxa = self.taxa or 0.0
        return taxa if taxa >= NADA_POUPADO * self._poupa(ctx) * c.normal else self._poupa(ctx) * c.normal

    def _voltas_no_baixo(self, ctx: RaceContext, c: Conta) -> int:
        return max(math.ceil(c.falta / self._litros_por_volta_no_baixo(ctx, c) - 0.05), 1)

    def _parado_no_box(self, ctx: RaceContext) -> Message | None:
        f = ctx.frame
        cap, restam = f.car.fuel_capacity_l, self._restam(ctx)
        poupava = ctx.economizou or bool(ctx.laps and ctx.laps[-1].eco)
        if (self.falou_no_box or self.fuel is None or not self.fuel.fora_do_alto() or not cap or restam is None or restam < 2.0
                or f.flags.full_course_yellow or not (self.ativa or poupava) or ctx.choveu):
            return None
        self.falou_no_box, self.disse_no_box = True, False
        normal = self.normal or self.fuel.consumo_cheio(ctx) or 0.0
        tanque, certo = self._tanque_na_saida(ctx, cap)
        depois = max((self.paradas or 1) - 1, 0)
        from radiochefe.engineer.monitors.fuel import folga
        sobra = folga(normal) if certo else folga_no_fim(f.session.track_length)
        falta = normal * (restam + sobra) - tanque - depois * self._util(ctx, normal)
        if not normal:
            return None
        self.pede_alto(ctx)
        if falta <= 0.1 * normal:
            self.disse_no_box = True
            self.fuel.said_half_distance = True
            return self._no_box(ctx, "economia_no_box_alto")
        if falta / max(restam - SAIDA_VOLTAS - 0.5, 1.0) > self._poupa(ctx) * normal or depois:
            self.pediu_alto = None
            return self._no_box(ctx, "economia_no_box_saida")
        self.box_volta = ctx.laps_completed + 1 + SAIDA_VOLTAS
        return self._no_box(ctx, "economia_no_box_depois_baixo", volta=N.extenso(self.box_volta, feminino=True))

    def _tanque_na_saida(self, ctx: RaceContext, cap: float) -> tuple[float, bool]:
        agora, fuel = ctx.frame.car.fuel_l or 0.0, self.fuel
        if self.tanque_na_entrada is None or fuel.litros_ditos is None or ctx.frame.t - fuel.litros_ditos_t > PEDIDO_VALE_S:
            return cap, False
        return min(cap, max(agora, self.tanque_na_entrada + fuel.litros_ditos)), True

    def _no_box(self, ctx: RaceContext, frase: str, **valores: str) -> Message | None:
        m = self.msg(ctx, "mapa", frase, Priority.ALTA, level=2, ttl=25, **valores)
        if m is not None:
            m.still_valid = lambda: ctx.player is not None and ctx.player.pit_mode is not PitMode.NONE
        return m

    def litros(self, ctx: RaceContext) -> float | None:
        return self._falta(ctx, self.normal, 0) if self.paradas else None

    def pede_alto(self, ctx: RaceContext) -> None:
        if self.fuel is not None and self.fuel.fora_do_alto():
            self.pediu_alto = ctx.laps_completed + ctx.lap_fraction()

    def _lembra_do_alto(self, ctx: RaceContext) -> Message | None:
        if self.pediu_alto is None or ctx.laps_completed + ctx.lap_fraction() - self.pediu_alto < LEMBRA_ALTO_VOLTAS:
            return None
        use = self.normal or (self.fuel.per_lap(ctx) if self.fuel else None)
        if ctx.frame.flags.full_course_yellow:
            return None
        self.pediu_alto = None
        restam, falta = ctx.laps_remaining(), self.fuel.real_short(ctx, use) if self.fuel and use else None
        if (self.fuel is None or not self.fuel.fora_do_alto() or self.ja(ctx) or restam is None or restam < LEMBRA_ALTO_RESTAM
                or falta is not None and falta > 0 and not self.resolvida):
            return None
        return self.msg(ctx, "fim", "economia_lembra_alto", Priority.NORMAL, level=2, ttl=30)

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        if any(isinstance(e, ev.SessionReset) for e in events):
            self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or f.session.kind is not SessionKind.RACE or ctx.over or ctx.race_start_t is None:
            return []
        if any(isinstance(e, ev.PitExited) and e.fuel_added for e in events):
            self.falhou = False
            self.paradas = self.paradas - 1 if self.paradas else self.paradas
        if p.pit_mode is PitMode.NONE:
            self.tanque_na_entrada = f.car.fuel_l
        if p.pit_mode is PitMode.STOPPED:
            m = self._parado_no_box(ctx)
            return [m] if m else []
        if p.pit_mode is not PitMode.NONE:
            return []
        self.falou_no_box = False
        if self.ja(ctx) or self.fuel is not None and self.fuel.mapa_baixo():
            ctx.economizou = True
        out: list[Message | None] = []
        poupando = self.ja(ctx)
        chuva = ctx.choveu and (f.weather.rain or 0.0) >= CHUVA_POUPA
        if self.ativa and (chuva or (dano := self._dano_manda_parar(ctx))):
            era = not self.resolvida
            self.desliga()
            self.normal = 0.0
            if era and not chuva and dano:
                self.esquece_t = f.t
            elif era:
                out.append(self.msg(ctx, "fim", "economia_chuva", Priority.ALTA, level=2, ttl=60))
        if self.esquece_t is not None and f.t - self.esquece_t >= ESQUECE_ESPERA_S:
            self.esquece_t = None
            out.append(self.msg(ctx, "fim", "economia_dano", Priority.ALTA, level=2, ttl=60))
        out.append(self._safety_car(ctx))
        if any(isinstance(e, ev.LapCompleted) for e in events) and not f.flags.full_course_yellow:
            out.append(self._andamento(ctx) if self.ativa else self._sugere(ctx))
        if self.ja(ctx) and not any(out):
            out.append(self._nao_defende(ctx))
        falou = any(m and m.key == "economia.fim" for m in out)
        if falou and self.ja(ctx) and self.fuel is not None and not self.fuel.mapa_baixo():
            self.pediu_baixo = True
        if poupando and not self.ja(ctx) and any(out):
            self.pede_alto(ctx)
        elif not any(out):
            out.append(self._lembra_do_alto(ctx))
        return [m for m in out if m]

    def _safety_car(self, ctx: RaceContext) -> Message | None:
        t = ctx.frame.t
        if not ctx.frame.flags.full_course_yellow:
            if self.sc_desde is not None and self.ativa and not self.resolvida:
                self.comeca = max(self.comeca or 0, ctx.laps_completed + 1 + RELARGADA_VOLTAS)
                self.dito_volta = ctx.laps_completed
            if self.sc_desde is not None:
                self.relargou = ctx.laps_completed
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
        depois = self._depois_da_que_fica(ctx, c)
        self._liga(ctx, c.paradas, c.normal, tira=True)
        base = {"litros": N.litros(c.falta), "ganho": N.segundos(round(c.ganho_s)), "paradas": self._quantas(c.paradas),
                "antes": L(N.extenso(c.paradas + 1, True), N.extenso(c.paradas + 1))}
        if depois is not None:
            self.comeca, voltas, por_volta = depois
            return self.msg(ctx, "fim", "economia_tira_parada_depois", Priority.ALTA, level=2, ttl=60, **base,
                            por_volta=N.litros_por_volta(por_volta), voltas=N.voltas(voltas))
        mapa = not self.fuel.mapa_baixo()
        return self.msg(ctx, "fim", "economia_tira_parada" if mapa else "economia_tira_parada_ja_baixo", Priority.ALTA, level=2,
                        ttl=60, **base, por_volta=N.litros_por_volta(c.por_volta), voltas=N.voltas(max(c.voltas - 0.5, 1.0)))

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
        self._mede(ctx, c)
        pronto = 0.0 if self.so_folga else -0.1 * c.normal
        if c.falta <= pronto:
            era_ja = self.ja(ctx) and (self._poupado(ctx)[0] > 0 or self.poupou > 0 or (self.so_folga and self.fuel.mapa_baixo()))
            sobra = N.litros(self._sobra(ctx, c))
            no_alto = self.fuel.no_alto()
            total = N.litros(self.total)
            if self.paradas:
                self.resolvida = True
                frase = "economia_pronta_uma_parada_ja_alto" if no_alto else "economia_pronta_uma_parada"
                return self.msg(ctx, "fim", frase, Priority.ALTA, level=2, ttl=60,
                                paradas=self._quantas(self.paradas), total=total) if era_ja else None
            self.desliga(volta)
            self.fuel.agora_chega_dito(ctx)
            frase = "economia_pronta_ja_alto" if no_alto else "economia_pronta"
            return self.msg(ctx, "fim", frase, Priority.ALTA, level=2, ttl=60, sobra=sobra) if era_ja else None
        if self.resolvida:
            self.dito_volta = volta
            if c.falta < 0.3 * c.normal:
                return None
            self.resolvida = False
        if self.comeca is not None:
            if volta + 1 < self.comeca:
                self.dito_volta = volta
                return None
            if not self.paradas and c.falta <= 0.1 * c.normal:
                return self._chega(ctx, c, "economia_chega")
            self.comeca, self.dito_volta = None, volta
            self.desde, self.ritmo, self.total, self.poupou = volta, ctx.my_pace() or self.ritmo, max(c.falta, 0.0), 0.0
            _, voltas = self._quando_comecar(ctx, c.falta, c.normal)
            self.curta = voltas <= CURTA_VOLTAS
            return self.msg(ctx, "fim", "economia_agora" if not self.fuel.mapa_baixo() else "economia_agora_ja_baixo",
                            Priority.ALTA, level=2, ttl=60, litros=N.litros(c.falta), voltas=N.voltas(voltas))
        medido = self.medido_no_baixo(ctx, c)
        impossivel = c.por_volta > 1.25 * (medido if medido is not None else self._poupa(ctx) * c.normal)
        if self.tira_parada and self.paradas and impossivel:
            return self._nao_tira(ctx, "economia_deixa" if self.sem_poupar else "economia_nao_tira")
        if not self.paradas and ctx.session_rules.refuel_allowed is not False and self._nao_chega(ctx, c):
            self.desliga(volta)
            self.falhou = True
            self.poupa_pouco = medido is not None
            if self.poupa_pouco:
                self.fuel._mapa_calado = self.fuel.said_half_distance = True
            self.pede_alto(ctx)
            return None
        if self.curta is None:
            self.curta = self._quando_comecar(ctx, c.falta, c.normal)[1] <= CURTA_VOLTAS
        toda_volta = self.curta or self._grande(ctx)
        poupou, voltas = self._poupado(ctx)
        if voltas < (1 if toda_volta else 2) or c.voltas < 1.0:
            return None
        self.dito_volta = volta
        por_volta = self.taxa = poupou / voltas
        parou = self.fuel.no_alto() and self.poupou - por_volta * voltas >= 0.5
        if self.fuel.mapa_baixo() and por_volta < NAO_POUPOU_PCT * c.normal:
            return None
        if por_volta < (NADA_POUPADO * self._poupa(ctx) if parou else NAO_POUPOU_PCT) * c.normal:
            fecha = c.por_volta <= FECHA_FOLGADA * self._poupa(ctx) * c.normal
            if fecha and self.poupou >= 0.5 and not self.sem_poupar and not self.toleradas:
                self.toleradas = 1
                return None
            self.sem_poupar += 1
            if self.sem_poupar == 1 and self.poupou >= 0.5:
                return self._nao_pouparam(ctx, c, voltas)
            if self.sem_poupar == 2 and self.poupou >= 0.5:
                return self._insiste(ctx)
            if self.sem_poupar > (1 if self.tira_parada and self.paradas else LEMBRA_RELATOS):
                return None
            if self.tira_parada and self.paradas:
                return self.msg(ctx, "fim", "economia_ainda_da", Priority.ALTA, level=2, ttl=45,
                                por_volta=N.litros_por_volta(c.por_volta), paradas=self._quantas(self.paradas))
            return self.msg(ctx, "fim", "economia_nao_comecou", Priority.ALTA, level=2, ttl=45, litros=N.litros(c.falta),
                            por_volta=N.litros_por_volta(c.por_volta))
        self.sem_poupar = self.toleradas = 0
        if self.tira_parada and self.paradas and self.custo_por_litro(ctx) is not None:
            resta = self._ganho(ctx, c.falta, c.normal)
            if resta is not None and resta < 0:
                return self._nao_tira(ctx, "economia_nao_compensa")
        bom = por_volta >= 0.9 * c.por_volta
        faltam = N.quantidade(self._voltas_no_baixo(ctx, c), *L(("volta", "voltas"), ("more lap", "more laps")), True)
        mapa = (L(f"Mapa no baixo por mais umas {faltam}.", f"Map on low for about {faltam}.") if self.fuel.no_alto() else
                L(f"Continua com o mapa no baixo, mais umas {faltam}.", f"Keep the map on low for about {faltam}."))
        if bom and not self.veredito:
            self.veredito = True
            da = L(f"dá para fazer {self._quantas(self.paradas)}", f"we can do it with {self._quantas(self.paradas)}") \
                if self.paradas else L("dá até o fim", "we make the end")
            mapa = L(f"Desse jeito {da}. ", f"Like this {da}. ") + mapa
        return self.msg(ctx, "fim", "economia_no_caminho" if bom else "economia_pouca", Priority.ALTA, level=2, ttl=45, mapa=mapa,
                        dos=self._dos(self.poupou, self.total), por_volta=N.litros_por_volta(c.por_volta))

    def _nao_pouparam(self, ctx: RaceContext, c: Conta, voltas: int) -> Message | None:
        essas = (L("Essa volta não poupou", "That lap saved") if voltas == 1 else
                 L(f"Essas {N.extenso(voltas, True)} voltas não pouparam", f"Those {N.extenso(voltas)} laps saved"))
        mapa = (L("Fica no mapa baixo", "Stay on the low map") if self.fuel.mapa_baixo() else
                L("Volta para o mapa baixo", "Go back to the low map"))
        return self.msg(ctx, "fim", "economia_nada", Priority.ALTA, level=2, ttl=45, essas=essas,
                        litros=N.litros(c.falta), mapa=mapa, voltas=N.quantidade(self._voltas_no_baixo(ctx, c),
                                                                       *L(("volta", "voltas"), ("more lap", "more laps")), True))

    def _insiste(self, ctx: RaceContext) -> Message | None:
        pos, st = ctx.class_position(), self.strategy
        perde = st.posicoes_de_mais_uma_parada(ctx) if st is not None else 0
        if pos is None or not perde or ctx.session_rules.refuel_allowed is False:
            return None
        return self.msg(ctx, "fim", "economia_insiste", Priority.ALTA, level=2, ttl=45,
                        quantas=N.quantidade(perde, *L(("posição", "posições"), ("place", "places")), True))

    def medido_no_baixo(self, ctx: RaceContext, c: Conta) -> float | None:
        if self.fuel is None or not self.fuel.mapa_baixo():
            return None
        voltas = self.fuel.consumo_no_mapa(ctx)
        if len(voltas) < (1 if self._grande(ctx) else VEREDITO_VOLTAS):
            return None
        return max(c.normal - statistics.median(voltas), 0.0)

    def _nao_chega(self, ctx: RaceContext, c: Conta) -> bool:
        falta = c.falta - folga_no_fim(ctx.frame.session.track_length) * c.normal
        if falta <= 0:
            return False
        if self.taxa is not None and c.voltas <= PERTO_DO_FIM and falta > max(self.taxa, 0.0) * c.voltas:
            return True
        medido = self.medido_no_baixo(ctx, c)
        if medido is not None:
            return falta / max(c.voltas, 0.5) > max(ALIVIA_MAIS * medido, medido + 0.01 * c.normal)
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
        nome = ctx.nome_de(c) or L("O de trás", "The car behind")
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
            return L(f" Já poupamos o bastante para fazer {self._quantas(self.paradas)}: ",
                     f" We've saved enough for {self._quantas(self.paradas)}: ") + self._mapa_livre()
        if c is not None and self.paradas == 0 and c.falta <= -0.1 * c.normal:
            sobra = N.litros(self._sobra(ctx, c))
            junto = (L("Somando com o que poupamos antes da parada, já temos", "Counting what we saved before the stop, we have")
                     if self.antes_da_parada >= 0.5 else L("Já temos", "We have"))
            return L(f" {junto} combustível até o fim, com {sobra} de folga: ",
                     f" {junto} the fuel to finish, with {sobra} to spare: ") + self._mapa_livre()
        if c is not None and c.falta > -0.1 * c.normal:
            falta, por_volta = N.litros(c.falta), N.litros_por_volta(c.por_volta)
            if self.comeca is not None:
                quando = N.na_volta(self.comeca, ctx.laps_completed + 1)
                return L(f" Falta poupar {falta}, mas não agora: mapa no alto por enquanto, e {quando} a gente põe no baixo.",
                         f" We need to save {falta}, but not now: high map for the moment, and we go to low {quando}.")
            if self.sem_poupar and self.paradas:
                return L(f" Economizando {por_volta} por volta, ainda dá para fazer {self._quantas(self.paradas)}.",
                         f" Saving {por_volta} a lap, we can still do it with {self._quantas(self.paradas)}.")
            self._mede(ctx, c)
            ja = (L(f" Já poupamos {self._dos(self.poupou, self.total)}.", f" We've saved {self._dos(self.poupou, self.total)}.")
                  if self.poupou >= 0.4 else L(f" Ainda não poupamos nada dos {N.litros(self.total)}.",
                                               f" We haven't saved any of the {N.litros(self.total)} yet."))
            medido = self.medido_no_baixo(ctx, c)
            if medido is not None and self._nao_chega(ctx, c):
                return ja + L(f" Desse jeito não dá: o mapa baixo poupa {N.litros_por_volta(medido)} por volta, e precisava de"
                              f" {por_volta}. Volta para o mapa alto, que vamos ter que parar de novo.",
                              f" Like this we won't make it: the low map saves {N.litros_por_volta(medido)} a lap, and we'd need"
                              f" {por_volta}. Go back to the high map, we'll have to stop again.")
            if medido is None and self.fuel.mapa_baixo():
                ja += L(" Com duas voltas no mapa baixo eu te digo se vai dar.",
                        " After two laps on the low map I'll tell you if we'll make it.")
            n = self._voltas_no_baixo(ctx, c)
            if self.poupou >= 0.4 and n <= c.voltas - 1.0:
                fica = L("Volta para o mapa baixo por", "Go back to the low map for") if self.fuel.no_alto() else \
                    L("Fica no mapa baixo mais", "Keep the map on low for")
                return ja + L(f" {fica} {N.quantidade(n, 'volta', 'voltas', True)}, e depois pode subir para o alto.",
                              f" {fica} {N.quantidade(n, 'more lap', 'more laps')}, then you can go to high.")
            return ja + L(f" Falta poupar {falta} para {self._objetivo()}, {por_volta} por volta.",
                          f" {falta[0].upper()}{falta[1:]} still to save to {self._objetivo()}, {por_volta} a lap.")
        if c is None and ctx.laps_completed >= 2 and (s := self.tirar_parada(ctx)) is not None:
            return L(f" Economizando {N.litros_por_volta(s.por_volta)} por volta, dá para fazer {self._quantas(s.paradas)}, e a"
                     f" gente ganha uns {N.segundos(round(s.ganho_s))}.",
                     f" Saving {N.litros_por_volta(s.por_volta)} a lap, we can do it with {self._quantas(s.paradas)}, and gain"
                     f" about {N.segundos(round(s.ganho_s))}.")
        if c is None and ctx.laps_completed >= 2 and (litros := self._quase_da(ctx)) is not None:
            return L(f" Tirar uma parada não dá: teria que poupar {N.litros_por_volta(litros)} por volta.",
                     f" Dropping a stop won't work: we'd have to save {N.litros_por_volta(litros)} a lap.")
        return ""

    def _mapa_livre(self) -> str:
        return (L("continua no mapa alto.", "stay on the high map.") if self.fuel is not None and self.fuel.no_alto() else
                L("pode voltar para o mapa alto.", "you can go back to the high map."))

    def liberado(self, ctx: RaceContext) -> bool:
        c = self.conta(ctx)
        return c is not None and self.paradas == 0 and c.falta <= -0.1 * c.normal

    def plano(self, ctx: RaceContext, quando: str) -> str | None:
        c = self.conta(ctx)
        if c is None or not self.tira_parada or not self.paradas or self.comeca is not None:
            return None
        meu = len(ctx.rival_stops.get(ctx.player.index, ())) if ctx.player else 0
        meu = max(meu, ctx.stops_done) + self.paradas
        deles = self.strategy.rivais_param(ctx) if self.strategy is not None else None
        mais = deles is not None and deles > meu
        partes = [L("Estamos economizando combustível para fazer uma parada a menos" + (" que os rivais." if mais else "."),
                    "We're saving fuel to make one stop fewer" + (" than the rivals." if mais else "."))]
        self._mede(ctx, c)
        pronto = self.resolvida or c.falta <= -0.1 * c.normal
        if pronto:
            partes.append(L("Já poupamos o que precisava: ", "We've saved what we needed: ") + self._mapa_livre())
        elif self.poupou >= 0.4:
            n = N.quantidade(self._voltas_no_baixo(ctx, c), *L(("volta", "voltas"), ("more lap", "more laps")), True)
            fica = L("Volta para o mapa baixo por", "Go back to the low map for") if self.fuel.no_alto() else \
                L("Fica com o mapa no baixo mais", "Keep the map on low for")
            partes.append(L(f"Já poupamos {self._dos(self.poupou, self.total)} que precisamos para chegar com folga."
                            f" {fica} {n}, e depois pode subir para o alto.",
                            f"We've saved {self._dos(self.poupou, self.total)} we need to finish with some to spare. {fica} {n},"
                            " then you can go to high."))
        else:
            falta, por_volta = N.litros(c.falta), N.litros_por_volta(c.por_volta)
            partes.append(L(f"Precisamos poupar {falta}, {por_volta} por volta, com o mapa no baixo.",
                            f"We need to save {falta}, {por_volta} a lap, with the map on low."))
        if self.paradas == 1:
            partes.append(L(f"Só falta uma parada, {quando}, enchendo o tanque" + (
                f"; os rivais devem fazer {N.extenso(deles, True)} na corrida." if mais else "."),
                f"Just one stop to go, {quando}, filling the tank" + (
                f"; the rivals should make {N.extenso(deles)} in the race." if mais else ".")))
        else:
            partes.append(L(f"Ainda são {N.extenso(self.paradas, True)} paradas, a próxima {quando}, enchendo o tanque.",
                            f"Still {N.extenso(self.paradas)} stops, the next one {quando}, filling the tank."))
        return " ".join(partes)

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
