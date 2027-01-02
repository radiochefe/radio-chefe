from __future__ import annotations

import math
import re
import time
from dataclasses import replace
from typing import TYPE_CHECKING

from radiochefe import idioma
from radiochefe.engineer import punicao
from radiochefe.engineer.monitors.track_mapper import LONGA_M
from radiochefe.engineer.monitors.tyres import graus_da_pista, pista_fria
from radiochefe.engineer.monitors.weather import PINGOS, PRIMEIROS_PINGOS, SECO_ABAIXO, nivel, nome_da_chuva
from radiochefe.idioma import L
from radiochefe.speech_in.commands import Intent, normalize, posicao_falada
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import field, weather_plan
from radiochefe.state.race_context import GAP_MINIMO_S
from radiochefe.telemetry.model import CarStatus, PitMode, SessionKind, SessionPhase
from radiochefe.tracks.model import load_track
from radiochefe.vision.session_rules import parse_duration

if TYPE_CHECKING:
    from radiochefe.engine import Engine

LEVELS = {"nivel_silencio": 1, "nivel_necessario": 2, "nivel_normal": 3, "nivel_fala_mais": 4}
VOLUME_STEP = 0.15

CONFIRMA_DEPOIS_DE = 0.5
_CONFIRMACOES = {"ok", "okay", "beleza", "ta bom", "esta bom", "entendi", "ja entendi", "ja sei", "got it",
                 "i know", "copy", "copy that", "understood", "alright"}
_PARA_DE_VERDADE = {"para", "parar", "chega", "cala", "stop", "enough", "cancel", "radio", "chefe", "chef"}


def _so_confirmacao(texto: str) -> bool:

    t = normalize(texto)
    palavras = set(t.split())
    return bool(palavras) and not (palavras & _PARA_DE_VERDADE) and any(
        f" {c} " in f" {t} " for c in _CONFIRMACOES)


IMPORTANTE = ("box", "litro", "parar", "parada", "coloca", "chega", "dano", "conserta", "pneu", "volta", "falta",
              "obrigatória", "punição", "segundos",
              "litre", "stop", "pit", "put in", "make it", "damage", "repair", "tyre", "lap", "to go", "mandatory",
              "penalty", "seconds")


REPETE_INTEIRA = {"resposta.regras", "resposta.piloto_info"}


def resumo(msg: Message) -> str:
    if msg.short_text:
        return msg.short_text
    if len(msg.text) <= 110 or msg.key in REPETE_INTEIRA:
        return msg.text
    frases = [f.strip() for f in re.split(r"(?<=[.!?])\s+", msg.text) if f.strip()]
    chave = [f for f in frases if any(k in f.lower() for k in IMPORTANTE)]
    return " ".join((chave or frases)[:2])


def _voltas_faltando(restante: float) -> int:
    return max(math.ceil(restante - FIM_DE_VOLTA), 1)


FIM_DE_VOLTA = 0.2
FIM_SEM_PALPITE = 8
SO_CHUVA = {"chuva", "chover", "chovendo", "previsão", "rain", "raining", "forecast"}
SO_TEMPERATURA = {"temperatura", "asfalto", "quente", "fria", "calor", "frio", "esfriar", "esquentar",
                  "temperature", "temp", "asphalt", "hot", "cold", "cooling", "warming"}


class Responder:
    def __init__(self, engine: Engine) -> None:
        self.e = engine
        self._plano_dito = False

    def _say(self, key: str, phrase: str, **values) -> Message | None:
        text = self.e.phrases.montar(phrase, **values)
        if not text:
            return None
        now = self.e.ctx.frame.t if self.e.ctx.frame else time.perf_counter()
        return Message(key=f"resposta.{key}", text=text, priority=Priority.ALTA, level=1, created=now, ttl=25,
                       post_race_ok=True)

    SEMPRE = frozenset({"repete", "volume_mais", "volume_menos", "nivel_silencio", "nivel_necessario", "nivel_normal",
                        "nivel_fala_mais", "parar_fala", "regras", "clima", "campeonato"})
    DE_POSICAO = frozenset({"visao_geral", "posicao_virtual", "lider", "rival_frente", "rival_tras", "classe_frente",
                            "classe_tras"})

    def fora_da_sessao(self) -> bool:
        ctx = self.e.ctx
        return bool(getattr(self.e, "fora_da_sessao", False) or ctx.frame is None or ctx.over)

    def _planeja_a_corrida(self, name: str) -> bool:
        f = self.e.ctx.frame
        return name == "estrategia" and f is not None and f.session.kind is not SessionKind.RACE

    def _sem_sessao(self) -> bool:
        return bool(getattr(self.e, "fora_da_sessao", False) or self.e.ctx.frame is None)

    def total_de_carros(self) -> int:
        ctx, f = self.e.ctx, self.e.ctx.frame
        agora = len(field.competitors(f))
        return max(agora, len(ctx.grid_positions)) if f and f.session.kind is SessionKind.RACE else agora

    def _ultimo_resultado(self) -> Message | None:
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not p.position:
            return self._say("fora", "fora_sem_resultado")
        na, a_ = {SessionKind.RACE: (L("na corrida", "race"), L("A corrida", "The race")),
                  SessionKind.QUALIFY: (L("na classificação", "qualifying"), L("A classificação", "Qualifying")),
                  SessionKind.PRACTICE: (L("no treino", "practice"), L("O treino", "Practice"))}.get(
            f.session.kind, (L("na sessão", "session"), L("A sessão", "The session")))
        largada = ""
        if f.session.kind is SessionKind.RACE and ctx.start_position:
            largada = L(f"largamos pê {N.extenso(ctx.start_position)} e ", f"we started P {N.extenso(ctx.start_position)} and ")
        fim = L(f"terminamos pê {N.extenso(p.position)} de {N.extenso(self.total_de_carros())}",
                f"finished P {N.extenso(p.position)} of {N.extenso(self.total_de_carros())}")
        abertura = "fora_ultimo" if self._sem_sessao() else "fora_acabou"
        return self._say("fora", abertura, na_sessao=na, a_sessao=a_, resultado=largada + fim)

    def respond(self, intent: Intent) -> list[Message]:
        name = intent.name
        handler = getattr(self, f"_{name}", None)
        if handler is None:
            return []
        if intent.parcial and name not in self.SEMPRE and (not getattr(self.e, "jogo_aberto", True) or self._sem_sessao()):
            return []
        if name not in self.SEMPRE and not getattr(self.e, "jogo_aberto", True):
            out = self._say("fora", "jogo_fechado")
        elif name not in self.SEMPRE and self.fora_da_sessao() and not self._planeja_a_corrida(name):
            out = (self._ultimo_resultado() if name in self.DE_POSICAO
                   else self._say("fora", "fora_da_sessao" if self._sem_sessao() else "sessao_acabou"))
        else:
            out = handler(intent)
        if out is None:
            return []
        msgs = [m for m in (out if isinstance(out, list) else [out]) if m]
        for m in msgs:
            m.key = f"resposta.{name}"
            if name in self.SOBRE_A_PARADA and self._na_pista():
                m.still_valid = self._na_pista
        return msgs

    SOBRE_A_PARADA = frozenset({"estrategia", "opcoes_estrategia", "posicao_virtual"})

    def _na_pista(self) -> bool:
        p = self.e.ctx.player
        return p is not None and p.pit_mode is PitMode.NONE

    def _parar_fala(self, i: Intent) -> None:
        if _so_confirmacao(i.text):
            sp = self.e.speaker
            now = self.e.ctx.frame.t if self.e.ctx.frame else 0.0
            if sp.playing is None:
                return None
            if sp.progress(now) < CONFIRMA_DEPOIS_DE:
                self.e._interrupt_for_voice(now)
                return None
        self.e.hush()

    def _nivel(self, name: str) -> Message | None:
        self.e.level = LEVELS[name]
        return self._say("nivel", name)

    def _nivel_silencio(self, i: Intent):
        now = self.e.ctx.frame.t if self.e.ctx.frame else 0.0
        if self.e.speaker.busy(now) or now - self.e.last_spoken_at < 3.0:
            self.e.hush()
            return None
        return self._nivel(i.name)

    def _nivel_necessario(self, i: Intent):
        return self._nivel(i.name)

    def _nivel_normal(self, i: Intent):
        return self._nivel(i.name)

    def _nivel_fala_mais(self, i: Intent):
        return self._nivel(i.name)

    def _volume_mais(self, _i: Intent):
        self.e.speaker.set_volume(self.e.speaker.volume + VOLUME_STEP)
        return self._say("volume", "volume_mais")

    def _volume_menos(self, _i: Intent):
        self.e.speaker.set_volume(self.e.speaker.volume - VOLUME_STEP)
        return self._say("volume", "volume_menos")

    def _repete(self, _i: Intent):
        last = next((m for _, m in reversed(self.e.speaker.spoken) if m.key != "resposta.repete"
                     and not m.key.startswith(("resposta.volume", "resposta.nivel"))), None)
        if last is None:
            return self._say("repete", "nada_para_repetir")
        now = self.e.ctx.frame.t if self.e.ctx.frame else 0.0
        self.e.scheduler.queue = [m for m in self.e.scheduler.queue if not (m.retried and m.key == last.key)]
        texto = resumo(last)
        if last.key == "rivais.lideranca" and last.still_valid is not None and not last.still_valid():
            f = self.e.ctx.frame
            lider = field.class_leader(f, f.player.car_class) if f and f.player else None
            nome = field.spoken_name(lider.name) if lider is not None and not lider.is_player else None
            texto = L(f"Mudou de novo: agora o líder é {nome}.", f"It changed again: {nome} leads now.") if nome else texto
        return Message(key="resposta.repete", text=texto, priority=Priority.ALTA, level=1, created=now, ttl=15,
                       post_race_ok=True)

    def _fuel_state(self):
        ctx, fuel_mon = self.e.ctx, self.e.fuel
        f = ctx.frame
        if f is None or f.car.fuel_l is None:
            return None
        use = fuel_mon.consumo_de_agora(ctx)
        is_race = f.session.kind is SessionKind.RACE and ctx.race_start_t is not None
        return f.car.fuel_l, use, is_race

    def _antes_da_largada(self) -> bool:
        f = self.e.ctx.frame
        return f is not None and f.session.kind is SessionKind.RACE and self.e.ctx.race_start_t is None

    def _se_1x(self) -> str:
        conta = self.e.ctx.litros_no_1x()
        if conta is None:
            return ""
        por_volta, total = conta
        if total:
            n = N.litros(total)
            return L(f" Se o consumo estiver no autêntico, 1x, são uns {n} para a corrida toda.",
                     f" If fuel usage is on authentic, 1x, it's about {n} for the whole race.")
        n = N.litros_por_volta(por_volta)
        return L(f" Se o consumo estiver no autêntico, 1x, são uns {n} por volta.",
                 f" If fuel usage is on authentic, 1x, it's about {n} a lap.")

    def _time_trial(self) -> bool:
        f = self.e.ctx.frame
        return f is not None and f.session.kind is SessionKind.TIME_ATTACK

    def _combustivel(self, _i: Intent):
        if self._time_trial():
            return self._say("combustivel", "combustivel_time_trial")
        if self.e.ctx.sem_consumo():
            return self._say("combustivel", "combustivel_nao_gasta")
        st = self._fuel_state()
        if st is None:
            return self._say("combustivel", "sem_dados")
        fuel, use, is_race = st
        litros = N.litros(fuel)
        if not use and self._antes_da_largada():
            return self._say("combustivel", "combustivel_sem_volta", litros=litros, se_1x=self._se_1x())
        if not use:
            return self._say("combustivel", "combustivel_sem_consumo", litros=litros)
        voltas = N.voltas(fuel / use)
        consumo = N.consumo(use)
        if not is_race or self.e.ctx.over or self.e.ctx.laps_remaining() is None:
            return self._say("combustivel", "combustivel_simples", litros=litros, voltas=voltas, consumo=consumo)
        voltas = N.voltas_aprox(fuel / use)
        return self._com_economia(self._fuel_plan("combustivel", litros=litros, voltas=voltas, consumo=consumo,
                                                  mapa=self._map_text()))

    def _economizar(self, i: Intent):
        eco, ctx = self.e.economia, self.e.ctx
        st = self._fuel_state()
        if self._time_trial() or ctx.sem_consumo() or st is None or not st[1] or not st[2] or ctx.over:
            return self._combustivel(i)
        if eco.ativa and (texto := eco.resposta(ctx).strip()):
            if eco.liberado(ctx):
                eco.liberou(ctx)
            return self._say("economizar", "estrategia_plano", texto=texto)
        fora = self._fuel_outlook()
        if fora is not None and self._plano_do_combustivel() == "chega":
            return self._say("economizar", "economizar_nao_precisa", sobra=N.litros(fora[0]))
        mon = self.e.fuel
        if mon.espera is not None and (mon.espera.mandou or mon.mapa_baixo()) and (plano := mon.espera.texto(ctx)):
            return self._say("economizar", "estrategia_plano", texto=self._ja_poupa(ctx) + plano)
        m = self._combustivel(i)
        if m is not None and mon.mapa_baixo():
            m.text = self._ja_poupa(ctx) + m.text
        elif m is not None:
            m.text = L("Agora não estamos economizando. ", "We're not saving fuel right now. ") + m.text
        return m

    def _ja_poupa(self, ctx) -> str:
        mon = self.e.fuel
        if not mon.mapa_baixo():
            return ""
        normal, agora = mon._no_mapa(ctx)
        if normal is None or not agora or sum(normal - x for x in agora) < 0.4:
            return L("O mapa está no baixo, estamos economizando. Quanto já poupamos eu digo daqui a pouco. ",
                     "The map is on low, we're saving. I'll tell you how much shortly. ")
        return L(f"O mapa está no baixo, e já poupamos {N.litros(sum(normal - x for x in agora))}. ",
                 f"The map is on low, and we've saved {N.litros(sum(normal - x for x in agora))}. ")

    def _com_economia(self, m):
        eco, ctx = self.e.economia, self.e.ctx
        if m is None or self._plano_dito:
            self._plano_dito = False
            return m
        if eco.paradas == 0 and self._plano_do_combustivel() == "parar" and not eco.cuida(ctx):
            return m
        m.text += eco.resposta(ctx)
        if eco.liberado(ctx):
            eco.liberou(ctx)
        return m

    def _map_text(self) -> str:
        return ""

    def _fuel_outlook(self):
        ctx, mon = self.e.ctx, self.e.fuel
        use = mon.consumo_de_agora(ctx)
        remaining = ctx.laps_remaining()
        fuel = ctx.frame.car.fuel_l
        if not use or remaining is None or fuel is None:
            return None
        previsto = ctx.sc_previsto if not ctx.frame.flags.full_course_yellow else 0.0
        return fuel - use * (remaining - previsto), mon.real_short(ctx, use), remaining, use

    def plano_do_clima(self) -> str:
        out = self._fuel_outlook() if self.e.ctx.frame is not None else None
        if out is None or out[0] < 0:
            return ""
        m = self._so_o_clima(out[0])
        return m.text if m is not None else ""

    def _so_o_clima(self, sobra: float) -> Message | None:
        from radiochefe.engineer.monitors.weather import pneu_de_chuva

        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None or (wet := pneu_de_chuva(p.tyre_compound)) is None:
            return None
        if ctx.session_rules.mandatory_pit and p.index not in ctx.cars_stopped:
            return None
        chove = (f.weather.rain or 0.0) >= 0.2
        vem_chuva = any(x.clima in weather_plan.CHOVE for x in weather_plan.faltam(ctx))
        if not wet and not chove and not vem_chuva:
            return None
        previsto = weather_plan.texto_do_que_vem(ctx)
        previsto = f" {previsto}" if previsto else ""
        if wet and weather_plan.chove_ate_o_fim(ctx):
            previsto = L(" Previsão: chuva até o fim.", " Forecast: rain to the end.")
            return Message(key="resposta.estrategia", text=L(
                f"Combustível até o fim, sobrando {N.litros(sobra)}.{previsto} O pneu é esse mesmo: vamos assim até a"
                " bandeirada.", f"Fuel to the end, with {N.litros(sobra)} to spare.{previsto} These are the right tyres:"
                " we stay like this to the flag."), priority=Priority.ALTA, level=1, created=f.t, ttl=25, post_race_ok=True)
        incerto = wet and not previsto and (any(x.clima == "aleatorio" for x in weather_plan.plano(ctx))
                                            or (ctx.laps_remaining() or 99) <= FIM_SEM_PALPITE)
        if incerto and chove:
            return Message(key="resposta.estrategia", text=L(
                f"Combustível até o fim, sobrando {N.litros(sobra)}. O pneu é esse mesmo. Se o tempo mudar, eu aviso.",
                f"Fuel to the end, with {N.litros(sobra)} to spare. These are the right tyres. If the weather changes, I'll"
                " tell you."), priority=Priority.ALTA, level=1, created=f.t, ttl=25, post_race_ok=True)
        if wet:
            depois = L(" Quando a pista secar e o pneu de chuva começar a cair, vale parar para o slick.",
                       " When the track dries and the wet tyre starts to fade, it's worth stopping for slicks.")
        else:
            depois = L(" Se a chuva apertar e o slick não segurar, vale parar para o pneu de chuva.",
                       " If the rain gets heavier and the slick can't hold on, it's worth stopping for wets.")
        texto = L(f"Combustível até o fim, sobrando {N.litros(sobra)}. Agora a estratégia depende do clima."
                  f"{previsto}{depois}",
                  f"Fuel to the end, with {N.litros(sobra)} to spare. Now the strategy depends on the weather."
                  f"{previsto}{depois}")
        return Message(key="resposta.estrategia", text=texto, priority=Priority.ALTA, level=1, created=f.t, ttl=25,
                       post_race_ok=True)

    def _plano_do_combustivel(self) -> str | None:
        ctx, mon, out = self.e.ctx, self.e.fuel, self._fuel_outlook()
        if out is None:
            return None
        sobra, short, remaining, use = out
        if short is None or short <= 0:
            return "chega"
        if mon.obrigatoria_pendente(ctx) and ctx.session_rules.refuel_allowed is not False:
            return "parar"
        if sobra >= 0:
            return "justo"
        return "economia" if 100 * short / max(remaining - 0.5, 1.0) / use <= mon.rule.economia_maxima_pct else "parar"

    def _fuel_plan(self, key: str, **base):
        ctx, mon = self.e.ctx, self.e.fuel
        out = self._fuel_outlook()
        if out is None:
            return self._say(key, "estrategia_sem_dados")
        sobra, short, remaining, use = out
        base.setdefault("mapa", "")
        base["faltam"] = N.faltam_voltas(remaining)
        if remaining > 1.05:
            base["faltam"] += L(" contando esta", " counting this one")
        base["Faltam"] = base["faltam"][0].upper() + base["faltam"][1:]
        prefix = "combustivel" if key == "combustivel" else "estrategia"
        plano = self._plano_do_combustivel()
        eco = self.e.economia
        if (plano != "parar" or eco.cuida(ctx)) and eco.paradas == 0 and eco.resposta(ctx):
            return self._say(key, f"{prefix}_economizando", **base)
        if short is None or plano == "chega":
            if prefix == "estrategia" and (clima := self._so_o_clima(sobra)):
                return clima
            return self._say(key, f"{prefix}_chega" if prefix == "combustivel" else "estrategia_sem_parada",
                             sobra=N.litros(sobra), **base)
        if plano == "justo":
            return self._say(key, f"{prefix}_chega_justo", sobra=N.litros(sobra), **base)
        if plano == "economia":
            per_lap_saving = short / max(remaining - 0.5, 1.0)
            frase = f"{prefix}_nao_chega_economia" if prefix == "combustivel" else "estrategia_economia"
            return self._say(key, frase, por_volta=N.litros_por_volta(per_lap_saving), falta=N.litros(-sobra),
                             **base)
        box_lap = mon.planned_box_lap(ctx, use) or (ctx.laps_completed + 1)
        refill = mon.litres_short(ctx, use) or short
        frase = f"{prefix}_nao_chega_parar" if prefix == "combustivel" else "estrategia_parar"
        n = mon.paradas_ate_o_fim(ctx, use)
        if prefix == "estrategia" and (texto := eco.plano(ctx, N.no_fim_da_volta(box_lap, ctx.laps_completed + 1))):
            self._plano_dito = True
            return self._say(key, "estrategia_plano", texto=texto)
        varias = prefix == "estrategia" and n > 1
        if varias:
            frase, base["paradas"] = "estrategia_parar_mais_vezes", N.extenso(n, True)
            base["tanque"] = mon.conta_do_tanque(ctx, use)
        elif prefix == "estrategia" and (espera := self.e.strategy.parada_na_chuva(ctx)):
            return self._say(key, "estrategia_parar_na_chuva", quando=espera, com=self.e.strategy.junta_com(ctx),
                             abastecer=mon.abastecer_txt(ctx, use, refill, margem=True), **base)
        return self._say(key, frase, no_fim=N.no_fim_da_volta(box_lap, ctx.laps_completed + 1),
                         abastecer=mon.abastecer_txt(ctx, use, refill, margem=prefix == "estrategia", so_esta=varias), **base)

    def _estrategia(self, _i: Intent):
        if self._time_trial():
            return self._say("estrategia", "time_trial_sem_corrida")
        st = self._fuel_state()
        if st is None:
            return self._say("estrategia", "sem_dados")
        fuel, use, is_race = st
        reason = self.e.damage.box_reason(self.e.ctx)
        if reason and not self.e.damage.late_no_stop(self.e.ctx):
            plano = L("Box para reparar.", "Box for repairs.")
            if is_race and self.e.ctx.player is not None and self.e.ctx.player.pit_mode is PitMode.NONE:
                vem = weather_plan.texto_do_que_vem(self.e.ctx) if weather_plan.faltam(self.e.ctx) else ""
                plano = " ".join(x for x in (self.e.strategy.texto_do_conserto(self.e.ctx), vem) if x)
            return self._say("estrategia", "estrategia_dano", motivo=reason, plano=plano)
        sem_consumo = self.e.ctx.sem_consumo()
        if not is_race and sem_consumo:
            return self._say("estrategia", self._sem_consumo_frase(), clima=weather_plan.estrategia_do_clima(
                self.e.ctx, bool(self.e.ctx.session_rules.mandatory_pit)))
        if not is_race:
            plan = self.e.strategy.race_plan(self.e.ctx)
            if plan:
                return self._say("estrategia", "estrategia_plano", texto=plan)
            if use:
                if self.e.ctx.frame.session.test_day:
                    return self._say("estrategia", "estrategia_teste", voltas=N.voltas(fuel / use))
                if self.e.ctx.session_rules.duration:
                    return self._say("estrategia", "estrategia_sem_ritmo", voltas=N.voltas(fuel / use))
                return self._say("estrategia", "estrategia_treino", voltas=N.voltas(fuel / use))
            if self._antes_da_largada():
                return self._say("estrategia", "estrategia_sem_volta", se_1x=self._se_1x())
            return self._say("estrategia", "estrategia_treino_sem_consumo")
        if (not use and not sem_consumo) or self.e.ctx.laps_remaining() is None:
            return self._say("estrategia", "estrategia_sem_dados")
        if (texto := self.e.strategy.resposta_no_sc(self.e.ctx)) is not None:
            return self._say("estrategia", "estrategia_plano", texto=texto)
        if self.e.weather.vale_slick(self.e.ctx):
            return self._say("estrategia", "estrategia_plano", texto=L(
                "O traçado deve estar secando, o pneu de chuva está esquentando. Olha a pista: se a faixa onde os carros passam"
                " está mais clara e sem brilho, eu pararia para o slick. As voltas que faltam pagam a parada.",
                "The racing line should be drying, the wets are heating up. Look at the track: if the strip where the cars run"
                " is lighter with no shine, I'd stop for slicks. The laps left pay for the stop."))
        if sem_consumo:
            return self._say("estrategia", self._sem_consumo_frase(), clima="")
        if self.e.fuel.espera is not None and (plano := self.e.fuel.espera.texto(self.e.ctx)):
            faltam = N.faltam_voltas(self.e.ctx.laps_remaining() or 0.0)
            obrig = self.e.fuel.obrigatoria_pendente(self.e.ctx)
            return self._say("estrategia", "estrategia_plano", texto=faltam[0].upper() + faltam[1:] + (
                L(" contando esta, e ainda precisamos parar uma vez", " counting this one, and we still need to stop once"))
                + (L(", que já é a obrigatória. ", ", which is also the mandatory one. ") if obrig else ". ") + plano)
        texto = self._estrategia_daqui(use)
        sc = self.e.strategy.plano_no_sc(self.e.ctx)
        if texto:
            return self._com_economia(self._say("estrategia", "estrategia_plano", texto=self._map_text() + texto + sc))
        plano = self._com_economia(self._fuel_plan("estrategia", mapa=self._map_text()))
        return replace(plano, text=plano.text + sc) if plano is not None and sc else plano

    def _quando_sai_o_sc(self) -> str:
        r, s = self.e.ctx.session_rules, self.e.ctx.frame.session if self.e.ctx.frame else None
        if r.sc_momento == -1:
            return L("Safety car aleatório.", "Random safety car.")
        if not r.sc_momento:
            return L("Tem safety car programado.", "There's a scheduled safety car.")
        corrida = s is not None and s.kind is SessionKind.RACE
        minutos, voltas, _ = parse_duration(r.duration)
        minutos = float(minutos) if minutos else None
        if corrida and (s.laps_total or s.time_total):
            voltas, minutos = s.laps_total, None if s.laps_total else (s.time_total or 0) / 60
        onde = ""
        if voltas:
            onde = L(f", lá pela volta {N.extenso(max(math.ceil(voltas * r.sc_momento / 100), 1), True)}",
                     f", around lap {N.extenso(max(math.ceil(voltas * r.sc_momento / 100), 1))}")
        elif minutos:
            m = round(minutos * r.sc_momento / 100)
            onde = (L(f", lá pelos {N.extenso(m)} minutos", f", around {N.extenso(m)} minutes in") if m > 1 else
                    L(", logo no começo", ", right at the start"))
        return L(f"Safety car programado aos {N.extenso(r.sc_momento)} por cento da corrida{onde}.",
                 f"Scheduled safety car at {N.extenso(r.sc_momento)} percent of the race{onde}.")

    def _sem_consumo_frase(self) -> str:
        ctx = self.e.ctx
        falta = (self.e.strategy.needs_stop(ctx) == "obrigatoria" if ctx.race_start_t is not None
                 else bool(ctx.session_rules.mandatory_pit))
        return "estrategia_nao_gasta_obrigatoria" if falta else "estrategia_nao_gasta"

    def _estrategia_daqui(self, use: float) -> str | None:
        ctx = self.e.ctx
        rules, p = ctx.session_rules, ctx.player
        if not rules.mandatory_pit or p is None:
            return None
        out = self._fuel_outlook()
        if out is None:
            return None
        sobra, short, remaining, _ = out
        if remaining <= 1.0:
            return None
        inferida = ctx.stopped_before_join(use)
        pendente = (p.index not in ctx.cars_stopped or not ctx.mandatory_tyres_done(rules.min_tyres)) and not inferida
        if not pendente:
            return None
        faltam = N.faltam_voltas(remaining)
        pneus = L(f" com {N.extenso(rules.min_tyres)} pneus",
                  f" with {N.extenso(rules.min_tyres)} tyres") if rules.min_tyres else ""
        aviso = (L(" Liguei com a corrida andando: se você já fez, ignora essa parte.",
                   " I came on with the race already running: if you've already done it, ignore that part.")
                 if ctx.joined_late else "")
        plano, last, atual = self.e.fuel.planned_box_lap(ctx, use), None, ctx.laps_completed + 1
        ja = (self.e.weather.level == "forte" and self.e.weather.troca_de_tipo(ctx) == "chuva"
              and not self.e.weather.slick_ainda_serve(ctx))
        if ja:
            plano = self.e.fuel.next_entry_lap(ctx) or ctx.laps_completed + 1
        if short is None or short <= 0:
            comb = L(f"combustível não precisa, sobram uns {N.litros(sobra)} no fim",
                     f"no fuel needed, about {N.litros(sobra)} left at the end")
        else:
            refill = self.e.fuel.litres_short(ctx, use) or short
            quanto = self.e.fuel.abastecer_txt(ctx, use, refill)
            comb = (L(f"coloca {quanto}", f"put in {quanto}") if "," in quanto
                    else L(f"coloca {quanto} e chega ao fim", f"put in {quanto} and we make the end"))
            last = self.e.fuel.box_lap(ctx, use)
        quando = L(f"para {N.na_volta(plano, atual)}, ", f"stop {N.na_volta(plano, atual)}, ") if plano else ""
        limite = ""
        if plano and last and last > plano and not ja:
            ate = N.na_volta(last, atual)
            limite = (L(f" O limite do combustível é a volta {N.extenso(last, feminino=True)}.",
                        f" The fuel limit is lap {N.extenso(last)}.") if last - atual > 3
                      else L(f" O limite do combustível é {ate}.", f" The fuel limit is {ate}."))
        if ja:
            limite = L(" Põe pneu de chuva.", " Fit wet tyres.")
        elif plano and (espera := self.e.strategy.parada_na_chuva(ctx)):
            quando, limite = espera, ""
        return (f"{faltam[0].upper() + faltam[1:]}. "
                + L(f"Ainda falta a parada obrigatória{pneus}: {quando}{comb}.{limite}{aviso}",
                    f"The mandatory stop{pneus} is still to do: {quando}{comb}.{limite}{aviso}"))

    def _tempo(self, _i: Intent):
        ctx = self.e.ctx
        f = ctx.frame
        if f is None:
            return self._say("tempo", "sem_dados")
        s = f.session
        remaining = ctx.laps_remaining(exato=True)
        if s.laps_total:
            left = math.ceil(ctx.laps_completed + ctx.lap_fraction() + (remaining or 0.0) - 0.01) - ctx.laps_completed
            if left <= 1:
                return self._say("tempo", "tempo_ultima")
            return self._say("tempo", "tempo_voltas", voltas=N.quantidade(left, L("volta", "lap"), L("voltas", "laps"), True))
        if ctx.leader_target_laps is not None and remaining is not None and not s.time_remaining:
            if remaining <= 1.0:
                return self._say("tempo", "tempo_ultima")
            return self._say("tempo", "tempo_acabou", voltas=N.quantidade(_voltas_faltando(remaining), L("volta", "lap"),
                                                                          L("voltas", "laps"), True))
        if s.time_remaining is not None:
            minutos = N.minutos(s.time_remaining) if s.time_remaining >= 60 else L("menos de um minuto", "less than a minute")
            extra = (s.extra_laps_after_time or 0) if s.kind is SessionKind.RACE else 0
            mais = ("" if not extra else L(" mais uma volta", " plus one lap") if extra == 1
                    else L(f" mais {N.voltas(extra)}", f" plus {N.voltas(extra)}"))
            if remaining:
                return self._say("tempo", "tempo_minutos", minutos=minutos, mais=mais,
                                 voltas=N.voltas(_voltas_faltando(remaining)))
            return self._say("tempo", "tempo_minutos_sem_voltas", minutos=minutos, mais=mais)
        return self._say("tempo", "tempo_sem")

    def _track_limits(self, i: Intent):
        m = self._avisos_de_pista(i)
        if m is not None and self.e.ctx.time_penalty_s > 0:
            m.text += punicao.total(self.e.ctx)
        return m

    def _avisos_de_pista(self, _i: Intent):
        ctx = self.e.ctx
        n = ctx.track_limits
        if ctx.drive_through_pending() and ctx.dt_received_lap is not None:
            prazo = self.e.flags.drive_through_laps
            restam = ctx.dt_received_lap + prazo - ctx.laps_completed if prazo else None
            acaba = self.e.flags.corrida_acaba_em(ctx)
            if acaba is not None and acaba > 1:
                quando = L(f" A corrida acaba antes do prazo: só {N.voltas(acaba)} para pagar, contando esta.",
                           f" The race ends before the deadline: only {N.voltas(acaba)} to do it, counting this one.")
            elif acaba == 0:
                quando = L(" Não dá mais para pagar: o jogo soma uns vinte segundos no fim.",
                           " There's no time left to serve it: the game adds about twenty seconds at the end.")
            elif acaba == 1:
                quando = L(" Tem que ser nesta volta.", " It has to be this lap.")
            elif restam is None:
                quando = ""
            elif restam <= 1:
                quando = L(" Tem que ser nesta volta.", " It has to be this lap.")
            else:
                quando = L(f" Faltam {N.extenso(restam, True)} voltas para o prazo, contando esta.",
                           f" {N.extenso(restam).capitalize()} laps left to do it, counting this one.")
            return self._say("tl", "dt_pendente", quando=quando)
        if n == 0:
            return self._say("tl", "tl_nenhum")
        avisos = N.quantidade(n, L("aviso", "warning"), L("avisos", "warnings"))
        if ctx.track_limit_max:
            restam = int(ctx.track_limit_max) - n
            if restam > 0:
                resto = L(f"Ainda temos {N.extenso(restam)} de sobra.", f"We still have {N.extenso(restam)} to spare.")
            elif restam == 0:
                return self._say("tl", "tl_conta_ultimo", n=N.extenso(n).capitalize(), limite=N.extenso(n))
            else:
                resto = L("Já passou do limite, cada novo é punição.", "You're over the limit, every new one is a penalty.")
            return self._say("tl", "tl_conta_limite", avisos=avisos, limite=N.extenso(int(ctx.track_limit_max)),
                             resto=resto)
        return self._say("tl", "tl_conta", avisos=avisos)

    def _regras(self, _i: Intent):
        from radiochefe.vision.session_rules import duration_spoken

        if self._time_trial():
            return self._say("regras", "time_trial_sem_corrida")
        r = self.e.ctx.session_rules
        if not r.known():
            return self._say("regras", "regras_nao_lidas")
        ctx = self.e.ctx
        andando = ctx.race_start_t is not None and ctx.in_race
        partes = []
        f = ctx.frame
        na_corrida = f is not None and f.session.kind is SessionKind.RACE
        if not andando and (r.duration or na_corrida):
            d = (duration_spoken(r.duration) or r.duration.lower()) if r.duration else self._duracao_do_jogo()
            if d:
                partes.append(L(f"Corrida de {d}.", f"Race length: {d}."))
        if andando and r.mandatory_pit and ctx.stops_done > 0 and not ctx.joined_late:
            trocados = max(ctx.tyre_stops, default=0)
            if r.min_tyres and trocados < r.min_tyres:
                partes.append(L(f"Parada feita, mas só com {N.extenso(trocados)} pneus trocados: a regra pede "
                                f"{N.extenso(r.min_tyres)}.",
                                f"Stop done, but only {N.extenso(trocados)} tyres changed: the rule asks for "
                                f"{N.extenso(r.min_tyres)}."))
            elif r.min_tyres:
                partes.append(L(f"Parada obrigatória já feita, com os {N.extenso(trocados)} pneus trocados.",
                                f"Mandatory stop done, with all {N.extenso(trocados)} tyres changed."))
            else:
                partes.append(L("Parada obrigatória já feita.", "Mandatory stop already done."))
        elif andando and r.mandatory_pit and not ctx.joined_late:
            txt = L("Ainda falta a parada obrigatória", "The mandatory stop is still to do")
            if r.min_tyres:
                txt += L(f", trocando no mínimo {N.extenso(r.min_tyres)} pneus",
                         f", changing at least {N.extenso(r.min_tyres)} tyres")
            partes.append(txt + ".")
        elif r.mandatory_pit is not None:
            if not r.mandatory_pit:
                txt = L("A parada no box não é obrigatória", "There's no mandatory pit stop")
            else:
                txt = L("Tem parada obrigatória no box", "There's a mandatory pit stop")
                if r.min_tyres:
                    txt += L(f", trocando no mínimo {N.extenso(r.min_tyres)} pneus",
                             f", changing at least {N.extenso(r.min_tyres)} tyres")
                elif r.min_tyres == 0:
                    txt += L(", sem precisar trocar pneus", ", with no tyre change required")
            partes.append(txt + ".")
        if r.refuel_allowed is not None:
            partes.append(L("Pode reabastecer.", "Refuelling allowed.") if r.refuel_allowed
                          else L("Não pode reabastecer.", "No refuelling."))
        if r.track_limits_max and not andando:
            partes.append(L(f"Limite de {N.extenso(r.track_limits_max)} avisos de pista.",
                            f"Limit of {N.extenso(r.track_limits_max)} track limits warnings."))
        if r.pit_speed_kmh and not andando:
            partes.append(L(f"Pit a {N.extenso(r.pit_speed_kmh)}.", f"Pit speed {N.extenso(r.pit_speed_kmh)}."))
        if r.scheduled_sc is not None:
            partes.append(self._quando_sai_o_sc() if r.scheduled_sc else
                          L("Safety car programado não tem, só se acontecer alguma coisa na pista.",
                            "No scheduled safety car, only if something happens on track."))
        if r.fcy_with_sc:
            partes.append(L("Se tiver bandeira amarela geral, entra o safety car.",
                            "If there's a full course yellow, the safety car comes out."))
        clima = self._clima_agora()
        pode = L("Pode chover: o jogo não me dá a previsão, mas eu aviso uns minutos antes.",
                 "It may rain: the game gives me no forecast, but I'll warn you a few minutes before.")
        previsto = weather_plan.texto_da_corrida(ctx) if not andando else weather_plan.texto_do_que_vem(ctx)
        if previsto:
            partes.append(previsto)
            if na_corrida and clima:
                partes.append(L(f"Agora está {clima}.", f"Right now it's {clima}."))
        elif not na_corrida:
            if r.weather_progression is not None:
                partes.append(L("O clima muda durante a corrida.", "The weather changes during the race.") + f" {pode}"
                              if r.weather_progression else
                              L("O clima não muda durante a corrida.", "The weather doesn't change during the race."))
        elif r.weather_progression is not None:
            if r.weather_progression:
                partes.append(L("O clima muda durante a corrida", "The weather changes during the race")
                              + (L(f", agora está {clima}.", f", right now it's {clima}.") if clima else "."))
                if self.e.weather.chegando:
                    partes.append(L("A chuva está chegando.", "Rain is on the way."))
                elif self.e.weather.level in (None, "seco"):
                    partes.append(pode)
            else:
                partes.append(L("O clima não muda", "The weather doesn't change") + (f": {clima}." if clima else "."))
        elif clima:
            partes.append(L(f"Agora está {clima}.", f"Right now it's {clima}."))
        if not andando:
            volta = {True: L("com volta de apresentação", "with a formation lap"),
                     False: L("sem volta de apresentação", "without a formation lap")}.get(r.formation_lap)
            if r.rolling_start is not None:
                largada = L("Largada em movimento", "Rolling start") if r.rolling_start else L("Largada parada",
                                                                                                "Standing start")
                partes.append(f"{largada}, {volta}." if volta else f"{largada}.")
            elif volta:
                partes.append(L(f"Largada {volta}.", f"Start {volta}."))
        if clima and not na_corrida:
            sessao = {SessionKind.QUALIFY: L(" na classificação", " in qualifying"),
                      SessionKind.PRACTICE: L(" no treino", " in practice")}.get(f.session.kind, "") if f else ""
            partes.append(L(f"Agora{sessao} está {clima}.", f"Right now{sessao}, it's {clima}.") if sessao
                          else L(f"Agora está {clima}.", f"Right now it's {clima}."))
        if da_sessao := weather_plan.texto_da_sessao(ctx):
            partes.append(da_sessao)
        if not andando and r.mandatory_pit is None and r.rolling_start is None and getattr(self.e.settings, "ler_tela", True):
            partes.append(L("O resto das regras ainda não li: deixa a tela das regras aberta uns segundos e pergunta de novo.",
                            "I haven't read the rest of the rules yet: leave the rules screen open for a few seconds and ask"
                            " again."))
        return self._say("regras", "regras", texto=" ".join(partes))

    def _duracao_do_jogo(self) -> str:
        s = self.e.ctx.frame.session
        if s.laps_total:
            return N.quantidade(s.laps_total, L("volta", "lap"), L("voltas", "laps"), feminino=True)
        if not s.time_total:
            return ""
        h, m = divmod(round(s.time_total / 60), 60)
        partes = [N.quantidade(h, L("hora", "hour"), L("horas", "hours"), feminino=True)] if h else []
        if m:
            partes.append(N.quantidade(m, L("minuto", "minute"), L("minutos", "minutes")))
        return L(" e ", " and ").join(partes)

    def _clima_agora(self) -> str:
        f = self.e.ctx.frame
        w = f.weather if f is not None else None
        if w is None:
            return ""
        rain, wet = w.rain or 0.0, w.track_wetness or 0.0
        if nivel(rain) == "forte":
            txt = L("com chuva forte", "heavy rain")
        elif rain >= 0.1:
            txt = L("com chuva", "raining")
        elif wet >= 0.15:
            txt = L("sem chuva, mas pista molhada", "no rain, but the track is wet")
        else:
            txt = L("seco", "dry")
        if w.track_c is not None:
            txt += L(f", pista a {N.extenso(round(w.track_c))} graus", f", track at {N.extenso(round(w.track_c))} degrees")
        return txt

    def _dano(self, i: Intent):
        if self.e.ctx.frame is None:
            return self._say("dano", "sem_dados")
        return self._say("dano", "dano", texto=self.e.damage.report(
            self.e.ctx, quem=re.search(r"\b(quem|toque|who|touch|contact)\b", i.text or "", re.I) is not None))

    def _tempo_volta(self, _i: Intent):
        ctx = self.e.ctx
        p = ctx.player
        f = ctx.frame
        if f is None or p is None:
            return self._say("tempo_volta", "sem_dados")
        validas = [lap.time for lap in ctx.laps if lap.time and lap.valid and not lap.pit]
        ultima = p.last_lap
        if ultima and p.best_lap and abs(ultima - p.best_lap) < 0.002:
            validas.append(ultima)
        if not ultima and not validas:
            return self._say("tempo_volta", "volta_sem_tempo")
        melhor = min(validas) if validas else p.best_lap
        outros = [(c.best_lap, c) for c in f.cars if not c.is_player and c.best_lap
                  and (not ctx.multiclass() or c.race_class == p.race_class)]
        if ctx.multiclass():
            da = L("da classe", "in class")
        else:
            da = L("da corrida", "of the race") if f.session.kind is SessionKind.RACE else L("da sessão", "of the session")
        melhor_txt = ""
        if melhor:
            melhor_txt = L(f" Sua melhor, {N.tempo_volta(melhor)}", f" Your best, {N.tempo_volta(melhor)}")
            if outros:
                rival, quem = min(outros, key=lambda x: x[0])
                pos_dono = ctx.class_position(quem) if ctx.multiclass() else quem.position
                dono = L(f", do pê {N.extenso(pos_dono)}", f", set by P {N.extenso(pos_dono)}") if pos_dono else ""
                if abs(melhor - rival) < 0.05:
                    melhor_txt += L(f", empatada com a mais rápida {da}{dono}.", f", level with the fastest {da}{dono}.")
                elif melhor < rival:
                    melhor_txt += L(f", a mais rápida {da}: {N.segundos(rival - melhor)} na frente da"
                                    f" segunda melhor{dono}.", f", the fastest {da}: {N.segundos(rival - melhor)} ahead"
                                    f" of the second best{dono}.")
                else:
                    melhor_txt += L(f". Você está tomando {N.segundos(melhor - rival)} da mais rápida {da}{dono}.",
                                    f". You're {N.segundos(melhor - rival)} off the fastest {da}{dono}.")
            else:
                melhor_txt += "."
        fora = L(", que não valeu", ", which didn't count") if (
            ultima and melhor and ultima < melhor - 0.002
            and any(lap.time and abs(lap.time - ultima) < 0.002 and not lap.valid for lap in ctx.laps[-2:])) else ""
        tempo = N.tempo_volta(ultima) if ultima else ""
        ultima_txt = L(f"Última volta {tempo}{fora}.", f"Last lap {tempo}{fora}.") if ultima else ""
        return self._say("tempo_volta", "tempo_volta", ultima=ultima_txt, melhor=melhor_txt)

    def _ritmo(self, _i: Intent):
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        mine = ctx.my_pace() if f and p else None
        if not mine:
            return self._say("ritmo", "ritmo_sem_dados")
        corrida = f.session.kind is SessionKind.RACE
        if self.e.weather.level in (None, "seco", "garoa") and (f.weather.rain or 0.0) >= PINGOS:
            partes = [L(f"Seu ritmo na chuva fina, {N.tempo_volta(mine)}.",
                        f"Your pace in the light rain, {N.tempo_volta(mine)}.")]
        elif self.e.weather.level in ("chuva", "forte") and corrida and not ctx.volta_inteira_na_chuva():
            return self._say("ritmo", "ritmo", texto=L(
                f"Ainda não temos uma volta inteira na chuva. No seco, o seu ritmo era {N.tempo_volta(mine)}.",
                f"We don't have a full lap in the rain yet. In the dry, your pace was {N.tempo_volta(mine)}."))
        elif self.e.weather.level not in (None, "seco"):
            partes = [L(f"Seu ritmo na chuva, {N.tempo_volta(mine)}.", f"Your pace in the rain, {N.tempo_volta(mine)}.")]
        else:
            partes = [L(f"Seu ritmo, {N.tempo_volta(mine)}.", f"Your pace, {N.tempo_volta(mine)}.")]
        classe = field.class_cars(f, p.car_class)
        idx = next((i for i, c in enumerate(classe) if c.is_player), None)

        contra = self._pace_vs if corrida else (lambda c, _frente, quem: " " + self._melhor_volta_vs(c, quem))
        if idx is not None and idx > 0:
            partes.append(contra(classe[idx - 1], True, L("O da frente", "The car ahead")))
        if idx is not None and idx + 1 < len(classe):
            partes.append(contra(classe[idx + 1], False, L("O de trás", "The car behind")))
        proj = ctx.finish_projection(self._stops_left(), self.e.strategy.rival_loss(ctx))
        is_race = f.session.kind is SessionKind.RACE and ctx.race_start_t is not None and not ctx.over
        if is_race and p.index in proj and len(proj) > 1:
            final = 1 + sum(1 for i, v in proj.items() if i != p.index and v > proj[p.index])
            na_classe = L(" na classe", " in class") if ctx.multiclass() else ""
            atual = idx + 1 if idx is not None else p.position
            if final == atual:
                partes.append(L(f" Nesse ritmo, mantemos pê {N.extenso(final)}{na_classe}.",
                                f" At this pace, we hold P {N.extenso(final)}{na_classe}."))
            else:
                partes.append(L(f" Nesse ritmo, terminamos em pê {N.extenso(final)}{na_classe}.",
                                f" At this pace, we finish P {N.extenso(final)}{na_classe}."))
        melhor = min(((ctx.car_pace(c), c) for c in classe if ctx.car_pace(c)), key=lambda x: x[0], default=None)
        if melhor and not melhor[1].is_player and melhor[0] < mine - 0.1:
            partes.append(L(f" O melhor ritmo é do pê {N.extenso(melhor[1].position)}, {N.segundos(mine - melhor[0])}"
                            " mais rápido que você.", f" The best pace is P {N.extenso(melhor[1].position)}'s,"
                            f" {N.segundos(mine - melhor[0])} faster than you."))
        return self._say("ritmo", "ritmo", texto="".join(partes) + self._mais_lento_de_proposito())

    def _mais_lento_de_proposito(self) -> str:
        return L(" Mas lembra: a gente está mais lento de propósito, economizando.",
                 " But remember: we're slower on purpose, saving fuel.") if self.e.economia.ja(self.e.ctx) else ""

    def _melhor_volta_vs(self, car, quem: str) -> str:
        p = self.e.ctx.player
        dele, minha = car.best_lap, p.best_lap if p else None
        if not dele:
            return L(f"{quem}, ainda sem volta.", f"{quem}, no lap time yet.")
        if not minha:
            return L(f"{quem}, melhor volta {N.tempo_volta(dele)}.", f"{quem}, best lap {N.tempo_volta(dele)}.")
        delta = dele - minha
        if abs(delta) < 0.0005:
            return L(f"{quem}, com a mesma melhor volta que a sua.", f"{quem}, with the same best lap as yours.")
        lado = L("mais rápida", "faster") if delta < 0 else L("mais lenta", "slower")
        return L(f"{quem}, com a melhor volta {N.segundos(abs(delta))} {lado} que a sua.",
                 f"{quem}, with a best lap {N.segundos(abs(delta))} {lado} than yours.")

    def _pace_vs(self, car, frente: bool, quem: str) -> str:
        ctx = self.e.ctx
        mine, p = ctx.my_pace(), ctx.player
        pace, prog, my_prog = ctx.car_pace(car), ctx.progress(car), ctx.progress(p) if p else None
        if not mine or prog is None or my_prog is None:
            return ""
        remaining = ctx.laps_remaining()
        gap = abs(prog - my_prog) * mine
        voltas_de_diferenca = int(abs(prog - my_prog))
        st = self.e.strategy
        stops = self._stops_left()
        diff = stops.get(car.index, 0) - stops.get(p.index, 0)
        if diff and voltas_de_diferenca < 1:
            rloss = st.rival_loss(ctx) if diff > 0 else st.stop_loss(ctx)[0]
            depois = (gap if frente else -gap) - diff * rloss
            if diff > 0:
                parar, stop = ((L("tem a parada obrigatória", "still has the mandatory stop"),
                                L("quando ele parar", "when he stops")) if ctx.session_rules.mandatory_pit
                               else (L("tem que parar", "still has to stop"), L("quando isso acontecer", "when he does")))
                if depois <= 0:
                    return L(f" {quem}, a {N.segundos(gap)}, ainda {parar}: {stop},"
                             f" você fica na frente, por uns {N.segundos(-depois)}.",
                             f" {quem}, {N.segundos(gap)} away, {parar}: {stop},"
                             f" you'll be ahead, by about {N.segundos(-depois)}.")
                return L(f" {quem}, a {N.segundos(gap)}, ainda {parar}: depois disso, fica uns"
                         f" {N.segundos(depois)} na sua frente.",
                         f" {quem}, {N.segundos(gap)} away, {parar}: after that, he'll be about"
                         f" {N.segundos(depois)} ahead of you.")
        voltas_txt = N.quantidade(voltas_de_diferenca, L("volta", "lap"), L("voltas", "laps"), True)
        if not pace:
            if voltas_de_diferenca >= 1:
                return L(f" {quem}, a {voltas_txt}.", f" {quem}, {voltas_txt} away.")
            return L(f" {quem}, a {N.segundos(gap)}. Ainda sem o ritmo dele.",
                     f" {quem}, {N.segundos(gap)} away. No pace for him yet.")
        if voltas_de_diferenca >= 1:
            dist = L(f", a {voltas_txt},", f", {voltas_txt} away,")
            if delta := pace - mine:
                lado = L("mais lento", "slower") if delta > 0 else L("mais rápido", "faster")
                return L(f" {quem}{dist} anda {N.segundos(abs(delta))} {lado}.",
                         f" {quem}{dist} is {N.segundos(abs(delta))} {lado}.")
            return L(f" {quem}{dist} tem o mesmo ritmo.", f" {quem}{dist} has the same pace.")
        dist = L(f", a {N.segundos(gap)},", f", {N.segundos(gap)} away,")
        delta = pace - mine
        if abs(delta) < 0.1:
            return L(f" {quem}{dist} tem o mesmo ritmo.", f" {quem}{dist} has the same pace.")
        if frente and delta > 0:
            voltas = gap / delta
            em = (L("já na próxima volta", "as soon as next lap") if voltas <= 1
                  else L(f"em umas {N.voltas(math.ceil(voltas))}", f"in about {N.voltas(math.ceil(voltas))}"))
            fim = (L(f": alcança {em}", f": you catch him {em}") if remaining is None or voltas <= remaining
                   else L(", mas não alcança antes do fim", ", but you won't catch him before the end"))
            return L(f" {quem}{dist} anda {N.segundos(delta)} mais lento{fim}.",
                     f" {quem}{dist} is {N.segundos(delta)} slower{fim}.")
        if frente:
            return L(f" {quem}{dist} anda {N.segundos(-delta)} mais rápido, vai abrindo.",
                     f" {quem}{dist} is {N.segundos(-delta)} faster, pulling away.")
        if delta < 0:
            voltas = gap / -delta
            em = (L("já na próxima volta", "as soon as next lap") if voltas <= 1
                  else L(f"em umas {N.voltas(math.ceil(voltas))}", f"in about {N.voltas(math.ceil(voltas))}"))
            fim = (L(f": chega em você {em}", f": he'll catch you {em}") if remaining is None or voltas <= remaining
                   else L(", mas não chega antes do fim", ", but he won't catch you before the end"))
            return L(f" {quem}{dist} anda {N.segundos(-delta)} mais rápido{fim}.",
                     f" {quem}{dist} is {N.segundos(-delta)} faster{fim}.")
        return L(f" {quem}{dist} anda {N.segundos(delta)} mais lento, você vai abrindo.",
                 f" {quem}{dist} is {N.segundos(delta)} slower, you're pulling away.")

    def _backmarker(self, ahead: bool, max_m: float = 800.0):
        return self.e.ctx.retardatario(1 if ahead else -1, max_m)

    def _rival(self, ahead: bool):
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not p.position:
            return self._say("rival", "sem_dados")
        partes = []
        speed = max(f.car.speed, 20.0)
        lapped = self._backmarker(ahead)
        if lapped is not None:
            d, c = lapped
            pos = ctx.class_position(c)
            dsc = L(" da sua classe", " from your class") if ctx.multiclass() else ""
            s = N.segundos(d / speed)
            if ahead:
                partes.append(L(f"Tem um retardatário{dsc} a {s} à frente, o pê {N.extenso(pos)}.",
                                f"There's a backmarker{dsc} {s} ahead, P {N.extenso(pos)}."))
            else:
                quem = L("o líder", "the leader") if pos == 1 else L(f"o pê {N.extenso(pos)}", f"P {N.extenso(pos)}")
                partes.append(L(f"Atrás de você, a {s}, vem {quem}{dsc}, uma volta na frente.",
                                f"Behind you, {s} back, is {quem}{dsc}, a lap ahead."))
        rival = ctx.class_neighbor(-1 if ahead else +1)
        classe = L(" da classe", " in class") if ctx.multiclass() else ""
        if rival is None:
            partes.append(L(f"Ninguém{classe} na sua frente: você lidera.", f"Nobody{classe} ahead of you: you're leading.")
                          if ahead else
                          L(f"Ninguém{classe} atrás de você: você é o último.", f"Nobody{classe} behind you: you're last."))
        else:
            nome = field.spoken_name(rival.name)
            pos = N.extenso(ctx.class_position(rival))
            if idioma.ingles():
                lado = "ahead" if ahead else "behind"
                quem = f"Your rival {lado} is {nome}, P {pos}{classe}" if nome else f"Your rival {lado} is P {pos}{classe}"
            else:
                lado = "à frente" if ahead else "atrás"
                quem = f"Seu rival {lado} é {nome}, pê {pos}{classe}" if nome else f"Seu rival {lado} é o pê {pos}{classe}"
            corrida = f.session.kind is SessionKind.RACE
            texto = self._pace_vs(rival, ahead, quem).strip() if corrida else self._melhor_volta_vs(rival, quem)
            if not texto:
                gaps = ctx.gaps()
                g = gaps[0] if ahead else gaps[1]
                perto = g is not None and g >= GAP_MINIMO_S
                texto = L(f"{quem}, a {N.segundos(g)}.", f"{quem}, {N.segundos(g)} away.") if perto else f"{quem}."
            partes.append(texto)
            onde = self.e.corners.rival_compare_text(ctx, rival)
            if onde:
                partes.append(onde)
        return self._say("rival", "rival_resposta", texto=" ".join(partes))

    def _rival_frente(self, _i: Intent):
        return self._rival(True)

    def _rival_tras(self, _i: Intent):
        return self._rival(False)

    def _stops_left(self) -> dict[int, int]:
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        out = {c.index: n for c in f.cars if (n := self.e.strategy.stops_left(ctx, c))}
        use = self.e.fuel.per_lap(ctx)
        short = self.e.fuel.real_short(ctx, use) if use else None
        if short is not None and short > 0 and ctx.session_rules.refuel_allowed is not False:
            out[p.index] = max(out.get(p.index, 0), 1)
        return out

    def _volta_perfeita(self, _i: Intent):
        ctx, mon = self.e.ctx, self.e.corners
        p = ctx.player
        ideal = mon.ideal_lap(ctx) if p else None
        if not ideal:
            return self._say("ideal", "volta_perfeita_sem_dados")
        best = p.best_lap
        if len(mon.voltas_do_ideal(ctx)) == 1:
            return self._say("ideal", "volta_perfeita_uma", tempo=N.tempo_volta(ideal))
        if not best or best - ideal < 0.05:
            return self._say("ideal", "volta_perfeita_igual", tempo=N.tempo_volta(ideal))
        diff = L(f", {N.segundos(best - ideal)} abaixo da sua melhor volta", f", {N.segundos(best - ideal)} under your best lap")
        return self._say("ideal", "volta_perfeita", tempo=N.tempo_volta(ideal), diff=diff)

    def _consistencia(self, _i: Intent):
        g = self.e.corners.consistency_grade(self.e.ctx)
        if g is None:
            return self._say("consistencia", "consistencia_sem_dados")
        c, nota = g
        erros = ""
        if c.erros:
            erros = L(f" Fora {N.voltas(c.erros)} com erro, que não {'entrou' if c.erros == 1 else 'entraram'} na conta.",
                      f" Not counting {N.voltas(c.erros)} with a mistake.")
        return self._say("consistencia", f"consistencia_{nota}", voltas=N.extenso(c.voltas, True), erros=erros,
                         variacao=N.segundos(c.media), faixa=N.segundos(c.faixa))

    def _neighbor(self, offset: int):
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not p.position:
            return None
        return ctx.class_neighbor(offset)

    def _car_on_track(self, ahead: bool, max_m: float = 400.0):
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None or p.lap_distance is None or not f.session.track_length:
            return None
        if p.position and f.session.kind is SessionKind.RACE and (
                f.session.phase is not SessionPhase.GREEN or not p.lap_distance):
            alvo = p.position - 1 if ahead else p.position + 1
            return next((c for c in field.competitors(f) if c.position == alvo), None)
        length, best = f.session.track_length, None
        for c in field.competitors(f):
            if c.is_player or c.lap_distance is None or c.pit_mode is not PitMode.NONE:
                continue
            d = (c.lap_distance - p.lap_distance) % length if ahead else (p.lap_distance - c.lap_distance) % length
            if d <= max_m and (best is None or d < best[0]):
                best = (d, c)
        return best[1] if best else None

    def _classe_carro(self, ahead: bool):
        ctx = self.e.ctx
        car = self._car_on_track(ahead)
        if car is None:
            return self._say("classe", "classe_sem_carro", onde=L("na frente", "ahead") if ahead else L("atrás", "behind"))
        f, p = ctx.frame, ctx.player
        onde = L("à frente", "ahead") if ahead else L("atrás", "behind")
        nome = field.spoken_name(car.name) or L("um piloto", "a driver")
        modelo = (car.car_name or "").split(" - ")[0].strip()
        gap = ""
        comp = f.session.track_length
        if p.lap_distance is not None and car.lap_distance is not None and comp:
            d = (car.lap_distance - p.lap_distance) % comp if ahead else (p.lap_distance - car.lap_distance) % comp
            volta = (ctx.my_pace() or ctx.fastest_lap_time() or p.best_lap
                     or field.class_best_laps(field.competitors(f)).get(p.race_class) or car.best_lap)
            seg = d / comp * volta if volta else (d / f.car.speed if f.car.speed > 25 else None)
            if seg is not None:
                gap = L(f", a {N.segundos(seg)}", f", {N.segundos(seg)}")
        if car.race_class == p.race_class:
            pos = ctx.class_position(car)
            onde_cls = L(f", pê {N.extenso(pos)} da classe", f", P {N.extenso(pos)} in class") if pos and ctx.multiclass() else ""
            texto = L(f"{onde.capitalize()}{gap}: {nome}, da nossa classe{onde_cls}.",
                      f"{onde.capitalize()}{gap}: {nome}, from our class{onde_cls}.")
        else:
            classe = self.e.multiclass.class_of(ctx, car)
            if idioma.ingles():
                texto = f"{onde.capitalize()}{gap}: {classe}" + (f", {modelo}" if modelo else "") + f", driven by {nome}."
            else:
                texto = f"{onde.capitalize()}{gap}: {classe}" + (f", {modelo}" if modelo else "") + f", com {nome}."
        return self._say("classe", "rival_resposta", texto=texto)

    def _classe_frente(self, _i: Intent):
        return self._classe_carro(True)

    def _classe_tras(self, _i: Intent):
        return self._classe_carro(False)

    def _parar_agora(self, _i: Intent):
        ctx = self.e.ctx
        if ctx.frame is None or ctx.player is None or not ctx.player.position:
            return self._say("parar_agora", "sem_dados")
        if ctx.frame.session.kind is not SessionKind.RACE:
            return self._say("parar_agora", "parar_agora",
                             texto=L("Fora da corrida a posição é pelo tempo de volta: parar agora não muda a sua.",
                                     "Outside the race, position goes by lap time: stopping now doesn't change yours."))
        return self._say("parar_agora", "parar_agora", texto=self.e.strategy.answer_stop_now(ctx))

    def _opcoes_estrategia(self, _i: Intent):
        if self._time_trial():
            return self._say("opcoes", "time_trial_sem_corrida")
        return self._say("opcoes", "rival_resposta", texto=self.e.strategy.options_text(self.e.ctx))

    def _posicao_virtual(self, _i: Intent):
        ctx = self.e.ctx
        if ctx.frame is None or ctx.player is None or not ctx.player.position:
            return self._say("virtual", "sem_dados")
        if ctx.frame.session.kind is not SessionKind.RACE:
            return self._say("virtual", "rival_resposta",
                             texto=L("A posição virtual eu acompanho na corrida: ela conta as paradas de cada um.",
                                     "I track the virtual position in the race: it counts everyone's stops."))
        if not ctx.session_rules.mandatory_pit and not self.e.strategy.todos_param(ctx):
            pos = ctx.class_position()
            classe = L(" na classe", " in class") if ctx.multiclass() else ""
            return self._say("virtual", "rival_resposta",
                             texto=L(f"Pê {N.extenso(pos)}{classe}. Sem parada obrigatória, a virtual é a mesma.",
                                     f"P {N.extenso(pos)}{classe}. No mandatory stop, so the virtual position is the same."))
        return self._say("virtual", "rival_resposta", texto=self.e.strategy.virtual_text(ctx))

    def _rivais_pararam(self, _i: Intent):
        return self._pararam(True, True)

    def _rivais_pararam_frente(self, i: Intent):
        return self._parou_o_rival(i, True) or self._pararam(True, False)

    def _rivais_pararam_tras(self, i: Intent):
        return self._parou_o_rival(i, False) or self._pararam(False, True)

    def _parou_o_rival(self, i: Intent, na_frente: bool):
        ctx = self.e.ctx
        f = ctx.frame
        if (f is None or f.session.kind is not SessionKind.RACE or ctx.player is None
                or not re.search(r"\b(rival|o da|o de|o cara|carro|car|guy|one)\b", i.text or "", re.I)
                or re.search(r"\b(quem|os|rivais|who|cars|rivals)\b", i.text or "", re.I)):
            return None
        c = ctx.class_neighbor(-1 if na_frente else +1)
        if c is None:
            return None
        quem = self._quem_e(c)
        texto = f"{quem[0].upper()}{quem[1:]} {self.e.strategy.paradas_do_rival(ctx, c, curto=True)}."
        if ctx.stops_done:
            n = ctx.stops_done
            ult = self._ultima_parada_nossa(ctx.minhas_paradas)
            texto += L(f" Nós paramos {N.quantidade(n, 'vez', 'vezes', True)}{ult}.",
                       f" We've stopped {'once' if n == 1 else N.extenso(n) + ' times'}{ult}.")
        return self._say("pararam", "rival_resposta", texto=texto)

    def _pararam(self, na_frente: bool, atras: bool):
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not p.position:
            return self._say("pararam", "sem_dados")
        if f.session.kind is not SessionKind.RACE:
            return self._say("pararam", "rival_resposta",
                             texto=L("As paradas dos rivais eu acompanho na corrida.", "I track the rivals' stops in the race."))
        cars = field.class_cars(f, p.car_class)
        idx = next((i for i, c in enumerate(cars) if c.is_player), None)
        if idx is None:
            return self._say("pararam", "sem_dados")
        frente = [c for c in cars[:idx] if field.running(c)]
        tras = [c for c in cars[idx + 1:] if field.running(c)]
        partes = []
        if na_frente:
            if frente:
                partes.append(self._pararam_lado(frente, L("na sua frente", "ahead of you"), list(reversed(frente))))
            else:
                classe = L(" da classe", " in class") if ctx.multiclass() else ""
                partes.append(L(f"Não tem ninguém na sua frente, você é o pê um{classe}.",
                                f"There's nobody ahead of you, you're P one{classe}."))
        if atras:
            partes.append(self._pararam_lado(tras, L("atrás de você", "behind you"), tras) if tras else
                          L("Não tem ninguém atrás de você.", "There's nobody behind you."))
        st = self.e.strategy
        if ctx.stops_done:
            n, ult = ctx.stops_done, self._ultima_parada_nossa(ctx.minhas_paradas)
            partes.append(L(f"Nós paramos {N.quantidade(n, 'vez', 'vezes', True)}{ult}.",
                            f"We've stopped {'once' if n == 1 else N.extenso(n) + ' times'}{ult}."))
        if st.needs_stop(ctx) == "obrigatoria":
            partes.append(L("Nós ainda temos a parada obrigatória.", "We still have the mandatory stop to make."))
        if ctx.joined_late:
            partes.insert(0, L("Liguei com a corrida andando: só vi as paradas daqui para a frente.",
                               "I came on with the race already running: I've only seen the stops from now on."))
        return self._say("pararam", "rival_resposta", texto=" ".join(partes))

    @staticmethod
    def _ultima_parada_nossa(paradas: list[int]) -> str:
        if not paradas:
            return ""
        n = N.extenso(paradas[-1])
        return L(f", {'a última ' if len(paradas) > 1 else ''}na volta {n}", f", {'last ' if len(paradas) > 1 else ''}on lap {n}")

    def _pararam_lado(self, carros: list, onde: str, por_perto: list) -> str:
        ctx = self.e.ctx
        ja, n = [c for c in carros if c.index in ctx.cars_stopped], len(carros)
        partes = []
        if ja and n > 1:
            grupos: dict[tuple[int, int], list] = {}
            for c in por_perto:
                grupos.setdefault(self._situacao(c), []).append(c)
            igual, maioria = max(grupos.items(), key=lambda g: len(g[1]))
            if len(maioria) == n or n > 3 and len(maioria) > n / 2:
                k = len(maioria)
                todos = L(f"Os {N.extenso(n)} {onde}" if k == n else f"Dos {N.extenso(n)} {onde}, {N.extenso(k)}",
                          f"All {N.extenso(n)} {onde}" if k == n else f"Of the {N.extenso(n)} {onde}, {N.extenso(k)}")
                partes.append(f"{todos} {self._situacao_txt(*igual)}.")
                for c in [c for c in por_perto if c not in maioria][:3]:
                    txt = f"{self._quem_e(c)} {self.e.strategy.paradas_do_rival(ctx, c, curto=True)}."
                    partes.append(txt[0].upper() + txt[1:])
                return " ".join(partes)
        if n > 1:
            total = N.extenso(n)
            if not ja:
                partes.append(L(f"Nenhum dos {total} {onde} parou ainda.", f"None of the {total} {onde} has stopped yet."))
                return partes[0] + (" " + self._deve_parar(carros) if self._deve_parar(carros) else "")
            if len(ja) == n:
                partes.append(L(f"Os {total} {onde} já pararam.", f"All {total} {onde} have stopped."))
            else:
                partes.append(L(f"Dos {total} {onde}, {N.extenso(len(ja))} {'já parou' if len(ja) == 1 else 'já pararam'}.",
                                f"Of the {total} {onde}, {N.extenso(len(ja))} {'has' if len(ja) == 1 else 'have'} stopped."))
        for c in por_perto[:3]:
            txt = f"{self._quem_e(c)} {self.e.strategy.paradas_do_rival(ctx, c, curto=True)}."
            partes.append(txt[0].upper() + txt[1:])
        return " ".join(partes)

    def _situacao(self, c) -> tuple[int, int]:
        ctx, st = self.e.ctx, self.e.strategy
        return st.paradas_feitas(ctx, c), st.stops_left(ctx, c) if st.sabe_quem_para(ctx) else -1

    @staticmethod
    def _situacao_txt(fez: int, falta: int) -> str:
        vezes, times = N.quantidade(fez, "vez", "vezes", True), "once" if fez == 1 else f"{N.extenso(fez)} times"
        if not fez:
            pt, en = "ainda não pararam", "haven't stopped yet"
        elif fez == 1:
            pt, en = "já pararam", "have stopped"
        else:
            pt, en = f"já pararam {vezes}", f"have stopped {times}"
        if falta > 0:
            mais, more = N.quantidade(falta, "vez", "vezes", True), "once" if falta == 1 else f"{N.extenso(falta)} times"
            pt += " e devem parar " + ("de novo" if fez and falta == 1 else f"mais {mais}" if fez else mais)
            en += " and should stop " + ("again" if fez and falta == 1 else f"{more} more" if fez else more)
        elif falta == 0 and fez:
            pt, en = pt + " e, muito provavelmente, não param mais", en + " and most likely won't stop again"
        return L(pt, en)

    def _deve_parar(self, carros: list) -> str:
        faltam = {self.e.strategy.stops_left(self.e.ctx, c) for c in carros[:3]} if not self.e.ctx.joined_late else {0}
        if len(faltam) != 1 or not (n := faltam.pop()):
            return ""
        return L(f"Cada um deve parar {N.quantidade(n, 'vez', 'vezes', True)}.",
                 f"Each should stop {'once' if n == 1 else N.extenso(n) + ' times'}.")

    def _quem_e(self, c) -> str:
        pos = N.extenso(self.e.ctx.class_position(c) or c.position or 0)
        nome = self.e.ctx.nome_de(c)
        return L(f"{nome}, pê {pos}," if nome else f"o pê {pos}", f"{nome}, P {pos}," if nome else f"P {pos}")

    def _lider(self, _i: Intent):
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not p.position:
            return self._say("lider", "sem_dados")
        classe = L(" a classe", " in class") if ctx.multiclass() else ""
        lead = field.class_leader(f, p.car_class)
        if lead is None or lead.is_player:
            return self._say("lider", "lider_somos_nos", classe=L(" na classe", " in class") if classe else "")
        lidera = L(f"{field.spoken_name(lead.name) or 'O pê um'} lidera{classe}",
                   f"{field.spoken_name(lead.name) or 'P one'} leads{classe}")
        if f.session.kind is not SessionKind.RACE:
            return self._say("lider", "rival_resposta", texto=self._melhor_volta_vs(lead, lidera))
        a, b = ctx.progress(lead), ctx.progress(p)
        lap = ctx.my_pace() or ctx.fastest_lap_time()
        if a is None or b is None or not lap:
            return self._say("lider", "rival_resposta",
                             texto=L(f"{lidera}. Ainda não tenho a distância.", f"{lidera}. No gap yet."))
        elif a - b >= 1:
            gap = L("a ", "") + N.quantidade(int(a - b), L("volta", "lap"), L("voltas", "laps"), True)
        else:
            gap = N.segundos((a - b) * lap)
        nome = field.spoken_name(lead.name) or L("o pê um", "P one")
        ritmo = ""
        meu, dele = ctx.my_pace(), ctx.car_pace(lead)
        if meu and dele:
            d = meu - dele
            if abs(d) < 0.05:
                ritmo = L(" Vocês estão no mesmo ritmo.", " You're on the same pace.")
            elif d > 0:
                ritmo = L(f" Ele anda {N.segundos(d)} por volta mais rápido.", f" He's {N.segundos(d)} a lap faster.")
            else:
                ritmo = L(f" Você anda {N.segundos(-d)} por volta mais rápido que ele.",
                          f" You're {N.segundos(-d)} a lap faster than him.")
        return self._say("lider", "lider_resposta", quem=nome, classe=classe, gap=gap, ritmo=ritmo)

    def _campeonato(self, _i: Intent):
        return self._say("campeonato", "campeonato_texto",
                         texto=self.e.campeonato.resposta(self.e.ctx, self._sem_sessao()))

    def _piloto_info(self, i: Intent):
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None:
            return self._say("piloto", "sem_dados")
        outros = [c for c in field.competitors(f) if not c.is_player]
        mesma = field.class_cars(f, p.car_class)
        if i.pilotos:
            achados = [c for c in outros if c.name in i.pilotos]
            if not achados:
                return self._say("piloto", "piloto_saiu", piloto=field.spoken_name(i.pilotos[0]) or i.pilotos[0])
        elif i.number:
            achados = [c for c in mesma if ctx.class_position(c) == i.number]
            if not achados:
                return self._say("piloto", "piloto_sem_posicao", pos=N.extenso(i.number))
            if achados[0].is_player:
                return self._say("piloto", "piloto_e_voce", pos=N.extenso(i.number))
        elif (dito := posicao_falada(i.text)) == 1:
            return self._lider(i)
        elif dito:
            return self._piloto_info(Intent(i.name, i.text, dito))
        else:
            return self._say("piloto", "piloto_qual")
        achados.sort(key=lambda c: (c.race_class != p.race_class, abs((c.position or 99) - (p.position or 99))))
        car = achados[0]
        partes = [self._piloto_onde(car)]
        if f.session.kind is SessionKind.RACE:
            if field.running(car):
                partes += [self._piloto_ritmo(car), self._piloto_parada(car)]
        else:
            partes = [self._melhor_volta_vs(car, partes[0].rstrip("."))]
        if len(achados) > 1:
            o = achados[1]
            nome = field.spoken_name(o.name)
            pos = N.extenso(ctx.class_position(o)) if o.position else ""
            if nome and pos:
                pos += self._na_classe(o)
                partes.append(L(f"Tem também {nome}, pê {pos}.", f"There's also {nome}, P {pos}."))
        return self._say("piloto", "rival_resposta", texto=" ".join(x for x in partes if x))

    def _na_classe(self, car) -> str:
        ctx = self.e.ctx
        if not ctx.multiclass() or car.race_class == ctx.player.race_class:
            return ""
        classe = self.e.multiclass.label(car.race_class, ctx.frame)
        return L(f" na {classe}", f" in {classe}")

    def _piloto_onde(self, car) -> str:
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        nome = field.spoken_name(car.name) or L("Esse piloto", "That driver")
        pos = ctx.class_position(car)
        quem = nome + (L(f", pê {N.extenso(pos)}", f", P {N.extenso(pos)}") if pos else "")
        quem += self._na_classe(car)
        if f.session.kind is not SessionKind.RACE:
            return quem + "."
        if car.status in (CarStatus.DNF, CarStatus.DQ):
            return quem + (L(", está fora da corrida.", ", is out of the race."))
        if car.status is CarStatus.FINISHED:
            return quem + L(", já terminou.", ", has finished.")
        dele, meu, volta = ctx.progress(car), ctx.progress(p), ctx.my_pace() or ctx.fastest_lap_time()
        if dele is None or meu is None or not volta:
            return quem + "."
        d = dele - meu
        lado = L("na sua frente", "ahead of you") if d > 0 else L("atrás de você", "behind you")
        if abs(d) >= 1:
            dist = N.quantidade(int(abs(d)), L("volta", "lap"), L("voltas", "laps"), True)
        elif abs(d) * volta < GAP_MINIMO_S:
            return quem + L(", do seu lado.", ", right next to you.")
        else:
            dist = N.segundos(abs(d) * volta)
        return L(f"{quem}, a {dist} {lado}.", f"{quem}, {dist} {lado}.")

    def _piloto_ritmo(self, car) -> str:
        ctx = self.e.ctx
        meu, dele = ctx.my_pace(), ctx.car_pace(car)
        if not dele or not meu:
            return L("Ainda sem voltas para comparar o ritmo.", "Not enough laps to compare the pace yet.")
        d = meu - dele
        if abs(d) < 0.05:
            return L("O ritmo médio é igual ao seu.", "His average pace is the same as yours.")
        if d > 0:
            return L(f"O ritmo médio é melhor que o seu, cerca de {N.segundos(d)} mais rápido por volta.",
                     f"His average pace is better than yours, about {N.segundos(d)} a lap faster.")
        return L(f"O ritmo médio é pior que o seu, cerca de {N.segundos(-d)} mais lento por volta.",
                 f"His average pace is worse than yours, about {N.segundos(-d)} a lap slower.")

    def _piloto_parada(self, car) -> str:
        ctx = self.e.ctx
        if car.pit_mode is not PitMode.NONE:
            return L("Está no box agora.", "He's in the pits right now.")
        texto = self.e.strategy.paradas_do_rival(ctx, car)
        return texto[0].upper() + texto[1:] + "."

    def _melhorar(self, _i: Intent):
        text = self.e.corners.improve_text(self.e.ctx)
        return self._say("melhorar", "rival_resposta", texto=text) if text else self._say("melhorar", "melhorar_sem_dados")

    def _volta_guiada(self, _i: Intent):
        ctx, guia = self.e.ctx, self.e.guided
        if ctx.frame is None:
            return self._say("guia", "sem_dados")
        track = guia.track(ctx)
        tid = ctx.frame.session.track_id
        do_programa = load_track(tid, guia.game) if tid else None
        if track is None or not track.corners:
            if do_programa is None or not do_programa.corners:
                return self._say("guia", "volta_guiada_pista_nova")
            longa = (ctx.frame.session.track_length or 0) >= LONGA_M
            return self._say("guia", "volta_guiada_falta_medir", circuito=do_programa.circuito,
                             voltas=L("Dá uma volta completa", "Do one full lap") if longa
                             else L("Dá três voltas completas", "Do three full laps"))
        self.e.speaker.prefetch(guia.arm(ctx))
        if do_programa is None:
            from radiochefe.panel.enviar_pista import situacoes

            return self._say("guia", "volta_guiada_numeros", enviar="" if tid in situacoes() else
                             L(" Para receber os nomes numa próxima atualização, envia a pista pelo sininho do programa.",
                               " To get the names in a future update, send the track from the bell in the program."))
        return self._say("guia", "volta_guiada_armada", circuito=track.circuito)

    def _pneus(self, _i: Intent):
        ctx, mon = self.e.ctx, self.e.tyres
        f = ctx.frame
        if f is None or not f.car.tyres or any(t.temp_c is None for t in f.car.tyres):
            return self._say("pneus", "sem_dados")
        estado_txt = {"frios": L(" ainda frios,", " still cold,"), "quentes": L(" quentes demais,", " too hot,"),
                      "esquentando": L(" passando do ponto, esquentando,", " going over the window, heating up,"),
                      "quase": L(" quase no ponto,", " nearly in the window,"),
                      "no ponto": L(" no ponto,", " in the window,")}.get(mon.temp_state(ctx), L("", ":"))
        vida = ""
        life, remaining = mon.wear_life(ctx), ctx.laps_remaining()
        stint = mon.stint_left(ctx) if f.session.kind is SessionKind.RACE else None
        if life is not None and stint is not None:
            vida = (L(" Chegam tranquilo até a parada.", " They'll easily make the stop.") if life >= stint
                    else L(f" Aguentam mais umas {N.voltas(max(life, 1))}, não chegam até a parada.",
                           f" About {N.voltas(max(life, 1))} left in them, not enough to reach the stop."))
        elif life is not None and f.session.kind is SessionKind.RACE and remaining is not None:
            fim = mon._chegam_com(ctx, remaining)
            vida = (L(" Vão até o fim.", " They'll go to the end.") if life >= remaining
                    else L(f" Vão até o fim, com uns {N.extenso(fim)} por cento.",
                           f" They'll go to the end, at about {N.extenso(fim)} percent.") if fim is not None and fim >= 50
                    else L(f" Vão até o fim, mas chegam com uns {N.extenso(fim)} por cento.",
                           f" They'll go to the end, but down to about {N.extenso(fim)} percent.") if fim is not None
                    else L(f" Aguentam mais umas {N.voltas(max(life, 1))}.", f" About {N.voltas(max(life, 1))} left in them."))
        elif life is not None and life < 200:
            vida = L(f" Aguentam mais umas {N.voltas(max(life, 1))}.", f" About {N.voltas(max(life, 1))} left in them.")
        vida += self._cambagem_dos_pneus()
        sozinho = (mon.frio_sozinho(ctx) if mon.temp_state(ctx) in ("frios", "quase", "no ponto") else None) \
            or mon.quente_sozinho(ctx)
        if sozinho:
            return self._say("pneus", "pneus", estado=L("", ":"), graus=mon.graus_falados(ctx), desgaste=mon.vida_falada(ctx),
                             vida=" " + sozinho + vida)
        if pista_fria(ctx) and mon.temp_state(ctx) in ("frios", "quase"):
            g = graus_da_pista(ctx)
            vida = L(f" {g[0].upper() + g[1:]}: com esse frio demora mais a esquentar.",
                     f" {g[0].upper() + g[1:]}: in this cold they take longer to warm up.") + vida
        return self._say("pneus", "pneus", estado=estado_txt, graus=mon.graus_falados(ctx), desgaste=mon.vida_falada(ctx),
                         vida=vida)

    def _freios(self, _i: Intent):
        ctx, mon = self.e.ctx, self.e.tyres
        f = ctx.frame
        if f is None or len(f.car.brakes_temp_c) < 4 or any(x is None for x in f.car.brakes_temp_c):
            return self._say("freios", "sem_dados")
        b = f.car.brakes_temp_c
        lim, pk = mon.brake_limits(ctx), max((x for x in mon.last_lap_peaks or () if x is not None), default=0.0)
        c = mon.chegada(ctx)
        if pk > lim.quente:
            estado = L("superaquecendo", "overheating") if pk > lim.superaquecido else L("quentes demais", "too hot")
            analise = L(f"Pico na última volta, {N.extenso(round(pk))} graus: {estado}.",
                        f"Peak on the last lap, {N.extenso(round(pk))} degrees: {estado}.")
            analise = f"{analise} {mon.conselho_duto(ctx, 'quente')}".strip()
        elif c is None:
            analise = L("Ainda não medi como eles chegam nas freadas: preciso de umas duas voltas.",
                        "I haven't measured how they arrive at the braking zones yet: give me about two laps.")
        else:
            estado, graus, onde = c
            g = N.extenso(round(graus, -1))
            if estado == "boa":
                analise = L(f"Chegam bem nas freadas, com uns {g} graus.",
                            f"They arrive at the braking zones in good shape, about {g} degrees.")
                if pk:
                    analise += L(f" Pico na última volta, {N.extenso(round(pk, -1))} graus: normal.",
                                 f" Peak on the last lap, {N.extenso(round(pk, -1))} degrees: normal.")
            else:
                como = L("frios", "cold") if estado == "fria" else L("quentes demais", "too hot")
                analise = L(f"Chegam {como} {onde}, com uns {g} graus.", f"They're {como} {onde}, about {g} degrees.")
                analise = f"{analise} {mon.conselho_duto(ctx, estado)}".strip()
        return self._say("freios", "freios", frente=N.extenso(round((b[0] + b[1]) / 2)),
                         tras=N.extenso(round((b[2] + b[3]) / 2)), analise=analise)

    def _pressao(self, _i: Intent):
        f, p = self.e.ctx.frame, self.e.ctx.player
        hot = self.e.tyres.last_lap_pressures()
        if p is not None and p.pit_mode is not PitMode.NONE and hot:
            return self._say("pressao", "pressoes_no_box", pressoes=self.e.tyres.pressures_text(hot))
        if f is None or not f.car.tyres or not all(t.pressure_kpa for t in f.car.tyres):
            return self._say("pressao", "sem_dados")
        return self._say("pressao", "pressao", pressoes=self.e.tyres.pressures_text([t.pressure_kpa for t in f.car.tyres]))

    def _acerto(self, _i: Intent):
        mon = self.e.tyres
        txt = mon.analise_setup()
        if txt is None:
            mon.setup_pedido = "acerto"
            return self._say("acerto", "acerto", texto=mon.falta_para_setup())
        return self._say("acerto", "acerto", texto=txt)

    def _cambagem_dos_pneus(self) -> str:
        mon, f = self.e.tyres, self.e.ctx.frame
        if f is None or f.session.kind not in (SessionKind.PRACTICE, SessionKind.TIME_ATTACK) or mon.setup_travado:
            return ""
        txt = mon.analise_setup(so="cambagem")
        if txt is None:
            if mon.setup_pedido is None:
                mon.setup_pedido = "cambagem"
            falta = mon.falta_para_setup()
            txt = L("Cambagem: ", "Camber: ") + falta[0].lower() + falta[1:]
        return f" {txt}"

    def _clima(self, i: Intent):
        ctx = self.e.ctx
        f = ctx.frame
        w = f.weather if f else None
        if w is None or w.track_c is None:
            return self._say("clima", "sem_dados")
        tendencia = ""
        mudou = self.e.weather.pista_mudou(ctx)
        if mudou is not None and abs(mudou[0]) >= 1.5:
            delta, graus = mudou[0], N.extenso(round(abs(mudou[0])))
            pt, en = {"chuva": ("desde que começou a chover", "since the rain started"),
                      "parou": ("desde que parou de chover", "since the rain stopped"),
                      "noite": ("desde que anoiteceu", "since nightfall"),
                      "dia": ("desde que amanheceu", "since sunrise"),
                      "largada": ("desde a largada", "since the start"),
                      "minutos": ("nos últimos dez minutos", "in the last ten minutes")}[mudou[1]]
            tendencia = L(f" A pista {'caiu' if delta < 0 else 'subiu'} {graus} graus {pt}.",
                          f" The track has {'dropped' if delta < 0 else 'gone up'} {graus} degrees {en}.")
        palavras = set((i.text or "").split())
        previsao = self._previsao().strip()
        chuva = []
        if w.rain is not None and w.rain > SECO_ABAIXO:
            chuva.append(f"{nome_da_chuva(w.rain)}.")
        if previsao:
            chuva.append(previsao)
        elif self.e.weather.chegando and (w.rain or 0.0) < PRIMEIROS_PINGOS:
            chuva.append(L("A chuva deve chegar nos próximos minutos.", "Rain should arrive in the next few minutes."))
        graus = self.e.phrases.montar("clima", pista=N.extenso(round(w.track_c)), ar=N.extenso(round(w.air_c or 0)),
                                      tendencia=tendencia)
        if palavras & SO_TEMPERATURA:
            partes = [graus, *chuva]
        elif palavras & SO_CHUVA:
            partes = chuva or [L("Nada de chuva por enquanto, e eu não tenho a previsão desta sala.",
                                 "No rain for now, and I don't have the forecast for this session.")]
        else:
            partes = [*chuva, graus]
        return self._say("clima", "rival_resposta", texto=" ".join(partes) + self._dia_ou_noite())

    def _previsao(self) -> str:
        ctx = self.e.ctx
        if ctx.frame.session.kind is SessionKind.RACE and ctx.race_start_t is not None:
            txt = weather_plan.texto_do_que_vem(ctx)
        else:
            txt = " ".join(x for x in (weather_plan.texto_da_sessao(ctx), weather_plan.texto_da_corrida(ctx)) if x)
        return f" {txt}" if txt else ""

    def _dia_ou_noite(self) -> str:
        ctx = self.e.ctx
        virada = ctx.day.proxima() if ctx.frame.session.kind is SessionKind.RACE and not ctx.joined_late else None
        if virada is None or virada[2] > 900 or not ctx.day.acelerado:
            return ""
        minutos = max(1, round(virada[2] / 60))
        pt, en = N.quantidade(minutos, "minuto", "minutos"), N.quantidade(minutos, "minute", "minutes")
        uns = "em cerca de" if minutos == 1 else "em uns"
        return (L(f" Vai anoitecer {uns} {pt}.", f" Night falls in about {en}.") if virada[0] == "noite"
                else L(f" Vai amanhecer {uns} {pt}.", f" The sun comes up in about {en}."))

    def _visao_geral(self, _i: Intent):
        ctx = self.e.ctx
        f, p = ctx.frame, ctx.player
        if f is None or p is None:
            return self._say("visao", "sem_dados")
        if not p.position:
            posicao = L("Sem posição", "No position")
        elif ctx.multiclass():
            classe = field.class_cars(f, p.car_class)
            nome = self.e.multiclass.label(p.car_class, f)
            geral, total = N.extenso(p.position), N.extenso(self.total_de_carros())
            na_classe, total_classe = N.extenso(ctx.class_position()), N.extenso(len(classe))
            posicao = L(f"No geral, pê {geral} de {total}. Na classe {nome}, pê {na_classe} de {total_classe}",
                        f"Overall, P {geral} of {total}. In the {nome} class, P {na_classe} of {total_classe}")
            v = self.e.strategy.virtual_position(ctx)
            if v is not None and v != ctx.class_position():
                posicao += L(f"; virtualmente, pê {N.extenso(v)}", f"; virtually, P {N.extenso(v)}")
        else:
            posicao = L(f"Pê {N.extenso(p.position)} de {N.extenso(self.total_de_carros())}",
                        f"P {N.extenso(p.position)} of {N.extenso(self.total_de_carros())}")
        s = f.session
        if s.laps_total:
            volta, de = N.extenso(min(ctx.laps_completed + 1, s.laps_total), True), N.extenso(s.laps_total, True)
            andamento = L(f"Volta {volta} de {de}", f"Lap {volta} of {de}")
        elif s.time_remaining is not None:
            andamento = L(f"Faltam {N.minutos(s.time_remaining)}", f"{N.minutos(s.time_remaining)} to go")
        else:
            andamento = L(f"Volta {N.extenso(ctx.laps_completed + 1, True)}", f"Lap {N.extenso(ctx.laps_completed + 1)}")
        st = self._fuel_state()
        combustivel = ""
        if st and st[1] and st[2] and ctx.laps_remaining() is not None:
            plano = self._plano_do_combustivel()
            if plano == "economia":
                combustivel = L("Combustível: chega se economizar um pouco.", "Fuel: we make it if you save a little.")
            elif plano == "parar":
                box = self.e.fuel.planned_box_lap(ctx, st[1]) or (ctx.laps_completed + 1)
                espera = self.e.strategy.parada_na_chuva(ctx)
                combustivel = (L("Combustível não chega: ", "Fuel won't make it: ") + espera.rstrip(",: ") + "." if espera else
                               L(f"Combustível não chega: box {N.no_fim_da_volta(box, ctx.laps_completed + 1)}.",
                                f"Fuel won't make it: box {N.no_fim_da_volta(box, ctx.laps_completed + 1)}."))
            else:
                combustivel = L("Combustível dá até o fim.", "Fuel makes it to the end.")
        return self._say("visao", "visao_geral", posicao=posicao, andamento=andamento, combustivel=combustivel)
