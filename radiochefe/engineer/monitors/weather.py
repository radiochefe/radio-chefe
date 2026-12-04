from __future__ import annotations

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import SessionPhase

NIVEIS = [(0.0, "seco"), (0.04, "garoa"), (0.25, "chuva"), (0.6, "forte")]
HYST = 0.02
STABLE_S = 10.0
NOMES = {"seco": "seco", "garoa": "garoa", "chuva": "chuva", "forte": "chuva forte"}
NOMES_EN = {"seco": "dry", "garoa": "drizzle", "chuva": "rain", "forte": "heavy rain"}
WET_TYRE_WORDS = ("chuva", "wet", "rain", "intermedi", "molhad")
SLICK_IN_RAIN_S = 60.0
WETS_ON_DRY_S = 180.0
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
        lim_atual = NIVEIS[idx.index(atual)][0]
        lim_prox = NIVEIS[idx.index(atual) + 1][0] if idx.index(atual) + 1 < len(NIVEIS) else 9
        if lim_atual - HYST < rain < lim_prox + HYST:
            return atual
    return out


def pneu_de_chuva(compound: str | None) -> bool | None:
    if not compound:
        return None
    c = compound.lower()
    return any(w in c for w in WET_TYRE_WORDS)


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
            out += self._pneu(ctx, t)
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
