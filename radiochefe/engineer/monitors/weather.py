from __future__ import annotations

import statistics

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase

NIVEIS = [(0.0, "seco"), (0.1, "garoa"), (0.25, "chuva"), (0.35, "forte")]
SECO_ABAIXO = 0.02
HYST = 0.02
STABLE_S = 10.0
NOMES = {"seco": "seco", "garoa": "garoa", "chuva": "chuva", "forte": "chuva forte"}
NOMES_EN = {"seco": "dry", "garoa": "drizzle", "chuva": "rain", "forte": "heavy rain"}
WET_TYRE_WORDS = ("chuva", "wet", "rain", "intermedi", "molhad")
SLICK_IN_RAIN_S = 60.0
WETS_ON_DRY_S = 180.0
RIVAIS_NO_BOX = 3
RIVAIS_NO_BOX_S = 120.0
GANHO_TROCA_S = 1.5
PERDA_TROCA_S = 2.0
CUSTO_PARADA_S = 40.0
VOLTA_FORA_PCT = 1.12
BOX_MAX = 2
BOX_REPETE_VOLTAS = 2
SLICK_MIN_VOLTAS = 4
COOL_DROP_C = 8.0
HEAT_RISE_C = 10.0
TEMP_GAP_S = 600.0
TEMP_MAX_SAID = 2
TEMP_SETTLE_S = 30.0


def nivel(rain: float, atual: str | None = None) -> str:
    out = "seco"
    for lim, nome in NIVEIS:
        if rain >= lim:
            out = nome
    if atual is not None and out != atual:
        idx = [n for _, n in NIVEIS]
        lim_atual = NIVEIS[idx.index(atual)][0] if atual != "garoa" else SECO_ABAIXO + HYST
        lim_prox = NIVEIS[idx.index(atual) + 1][0] if idx.index(atual) + 1 < len(NIVEIS) else 9
        if lim_atual - HYST < rain < lim_prox + HYST:
            return atual
    return out


def pneu_de_chuva(compound: str | None) -> bool | None:
    if not compound:
        return None
    c = compound.lower()
    return any(w in c for w in WET_TYRE_WORDS)


def nome_da_chuva(rain: float) -> str:
    if rain <= SECO_ABAIXO:
        return L("Sem chuva", "No rain")
    if rain < NIVEIS[1][0]:
        return L("Quase sem chuva, só uns pingos", "Barely any rain, just a few drops")
    lv = nivel(rain)
    return {"garoa": L("Chuva fina", "Light rain"), "chuva": L("Chuva moderada", "Moderate rain")}.get(
        lv, L("Chuva forte", "Heavy rain"))


class WeatherMonitor(Monitor):
    name = "clima"

    def reset(self) -> None:
        self.level: str | None = None
        self.cand: str | None = None
        self.cand_since: float | None = None
        self.raining_since: float | None = None
        self.dry_since: float | None = None
        self.slick_said = False
        self.wets_said = False
        self.foi_ao_box: dict[int, float] = {}
        self.volta_do_box: dict[int, int] = {}
        self.box_ditos = 0
        self.box_volta = -99
        self.segura_dito = False
        self.temp_ref: float | None = None
        self.temp_first_t: float | None = None
        self.temp_said_t = -1e9
        self.temp_said = 0

    def __init__(self, phrases) -> None:
        super().__init__(phrases)
        self.reset()

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or ctx.over or f.session.phase is SessionPhase.MENU:
            return []
        t = f.t
        out: list[Message | None] = []
        rain = f.weather.rain
        if rain is not None:
            out += self._chuva(ctx, t, rain)
            troca = self._vale_trocar(ctx, t, any(isinstance(e, ev.LapCompleted) for e in events))
            out += [troca] if troca else self._pneu(ctx, t)
        tc = f.weather.track_c
        if tc is not None and f.in_car:
            out += self._temperatura(ctx, t, tc)
        return out

    def _chuva(self, ctx: RaceContext, t: float, rain: float) -> list[Message | None]:
        lv = nivel(rain, self.level)
        if lv in ("chuva", "forte"):
            self.raining_since = self.raining_since if self.raining_since is not None else t
            self.dry_since = None
        elif lv == "seco":
            self.dry_since = self.dry_since if self.dry_since is not None else t
            self.raining_since = None
        else:
            self.raining_since = None
            self.dry_since = None
        if self.level is None:
            self.level = lv
            return []
        if lv == self.level:
            self.cand = self.cand_since = None
            return []
        if lv != self.cand:
            self.cand, self.cand_since = lv, t
            return []
        if t - self.cand_since < STABLE_S:
            return []
        antes, self.level = self.level, lv
        self.cand = self.cand_since = None
        if "seco" in (antes, lv):
            self.foi_ao_box, self.volta_do_box = {}, {}
            self.box_ditos, self.box_volta, self.segura_dito = 0, -99, False
        ordem = [n for _, n in NIVEIS]
        if antes == "seco":
            frase = "chuva_comecou"
        elif lv == "seco":
            frase = "chuva_parou"
        elif ordem.index(lv) > ordem.index(antes):
            frase = "chuva_aumentou"
        else:
            frase = "chuva_diminuiu"
        if frase in ("chuva_comecou", "chuva_aumentou"):
            self.slick_said = False
        else:
            self.wets_said = False
        prio = Priority.ALTA if frase in ("chuva_comecou", "chuva_aumentou") else Priority.NORMAL
        return [self.msg(ctx, "chuva", frase, prio, level=2, ttl=30, nivel=L(NOMES[lv], NOMES_EN[lv]))]

    def troca_de_tipo(self, ctx: RaceContext) -> str | None:
        p = ctx.player
        wet = pneu_de_chuva(p.tyre_compound) if p else None
        if wet is None or self.level is None:
            return None
        if not wet:
            return "chuva" if self.level in ("chuva", "forte") else None
        if self.level != "seco":
            return None
        left = ctx.laps_remaining()
        secando_ha = ctx.frame.t - self.dry_since if self.dry_since is not None else 0.0
        return "slick" if left is None or left >= SLICK_MIN_VOLTAS or secando_ha >= WETS_ON_DRY_S else None

    def ganho_de_quem_trocou(self, ctx: RaceContext) -> float | None:
        f, p = ctx.frame, ctx.player
        minhas = [lap.time for lap in ctx.laps[-1:] if lap.time and not lap.pit and lap.green and not lap.first]
        fora, trocou = list(minhas), []
        for c in field.class_cars(f, p.car_class):
            if c.is_player or c.pit_mode is not PitMode.NONE or not field.running(c):
                continue
            laps = ctx.rival_laps.get(c.index, [])
            if not laps or laps[-1][2] or laps[-1][0] <= 1 or c.laps_completed - laps[-1][0] > 1:
                continue
            if c.index not in self.foi_ao_box:
                fora.append(laps[-1][1])
            elif laps[-1][0] > self.volta_do_box[c.index] + 1:
                trocou.append(laps[-1][1])
        if not fora or not trocou:
            return None
        fora = [x for x in fora if x <= min(fora) * VOLTA_FORA_PCT]
        trocou = [x for x in trocou if x <= min(trocou) * VOLTA_FORA_PCT]
        return statistics.median(fora) - statistics.median(trocou)

    def _vale_trocar(self, ctx: RaceContext, t: float, volta: bool) -> Message | None:
        f, p = ctx.frame, ctx.player
        if f.session.kind is not SessionKind.RACE or f.session.phase is not SessionPhase.GREEN or self.level is None:
            return None
        for c in field.class_cars(f, p.car_class):
            if not c.is_player and c.pit_mode is PitMode.STOPPED and c.index not in self.foi_ao_box:
                self.foi_ao_box[c.index], self.volta_do_box[c.index] = t, c.laps_completed
        wet = pneu_de_chuva(p.tyre_compound)
        left = ctx.laps_remaining()
        if wet is None or p.pit_mode is not PitMode.NONE or left is None or left <= 2 or wet == (self.level != "seco"):
            return None
        pode = self.box_ditos < BOX_MAX and ctx.laps_completed - self.box_volta >= BOX_REPETE_VOLTAS
        ganho = self.ganho_de_quem_trocou(ctx) if volta else None
        paga = ganho is not None and ganho >= GANHO_TROCA_S and ganho * (left - 1) > CUSTO_PARADA_S
        frase, dados = None, {}
        if pode and paga:
            frase = "troca_para_slick" if wet else "troca_para_chuva_rivais"
            dados = {"ganho": N.quantidade(max(round(ganho), 1), L("segundo", "second"), L("segundos", "seconds"))}
        elif pode and not wet and self.level == "forte":
            frase = "troca_para_chuva"
        elif (pode and not wet and self.level == "chuva"
              and sum(1 for x in self.foi_ao_box.values() if t - x <= RIVAIS_NO_BOX_S) >= RIVAIS_NO_BOX):
            frase = "troca_para_chuva_todos"
        if frase:
            self.box_ditos, self.box_volta = self.box_ditos + 1, ctx.laps_completed
            self.slick_said = self.wets_said = True
            return self.msg(ctx, "troca", frase, Priority.ALTA, level=1, ttl=40, **dados)
        if ganho is not None and ganho <= -PERDA_TROCA_S and not self.segura_dito and not wet:
            self.segura_dito = True
            return self.msg(ctx, "troca", "segura_de_slick", Priority.ALTA, level=2, ttl=40,
                            perda=N.quantidade(round(-ganho), L("segundo", "second"), L("segundos", "seconds")))
        return None

    def _pneu(self, ctx: RaceContext, t: float) -> list[Message | None]:
        wet = pneu_de_chuva(ctx.player.tyre_compound)
        if wet is None:
            return []
        if (wet is False and not self.slick_said and self.raining_since is not None
                and t - self.raining_since >= SLICK_IN_RAIN_S):
            self.slick_said = True
            return [self.msg(ctx, "pneu", "chuva_de_slick", Priority.ALTA, level=2, ttl=30,
                             nivel=L(NOMES[self.level or "chuva"], NOMES_EN[self.level or "chuva"]))]
        if (wet is True and not self.wets_said and self.dry_since is not None
                and t - self.dry_since >= WETS_ON_DRY_S):
            self.wets_said = True
            return [self.msg(ctx, "pneu", "seco_de_chuva", Priority.NORMAL, level=2, ttl=30)]
        return []

    def _temperatura(self, ctx: RaceContext, t: float, tc: float) -> list[Message | None]:
        if self.temp_first_t is None:
            self.temp_first_t = t
        if self.temp_ref is None:
            if t - self.temp_first_t >= TEMP_SETTLE_S:
                self.temp_ref = tc
            return []
        diff = tc - self.temp_ref
        if self.temp_said >= TEMP_MAX_SAID or t - self.temp_said_t < TEMP_GAP_S:
            return []
        if diff <= -COOL_DROP_C or diff >= HEAT_RISE_C:
            self.temp_said_t, self.temp_said = t, self.temp_said + 1
        if diff <= -COOL_DROP_C:
            self.temp_ref = tc
            return [self.msg(ctx, "aderencia", "pista_esfriou", Priority.NORMAL, level=3, ttl=60,
                             graus=N.extenso(round(-diff)), temp=N.extenso(round(tc)))]
        if diff >= HEAT_RISE_C:
            self.temp_ref = tc
            return [self.msg(ctx, "aderencia", "pista_esquentou", Priority.NORMAL, level=3, ttl=60,
                             graus=N.extenso(round(diff)), temp=N.extenso(round(tc)))]
        return []
