from __future__ import annotations

import bisect
import math

from radiochefe.engineer import punicao
from radiochefe.engineer.car_parts import car_type, pneu_depois_da_gasolina
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.engineer.monitors.tyres import pista_fria
from radiochefe.engineer.monitors.weather import pneu_de_chuva
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import CarState, PitMode, SessionKind, SessionPhase, TelemetryFrame
from radiochefe.tracks import entrada_box

PERDA_MAX_X = 3.0
LEMBRETE_S = 12.0
PEDIDO_VALE_S = 45.0
PEDIDO_CABE_S = 20.0
CEDO_S = 75.0
CEDO_VOLTA = 0.65
CEDO_CABE_S = 30.0
CURTO_S = 7.0
ACABOU_DE_DIZER_S = 20.0
SEM_ENTRADA_VOLTA = 0.7
SAIDA_DE_NOVO_S = 40.0
LIMITER_GRACE_S = 1.5
FORGOT_LIMITER_S = 3.0
ANDANDO = 8.0
COUNT_FROM = 5
FALA_ANTES_DA_CONTAGEM_S = 4.0
COUNT_MIN_S = 3.5
COUNT_AUDIO_LEAD_S = 0.2
FIRST_BOXES = 3
REQUEST_REPEAT_S = 30.0
DESGASTE_PARA_CONTAR = 0.02
PE_NO_LIMITADOR = 0.5
SPEEDING_MARGIN_KMH = 3.0
PUNICAO_PIT_S = 10.0
SPEEDING_SAY_AFTER_S = 2.0
COUNT_WORDS = {5: "cinco", 4: "quatro", 3: "três", 2: "dois", 1: "um", 0: "agora!"}
COUNT_WORDS_EN = {5: "five", 4: "four", 3: "three", 2: "two", 1: "one", 0: "now!"}

SLICK_POUCAS_VOLTAS = 6.0

GASTO_JUNTO, GANHO_JUNTO = 0.18, 0.6
PNEU_USADO = 0.06
TROCA_NO_SC_S = 12.0
VOLTAS_DEPOIS_DO_SC = 4.0
DITO_VALE_S, DITO_DIF_L = 120.0, 5.0


class PitAssistMonitor(Monitor):
    name = "pit"

    def reset(self) -> None:
        self.ja_tinha_punicao = False
        self.pena_em_olhada = False
        self.sala_sem_punicao = False
        self.tabela_vista = None
        self.saida_t = -1e9
        self.was_requested = False
        self.request_said_t = -1e9
        self.anunciado: int | None = None
        self.pedido_sem_litros = False
        self.approach_warned = False
        self.relogio: list[tuple[float, float]] = []
        self.relogio_antes: list[tuple[float, float]] = []
        self.entry_t: float | None = None
        self.chegou_de_chuva = False
        self.entry_warned = False
        self.limiter_on_track_since: float | None = None
        self.forgot_warned = False
        self.lane_guess = False
        self.prev_pit: PitMode = PitMode.NONE
        self.mandatory_warned = 0
        self.obrigatoria_dita = False
        self.speeding_t: float | None = None
        self.speeding_max = 0.0
        self.speeding_said = False
        self.limiter_fast_t: float | None = None
        self.limiter_fast_v = 0.0
        self.limiter_pos: tuple[float, float, float] | None = None
        self.count_next: int | None = None
        self.contagem_ate = -1e9

    def __init__(self, phrases, fuel=None, pit=None, car_types: dict | None = None) -> None:
        super().__init__(phrases)
        from radiochefe.config.rules import PitStopRule

        self.fuel = fuel
        self.pit = pit or PitStopRule()
        self.car_types = car_types or {}
        self.limite_aprendido: dict[str, int] = {}
        self.tyres = None
        self.tyre_limit = 0.5
        self.strategy = None
        self.weather = None
        self.on_entrada = None
        self.on_excesso = None
        self.reset()

    def _limiter_part(self, ctx: RaceContext) -> str:
        speed = self.limite_aprendido.get(ctx.frame.session.track_id) if ctx.frame else None
        if speed:
            return L(f"Lembra do limitador, pit a {N.extenso(speed)}.", f"Remember the limiter, pit speed {N.extenso(speed)}.")
        return L("Lembra do limitador na entrada.", "Remember the limiter at pit entry.")

    def _fuel_part(self, ctx: RaceContext) -> str:
        if self.fuel is None or ctx.session_rules.refuel_allowed is False:
            return ""
        use = self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)
        if not use or ctx.laps_remaining() is None:
            return ""
        refill = self.fuel.litres_short(ctx, use)
        if refill is None:
            return ""
        if refill > 0.3:
            cap, fuel = ctx.frame.car.fuel_capacity_l, ctx.frame.car.fuel_l
            gasta = use * (ctx.laps_to_next_pit_entry() or 0.0)
            if cap and fuel is not None and refill > cap - max(fuel - gasta, 0.0) + 0.5:
                return L(" Combustível: enche o tanque.", " Fuel: fill the tank.")
            return L(f" Coloca {N.litros(math.ceil(refill))} de combustível.",
                     f" Put in {N.litros(math.ceil(refill))} of fuel.")
        return L(" Combustível não precisa.", " No fuel needed.")

    @staticmethod
    def _rule_tyres(n: int) -> str:
        return L("os quatro pneus", "all four tyres") if n >= 4 else L(f"pelo menos {N.extenso(n)} pneus",
                                                                       f"at least {N.extenso(n)} tyres")

    def troca_de_tipo(self, ctx: RaceContext) -> str | None:
        return self.weather.troca_de_tipo(ctx) if self.weather is not None else None

    def segue_de_chuva(self, ctx: RaceContext) -> bool:
        return self.weather is not None and self.weather.segue_de_chuva(ctx)

    def _tipo_part(self, ctx: RaceContext) -> str:
        if self.segue_de_chuva(ctx):
            return L(" A chuva parou, mas a pista ainda deve estar molhada: segue de pneu de chuva. Se já sentir aderência, o"
                     " slick passa a valer.", " The rain has stopped, but the track should still be wet: stay on wets. If you"
                     " already feel the grip, slicks become an option.")
        return {"chuva": L(" Põe pneu de chuva.", " Fit wet tyres."),
                "slick": L(" A pista está secando: se já sentir aderência, põe slick.",
                           " The track is drying: if you already feel the grip, fit slicks.") + self._slick_nao_se_paga(ctx),
                }.get(self.troca_de_tipo(ctx) or "", "")

    def _slick_nao_se_paga(self, ctx: RaceContext) -> str:
        left, st = ctx.laps_remaining(), self.strategy
        if (st is None or self.weather is None or left is None or left > SLICK_POUCAS_VOLTAS or st.needs_stop(ctx)
                or st.damage_stop_said or ctx.frame.session.kind is not SessionKind.RACE or self.weather.vale_slick(ctx)):
            return ""
        custa, voltas = N.extenso(round(st.stop_loss(ctx)[0])), N.voltas(max(math.ceil(left), 1))
        return L(f" Só que a parada custa uns {custa} segundos, e em {voltas} o slick não deve pagar isso. A escolha é sua.",
                 f" But the stop costs about {custa} seconds, and in {voltas} slicks shouldn't win that back. It's up to you.")

    def _tyre_part(self, ctx: RaceContext) -> str:
        rules = ctx.session_rules
        need = rules.min_tyres
        if rules.mandatory_pit:
            pending = ctx.stops_done == 0 or (bool(need) and not ctx.mandatory_tyres_done(need))
            if pending:
                if need is None:
                    return L(" É a parada obrigatória, mas não consegui ler na tela quantos pneus a regra pede:"
                             " confere antes de sair.", " It's the mandatory stop, but I couldn't read on screen how"
                             " many tyres the rule asks for: check before you leave.")
                if need == 0:
                    return L(" É a parada obrigatória; a regra não exige troca de pneus.",
                             " It's the mandatory stop; the rule doesn't require a tyre change.") + self._tyre_advice(ctx)
                return L(f" É a parada obrigatória: pela regra, você tem que trocar {self._rule_tyres(need)}.",
                         f" It's the mandatory stop: by the rules, you have to change {self._rule_tyres(need)}."
                         ) + self._tipo_part(ctx)
            return self._tyre_advice(ctx)
        if need and rules.mandatory_pit is None and not ctx.mandatory_tyres_done(need):
            return L(f" Pela regra, você tem que trocar {self._rule_tyres(need)}.",
                     f" By the rules, you have to change {self._rule_tyres(need)}.")
        return self._tyre_advice(ctx)

    def _next_stint_laps(self, ctx: RaceContext) -> float | None:
        remaining = ctx.laps_remaining()
        if remaining is None:
            return None
        use = (self.fuel.per_lap(ctx) if self.fuel else None)
        cap = ctx.frame.car.fuel_capacity_l if ctx.frame else None
        if use and cap:
            return min(remaining, cap / use)
        return remaining

    def _refill(self, ctx: RaceContext) -> float:
        if self.fuel is None or ctx.session_rules.refuel_allowed is False:
            return 0.0
        use = self.fuel.per_lap(ctx) or self.fuel.provisional_per_lap(ctx)
        refill = self.fuel.litres_short(ctx, use) if use and ctx.laps_remaining() is not None else None
        cap, fuel = ctx.frame.car.fuel_capacity_l, ctx.frame.car.fuel_l
        ditos, quando = getattr(self.fuel, "litros_ditos", None), getattr(self.fuel, "litros_ditos_t", None)
        if (refill and ditos and quando is not None and 0 <= ctx.frame.t - quando <= DITO_VALE_S
                and 0 < ditos - refill <= DITO_DIF_L):
            refill = float(ditos)
        if refill and cap and fuel is not None:
            refill = min(refill, cap - fuel)
        return math.ceil(refill) if refill and refill > 0.3 else 0.0

    def litros_da_parada(self, ctx: RaceContext) -> float:
        return self._refill(ctx)

    def tyre_change_s(self, ctx: RaceContext) -> float:
        p = ctx.player
        learned = ctx.tyre_change_s_by_class.get(p.car_class) if p else None
        if learned:
            return learned
        kind = car_type(p.car_class, p.car_name, self.car_types) if p else "carro"
        return self.pit.tyre_s(p.car_class if p else "", kind)

    @staticmethod
    def _loss_per_lap(w: float) -> float:
        return 1.0 * w + 4.0 * w * w

    def _new_tyre_gain(self, ctx: RaceContext, wear: float, laps: float) -> float:
        rate = ctx.tyre_wear_per_lap() or 0.0
        n = int(round(laps))
        gain = sum(self._loss_per_lap(wear + rate * k) - self._loss_per_lap(rate * k) for k in range(n))
        measured = ctx.tyre_pace_loss()
        espera = self._loss_per_lap(wear)
        if measured is not None and measured > espera:
            gain += (min(measured, PERDA_MAX_X * espera) - espera) * n * 0.6
        return gain

    def ganho_da_melhor_troca(self, ctx: RaceContext, wear: float, voltas: float) -> float:
        rate, n = ctx.tyre_wear_per_lap() or 0.0, int(round(voltas))
        medido, espera = ctx.tyre_pace_loss(), self._loss_per_lap(wear)
        peso = min(max((medido or 0.0) / espera, 1.0), PERDA_MAX_X) if espera > 0 else 1.0
        velho = [self._loss_per_lap(wear + rate * k) for k in range(n)]
        novo = [self._loss_per_lap(rate * k) for k in range(n)]
        return peso * max((sum(velho[m:]) - sum(novo[:n - m]) for m in range(n)), default=0.0)

    def _troca_custa(self, ctx: RaceContext) -> float:
        classe = ctx.player.car_class if ctx.player else ""
        fuel_s = 0.0 if pneu_depois_da_gasolina(classe) else self._refill(ctx) / ctx.refuel_rate(self.pit.refuel(classe))
        return self.tyre_change_s(ctx) - fuel_s

    def vale_trocar_pneus(self, ctx: RaceContext) -> bool:
        wear, after = ctx.tyre_wear_max(), self._next_stint_laps(ctx)
        if wear is None or after is None or self.troca_de_tipo(ctx):
            return True
        if after < 3:
            return False
        if self._relarga_com_pneu_novo(ctx, wear):
            return True
        extra = self._troca_custa(ctx)
        fim = wear + (ctx.tyre_wear_per_lap() or 0.0) * after
        return fim > self.tyre_limit or self._troca_paga(self._new_tyre_gain(ctx, wear, after), extra, wear)

    @staticmethod
    def _troca_paga(ganho: float, extra: float, wear: float) -> bool:
        return extra <= 0.5 or ganho > extra * (GANHO_JUNTO if wear >= GASTO_JUNTO else 1.0)

    def _relarga_com_pneu_novo(self, ctx: RaceContext, wear: float) -> bool:
        esperado, restam = self.strategy.sc_esperado(ctx) if self.strategy is not None else None, ctx.laps_remaining()
        if esperado is None or restam is None or wear < PNEU_USADO or self._troca_custa(ctx) > TROCA_NO_SC_S:
            return False
        return ctx.laps_completed + ctx.lap_fraction() + restam - (esperado[0] + 1) >= VOLTAS_DEPOIS_DO_SC

    def deixa_os_pneus(self, ctx: RaceContext) -> bool:
        return self._troca_pneus(ctx) == L("não troca os pneus", "leave the tyres")

    def _tyre_advice(self, ctx: RaceContext) -> str:
        tipo = self._tipo_part(ctx)
        if tipo:
            return tipo
        wear = ctx.tyre_wear_max()
        if wear is None:
            return ""
        vida = N.extenso(max(0, round((1 - wear) * 100)))
        after = self._next_stint_laps(ctx)
        if after is not None and after < 3:
            return L(" Falta pouco: não precisa trocar pneus.", " Not long to go: no need to change tyres.")
        litros = self._refill(ctx)
        extra = self._troca_custa(ctx)
        if litros and extra <= 1.0:
            return L(f" Troca os quatro pneus: enquanto entram os {N.litros(litros)} dá tempo, não perde nada.",
                     f" Change all four tyres: there's time while the {N.litros(litros)} go in, you lose nothing.")
        if self._relarga_com_pneu_novo(ctx, wear):
            return L(" Troca os pneus: o safety car ainda vai juntar todo mundo, e na relargada pneu novo ajuda.",
                     " Change the tyres: the safety car will still bunch everyone up, and new tyres help at the restart.")
        gain = self._new_tyre_gain(ctx, wear, after or 0.0)
        rate = ctx.tyre_wear_per_lap() or 0.0
        end_wear = wear + rate * (after or 0.0)
        if end_wear > self.tyre_limit:
            fim = N.extenso(max(0, round((1 - end_wear) * 100)))
            return L(f" Vale trocar os pneus: com esses você chegaria ao fim do stint com {fim} por cento de vida."
                     " Pneu gasto trava e escorrega mais fácil.",
                     f" Worth changing tyres: with these you'd reach the end of the stint with {fim} percent life."
                     " Worn tyres lock up and slide more easily.")
        if self._troca_paga(gain, extra, wear):
            if gain <= extra and extra > 0.5:
                return L(f" Vale trocar os pneus: custa uns {N.segundos(extra)} no box, mas eles já estão com {vida} por cento"
                         " de vida e só pioram até o fim.", f" Worth changing tyres: it costs about {N.segundos(extra)} in the"
                         f" pits, but they're already at {vida} percent life and only get worse from here.")
            custo = L("quase nada", "almost nothing") if extra <= 1.0 else L(f"uns {N.segundos(extra)}",
                                                                             f"about {N.segundos(extra)}")
            ganho = L(f", e devolve uns {N.segundos(gain)} até o fim",
                      f", and gives back about {N.segundos(gain)} by the end") if gain >= 1.0 else ""
            return L(f" Vale trocar os pneus: custa {custo} no box{ganho}. Vida em {vida} por cento.",
                     f" Worth changing tyres: it costs {custo} in the pits{ganho}. Life at {vida} percent.")
        return L(f" Pneus com {vida} por cento de vida: trocar custaria uns {N.segundos(extra)} a mais no box e"
                 " não compensa.", f" Tyres at {vida} percent life: changing would cost about {N.segundos(extra)}"
                 " more in the pits, not worth it.")

    def _box_part(self, ctx: RaceContext) -> str:
        if self._box_is_early(ctx):
            rank = ctx.my_box_rank()
            if rank == 1:
                return L(" Cuidado: sua vaga é a primeira, logo no começo do pit.",
                         " Careful: your box is the first one, right at the start of the pit lane.")
            return L(" Cuidado: sua vaga é uma das primeiras, logo no começo do pit.",
                     " Careful: your box is one of the first, right at the start of the pit lane.")
        return ""

    def _box_is_early(self, ctx: RaceContext) -> bool:
        box, _ = ctx.my_box()
        if box is None:
            return False
        rank = ctx.my_box_rank()
        if rank is not None and rank <= FIRST_BOXES:
            return True
        entry, known = ctx.pit_entry_distance()
        f = ctx.frame
        if not known or entry is None or not f.session.track_length:
            return False
        brake_from_entry = (box - entry) % f.session.track_length - ctx.box_brake_lead()
        speed = (ctx.session_rules.pit_speed_kmh or 60) / 3.6
        return brake_from_entry / speed < COUNT_MIN_S

    def box_request_text(self, ctx: RaceContext) -> str:
        f = ctx.frame
        if f is not None and f.session.kind is not SessionKind.RACE:
            wear = ctx.tyre_wear_max()
            pneus = ""
            if wear and wear >= 0.05 and self.tyres is not None:
                quais = self.tyres.destoam(ctx)
                pneus = f" {quais[0].upper()}{quais[1:]}." if quais else \
                    L(" Pneus", " Tyres") + self.tyres.vida_falada(ctx).replace(",", "", 1) + "."
            return L("Box confirmado. ", "Box confirmed. ") + self._limiter_part(ctx) + pneus
        if self.strategy is not None and self.strategy.indo_consertar(ctx):
            return L("Box confirmado. ", "Box confirmed. ") + self._limiter_part(ctx) + self._servico_curto(ctx)
        sem = ""
        if self.fuel is not None and ctx.sem_consumo():
            self.fuel.sem_consumo_dito = True
            sem = L(" Combustível não precisa: esta sala está sem consumo.", " No fuel needed: this room has no fuel use.")
        return (L("Box confirmado. ", "Box confirmed. ") + self._limiter_part(ctx) + (sem or self._fuel_part(ctx))
                + self._tyre_part(ctx) + self._box_part(ctx) + self._exit_part(ctx))

    def _exit_part(self, ctx: RaceContext) -> str:
        st = self.strategy
        if st is None or ctx.pit_lane_loss() is None:
            return ""
        texto = st.exit_text(ctx, st.stop_loss(ctx)[0])
        return L(f" Na saída, {texto}.", f" On exit, {texto}.") if texto else ""

    def _pedido_ainda_vale(self, ctx: RaceContext, pedido_t: float) -> bool:
        f, p = ctx.frame, ctx.player
        if f is None or p is None or f.t - pedido_t <= 15.0:
            return True
        falta = self._falta_para_desviar(ctx)
        return f.car.pit_requested and p.pit_mode is PitMode.NONE and (falta is None or falta > PEDIDO_CABE_S)

    def _falta_para_desviar(self, ctx: RaceContext) -> float | None:
        f, p = ctx.frame, ctx.player
        linha, known = ctx.pit_entry_distance()
        volta = f.session.track_length
        if not known or linha is None or not volta or p.lap_distance is None:
            return None
        ponto = entrada_box.desvio(f.session.track_id, linha, volta)
        falta = (ponto - p.lap_distance) % volta
        if falta > volta / 2:
            return None
        if self.relogio_antes and p.lap_distance < ponto:
            aqui = bisect.bisect_left(self.relogio_antes, (p.lap_distance, 0.0))
            la = bisect.bisect_left(self.relogio_antes, (ponto, 0.0))
            if la < len(self.relogio_antes) and la > aqui:
                return self.relogio_antes[la][1] - self.relogio_antes[aqui][1]
        ritmo = ctx.my_pace() or ctx.fastest_lap_time()
        return falta / max(volta / ritmo if ritmo else f.car.speed, 15.0)

    def _anota_relogio(self, f: TelemetryFrame, p: CarState) -> None:
        volta = f.session.track_length
        if p.lap_distance is None or not volta:
            return
        if p.pit_mode is not PitMode.NONE:
            self.relogio = []
            return
        if self.relogio and p.lap_distance < self.relogio[-1][0]:
            if self.relogio[-1][0] - p.lap_distance > volta / 2 and self.relogio[0][0] < 0.1 * volta:
                self.relogio_antes = self.relogio
            self.relogio = []
        if not self.relogio or p.lap_distance - self.relogio[-1][0] >= 20.0:
            self.relogio.append((p.lap_distance, f.t))

    def _box_certo(self, ctx: RaceContext, falta: float | None) -> Message | None:
        f, p = ctx.frame, ctx.player
        lap = p.laps_completed + 1
        volta = ctx.my_pace() or ctx.fastest_lap_time()
        if (falta is None or not volta or f.car.pit_requested or self.anunciado == lap or p.pit_mode is not PitMode.NONE
                or f.session.kind is not SessionKind.RACE or f.flags.full_course_yellow or self.fuel is None
                or not CEDO_CABE_S <= falta <= min(CEDO_S, CEDO_VOLTA * volta) or ctx.drive_through_pending()):
            return None
        if not self.fuel.sem_outra_volta(ctx):
            return None
        self.anunciado = self.fuel.box_anunciado = lap
        self.request_said_t = f.t
        self.pedido_sem_litros = not self._refill(ctx)
        texto = self.box_request_text(ctx).replace(L("Box confirmado.", "Box confirmed."),
                                                   L("Box nessa volta.", "Box this lap."), 1)
        m = self.msg(ctx, "pedido", "box_confirmado_completo", Priority.ALTA, level=1, ttl=PEDIDO_VALE_S, texto=texto)
        if m is not None:
            m.still_valid = lambda: ctx.player is not None and ctx.player.pit_mode is PitMode.NONE and (
                (d := self._falta_para_desviar(ctx)) is None or d > PEDIDO_CABE_S)
        return m

    def _lembrete_box(self, ctx: RaceContext) -> Message | None:
        f = ctx.frame
        limite = self.limite_aprendido.get(f.session.track_id)
        if self.strategy is not None and self.strategy.desistiu_da_parada and self.strategy.chega_sem_parar(ctx):
            texto = L("Lembra: não precisa mais parar, o combustível dá até o fim. Passa reto.",
                      "Remember: no need to stop anymore, the fuel makes it to the end. Stay out.")
            return self.msg(ctx, "entrada", "box_confirmado_completo", Priority.ALTA, level=2, ttl=5, texto=texto)
        texto = L("Lembra, box nessa volta. Limitador", "Remember, box this lap. Limiter")
        texto += L(f" a {N.extenso(limite)}.", f" at {N.extenso(limite)}.") if limite else "."
        if f.session.kind is SessionKind.RACE and not ctx.drive_through_pending():
            texto += self._servico_curto(ctx)
        m = self.msg(ctx, "entrada", "box_confirmado_completo", Priority.ALTA, level=2, ttl=5, texto=texto)
        if m is not None:
            m.fura_fila = True
        return m

    def _servico_curto(self, ctx: RaceContext) -> str:
        litros, troca = self._refill(ctx), self._troca_pneus(ctx)
        if (not litros and troca in (None, L("não troca os pneus", "leave the tyres")) and self.strategy is not None
                and self.strategy.indo_consertar(ctx)):
            return L(" Só para consertar.", " Repair only.")
        cap, fuel = ctx.frame.car.fuel_capacity_l, ctx.frame.car.fuel_l
        coisas = []
        if litros and self.pedido_sem_litros:
            coisas.append(L(f"mudou o combustível: coloca {N.litros(litros)}", f"fuel changed: put in {N.litros(litros)}"))
        elif litros:
            coisas.append(L("enche o tanque", "fill the tank") if cap and fuel is not None and litros >= math.floor(cap - fuel)
                          else L(f"coloca {N.litros(litros)}", f"put in {N.litros(litros)}"))
        if troca is not None:
            coisas.append(troca)
        if not coisas:
            return ""
        frase = L(" e ", " and ").join(coisas)
        return f" {frase[0].upper()}{frase[1:]}."

    def _troca_pneus(self, ctx: RaceContext) -> str | None:
        rules, need = ctx.session_rules, ctx.session_rules.min_tyres
        tipo = {"chuva": L("põe pneu de chuva", "fit wet tyres"), "slick": L("põe slick se já sentir aderência",
                "fit slicks if you already feel the grip")}.get(self.troca_de_tipo(ctx) or "")
        if tipo:
            return tipo
        if need and rules.mandatory_pit is not False and not ctx.mandatory_tyres_done(need):
            return L(f"troca {self._rule_tyres(need)}", f"change {self._rule_tyres(need)}")
        if rules.mandatory_pit and need is None and ctx.stops_done == 0:
            return L("confere os pneus que a regra pede", "check the tyres the rule asks for")
        if ctx.tyre_wear_max() is None:
            return None
        de_graca = self._refill(ctx) and self._troca_custa(ctx) <= 1.0
        after = self._next_stint_laps(ctx)
        if (after is None or after >= 3) and (de_graca or self.vale_trocar_pneus(ctx)):
            return L("troca os pneus", "change the tyres")
        return L("não troca os pneus", "leave the tyres")

    def _lembrete_limitador(self, ctx: RaceContext) -> Message | None:
        m = self.msg(ctx, "entrada", "entrada_box_limitador", Priority.ALTA, level=2, ttl=6)
        if m is not None:
            m.fura_fila = True
        return m

    def _countdown(self, ctx: RaceContext, t: float) -> Message | None:
        f, p = ctx.frame, ctx.player
        box, _ = ctx.my_box()
        if box is None or p.lap_distance is None:
            return None
        dist = ctx.distance_to(box)
        if dist is None or dist > f.session.track_length / 2:
            return None
        eta = (dist - ctx.box_brake_lead()) / max(f.car.speed, 5.0) - COUNT_AUDIO_LEAD_S
        if self.count_next != -1 and COUNT_MIN_S <= eta < COUNT_FROM + FALA_ANTES_DA_CONTAGEM_S or (self.count_next or -1) > 0:
            self.contagem_ate = t + 1.5
        if self.count_next is None:
            if eta < COUNT_MIN_S or self._box_is_early(ctx):
                self.count_next = -1
                return None
            self.count_next = min(COUNT_FROM, int(eta))
        n = self.count_next
        if n < 0 or eta > n:
            return None
        while n > 0 and eta < n - 0.6:
            n -= 1
        self.count_next = n - 1
        return Message(key="pit.contagem", text=L(COUNT_WORDS[n], COUNT_WORDS_EN[n]), priority=Priority.EMERGENCIA, level=2,
                       created=t, ttl=0.8, radio_fx=False)

    def _obrigatoria(self, ctx: RaceContext) -> Message | None:
        r = ctx.session_rules
        if not r.mandatory_pit or self.obrigatoria_dita or ctx.joined_late or ctx.frame.session.kind is not SessionKind.RACE:
            return None
        n = max(ctx.tyre_stops, default=0)
        if r.min_tyres and n < r.min_tyres:
            if max((w or 0.0 for w in ctx._pit_wear_in or ()), default=0.0) < DESGASTE_PARA_CONTAR:
                return None
            vi = (N.quantidade(n, L("pneu trocado", "tyre changed"), L("pneus trocados", "tyres changed")) if n
                  else L("nenhum pneu trocado", "no tyres changed"))
            return self.msg(ctx, "obrigatoria", "parada_obrigatoria_faltou_pneu", Priority.ALTA, level=1, ttl=60, vi=vi,
                            regra=N.extenso(r.min_tyres))
        self.obrigatoria_dita = True
        pneus = (", " + N.quantidade(n, L("pneu trocado", "tyre changed"), L("pneus trocados", "tyres changed"))) if n else ""
        return self.msg(ctx, "obrigatoria", "parada_obrigatoria_cumprida", Priority.NORMAL, level=2, ttl=150, pneus=pneus)

    def _speeding(self, ctx: RaceContext, t: float) -> Message | None:
        f = ctx.frame
        kmh = f.car.speed * 3.6
        pista = f.session.track_id
        onde, self.limiter_pos = self.limiter_pos, ctx.player.world_pos
        parada = onde is not None and onde == ctx.player.world_pos
        if parada:
            self.limiter_fast_t = None
        elif f.car.pit_limiter and ctx.player.pit_mode is not PitMode.NONE and kmh > 30 and f.car.foot >= PE_NO_LIMITADOR:
            if self.limiter_fast_t is None or abs(kmh - self.limiter_fast_v) > 2.0:
                self.limiter_fast_t, self.limiter_fast_v = t, kmh
            elif t - self.limiter_fast_t >= 1.5:
                real = int(round(kmh / 5.0) * 5)
                if self.limite_aprendido.get(pista) != real:
                    self.limite_aprendido[pista] = real
                    self.speeding_t, self.speeding_max = None, 0.0
                self.limiter_fast_t = None
        else:
            self.limiter_fast_t = None
        limit = self.limite_aprendido.get(pista)
        if limit:
            ctx.session_rules.pit_speed_kmh = limit
        if not limit or self.speeding_said:
            return None
        if ctx.player.pit_mode is PitMode.NONE:
            if self.speeding_t is None:
                return None
            return self._aviso_excesso(ctx, limit)
        if kmh > limit + SPEEDING_MARGIN_KMH and not (f.car.pit_limiter and ctx.player.pit_mode is PitMode.EXITING):
            if self.speeding_t is None:
                self.speeding_t = t
            self.speeding_max = max(self.speeding_max, kmh)
            if t - self.speeding_t < SPEEDING_SAY_AFTER_S:
                return None
        elif self.speeding_t is None:
            return None
        return self._aviso_excesso(ctx, limit)

    def _aviso_excesso(self, ctx: RaceContext, limit: int) -> Message | None:
        self.speeding_said = True
        kind = ctx.frame.session.kind
        if kind is SessionKind.RACE and self.sala_sem_punicao:
            return self.msg(ctx, "acima_limite", "pit_acima_limite_sem_punicao", Priority.ALTA, level=1, ttl=10,
                            vel=N.extenso(round(self.speeding_max)), limite=N.extenso(limit))
        extra = {}
        if kind is SessionKind.RACE:
            self.ja_tinha_punicao = self.ja_tinha_punicao or ctx.time_penalty_s > 0
            extra = {"pen": N.extenso(round(PUNICAO_PIT_S)), "total": punicao.somar(ctx, PUNICAO_PIT_S)}
            self.tabela_vista, self.pena_em_olhada = None, True
            if self.on_excesso is not None:
                self.on_excesso()
        frase = {SessionKind.RACE: "pit_acima_limite_corrida",
                 SessionKind.QUALIFY: "pit_acima_limite_classificacao"}.get(kind, "pit_acima_limite_treino")
        if ctx.frame.session.test_day or kind is SessionKind.TIME_ATTACK:
            frase = "pit_acima_limite_teste"
        return self.msg(ctx, "acima_limite", frase, Priority.ALTA, level=1, ttl=10 if kind is not SessionKind.RACE else 20,
                        vel=N.extenso(round(self.speeding_max)), limite=N.extenso(limit), **extra)

    def olhou_na_entrada(self, ctx: RaceContext, vista: bool | None) -> None:
        if vista and self.speeding_t is None and not self.speeding_said:
            self.ja_tinha_punicao = True

    def _punicao_na_tabela(self, ctx: RaceContext) -> Message | None:
        (vista, letras), self.tabela_vista = self.tabela_vista, None
        em_olhada, self.pena_em_olhada = self.pena_em_olhada, False
        if not em_olhada or self.ja_tinha_punicao or vista is None:
            return None
        if vista and letras != "DT":
            self.ja_tinha_punicao = True
            return None
        ctx.time_penalty_s = max(ctx.time_penalty_s - PUNICAO_PIT_S, 0.0)
        if vista:
            self.ja_tinha_punicao = True
            return None
        self.sala_sem_punicao = True
        return self.msg(ctx, "punicao_desfeita", "pit_punicao_desfeita", Priority.ALTA, level=1, ttl=30,
                        pen=N.extenso(round(PUNICAO_PIT_S)))

    def valor_na_tela(self, ctx: RaceContext, segundos: float) -> bool:
        if not self.pena_em_olhada:
            return False
        self.pena_em_olhada, self.ja_tinha_punicao = False, True
        ctx.time_penalty_s += segundos - PUNICAO_PIT_S
        return True

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is not None and p is not None:
            if p.pit_mode in (PitMode.ENTERING, PitMode.STOPPED):
                self.lane_guess = True
            elif p.pit_mode is PitMode.EXITING or not f.car.pit_limiter:
                self.lane_guess = False
        em_jogo = f is not None and (f.session.phase is SessionPhase.GREEN or (
            f.session.phase is SessionPhase.COUNTDOWN and f.session.kind is not SessionKind.RACE))
        if f is None or p is None or ctx.over or not em_jogo or not f.in_car:
            if p is not None:
                self.prev_pit = p.pit_mode
            return out
        t, car = f.t, f.car

        self._anota_relogio(f, p)
        entry, known = ctx.pit_entry_distance()
        falta = self._falta_para_desviar(ctx)
        perto = falta is not None and falta < CURTO_S
        if (car.pit_requested and not self.was_requested and p.pit_mode is PitMode.NONE
                and t - self.request_said_t > REQUEST_REPEAT_S):
            ja_dito = self.anunciado == p.laps_completed + 1
            if not ja_dito:
                self.request_said_t = t
                self.pedido_sem_litros = not self._refill(ctx)
            if ja_dito:
                pass
            elif perto and car.pit_limiter is False:
                self.approach_warned = True
                out.append(self._lembrete_limitador(ctx))
            else:
                m = self.msg(ctx, "pedido", "box_confirmado_completo", Priority.ALTA, level=2, ttl=PEDIDO_VALE_S,
                             texto=self.box_request_text(ctx))
                if m is not None:
                    m.still_valid = lambda: self._pedido_ainda_vale(ctx, t)
                out.append(m)

        out.append(self._box_certo(ctx, falta))

        rules = ctx.session_rules
        if rules.mandatory_pit and ctx.stops_done == 0 and f.session.kind is SessionKind.RACE \
                and any(isinstance(e, ev.LapCompleted) for e in events):
            remaining = ctx.laps_remaining()
            if remaining is not None and remaining <= 1.6 and self.mandatory_warned < 2:
                self.mandatory_warned = 2
                out.append(self.msg(ctx, "obrigatoria", "parada_obrigatoria_ultima", Priority.EMERGENCIA, level=1,
                                    ttl=40))
            elif remaining is not None and remaining <= 3.6 and self.mandatory_warned < 1:
                self.mandatory_warned = 1
                out.append(self.msg(ctx, "obrigatoria", "parada_obrigatoria_falta", Priority.ALTA, level=1, ttl=40,
                                    voltas=N.voltas(remaining)))
        if any(isinstance(e, ev.PitExited) and e.stopped_time is not None for e in events):
            out.append(self._obrigatoria(ctx))
        if not car.pit_requested or (falta is None and p.lap_distance is not None
                                     and p.lap_distance < SEM_ENTRADA_VOLTA * (f.session.track_length or 0.0)):
            self.approach_warned = False
        self.was_requested = car.pit_requested

        if car.pit_requested and not self.approach_warned and p.pit_mode is PitMode.NONE and car.pit_limiter is False \
                and car.speed > ANDANDO:
            if falta is not None and falta <= LEMBRETE_S:
                self.approach_warned = True
                if t - self.request_said_t > ACABOU_DE_DIZER_S:
                    out.append(self._lembrete_box(ctx) if falta >= CURTO_S else self._lembrete_limitador(ctx))
            elif not known and f.session.track_length and p.lap_distance is not None \
                    and p.lap_distance >= SEM_ENTRADA_VOLTA * f.session.track_length:
                self.approach_warned = True
                if t - self.request_said_t > ACABOU_DE_DIZER_S:
                    out.append(self.msg(ctx, "entrada", "entrada_desconhecida", Priority.ALTA, level=2, ttl=10))

        if p.pit_mode is PitMode.ENTERING and self.prev_pit is PitMode.NONE:
            self.entry_t, self.entry_warned = t, False
            self.chegou_de_chuva = pneu_de_chuva(p.tyre_compound) is True
            if self.on_entrada is not None and ctx.frame.session.kind is SessionKind.RACE:
                self.on_entrada()
            self.count_next = None
            self.speeding_t, self.speeding_max, self.speeding_said = None, 0.0, False
        if p.pit_mode in (PitMode.ENTERING, PitMode.EXITING) or (self.speeding_t is not None and not self.speeding_said):
            out.append(self._speeding(ctx, t))
        if self.tabela_vista is not None:
            out.append(self._punicao_na_tabela(ctx))
        if p.pit_mode is PitMode.ENTERING and (car.pit_requested or not ctx.drive_through_pending()):
            out.append(self._countdown(ctx, t))
        if p.pit_mode is PitMode.ENTERING and self.entry_t is not None and not self.entry_warned \
                and car.pit_limiter is False and t - self.entry_t >= LIMITER_GRACE_S:
            self.entry_warned = True
            out.append(self.msg(ctx, "limitador", "limitador_ligar", Priority.EMERGENCIA, level=1, ttl=5))

        if p.pit_mode is PitMode.EXITING and self.prev_pit is not PitMode.EXITING and t - self.saida_t >= SAIDA_DE_NOVO_S:
            self.saida_t = t
            if self.prev_pit is PitMode.GARAGE or ctx.tyres_changed_now():
                molhada = self.weather is not None and self.weather.molhou and self.chegou_de_chuva \
                    and pneu_de_chuva(p.tyre_compound) is False
                m = self.msg(ctx, "saida", "saida_box_slick_molhada" if molhada else "saida_box_pneu_frio", Priority.ALTA,
                             level=1 if molhada else 2, ttl=10)
                if m is not None and pista_fria(ctx) and not molhada:
                    g = N.extenso(round(f.weather.track_c or 0.0))
                    m.text += L(f" Pista a {g} graus: o pneu vai demorar a esquentar.",
                                f" Track at {g} degrees: the tyres will take a while to warm up.")
                out.append(m)
            else:
                out.append(self.msg(ctx, "saida", "saida_box", Priority.ALTA, level=3, ttl=8))
            self.forgot_warned = False
        going_in = car.pit_requested or (known and entry is not None and p.lap_distance is not None
                                         and 0 < (entry - p.lap_distance) % f.session.track_length < 600)
        sem_posicao = p.laps_completed == 0 and not p.lap_distance
        if p.pit_mode is PitMode.NONE and car.pit_limiter and not going_in and not sem_posicao \
                and not self.lane_guess:
            if self.limiter_on_track_since is None:
                self.limiter_on_track_since = t
            elif t - self.limiter_on_track_since >= FORGOT_LIMITER_S and not self.forgot_warned:
                self.forgot_warned = True
                out.append(self.msg(ctx, "limitador", "limitador_desligar", Priority.EMERGENCIA, level=1, ttl=6))
        else:
            self.limiter_on_track_since = None
        self.prev_pit = p.pit_mode
        return out
