from __future__ import annotations

import statistics
from collections.abc import Callable

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.engineer.monitors.weather import PINGOS, pneu_de_chuva
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext, pace_of
from radiochefe.telemetry.model import CarState, PitMode, SessionKind, SessionPhase

PRIMEIRA_VOLTA = 3
INTERVALO_S = {3: 150.0, 4: 80.0}
FRENTE_S = {3: 12.0, 4: 30.0}
TRAS_S = {3: 8.0, 4: 20.0}
CALADO_S = 330.0
DEPOIS_PERTO_S = 25.0
TENDENCIA_VOLTAS = 2
INCIDENTE_S = 2.5
IGUAL_S = 0.15
RIVAL_DE_NOVO_VOLTAS = 4
RIVAL_MUDOU_S = 0.8
ERRO_PCT, ERRO_S = 0.015, 1.5
QUEDA_PCT, QUEDA_S = 0.006, 0.5
ALERTA_DE_NOVO_VOLTAS = 5
ATRAS_LENTO_S = 2.5
TRANSITO_POR_VOLTA_S = 20.0
VOLTANDO = 0.6
RELARGADA_VOLTAS = 3
PISTA_FRIA_C = 5.0
PISTA_FRIA_SOZINHA_C = 8.0
PRESO_S = 1.2
BOM_PCT = 0.005
BOM_DA_MEDIA_PCT = 0.003
ELOGIO_DE_NOVO_VOLTAS = 7
PREVISAO_DESDE = 0.35
PREVISAO_DE_NOVO_VOLTAS = 6
ANIMO_ATE = 5
PREVISAO_PERTO_VOLTAS = 0.03
RITMO_VALE_POSICOES = 3
RITMO_VALE_DE_NOVO_VOLTAS = 8
CHUVA_RITMO_VOLTAS = {3: 3, 4: 2}


class RacePaceMonitor(Monitor):
    name = "ritmo"

    def __init__(self, phrases, strategy=None, corners=None) -> None:
        super().__init__(phrases)
        self.strategy, self.corners = strategy, corners
        self.nivel: Callable[[], int] = lambda: 3
        self.ritmo_resposta: Callable[[], Message | None] = lambda: None
        self.reset()

    def reset(self) -> None:
        self.relargou: int | None = None
        self.no_sc = False
        self.dist: dict[int, dict[int, float]] = {}
        self.dito_t = -1e9
        self.alerta_volta = self.elogio_volta = self.previsao_volta = self.ritmo_vale_volta = -99
        self.chuva_volta = -99
        self.chove_desde: int | None = None
        self.transito: dict[int, float] = {}
        self.olhou_t: float | None = None
        self.pista_c: dict[int, float] = {}
        self.rival_dito: dict[int, tuple[int, float]] = {}
        self.ultimo_lado = 1

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        if any(isinstance(e, ev.SessionReset) for e in events):
            self.reset()
        self._olha_transito(ctx)
        volta = next((e for e in events if isinstance(e, ev.LapCompleted)), None)
        f, p = ctx.frame, ctx.player
        if f is not None:
            if p is not None and p.pit_mode is not PitMode.NONE:
                self.dist.clear()
            for c in f.cars:
                if c.pit_mode is not PitMode.NONE:
                    self.dist.pop(c.index, None)
        if volta is None or f is None or p is None or f.session.kind is not SessionKind.RACE:
            return []
        self._anota_distancias(ctx, volta.number)
        if f.weather.track_c is not None:
            self.pista_c[volta.number] = f.weather.track_c
        nivel = min(max(self.nivel(), 3), 4)
        if (volta.number < PRIMEIRA_VOLTA or volta.pit or not volta.green or ctx.over or ctx.retired
                or p.pit_mode is not PitMode.NONE or f.session.phase is not SessionPhase.GREEN
                or f.flags.full_course_yellow or f.t - self.dito_t < INTERVALO_S[nivel]):
            return []
        poupa = self._economizando(ctx)
        m = (self._ritmo_na_chuva(ctx, volta.number, nivel)
             or not poupa and self._alerta(ctx, volta.number) or self._rivais(ctx, volta.number, nivel)
             or not poupa and (self._ritmo_vale(ctx, volta.number) or self._elogio(ctx, volta.number)
                               or self._previsao(ctx, volta.number)) or None)
        if m is None:
            return []
        m.na_disputa = True
        self.dito_t = f.t
        return [m]

    def _anota_distancias(self, ctx: RaceContext, volta: int) -> None:
        for lado, g in zip((-1, 1), ctx.gaps(), strict=True):
            c = ctx.class_neighbor(lado)
            if c is not None and g is not None and c.pit_mode is PitMode.NONE:
                self.dist.setdefault(c.index, {})[volta] = lado * g

    def _por_volta(self, c: CarState, volta: int, lado: int) -> float | None:
        d = self.dist.get(c.index, {})
        agora, antes = d.get(volta), d.get(volta - TENDENCIA_VOLTAS)
        if agora is None or antes is None or antes * lado < 0:
            return None
        muda = (abs(agora) - abs(antes)) / TENDENCIA_VOLTAS
        ultima = abs(agora) - abs(d[volta - 1]) if volta - 1 in d else muda
        if abs(muda) > IGUAL_S and abs(ultima) > IGUAL_S and muda * ultima < 0:
            return None
        return muda if abs(muda) <= INCIDENTE_S else None

    def _economizando(self, ctx: RaceContext) -> bool:
        eco = getattr(self.strategy, "economia", None)
        return eco is not None and eco.ja(ctx)

    def _paradas(self, ctx: RaceContext, c: CarState) -> int:
        return self.strategy.stops_left(ctx, c) if self.strategy is not None else 0

    def _rivais(self, ctx: RaceContext, volta: int, nivel: int) -> Message | None:
        for lado in (-self.ultimo_lado, self.ultimo_lado):
            m = self._rival(ctx, volta, nivel, lado)
            if m is not None:
                self.ultimo_lado = lado
                return m
        return None

    def _rival(self, ctx: RaceContext, volta: int, nivel: int, lado: int) -> Message | None:
        c = ctx.class_neighbor(lado)
        g = ctx.gaps()[0 if lado < 0 else 1]
        if c is None or g is None or c.pit_mode is not PitMode.NONE:
            return None
        a_mais = self._paradas(ctx, c) - self._paradas(ctx, ctx.player)
        if a_mais:
            return self._depois_das_paradas(ctx, volta, lado, c, g, a_mais)
        if ctx.frame.t - self.dito_t > CALADO_S:
            nivel = 4
        if g > (FRENTE_S if lado < 0 else TRAS_S)[nivel]:
            return None
        muda = self._por_volta(c, volta, lado)
        if muda is None:
            return None
        antes = self.rival_dito.get(c.index)
        if antes is not None and volta - antes[0] < RIVAL_DE_NOVO_VOLTAS and abs(g - antes[1]) < RIVAL_MUDOU_S:
            return None
        faltam = ctx.laps_remaining() or 0.0
        nome = ctx.nome_de(c)
        seg, passo = N.segundos(g), N.segundos(muda)
        chega = g / -muda if muda < -IGUAL_S else None
        em = N.voltas(max(round(chega), 1)) if chega is not None else ""
        if lado < 0:
            quem = nome or L("O da frente", "The car ahead")
            curto = L(f"{quem} está a {seg}", f"{quem} is {seg} {'ahead' if nome else 'away'}")
            if muda > IGUAL_S:
                fim = L(f" e vem abrindo {passo} por volta.", f", pulling away by {passo} a lap.")
            elif chega is None:
                fim = L(", no mesmo ritmo que o nosso.", ", at the same pace as us.")
            elif g < 1.0:
                fim = L(" e estamos mais rápidos. Dá para atacar.", " and we're quicker. You can attack.")
            elif chega <= faltam:
                fim = L(f" e estamos tirando {passo} por volta. Nesse ritmo, chegamos nele em {em}.",
                        f" and we're gaining {passo} a lap. At this pace, we catch him in {em}.")
            else:
                fim = L(f" e estamos tirando {passo} por volta. Bom ritmo, continua assim.",
                        f" and we're gaining {passo} a lap. Good pace, keep it up.")
        else:
            quem = nome or L("O de trás", "The car behind")
            curto = L(f"Atrás, {quem} está a {seg}" if nome else f"{quem} está a {seg}",
                      f"{quem} is {seg} {'behind' if nome else 'back'}")
            if muda > IGUAL_S:
                fim = L(f" e estamos abrindo {passo} por volta.", f" and we're pulling away by {passo} a lap.")
            elif chega is None:
                fim = L(", no mesmo ritmo que o nosso.", ", at the same pace as us.")
            elif g < 1.0:
                fim = (L(" e vem mais rápido. Mantém a economia.", " and he's quicker. Keep saving.")
                       if self._economizando(ctx) else
                       L(" e vem mais rápido. Atenção na defesa.", " and he's quicker. Be ready to defend."))
            elif chega <= faltam:
                fim = L(f" e vem tirando {passo} por volta. Nesse ritmo, chega em nós em {em}.",
                        f" and he's gaining {passo} a lap. At this pace, he catches us in {em}.")
            else:
                fim = L(f" e vem tirando {passo} por volta, mas não chega até o fim.",
                        f" and he's gaining {passo} a lap, but won't catch us before the end.")
        self.rival_dito[c.index] = (volta, g)
        m = self.msg(ctx, "frente" if lado < 0 else "tras", "rival_resposta", Priority.NORMAL, level=3, ttl=45,
                     texto=curto + fim)
        if m is not None:
            idx = c.index
            m.still_valid = lambda: ((v := ctx.class_neighbor(lado)) is not None and v.index == idx
                                     and v.pit_mode is PitMode.NONE)
        return m

    def _depois_das_paradas(self, ctx: RaceContext, volta: int, lado: int, c: CarState, g: float,
                            a_mais: int) -> Message | None:
        antes = self.rival_dito.get(c.index)
        if self.strategy is None or (antes is not None and volta - antes[0] < RIVAL_DE_NOVO_VOLTAS):
            return None
        perda = self.strategy.rival_loss(ctx) if a_mais > 0 else self.strategy.stop_loss(ctx)[0]
        depois = (g if lado < 0 else -g) - a_mais * perda
        if abs(depois) > DEPOIS_PERTO_S:
            return None
        ja_fez, ja_fiz = c.index in ctx.cars_stopped, ctx.player is not None and ctx.player.index in ctx.cars_stopped
        if a_mais < 0 and not ja_fez and not ja_fiz:
            return None
        nome, seg = ctx.nome_de(c), N.segundos(depois)
        if ctx.da_ia(c):
            nome = L(f"O pê {N.extenso(ctx.class_position(c))}", f"P {N.extenso(ctx.class_position(c))}")
        meu = self._paradas(ctx, ctx.player) if ctx.player is not None else 0
        quem = nome or (L("O da frente", "The car ahead") if lado < 0 else L("O de trás", "The car behind"))
        if a_mais > 0:
            if meu:
                quem_para = L(f"{quem} vai parar mais vezes que a gente", f"{quem} will stop more often than us")
            else:
                quem_para = L(f"{quem} ainda vai parar", f"{quem} still has to stop")
            texto = (L(f"{quem_para}. Pela conta, ele volta uns {seg} na nossa frente.",
                       f"{quem_para}. By my maths, he comes back about {seg} ahead of us.") if depois > 0 else
                     L(f"{quem_para}. Pela conta, ficamos uns {seg} na frente dele.",
                       f"{quem_para}. By my maths, we end up about {seg} ahead of him."))
        elif ja_fiz:
            texto = (L(f"{quem} não deve parar mais, e nós ainda sim. Pela conta, voltamos uns {seg} atrás dele.",
                       f"{quem} shouldn't stop again, and we still will. By my maths, we come back about {seg} behind him.")
                     if depois > 0 else
                     L(f"{quem} não deve parar mais, e nós ainda sim. Pela conta, voltamos uns {seg} na frente dele.",
                       f"{quem} shouldn't stop again, and we still will. By my maths, we come back about {seg} ahead of him."))
        else:
            texto = (L(f"{quem} já parou e nós não. Pela conta, voltamos uns {seg} atrás dele.",
                       f"{quem} has stopped and we haven't. By my maths, we come back about {seg} behind him.") if depois > 0
                     else L(f"{quem} já parou e nós não. Pela conta, voltamos uns {seg} na frente dele.",
                            f"{quem} has stopped and we haven't. By my maths, we come back about {seg} ahead of him."))
        self.rival_dito[c.index] = (volta, g)
        m = self.msg(ctx, "paradas", "rival_resposta", Priority.NORMAL, level=3, ttl=45, texto=texto)
        if m is not None:
            m.still_valid = lambda: c.index in {x.index for x in ctx.frame.cars if x.pit_mode is PitMode.NONE} and (
                ctx.player is not None and ctx.player.pit_mode is PitMode.NONE)
        return m

    def _olha_transito(self, ctx: RaceContext) -> None:
        f, p = ctx.frame, ctx.player
        if f is None or p is None or self.strategy is None or f.session.kind is not SessionKind.RACE:
            return
        if self.no_sc and not f.flags.full_course_yellow:
            self.relargou = ctx.laps_completed
        self.no_sc = f.flags.full_course_yellow
        if self.olhou_t is not None and f.t - self.olhou_t < 1.0:
            return
        dt, self.olhou_t = min(f.t - self.olhou_t, 2.0) if self.olhou_t is not None else 0.0, f.t
        lentos = self.strategy.lentos_a_frente(ctx) if p.pit_mode is PitMode.NONE else []
        if lentos and lentos[0][0] <= ATRAS_LENTO_S:
            n = p.laps_completed + 1
            self.transito[n] = self.transito.get(n, 0.0) + dt

    def _motivo(self, ctx: RaceContext, ultimas: list, melhores: list) -> str | None:
        if self.relargou is not None and ultimas[0].number - self.relargou <= RELARGADA_VOLTAS:
            return L("o trânsito depois da relargada", "the traffic after the restart")
        partes = []
        if all(self.transito.get(r.number, 0.0) >= TRANSITO_POR_VOLTA_S for r in ultimas):
            lento = next(iter(self.strategy.lentos_a_frente(ctx)), None)
            mc = self.strategy.multiclass
            nome = mc.label(lento[2].race_class, ctx.frame) if lento and mc is not None else None
            partes.append(L(f"o trânsito dos {nome}", f"the {nome} traffic") if nome else L("o trânsito", "the traffic"))
        agora = self.pista_c.get(ultimas[-1].number)
        antes = [self.pista_c[r.number] for r in melhores if r.number in self.pista_c]
        frio = PISTA_FRIA_C if partes else PISTA_FRIA_SOZINHA_C
        if agora is not None and antes and statistics.median(antes) - agora >= frio:
            partes.append(L("a pista mais fria", "the colder track"))
        return L(" e d", " and ").join(partes) or None

    def _alerta(self, ctx: RaceContext, volta: int) -> Message | None:
        if volta - self.alerta_volta < ALERTA_DE_NOVO_VOLTAS or ctx.damaged_since_lap is not None or self._molhado(ctx):
            return None
        if any(r.eco for r in ctx.laps[-2:]):
            return None
        if any(r.wet for r in ctx.laps[-3:]) or (ctx.player is not None and pneu_de_chuva(ctx.player.tyre_compound)):
            return None
        restam = ctx.laps_remaining()
        if any(r.stopped for r in ctx.laps[-3:]) or restam is not None and restam <= 1.05:
            return None
        voltas = [r for r in ctx.laps if r.time and not r.first and not r.pit and r.green and not r.wet and not r.eco]
        if len(voltas) < 4:
            return None
        base = pace_of([r.time for r in voltas[:-2]])
        if not base:
            return None
        ruins = [r for r in voltas[-3:] if not r.valid or r.time - base > max(ERRO_PCT * base, ERRO_S)]
        perda = [r.time - base for r in voltas[-2:]]
        caiu = min(perda) > max(QUEDA_PCT * base, QUEDA_S) and perda[1] > VOLTANDO * perda[0]
        if caiu and all(r.valid for r in voltas[-2:]):
            motivo = self._motivo(ctx, voltas[-2:], sorted(voltas[:-2], key=lambda r: r.time)[:3])
            if motivo:
                self.alerta_volta = volta
                return self.msg(ctx, "queda", "ritmo_motivo", Priority.NORMAL, level=3, ttl=40, motivo=motivo,
                                perda=N.segundos(sum(perda) / 2), tempo=N.tempo_volta(base))
        if len(ruins) >= 2 and voltas[-1] in ruins:
            self.alerta_volta = volta
            return self.msg(ctx, "erros", "ritmo_erros", Priority.NORMAL, level=3, ttl=40, tempo=N.tempo_volta(base))
        ahead = ctx.gaps()[0]
        if ahead is not None and ahead < PRESO_S:
            return None
        if caiu:
            self.alerta_volta = volta
            return self.msg(ctx, "queda", "ritmo_caiu", Priority.NORMAL, level=3, ttl=40,
                            perda=N.segundos(sum(perda) / 2), tempo=N.tempo_volta(base))
        return None

    @staticmethod
    def _molhado(ctx: RaceContext) -> bool:
        w = ctx.frame.weather if ctx.frame is not None else None
        return bool(w and ((w.rain or 0) > 0.05 or (w.track_wetness or 0) > 0.05))

    def _ritmo_na_chuva(self, ctx: RaceContext, volta: int, nivel: int) -> Message | None:
        w = ctx.frame.weather
        chovendo = ((w.rain or 0.0) >= PINGOS or (w.track_wetness or 0.0) >= 0.15
                    or bool(pneu_de_chuva(ctx.player.tyre_compound)))
        if not chovendo:
            self.chove_desde = None
            return None
        if self.chove_desde is None:
            self.chove_desde = volta
        if volta - self.chove_desde < 3 or volta - self.chuva_volta < CHUVA_RITMO_VOLTAS[nivel]:
            return None
        if sum(1 for r in ctx.laps[-3:] if r.time and not r.pit and r.green and not r.first) < 3:
            return None
        classe = field.class_cars(ctx.frame, ctx.player.car_class)
        eu = next((i for i, c in enumerate(classe) if c.is_player), 0)
        for c in classe[max(eu - 1, 0):eu + 2]:
            if not c.is_player and any(pit for _, _, pit in ctx.rival_laps.get(c.index, [])[-3:]):
                return None
        resp = self.ritmo_resposta()
        if resp is None:
            return None
        self.chuva_volta = volta
        return self.msg(ctx, "chuva", "rival_resposta", Priority.NORMAL, level=3, ttl=40, texto=resp.text)

    def _ritmo_vale(self, ctx: RaceContext, volta: int) -> Message | None:
        p, meu, atual = ctx.player, ctx.my_pace(), ctx.class_position()
        if volta - self.ritmo_vale_volta < RITMO_VALE_DE_NOVO_VOLTAS or meu is None or atual is None or self._molhado(ctx):
            return None
        if sum(1 for r in ctx.laps if r.time and not r.pit and r.green and not r.first) < 3:
            return None
        ritmos = [r for c in field.class_cars(ctx.frame, p.car_class)
                  if not c.is_player and field.running(c) and (r := ctx.car_pace(c))]
        vale = 1 + sum(r < meu for r in ritmos)
        if len(ritmos) < 3 or atual - vale < RITMO_VALE_POSICOES:
            return None
        self.ritmo_vale_volta = volta
        classe = L(" da classe", " in class") if ctx.multiclass() else ""
        texto = L(f"Seu ritmo está bom: {N.tempo_volta(meu)} é ritmo de pê {N.extenso(vale)}{classe}. Continua assim que"
                  f" a gente vai subindo.", f"Your pace is good: {N.tempo_volta(meu)} is P {N.extenso(vale)} pace{classe}."
                  f" Keep it up and we'll keep climbing.")
        return self.msg(ctx, "ritmo_vale", "rival_resposta", Priority.NORMAL, level=3, ttl=45, texto=texto)

    def _elogio(self, ctx: RaceContext, volta: int) -> Message | None:
        dito = max(self.elogio_volta, self.corners.consist_said_lap if self.corners is not None else -99)
        ultimas = ctx.laps[-3:]
        if (volta - dito < ELOGIO_DE_NOVO_VOLTAS or len(ultimas) < 3
                or any(not r.time or not r.valid or r.pit or r.first or not r.green for r in ultimas)):
            return None
        tempos, base = [r.time for r in ultimas], ctx.my_pace()
        if (not base or max(tempos) - min(tempos) > BOM_PCT * base
                or sum(tempos) / 3 > base * (1 + BOM_DA_MEDIA_PCT)):
            return None
        self.elogio_volta = volta
        if self.corners is not None:
            self.corners.consist_said_lap = volta
        return self.msg(ctx, "elogio", "ritmo_bom", Priority.NORMAL, level=3, ttl=40,
                        variacao=N.segundos(max(tempos) - min(tempos)))

    def _previsao(self, ctx: RaceContext, volta: int) -> Message | None:
        if self.chove_desde is not None and volta - self.chove_desde < 3:
            return None
        if ctx.choveu and (any(r.pit for r in ctx.laps[-3:]) or any(
                pit for c in field.class_cars(ctx.frame, ctx.player.car_class) if not c.is_player and field.running(c)
                for _, _, pit in ctx.rival_laps.get(c.index, [])[-3:])):
            return None
        p, faltam = ctx.player, ctx.laps_remaining()
        if (volta - self.previsao_volta < PREVISAO_DE_NOVO_VOLTAS or faltam is None or faltam < 2
                or volta / (volta + faltam) < PREVISAO_DESDE or ctx.my_pace() is None):
            return None
        carros = [c for c in field.class_cars(ctx.frame, p.car_class) if field.running(c)]
        parou = {c.index in ctx.cars_stopped for c in carros}
        if len(parou) > 1 and not ctx.session_rules.mandatory_pit and not (
                self.strategy is not None and self.strategy.todos_param(ctx)):
            return None
        paradas = {c.index: self._paradas(ctx, c) for c in carros}
        proj = ctx.finish_projection(paradas, self.strategy.rival_loss(ctx) if self.strategy is not None else None)
        meu, atual = proj.get(p.index), ctx.class_position()
        correndo = {c.index for c in carros if ctx.car_pace(c)}
        proj = {i: v for i, v in proj.items() if i in correndo}
        if meu is None or atual is None or len(proj) < 2:
            return None
        na_frente = sorted((v, i) for i, v in proj.items() if i != p.index and v > meu)
        final = 1 + len(na_frente)
        if len({paradas[i] for i in proj if i in paradas}) > 1:
            frase = "previsao_paradas"
        elif final > atual:
            frase = "previsao_cai"
        elif final < atual:
            frase = "previsao_sobe"
        elif final > 1 and na_frente[0][0] - meu <= PREVISAO_PERTO_VOLTAS:
            frase = "previsao_briga"
        else:
            frase = "previsao_mantem"
        self.previsao_volta = volta
        return self.msg(ctx, "previsao", frase, Priority.NORMAL, level=3, ttl=45, pos=N.extenso(final),
                        animo=L(" Continua assim.", " Keep it up.") if final <= ANIMO_ATE else "",
                        briga=N.extenso(max(final - 1, 1)), atual=N.extenso(atual),
                        classe=L(" na classe", " in class") if ctx.multiclass() else "")
