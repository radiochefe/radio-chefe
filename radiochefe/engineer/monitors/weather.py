from __future__ import annotations

import statistics
from collections.abc import Callable

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field, weather_plan
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase

NIVEIS = [(0.0, "seco"), (0.2, "garoa"), (0.28, "chuva"), (0.36, "forte")]
TEMPESTADE = 0.5
SECO_ABAIXO = 0.02
CHEGANDO_S = 5.0
CHEGANDO_SUBIU = 0.01
HYST = 0.02
PAROU_PELA_CHUVA_S = 150.0
STABLE_S = 10.0
NOMES = {"seco": "seco", "garoa": "chuva fina", "chuva": "chuva", "forte": "chuva forte"}
NOMES_EN = {"seco": "dry", "garoa": "drizzle", "chuva": "rain", "forte": "heavy rain"}
WET_TYRE_WORDS = ("chuva", "wet", "rain", "intermedi", "molhad")
SLICK_IN_RAIN_S = 60.0
WETS_ON_DRY_S = 180.0
RIVAIS_NO_BOX = 3
RIVAIS_NO_BOX_S = 120.0
TROCA_CHUVA, TROCA_TARDE = 0.30, 0.36
SOBE_JANELA_S, SOBE_MIN_S = 90.0, 40.0
ORDEM_ATE_O_BOX = 0.5
GANHO_TROCA_S = 1.5
PERDA_TROCA_S = 2.0
CUSTO_PARADA_S = 40.0
SLICK_PERDENDO_PCT = 1.045
CHUVA_PASSOU_C, CHUVA_QUENTE_C = 50.0, 62.0
CHUVA_ESFRIOU_C = 46.0
SECANDO_S = 10.0
ESFRIA_VOLTAS = 3
SUBIU_VOLTAS, SUBIU_C = 3, 10.0
AMARELANDO = 100.0
COR_VALE_S = 10.0
TODOS_TROCOU, TODOS_FORA = 3, 2
JA_VEM_S = 90.0
PRIMEIROS_PINGOS = 0.1
FINA_AVISA = 0.08
PINGOS = 0.15
SAIU_DO_BOX_S = 120.0
SLICK_SECANDO_PCT = 0.03
ACOMPANHA_VOLTAS = 2
ACOMPANHA_MUDOU_S = 1.0
ACOMPANHA_IGUAL_S = 0.5
VOLTA_FORA_PCT = 1.12
BOX_MAX = 2
BOX_REPETE_VOLTAS = 2
SLICK_MIN_VOLTAS = 4
COOL_DROP_C = 8.0
HEAT_RISE_C = 10.0
TEMP_GAP_S = 600.0
TEMP_MAX_SAID = 2
VIRADA_AVISO_S = 75.0
VIRADA_FIM_S = 60.0
RAPIDO_JANELA_S, RAPIDO_C = 300.0, 4.0
RAPIDO_GAP_S = 240.0
PISTA_MORNA_C = 25.0
RAPIDO_MAX = 6
PISTA_GUARDA_S = 30.0
PISTA_COMPARA_S = 600.0
PISTA_LARGADA_S = 1200.0
PISTA_CHUVA_S = 1800.0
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


def media_de_chuva(ctx: RaceContext) -> float | None:
    f, p = ctx.frame, ctx.player
    if f is None or p is None or not pneu_de_chuva(p.tyre_compound) or len(f.car.tyres or ()) != 4:
        return None
    temps = [w.temp_c for w in f.car.tyres if w.temp_c is not None]
    return sum(temps) / 4 if len(temps) == 4 else None


def nome_do_nivel(lv: str, rain: float) -> str:
    if lv == "forte" and rain >= TEMPESTADE:
        return L("tempestade", "a storm")
    return L(NOMES[lv], NOMES_EN[lv])


def nome_da_chuva(rain: float) -> str:
    if rain <= SECO_ABAIXO:
        return L("Sem chuva", "No rain")
    if rain < PINGOS:
        return L("Quase sem chuva, só uns pingos", "Barely any rain, just a few drops")
    if rain >= TEMPESTADE:
        return L("Tempestade", "Storm")
    lv = nivel(max(rain, NIVEIS[1][0]))
    return {"garoa": L("Chuva fina", "Light rain"), "chuva": L("Chuva moderada", "Moderate rain")}.get(
        lv, L("Chuva forte", "Heavy rain"))


class WeatherMonitor(Monitor):
    name = "clima"

    def reset(self) -> None:
        self.chuva_t: list[tuple[float, float]] = []
        self.andou_s, self.visto_t = 0.0, None
        self.tipo_pneu: bool | None = None
        self.plano_falta = False
        self.level: str | None = None
        self.menor_no_seco: float | None = None
        self.subindo_desde: float | None = None
        self.subindo_de = 0.0
        self.outros_box: dict[int, int] = {}
        self.chegando = False
        self.chegando_desde: float | None = None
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
        self.acompanha: tuple[int, float] | None = None
        self.quente_desde: float | None = None
        self.secando = False
        self.secando_dito = False
        self.voltas_c: list[float] = []
        self.soma_c = [0.0, 0.0]
        self.tracado_dito = False
        self.passou_dito = False
        self.esfriou, self.pneu_volta = False, 0
        self.saiu_do_box: float | None = None
        self.vai_engrossar_dito, self.vai_engrossar_volta = False, -99
        self.chuva_volta: int | None = None
        self.serve_dito = False
        self.so_voce = False
        self.temp_ref: float | None = None
        self.temp_first_t: float | None = None
        self.temp_said_t = -1e9
        self.temp_said = 0
        self.molhou = False
        self.pneu_antes: bool | None = None
        self.temps: list[tuple[float, float]] = []
        self.pista: list[tuple[float, float]] = []
        self.pista_virou: tuple[float, float] | None = None
        self.era_noite: bool | None = None
        self.sol_virou: tuple[float, float, str] | None = None
        self.rapido_ditas = 0
        self.virada_dita: tuple[str, int] | None = None

    def __init__(self, phrases) -> None:
        super().__init__(phrases)
        self.strategy = None
        self.plano_do_clima: Callable[[], str] = lambda: ""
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
            self.andou_s += 0.0 if f.paused or self.visto_t is None else min(max(t - self.visto_t, 0.0), 1.0)
            self.visto_t = t
            if not self.chuva_t or self.andou_s - self.chuva_t[-1][0] >= 5.0:
                self.chuva_t = [x for x in self.chuva_t if self.andou_s - x[0] <= SOBE_JANELA_S] + [(self.andou_s, rain)]
            out += self._chuva(ctx, t, rain)
            out.append(self._chegando(ctx, t, rain))
            out.append(self._plano_novo(ctx, events))
            troca = self._vale_trocar(ctx, t, any(isinstance(e, ev.LapCompleted) for e in events))
            secou = self._pista_secando(ctx, t, any(isinstance(e, ev.LapCompleted) for e in events))
            volta = any(isinstance(e, ev.LapCompleted) for e in events)
            segue = None if secou or troca or not volta else self._acompanha(ctx)
            out += [secou] if secou else [troca] if troca else [segue] if segue else self._pneu(ctx, t)
        tc = f.weather.track_c
        if tc is not None and f.in_car:
            if not self.pista or t - self.pista[-1][0] >= PISTA_GUARDA_S:
                self.pista = [x for x in self.pista if t - x[0] <= PISTA_COMPARA_S + PISTA_GUARDA_S] + [(t, tc)]
            noite = ctx.day.noite() if ctx.day.proxima() is not None and not ctx.joined_late else None
            if noite is not None and self.era_noite is not None and noite != self.era_noite:
                self.sol_virou = (t, tc, "noite" if noite else "dia")
            self.era_noite = noite
            virada = self._virada(ctx, t, tc)
            out += [virada] if virada is not None else self._temperatura(ctx, t, tc)
        return out

    def pista_mudou(self, ctx: RaceContext) -> tuple[float, str] | None:
        f = ctx.frame
        if f is None or f.weather.track_c is None:
            return None
        t, agora = f.t, f.weather.track_c
        marcos: list[tuple[float, float, str, float]] = []
        if ctx.race_start_t is not None and ctx.track_temp_at_start is not None:
            marcos.append((ctx.race_start_t, ctx.track_temp_at_start, "largada", PISTA_LARGADA_S))
        if self.sol_virou is not None:
            marcos.append((*self.sol_virou, PISTA_LARGADA_S))
        if self.pista_virou is not None:
            seco = self.level == "seco"
            marcos.append((*self.pista_virou, "parou" if seco else "chuva", PISTA_COMPARA_S if seco else PISTA_CHUVA_S))
        if marcos:
            quando, graus, qual, vale = max(marcos)
            if t - quando < vale:
                return agora - graus, qual
        antiga = next((c for x, c in self.pista if t - x <= PISTA_COMPARA_S + PISTA_GUARDA_S), None)
        if antiga is None or t - self.pista[0][0] < PISTA_COMPARA_S - PISTA_GUARDA_S:
            return None
        return agora - antiga, "minutos"

    def _chuva(self, ctx: RaceContext, t: float, rain: float) -> list[Message | None]:
        lv = nivel(rain, self.level)
        self.molhou = (self.molhou or lv != "seco" or ctx.frame is not None and ctx.frame.session.kind is SessionKind.RACE
                       and weather_plan.larga_molhada(ctx))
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
        if lv in ("seco", "garoa"):
            self.chuva_volta, self.vai_engrossar_dito = None, False
        elif self.chuva_volta is None:
            self.chuva_volta = ctx.laps_completed
        self.cand = self.cand_since = None
        if "seco" in (antes, lv):
            self.outros_box = {}
            tc = ctx.frame.weather.track_c if ctx.frame else None
            self.pista_virou = (t, tc) if tc is not None else None
        if "seco" in (antes, lv):
            desde = self.chegando_desde if antes == "seco" and self.chegando else None
            if desde is None:
                self.foi_ao_box, self.volta_do_box = {}, {}
            else:
                desde = max(desde, t - PAROU_PELA_CHUVA_S)
                fica = {i for i, x in self.foi_ao_box.items() if x >= desde}
                if ctx.player is None or 2 * len(fica) < len(field.class_cars(ctx.frame, ctx.player.car_class)) - 1:
                    fica = set()
                self.foi_ao_box = {i: x for i, x in self.foi_ao_box.items() if i in fica}
                self.volta_do_box = {i: v for i, v in self.volta_do_box.items() if i in fica}
            self.segura_dito = self.serve_dito = False
            if not self.secando_dito:
                self.box_ditos, self.box_volta = 0, -99
        ordem = [n for _, n in NIVEIS]
        if antes == "seco":
            frase = "chuva_comecou"
        elif lv == "seco":
            if self.secando_dito:
                return []
            wet = pneu_de_chuva(ctx.player.tyre_compound) if ctx.player is not None else None
            frase = "chuva_parou" if wet is not False else "chuva_parou_de_slick"
        elif ordem.index(lv) > ordem.index(antes):
            frase = "chuva_aumentou"
        else:
            frase = "chuva_diminuiu"
        if frase in ("chuva_comecou", "chuva_aumentou"):
            self.slick_said = False
        else:
            self.wets_said = False
        prio = Priority.ALTA if frase in ("chuva_comecou", "chuva_aumentou") else Priority.NORMAL
        diz = lv != "chuva"
        nome = nome_do_nivel(lv, rain)
        if frase == "chuva_aumentou":
            nome = L(f": já é {nome}", f": it's {nome} now") if diz else ""
        elif frase == "chuva_diminuiu":
            nome = L(f": {nome} agora", f": {nome} now") if diz else L(" um pouco", " a little")
        return [self.msg(ctx, "chuva", frase, prio, level=2, ttl=30, nivel=nome)]

    def _plano_novo(self, ctx: RaceContext, events: list[ev.Event]) -> Message | None:
        f, p = ctx.frame, ctx.player
        if f is None or p is None or f.session.kind is not SessionKind.RACE:
            self.tipo_pneu, self.plano_falta = None, False
            return None
        wet = pneu_de_chuva(p.tyre_compound)
        if wet is not None:
            if self.tipo_pneu is not None and wet != self.tipo_pneu:
                self.plano_falta = True
            self.tipo_pneu = wet
        volta = next((e for e in events if isinstance(e, ev.LapCompleted)), None)
        if not self.plano_falta or volta is None or volta.pit or ctx.over or p.pit_mode is not PitMode.NONE:
            return None
        texto = self.plano_do_clima()
        if not texto:
            return None
        self.plano_falta = False
        return self.msg(ctx, "plano", "rival_resposta", Priority.NORMAL, level=2, ttl=60, texto=texto)

    def _chegando(self, ctx: RaceContext, t: float, rain: float) -> Message | None:
        if self.level != "seco":
            self.menor_no_seco, self.subindo_desde, self.chegando = None, None, False
            return None
        if self.menor_no_seco is None or rain < self.menor_no_seco:
            self.menor_no_seco = rain
        if rain <= 0.001:
            self.chegando, self.chegando_desde = False, None
        if self.chegando:
            return None
        if not CHEGANDO_SUBIU <= rain - self.menor_no_seco or rain >= NIVEIS[1][0]:
            self.subindo_desde = None
            return None
        if self.subindo_desde is None:
            self.subindo_desde, self.subindo_de = t, rain
        if t - self.subindo_desde < CHEGANDO_S:
            return None
        fina = weather_plan.so_chuva_fina(ctx) and self.de_slick(ctx)
        if fina and rain < FINA_AVISA:
            return None
        self.chegando, self.chegando_desde = True, t
        if fina:
            return self.msg(ctx, "chegando", "chuva_fina_chegando", Priority.NORMAL, level=2, ttl=40)
        segura = self.strategy is not None and self.strategy.da_para_segurar(ctx)
        por_s = (rain - self.subindo_de) / (t - self.subindo_desde)
        logo = por_s > 0 and (PINGOS - rain) / por_s <= JA_VEM_S
        frase = ("chuva_ja_vem" if logo else "chuva_chegando") + ("_parada" if segura else "")
        falta = segura and self.strategy.fuel.obrigatoria_pendente(ctx)
        m = self.msg(ctx, "chegando", frase, Priority.ALTA, level=2, ttl=40,
                     **({"obrigatoria": L(" e já cumpre a obrigatória", " and that's the mandatory stop done")
                         if falta else ""} if segura else {}))
        if m is not None:
            m.still_valid = lambda: self.chegando
        return m

    def de_slick(self, ctx: RaceContext) -> bool:
        return pneu_de_chuva(ctx.player.tyre_compound if ctx.player else None) is False

    def vai_chamar(self, ctx: RaceContext) -> bool:
        return (self.vai_engrossar_dito and self.box_ditos == 0 and self.de_slick(ctx) and self.level != "seco"
                and ctx.laps_completed - self.vai_engrossar_volta <= 1)

    def todos_vao_parar(self, ctx: RaceContext) -> bool:
        f, p = ctx.frame, ctx.player
        if f is None or p is None or self.troca_de_tipo(ctx) != "chuva":
            return False
        rivais = [c for c in field.class_cars(f, p.car_class) if not c.is_player and field.running(c)]
        return bool(rivais) and 2 * sum(self.falta_por_chuva(ctx, c) for c in rivais) > len(rivais)

    def falta_por_chuva(self, ctx: RaceContext, car) -> bool:
        if self.chuva_volta is None or self.level not in ("chuva", "forte") or car.index in self.foi_ao_box:
            return False
        voltas = ctx.rival_stops.get(car.index)
        return not voltas or voltas[-1] < self.chuva_volta

    def troca_de_tipo(self, ctx: RaceContext) -> str | None:
        p = ctx.player
        wet = pneu_de_chuva(p.tyre_compound) if p else None
        if wet is None or self.level is None:
            return None
        if not wet:
            if self.level == "chuva" and (self.ganho_de_quem_trocou(ctx) or 0.0) <= -PERDA_TROCA_S:
                return None
            return "chuva" if self.level in ("chuva", "forte") else None
        left = ctx.laps_remaining()
        if self.secando and (left is None or left >= 2):
            return "slick"
        if self.level != "seco" or (left is not None and left < SLICK_MIN_VOLTAS) or weather_plan.chove_de_novo(ctx):
            return None
        ganho = self.ganho_de_quem_trocou(ctx)
        return "slick" if ganho is not None and ganho >= 0 else None

    def segue_de_chuva(self, ctx: RaceContext) -> bool:
        return (self.level == "seco" and ctx.player is not None and pneu_de_chuva(ctx.player.tyre_compound) is True
                and self.molhou and self.troca_de_tipo(ctx) is None)

    def ganho_de_quem_trocou(self, ctx: RaceContext) -> float | None:
        f, p = ctx.frame, ctx.player
        minhas = [lap.time for lap in ctx.laps if lap.time and not lap.pit and lap.green and not lap.first]
        ultima = ctx.laps[-1] if ctx.laps else None
        fora, trocou = [], []
        if ultima is not None and minhas and ultima.time == minhas[-1]:
            fora.append((minhas[-1], minhas[-1] - min(minhas)))
        for c in field.class_cars(f, p.car_class):
            if c.is_player or c.pit_mode is not PitMode.NONE or not field.running(c):
                continue
            laps = ctx.rival_laps.get(c.index, [])
            if not laps or laps[-1][2] or laps[-1][0] <= 1 or c.laps_completed - laps[-1][0] > 1:
                continue
            volta = laps[-1][1]
            perdeu = volta - min(x for n, x, box in laps if not box and n > 1)
            if c.index not in self.foi_ao_box:
                fora.append((volta, perdeu))
            elif laps[-1][0] > self.volta_do_box[c.index] + 1:
                trocou.append((volta, perdeu))
        if not fora or not trocou:
            self.so_voce = False
            return self._ganho_de_todos(ctx, minhas)
        self.so_voce = len(fora) == 1 and ultima is not None and minhas and fora[0][0] == minhas[-1]
        def tipico(grupo: list[tuple[float, float]]) -> float:
            melhor = min(v for v, _ in grupo)
            return statistics.median(p for v, p in grupo if v <= melhor * VOLTA_FORA_PCT)

        return tipico(fora) - tipico(trocou)

    def _ganho_de_todos(self, ctx: RaceContext, minhas: list[float]) -> float | None:
        if not minhas:
            return None
        fora, trocou = [minhas[-1] / min(minhas) - 1] if ctx.laps[-1].time == minhas[-1] else [], []
        for c in ctx.frame.cars:
            if c.is_player or c.pit_mode is not PitMode.NONE or not field.running(c):
                continue
            laps = ctx.rival_laps.get(c.index, [])
            if not laps or laps[-1][2] or laps[-1][0] <= 1 or c.laps_completed - laps[-1][0] > 1:
                continue
            perdeu = laps[-1][1] / min(x for n, x, box in laps if not box and n > 1) - 1
            volta = self.volta_do_box.get(c.index, self.outros_box.get(c.index))
            if volta is None:
                fora.append(perdeu)
            elif laps[-1][0] > volta + 1:
                trocou.append(perdeu)
        if len(trocou) < TODOS_TROCOU or len(fora) < TODOS_FORA:
            return None

        def tipico(grupo: list[float]) -> float:
            return statistics.median(p for p in grupo if p <= min(grupo) + VOLTA_FORA_PCT - 1)

        return (tipico(fora) - tipico(trocou)) * min(minhas)

    def slick_ainda_serve(self, ctx: RaceContext) -> bool:
        ganho = self.ganho_de_quem_trocou(ctx)
        if ganho is not None and abs(ganho) >= GANHO_TROCA_S:
            return ganho < 0
        voltas = [lap.time for lap in ctx.laps if lap.time and not lap.pit and lap.green and not lap.first and not lap.stopped]
        return len(voltas) >= 2 and voltas[-1] <= min(voltas) * SLICK_PERDENDO_PCT

    def perda_de_chuva(self, ctx: RaceContext) -> float | None:
        perdas = []
        minhas = [lap.time for lap in ctx.laps if lap.time and not lap.pit and lap.green and not lap.first]
        if minhas and ctx.laps[-1].time == minhas[-1]:
            perdas.append(minhas[-1] - min(minhas))
        for c in field.class_cars(ctx.frame, ctx.player.car_class):
            laps = [(n, x) for n, x, box in ctx.rival_laps.get(c.index, []) if not box and n > 1]
            if not c.is_player and field.running(c) and len(laps) >= 2 and c.laps_completed - laps[-1][0] <= 1:
                perdas.append(laps[-1][1] - min(x for _, x in laps))
        return statistics.median(perdas) if perdas else None

    def vale_slick(self, ctx: RaceContext) -> float | None:
        perda, left, ref = self.perda_de_chuva(ctx), ctx.laps_remaining(), ctx.my_pace() or ctx.fastest_lap_time()
        if not self.secando or perda is None or left is None or not ref:
            return None
        ganho = perda - SLICK_SECANDO_PCT * ref
        custo = self.strategy.stop_loss(ctx)[0] if self.strategy is not None else CUSTO_PARADA_S
        return ganho if ganho >= GANHO_TROCA_S and ganho * (left - 1) > custo else None

    def _pista_secando(self, ctx: RaceContext, t: float, volta: bool) -> Message | None:
        f, p = ctx.frame, ctx.player
        media = media_de_chuva(ctx)
        self._medir_volta(ctx, media, volta)
        amarelou = self.amarelando(ctx)
        if media is None or (media < CHUVA_ESFRIOU_C and not amarelou):
            self.quente_desde, self.secando = None, False
            self.esfriou = media is not None
            if p is not None and not pneu_de_chuva(p.tyre_compound):
                self.pneu_volta = ctx.laps_completed + 1
            if media is None:
                self.secando_dito = self.tracado_dito = self.passou_dito = False
            return None
        if p.pit_mode is not PitMode.NONE:
            self.saiu_do_box, self.quente_desde = t, None
            self.esfriou, self.pneu_volta = False, ctx.laps_completed
            return None
        if f.session.phase is not SessionPhase.GREEN or not f.in_car:
            return None
        if (self.saiu_do_box is not None and t - self.saiu_do_box < SAIU_DO_BOX_S) or self.level in ("chuva", "forte"):
            self.quente_desde = None
            return None
        if not self.esfriou and ctx.laps_completed - self.pneu_volta < ESFRIA_VOLTAS:
            self.quente_desde, self.secando = None, False
            return None
        if weather_plan.chove_de_novo(ctx):
            self.quente_desde, self.secando = None, False
            return None
        if media >= CHUVA_PASSOU_C and self.quente_desde is None:
            self.quente_desde = t
        mudou = self.dry_since is not None and (self.pista_evoluindo() or amarelou)
        if not mudou and (self.quente_desde is None or t - self.quente_desde < SECANDO_S):
            return None
        self.secando = True
        corrida = f.session.kind is SessionKind.RACE
        ganho = self.vale_slick(ctx) if corrida else None
        if ganho and amarelou and mudou and not self.passou_dito:
            self.secando_dito = self.wets_said = self.tracado_dito = self.passou_dito = True
            self.box_ditos, self.box_volta = self.box_ditos + 1, ctx.laps_completed
            return self.msg(ctx, "troca", "chuva_amarelando", Priority.ALTA, level=1, ttl=40)
        if ganho and mudou and not self.tracado_dito:
            self.secando_dito = self.wets_said = self.tracado_dito = True
            self.box_ditos, self.box_volta = self.box_ditos + 1, ctx.laps_completed
            return self.msg(ctx, "troca", "tracado_seco", Priority.ALTA, level=1, ttl=40)
        if self.secando_dito:
            return None
        self.secando_dito = self.wets_said = True
        if ganho:
            self.box_ditos, self.box_volta = self.box_ditos + 1, ctx.laps_completed
            parou = (f.weather.rain or 0.0) < SECO_ABAIXO
            return self.msg(ctx, "troca", "secando_box" if parou else "secando_box_garoa", Priority.ALTA, level=1, ttl=40)
        left = ctx.laps_remaining()
        fim = corrida and left is not None and left <= SLICK_MIN_VOLTAS
        return self.msg(ctx, "pneu", "secando_fica" if fim else "secando", Priority.ALTA, level=2, ttl=40)

    def _medir_volta(self, ctx: RaceContext, media: float | None, volta: bool) -> None:
        if media is None:
            self.voltas_c, self.soma_c = [], [0.0, 0.0]
            return
        if ctx.player.pit_mode is not PitMode.NONE:
            self.soma_c = [0.0, -1.0]
        elif volta:
            if self.soma_c[1] > 0:
                self.voltas_c = [*self.voltas_c[-SUBIU_VOLTAS:], self.soma_c[0] / self.soma_c[1]]
            self.soma_c = [0.0, 0.0]
        elif self.soma_c[1] >= 0:
            self.soma_c = [self.soma_c[0] + media, self.soma_c[1] + 1]

    def pista_evoluindo(self) -> bool:
        return bool(self.voltas_c) and self.voltas_c[-1] - min(self.voltas_c) >= SUBIU_C

    @staticmethod
    def amarelando(ctx: RaceContext) -> bool:
        cor = ctx.cor_hud
        return (cor is not None and ctx.frame.t - cor[0] <= COR_VALE_S
                and sum(1 for m in cor[1] if m <= AMARELANDO) >= 2)

    def _vale_trocar(self, ctx: RaceContext, t: float, volta: bool) -> Message | None:
        f, p = ctx.frame, ctx.player
        if f.session.kind is not SessionKind.RACE or f.session.phase is not SessionPhase.GREEN or self.level is None:
            return None
        for c in field.class_cars(f, p.car_class):
            if not c.is_player and c.pit_mode is PitMode.STOPPED and c.index not in self.foi_ao_box:
                self.foi_ao_box[c.index], self.volta_do_box[c.index] = t, c.laps_completed
        for c in f.cars:
            if c.car_class != p.car_class and c.pit_mode is PitMode.STOPPED and c.index not in self.outros_box:
                self.outros_box[c.index] = c.laps_completed
        wet = pneu_de_chuva(p.tyre_compound)
        left = ctx.laps_remaining()
        if wet is None or p.pit_mode is not PitMode.NONE or left is None or left <= 2 or wet == (self.level != "seco"):
            return None
        pode = self.box_ditos < BOX_MAX and ctx.laps_completed - self.box_volta >= BOX_REPETE_VOLTAS
        ate_o_box = ctx.laps_to_next_pit_entry()
        na_hora = ate_o_box is None or ate_o_box <= ORDEM_ATE_O_BOX
        ganho = self.ganho_de_quem_trocou(ctx) if volta else None
        paga = ganho is not None and ganho >= GANHO_TROCA_S and ganho * (left - 1) > CUSTO_PARADA_S
        frase, dados = None, {}
        if pode and paga and not (wet and weather_plan.chove_de_novo(ctx)):
            frase = "troca_para_slick" if wet else "troca_para_chuva_rivais"
            self.acompanha = (ctx.laps_completed, ganho)
            dados = {"ganho": N.quantidade(max(round(ganho), 1), L("segundo", "second"), L("segundos", "seconds"))}
        elif (pode and not wet and not f.car.pit_requested and self._vai_passar_do_ponto(ctx)
              and (self.ganho_de_quem_trocou(ctx) or 0.0) > -PERDA_TROCA_S
              and not (na_hora and (f.weather.rain or 0.0) >= TROCA_CHUVA)):
            if self.vai_engrossar_dito or self.level == "forte" or not self.strategy.needs_stop(ctx):
                return None
            self.vai_engrossar_dito, self.vai_engrossar_volta = True, ctx.laps_completed
            return self.msg(ctx, "vai_engrossar", "chuva_vai_engrossar", Priority.ALTA, level=2, ttl=40)
        elif (pode and not wet and not f.car.pit_requested and self._vai_passar_do_ponto(ctx)
              and (self.ganho_de_quem_trocou(ctx) or 0.0) > -PERDA_TROCA_S
              and (litros := self.strategy.fuel.antecipar(ctx, None))):
            frase, dados = "chuva_vai_apertar", {"abastecer": litros}
            self.serve_dito = True
        elif (pode and not wet and self.level == "forte" and not f.car.pit_requested and not na_hora
              and self.strategy is not None and self.strategy.needs_stop(ctx)):
            return None
        elif (pode and not wet and self.level == "forte" and not f.car.pit_requested and self.strategy is not None
              and self.strategy.fuel is not None and (litros := self.strategy.fuel.antecipar(ctx))):
            frase, dados = "chuva_antecipa_parada", {"abastecer": litros}
            self.serve_dito = True
        elif not wet and self.level == "forte" and self.slick_ainda_serve(ctx):
            if not self.serve_dito and not self.segura_dito and not f.car.pit_requested:
                self.serve_dito = self.slick_said = True
                atual = self.ganho_de_quem_trocou(ctx)
                if atual is not None and atual <= -PERDA_TROCA_S:
                    return self._segura(ctx, atual)
                return self.msg(ctx, "troca", "slick_ainda_segura", Priority.ALTA, level=2, ttl=40)
        elif pode and not wet and self.level == "forte":
            frase = "troca_para_chuva"
        elif (pode and not wet and self.level == "chuva"
              and (self.ganho_de_quem_trocou(ctx) or 0.0) > -PERDA_TROCA_S
              and sum(1 for x in self.foi_ao_box.values() if t - x <= RIVAIS_NO_BOX_S) >= RIVAIS_NO_BOX):
            frase = "troca_para_chuva_todos"
        if frase:
            self.box_ditos, self.box_volta = self.box_ditos + 1, ctx.laps_completed
            self.slick_said = self.wets_said = True
            return self.msg(ctx, "troca", frase, Priority.ALTA, level=1, ttl=40, **dados)
        if ganho is not None and ganho <= -PERDA_TROCA_S and not self.segura_dito and not wet and not f.car.pit_requested:
            return self._segura(ctx, ganho)
        return None

    def _vai_passar_do_ponto(self, ctx: RaceContext) -> bool:
        falta, volta = ctx.laps_to_next_pit_entry(), ctx.my_pace() or ctx.fastest_lap_time()
        if (self.level == "seco" or self.strategy is None or self.strategy.fuel is None or falta is None or not volta
                or not self.chuva_t or self.andou_s - self.chuva_t[0][0] < SOBE_MIN_S or weather_plan.so_chuva_fina(ctx)):
            return False
        t0, antes = self.chuva_t[0]
        agora = ctx.frame.weather.rain or 0.0
        por_s = (agora - antes) / (self.andou_s - t0)
        na_entrada = agora + por_s * falta * volta
        return por_s > 0 and na_entrada >= TROCA_CHUVA and na_entrada + por_s * volta >= TROCA_TARDE

    def _acompanha(self, ctx: RaceContext) -> Message | None:
        f, p = ctx.frame, ctx.player
        if (f.session.kind is not SessionKind.RACE or f.session.phase is not SessionPhase.GREEN or self.level is None
                or not self.molhou or p.pit_mode is not PitMode.NONE or (ctx.laps_remaining() or 0) <= 1):
            return None
        ganho = self.ganho_de_quem_trocou(ctx)
        if ganho is None:
            return None
        if pneu_de_chuva(p.tyre_compound) is (self.level != "seco"):
            return None
        volta = ctx.laps_completed
        if self.acompanha is not None:
            virou = ganho * self.acompanha[1] < 0 and min(abs(ganho), abs(self.acompanha[1])) >= PERDA_TROCA_S
            if not virou and (volta - self.acompanha[0] < ACOMPANHA_VOLTAS
                              or abs(ganho - self.acompanha[1]) < ACOMPANHA_MUDOU_S):
                return None
        self.acompanha = (volta, ganho)
        para = "chuva" if self.level != "seco" else "slick"
        frase = ("trocou_igual" if abs(ganho) < ACOMPANHA_IGUAL_S else
                 "trocou_ganhando" if ganho > 0 else "trocou_perdendo")
        voce = "_voce" if self.so_voce and self.phrases.tem(f"{frase}_{para}_voce") else ""
        return self.msg(ctx, "acompanha", f"{frase}_{para}{voce}", Priority.NORMAL, level=2, ttl=30,
                        dif=N.segundos(abs(ganho)))

    def _segura(self, ctx: RaceContext, ganho: float) -> Message | None:
        self.segura_dito = True
        self.acompanha = (ctx.laps_completed, ganho)
        return self.msg(ctx, "troca", "segura_de_slick", Priority.ALTA, level=2, ttl=40,
                        perda=N.quantidade(round(-ganho), L("segundo", "second"), L("segundos", "seconds")))

    def _pneu(self, ctx: RaceContext, t: float) -> list[Message | None]:
        wet = pneu_de_chuva(ctx.player.tyre_compound)
        if wet is None:
            return []
        antes, self.pneu_antes = self.pneu_antes, wet
        if (wet and antes is False and self.level == "seco" and not self.molhou and not self.chegando
                and ctx.frame.session.kind is SessionKind.RACE):
            self.wets_said = True
            m = self.msg(ctx, "pneu_errado", "chuva_no_seco", Priority.ALTA, level=1, ttl=120)
            if m is not None:
                m.still_valid = lambda: ctx.player is not None and pneu_de_chuva(ctx.player.tyre_compound) is True
            return [m]
        if (wet is False and not self.slick_said and not self.vai_chamar(ctx) and not ctx.frame.car.pit_requested
                and self.raining_since is not None and t - self.raining_since >= SLICK_IN_RAIN_S):
            self.slick_said = True
            return [self.msg(ctx, "pneu", "chuva_de_slick", Priority.ALTA, level=2, ttl=30,
                             nivel=nome_do_nivel(self.level or "chuva", ctx.frame.weather.rain or 0.0))]
        if (wet is True and not self.wets_said and self.dry_since is not None and not weather_plan.chove_de_novo(ctx)
                and t - self.dry_since >= WETS_ON_DRY_S):
            self.wets_said = True
            return [self.msg(ctx, "pneu", "seco_de_chuva", Priority.NORMAL, level=2, ttl=30)]
        return []

    def _virada(self, ctx: RaceContext, t: float, tc: float) -> Message | None:
        f = ctx.frame
        if f.session.kind is not SessionKind.RACE or ctx.joined_late or f.session.phase is not SessionPhase.GREEN:
            return None
        prox = ctx.day.proxima()
        if prox is None:
            return None
        qual, dia, falta = prox
        left, volta = ctx.laps_remaining(), ctx.my_pace() or ctx.fastest_lap_time() or 90.0
        if falta > (VIRADA_AVISO_S if ctx.day.acelerado else 2.0) or self.virada_dita == (qual, dia):
            return None
        self.virada_dita = (qual, dia)
        if left is not None and left * volta < VIRADA_FIM_S + falta:
            return None
        self.temp_ref, self.temp_said_t = tc, t
        frase = "amanhecendo" if qual == "dia" else "anoitecendo_classes" if ctx.multiclass() else "anoitecendo"
        return self.msg(ctx, "virada", frase, Priority.ALTA, level=2, ttl=120, temp=N.extenso(round(tc)))

    def _mudando_rapido(self, ctx: RaceContext, t: float, tc: float) -> Message | None:
        if not self.temps or t - self.temps[-1][0] >= 5.0:
            self.temps.append((t, tc))
        while len(self.temps) > 1 and t - self.temps[1][0] >= RAPIDO_JANELA_S:
            self.temps.pop(0)
        antes = next(((a, c) for a, c in self.temps if a >= self.temp_said_t), self.temps[-1])
        muda = tc - antes[1]
        if (self.level != "seco" or self.rapido_ditas >= RAPIDO_MAX or abs(muda) < RAPIDO_C
                or t - self.temp_said_t < RAPIDO_GAP_S):
            return None
        self.temp_said_t, self.temp_ref, self.rapido_ditas = t, tc, self.rapido_ditas + 1
        frase = ("pista_esfriando_rapido" if muda < 0 else "pista_esquentando_rapido" if tc >= PISTA_MORNA_C
                 else "pista_fria_esquentando")
        return self.msg(ctx, "aderencia", frase, Priority.ALTA, level=2, ttl=120,
                        graus=N.extenso(round(abs(muda))), temp=N.extenso(round(tc)))

    def _temperatura(self, ctx: RaceContext, t: float, tc: float) -> list[Message | None]:
        if self.temp_first_t is None:
            self.temp_first_t = t
        if self.temp_ref is None:
            if t - self.temp_first_t >= TEMP_SETTLE_S:
                self.temp_ref = tc
            return []
        rapida = self._mudando_rapido(ctx, t, tc)
        if rapida is not None:
            return [rapida]
        diff = tc - self.temp_ref
        if self.temp_said >= TEMP_MAX_SAID or t - self.temp_said_t < TEMP_GAP_S:
            return []
        if diff <= -COOL_DROP_C or diff >= HEAT_RISE_C:
            self.temp_said_t, self.temp_said = t, self.temp_said + 1
        if diff <= -COOL_DROP_C:
            self.temp_ref = tc
            return [self.msg(ctx, "aderencia", "pista_esfriou", Priority.NORMAL, level=3, ttl=150,
                             graus=N.extenso(round(-diff)), temp=N.extenso(round(tc)))]
        if diff >= HEAT_RISE_C:
            self.temp_ref = tc
            return [self.msg(ctx, "aderencia", "pista_esquentou", Priority.NORMAL, level=3, ttl=150,
                             graus=N.extenso(round(diff)), temp=N.extenso(round(tc)))]
        return []
