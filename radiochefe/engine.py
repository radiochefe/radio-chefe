from __future__ import annotations

import logging
import queue
import re
import time

from radiochefe.config.rules import GameRules
from radiochefe.config.settings import Settings
from radiochefe.core.log import LiveLog
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.engineer.monitors.blue_flag import BlueFlagMonitor
from radiochefe.engineer.monitors.campeonato import CampeonatoMonitor
from radiochefe.engineer.monitors.corners import CornersMonitor
from radiochefe.engineer.monitors.damage import DamageMonitor
from radiochefe.engineer.monitors.economia import EconomiaMonitor
from radiochefe.engineer.monitors.espera_sc import EsperaSCMonitor
from radiochefe.engineer.monitors.flags import FlagsMonitor
from radiochefe.engineer.monitors.formation_speed import FormationSpeedMonitor
from radiochefe.engineer.monitors.fuel import FuelMonitor
from radiochefe.engineer.monitors.guided_lap import GuidedLapMonitor
from radiochefe.engineer.monitors.hazards import HazardMonitor
from radiochefe.engineer.monitors.lap_times import LapTimesMonitor
from radiochefe.engineer.monitors.multiclass import MulticlassMonitor
from radiochefe.engineer.monitors.pit_assist import PitAssistMonitor
from radiochefe.engineer.monitors.practice_quali import PracticeQualiMonitor
from radiochefe.engineer.monitors.race_pace import RacePaceMonitor
from radiochefe.engineer.monitors.rejoin import RejoinMonitor
from radiochefe.engineer.monitors.rivals import RivalsMonitor
from radiochefe.engineer.monitors.session_flow import SessionFlowMonitor
from radiochefe.engineer.monitors.stall import StallMonitor
from radiochefe.engineer.monitors.strategy import StrategyMonitor
from radiochefe.engineer.monitors.track_mapper import TrackMapperMonitor
from radiochefe.engineer.monitors.tyres import TyresBrakesMonitor
from radiochefe.engineer.monitors.weather import WeatherMonitor
from radiochefe.engineer.responder import Responder
from radiochefe.idioma import L
from radiochefe.speech_in.commands import Intent
from radiochefe.speech_out.assuntos import desligados
from radiochefe.speech_out.message import Message, Priority
from radiochefe.speech_out.phrases import Phrases
from radiochefe.speech_out.scheduler import IMPORTANTES, Scheduler, SpeakContext
from radiochefe.speech_out.speaker import Speaker
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase, TelemetryFrame

log = logging.getLogger(__name__)

ERRO_LOG_A_CADA_S = 600
MONITOR_REINICIA_APOS = 50

SPEAK_GRACE_S = 0.6
MAX_RETRIES = 2
MAX_RETRIES_CALL, CALL_RECENTE_S = 1, 300.0
DELIVERED_AT = 0.8
DELIVERED_SHORT_AT, SHORT_CHARS = 0.5, 45
VOLTA_ATE_S = 25.0
PASSA_A_HORA = ("bandeiras.", "azul.", "perigo.", "retorno.", "multiclasse.", "curvas.", "pit.")
CONTINUA_ATE_S = 15.0
PAUSE_BETWEEN_S = 0.8
SO_NA_PISTA = ("bandeiras.amarela", "bandeiras.azul", "azul.", "perigo.frente", "perigo.atras", "multiclasse.",
               "curvas.", "tempos.", "clima.", "pneus.temp", "treino.volta")
SO_NA_PISTA_SAINDO = ("multiclasse.", "curvas.", "tempos.", "clima.", "treino.volta")
MESMA_SALA_S = 2 * 3600.0
EM_CALL_S = 60.0
SAIU_S = 3.0
CALADO_S = 10.0
FORA_DA_VOLTA_DO_BOX = ("rivais.box_grupo", "rivais.lideranca", "rivais.briga_lideranca", "rivais.volta_rapida",
                        "curvas.slip", "curvas.consistencia", "tempos.", "ritmo.", "estrategia.undercut",
                        "estrategia.antes_do_transito")
ESPERA_NA_CALL_S = {"tempos.volta": 60, "tempos.recorde": 60, "tempos.donos": 80, "rivais.volta_rapida": 60,
                    "rivais.fora.": 60, "rivais.box.": 40, "rivais.posicao": 30, "pneus.desgaste": 90,
                    "curvas.consistencia": 80, "curvas.habito": 60, "combustivel.metade": 90, "pit.obrigatoria": 60,
                    "dano.": 60, "estrategia.undercut": 60, "estrategia.overcut.": 40, "estrategia.voltou": 25,
                    "sessao.fim": 45, "ritmo.": 60}
CURTA_NA_CALL, CURTA_DE_NOVO = 110, 70
TERMINA_SE_FALTA_S = 1.2
OUVIR_BOTAO_S = 4.0
ECO_ATRASO_S = 2.0
SO_CONSERTANDO = ("pit.", "dano.", "resposta.", "bandeiras.", "perigo.", "retorno.", "azul.", "multiclasse.", "motor.",
                  "estrategia.dano_box", "combustivel.box", "sessao.fim", "sistema.")
STOP_WINDOW_S = 4.0
EMERGENCY_WAITS_S = 1.5


def encurtar(texto: str, letras: int) -> str:
    partes = re.split(r"(?<=[.!?])\s+", texto)
    out = partes[0]
    for p in partes[1:]:
        if len(out) + 1 + len(p) > letras:
            break
        out += " " + p
    return out


def resto_da_fala(texto: str, tocou: float) -> str:
    partes, corte, pos = re.split(r"(?<=[.!?])\s+", texto), tocou * len(texto), 0
    for i, p in enumerate(partes):
        if corte < pos + len(p) + 1:
            quase = i == len(partes) - 1 and (corte - pos) / max(len(p), 1) >= DELIVERED_AT
            return "" if quase else " ".join(partes[i:])
        pos += len(p) + 1
    return ""


class Engine:
    def __init__(self, settings: Settings, rules: GameRules, speaker: Speaker,
                 phrases: Phrases | None = None, live_log: LiveLog | None = None,
                 report_path=None) -> None:
        self.settings = settings
        self.speaker = speaker
        self.phrases = phrases or Phrases(nome=settings.nome)
        self.ctx = RaceContext()
        self.scheduler = Scheduler(desligados(settings))
        self.live = live_log or LiveLog(enabled=False)
        self.fuel = FuelMonitor(self.phrases, rules.combustivel)
        self.damage = DamageMonitor(self.phrases, rules.tipos_de_carro)
        self.economia = EconomiaMonitor(self.phrases, self.fuel)
        self.fuel.economia = self.economia
        self.tyres = TyresBrakesMonitor(self.phrases, rules)
        self.guided = GuidedLapMonitor(self.phrases, rules.jogo)
        self.corners = CornersMonitor(self.phrases, self.guided.track)
        self.tyres.trechos = self.corners.segments
        self.mapper = TrackMapperMonitor(self.phrases, rules.jogo, on_mapped=lambda t: self.guided.forget_track(t.track_id))
        self.pit_assist = PitAssistMonitor(self.phrases, self.fuel, rules.parada, rules.tipos_de_carro)
        self.pit_assist.tyre_limit = rules.pneus.desgaste_limite
        self.pit_assist.tyres, self.tyres.pit_assist = self.tyres, self.pit_assist
        self.hazards = HazardMonitor(self.phrases)
        self.strategy = StrategyMonitor(self.phrases, self.hazards, self.fuel, self.pit_assist, self.damage)
        self.pit_assist.strategy = self.strategy
        self.economia.strategy, self.economia.pit_assist = self.strategy, self.pit_assist
        self.strategy.economia = self.corners.economia = self.economia
        self.economia.damage = self.damage
        self.espera = self.fuel.espera = EsperaSCMonitor(self.phrases, self.fuel, self.strategy)
        self.multiclass = MulticlassMonitor(self.phrases, rules.multiclasse, rules.nomes_de_classe)
        self.flags = FlagsMonitor(self.phrases, rules.drive_through_voltas_para_cumprir)
        self.flags.hazards = self.hazards
        self.on_track_limit = None
        self.on_pit_entered = None
        self.weather = WeatherMonitor(self.phrases)
        self.pit_assist.weather = self.weather
        self.fuel.chuva_vai_chamar = self.weather.vai_chamar
        self.strategy.weather, self.weather.strategy = self.weather, self.strategy
        self.strategy.multiclass = self.multiclass
        self.race_pace = RacePaceMonitor(self.phrases, self.strategy, self.corners)
        self.race_pace.nivel = lambda: self.level
        self._regras_da_anterior: dict | None = None
        self._herdadas: dict = {}
        self.monitors: list[Monitor] = [
            self.economia,
            self.fuel,
            self.espera,
            self.damage,
            StallMonitor(self.phrases),
            FormationSpeedMonitor(self.phrases, rules.apresentacao_limite_kmh, rules.apresentacao_limite_s),
            self.weather,
            self.flags,
            fluxo := SessionFlowMonitor(self.phrases),
            self.pit_assist,
            LapTimesMonitor(self.phrases),
            self.hazards,
            RejoinMonitor(self.phrases, self.hazards, rules.nomes_de_classe),
            PracticeQualiMonitor(self.phrases),
            self.tyres,
            self.guided,
            self.mapper,
            self.corners,
            RivalsMonitor(self.phrases, self.strategy),
            self.multiclass,
            BlueFlagMonitor(self.phrases, rules.tipos_de_carro),
            self.strategy,
            self.race_pace,
        ]
        self.events_log: list[ev.Event] = []
        from radiochefe.storage.reports import ReportWriter

        self.report = ReportWriter(report_path)
        for chave, tempo in self.report.recordes().items():
            self.ctx.records[chave] = min(tempo, self.ctx.records.get(chave, tempo))
        self.campeonato = CampeonatoMonitor(self.phrases, self.report)
        self.campeonato.strategy, fluxo.campeonato = self.strategy, self.campeonato.no_resultado
        self.monitors.append(self.campeonato)
        self.someone_talking = False
        self.responder = Responder(self)
        self.weather.plano_do_clima = self.responder.plano_do_clima
        self.race_pace.ritmo_resposta = lambda: self.responder._ritmo(None)
        self._intents: queue.Queue[Intent] = queue.Queue()
        self.level = settings.nivel_fala
        self.last_spoken_at = -1e9
        self._spoke_over_voice = False
        self._was_busy = False
        self.ouvir_ate = 0.0
        self.calado_ate = -1e9
        self.last_speech_end = -1e9
        self._call_t = -1e9
        self._adiantado = ""
        self._silencios: list[float] = []
        self._silencio_t, self._falavam = 0.0, False
        self._tick_t: float | None = None
        self.in_menu = True
        self._erros: dict[str, list] = {}
        self._falhas_seguidas: dict[str, int] = {}
        self.jogo_aberto = True
        self._saiu_em: float | None = None
        self._guardou_ao_sair = False
        self.fora_da_sessao = True
        self.watching: str | None = None
        self.watching_end_t: float | None = None
        self.voice_activity = None
        self.rules_watcher = None
        self._session_began = time.monotonic()
        self._session_seen: tuple | None = None
        self.on_pilotos = None
        self._pilotos: frozenset[str] = frozenset()
        self._pilotos_t = -1e9

    def apply_rules(self, rules) -> None:
        from copy import deepcopy

        self.ctx.session_rules = deepcopy(rules)
        self._herda_parada()
        if rules.track_limits_max and self.ctx.track_limit_max is None:
            self.ctx.track_limit_max = rules.track_limits_max

    def _herda_parada(self) -> None:
        r = self.ctx.session_rules
        if self._herdadas and r.mandatory_pit is None:
            r.mandatory_pit = True
            if r.min_tyres is None:
                r.min_tyres = self._herdadas["min_tyres"]

    def _parada_da_corrida_anterior(self, frame: TelemetryFrame) -> None:
        p, agora = frame.player, time.monotonic()
        if p is None:
            return
        nomes = {c.name for c in field.competitors(frame) if c.name}
        a, r = self._regras_da_anterior, self.ctx.session_rules
        if (r.mandatory_pit is None and a is not None and a["pista"] == frame.session.track_id
                and a["classe"] == p.race_class and agora - a["quando"] < MESMA_SALA_S
                and len(nomes & a["nomes"]) >= max(3, len(nomes) / 2)):
            self._herdadas = a
            self._herda_parada()
            self.live.write("regras", L("parada obrigatória: a mesma da corrida anterior desta sala",
                                        "mandatory stop: same as in this room's previous race"))
        if r.mandatory_pit is not None:
            self._regras_da_anterior = {"pista": frame.session.track_id, "classe": p.race_class, "quando": agora,
                                        "nomes": nomes, "min_tyres": r.min_tyres} if r.mandatory_pit else None

    def _check_rules_match(self, frame: TelemetryFrame) -> None:
        from radiochefe.vision.session_rules import SessionRules, parse_duration

        r, s = self.ctx.session_rules, frame.session
        minutes, laps, timed = parse_duration(r.duration)
        wrong = None
        if minutes and s.time_total and abs(minutes * 60 - s.time_total) > 90:
            wrong = f"duração {r.duration} x corrida de {round(s.time_total / 60)} min"
        elif laps and s.laps_total and laps != s.laps_total:
            wrong = f"duração {r.duration} x corrida de {s.laps_total} voltas"
        elif timed and s.laps_total and not s.time_total:
            wrong = f"duração {r.duration} x corrida por voltas"
        elif laps and s.time_total and not s.laps_total:
            wrong = f"duração {r.duration} x corrida por tempo"
        watcher = self.rules_watcher
        if wrong and watcher is not None and getattr(watcher, "last_read_at", 0.0) >= self._session_began:
            from dataclasses import replace

            log.info("Duração lida na tela não bate (%s): fica a do jogo, o resto das regras vale", wrong)
            self.live.write("regras", L(f"duração lida não bate ({wrong}): fica a do jogo, o resto das regras vale",
                                        f"race length read doesn't match ({wrong}): using the game's, the other rules stand"))
            self.ctx.session_rules = replace(r, duration=None)
            watcher.rules = replace(watcher.rules, duration=None)
            return
        if wrong:
            log.info("Regras lidas na tela eram de outra corrida (%s): descartadas", wrong)
            self.live.write("regras", L(f"regras lidas eram de outra corrida ({wrong}): descartadas",
                                        f"rules read were from another race ({wrong}): discarded"))
            self.ctx.session_rules = SessionRules()
            self.ctx.track_limit_max = None
            if self.rules_watcher is not None:
                self.rules_watcher.rules = SessionRules()

    def botao_apertado(self) -> None:
        self.ouvir_ate = time.perf_counter() + OUVIR_BOTAO_S

    def soando(self, now: float) -> bool:
        return (self.speaker.playing is not None and self.speaker.busy(now)) or now - self.last_speech_end < ECO_ATRASO_S

    def submit_intent(self, intent: Intent) -> None:
        self.ouvir_ate = 0.0
        self._intents.put(intent)

    def _process_intents(self, now: float) -> None:
        while True:
            try:
                intent = self._intents.get_nowait()
            except queue.Empty:
                return
            try:
                msgs = self.responder.respond(intent)
            except Exception:  # noqa: BLE001 - uma resposta com defeito não derruba o programa
                log.exception("Erro respondendo ao comando %s", intent.name)
                continue
            self.live.write("entendeu", intent.text, comando=intent.name, numero=intent.number)
            for m in msgs:
                m.created = now
                self.scheduler.submit(m)

    def idle(self, now: float) -> Message | None:
        self.fora_da_sessao = True
        self._guardar_ao_sair(now)
        self._process_intents(now)
        if not self.talking_enabled:
            return None
        return self._maybe_speak(now)

    @property
    def talking_enabled(self) -> bool:
        return self.settings.modo == "completo"

    SPECTATING_OK = frozenset({"sessao", "treino", "rivais", "tempos", "campeonato"})

    PILOTOS_A_CADA_S = 5.0

    def _avisar_pilotos(self, frame: TelemetryFrame) -> None:
        if self.on_pilotos is None or 0 <= frame.t - self._pilotos_t < self.PILOTOS_A_CADA_S:
            return
        self._pilotos_t = frame.t
        eu = self.ctx.my_name or (frame.player.name if frame.player else None)
        nomes = frozenset(c.name for c in field.competitors(frame) if c.name and c.name != eu)
        if nomes and nomes != self._pilotos:
            self._pilotos = nomes
            self.on_pilotos(sorted(nomes))

    def tick(self, frame: TelemetryFrame) -> Message | None:
        self.fora_da_sessao = frame.session.phase is SessionPhase.MENU
        self._pausado(frame)
        self._guardar_ao_sair(frame.t)
        events = self.ctx.update(frame)
        self._avisar_pilotos(frame)
        key = (frame.session.track_id, frame.session.kind)
        if key != self._session_seen or any(isinstance(e, ev.SessionReset) for e in events):
            mesma_sala = self._session_seen is not None and self._session_seen[0] == key[0]
            self._session_seen, self._session_began = key, time.monotonic()
            if self.rules_watcher is not None:
                self.rules_watcher.sessao_desde = self._session_began
                if not mesma_sala:
                    self.rules_watcher.sala_desde = None
        if self.rules_watcher is not None:
            if self.fora_da_sessao or not frame.session.track_id:
                self.rules_watcher.sala_desde = None
            elif self.rules_watcher.sala_desde is None:
                self.rules_watcher.sala_desde = time.monotonic()
        self._eventos(frame, events)
        watching = self._assistindo(frame)
        tocando = self.speaker.playing or self.speaker.preparando
        self.guided.radio_ocupado = (self.speaker.busy(frame.t) and tocando is not None
                                     and not tocando.key.startswith("guia."))
        self._monitores(frame, events, watching)
        self._process_intents(frame.t)

        if not self.talking_enabled:
            self.scheduler.clear()
            return None
        return self._maybe_speak(frame.t)

    def _pausado(self, frame: TelemetryFrame) -> None:
        antes, self._tick_t = self._tick_t, frame.t
        pausa = not frame.in_car and frame.session.phase is SessionPhase.GREEN and getattr(frame, "spectating", None) is None
        if pausa and antes is not None and 0.0 < frame.t - antes < 5.0:
            for m in self.scheduler.queue:
                m.created += frame.t - antes

    def _eventos(self, frame: TelemetryFrame, events: list) -> None:
        if self.on_track_limit is not None:
            for e in events:
                if isinstance(e, ev.TrackLimitWarning):
                    try:
                        self.on_track_limit(e.count)
                    except Exception:  # noqa: BLE001
                        log.exception("Erro ao ler o limite de pista na tela")
        if self.on_pit_entered is not None and any(isinstance(e, ev.PitEntered) for e in events):
            try:
                self.on_pit_entered()
            except Exception:  # noqa: BLE001
                log.exception("Erro ao ler o limite do pit na tela")
        if self.report.path is not None:
            try:
                self.report.observe(self.ctx, events, self.speaker.spoken)
            except Exception:  # noqa: BLE001 - relatório nunca derruba o rádio
                self.registrar_erro("relatório")
        if events:
            self.events_log.extend(events)
            if self.rules_watcher is not None and any(isinstance(e, ev.RaceStarted) for e in events):
                self.rules_watcher.mark_race()
        if any(isinstance(e, ev.RaceStarted) for e in events):
            self._check_rules_match(frame)
            self._parada_da_corrida_anterior(frame)
        if any(isinstance(e, ev.SessionReset) for e in events):
            self.scheduler.clear()
            self.speaker.stop()
            self._resumo_da_call()
            if any(isinstance(e, ev.SessionReset) and e.reason == "nova_sessao" for e in events):
                self._herdadas = {}
                self.level = self.settings.nivel_fala
            for m in self.monitors:
                m.reset()


    def _assistindo(self, frame: TelemetryFrame) -> str | None:
        watching = getattr(frame, "spectating", None)
        if watching != self.watching:
            if watching:
                if self.watching is None:
                    self.scheduler.clear()
                    print(f"[assistindo {watching}: só falo da sessão e do seu resultado]", flush=True)
                    self.live.write("sistema", L(f"Assistindo {watching}: só falo da sessão e do seu resultado",
                                                 f"Spectating {watching}: I'll only talk about the session and your result"))
                self.watching, self.watching_end_t = watching, None
            elif self.watching_end_t is None:
                self.watching_end_t = frame.t
            elif frame.t - self.watching_end_t >= 2.0:
                self.watching = None
                print("[de volta no seu carro]", flush=True)
                self.live.write("sistema", L("De volta no seu carro", "Back in your car"))
        else:
            self.watching_end_t = None
        return self.watching

    def _monitores(self, frame: TelemetryFrame, events: list, watching: str | None) -> None:
        for mon in self.monitors:
            try:
                for msg in mon.on_tick(self.ctx, events):
                    if msg is not None and (not watching or mon.name in self.SPECTATING_OK):
                        if msg.key.startswith(FORA_DA_VOLTA_DO_BOX) and self.strategy.parada_nesta_volta(self.ctx):
                            continue
                        self._espera_da_call(msg, frame.t)
                        self.scheduler.submit(msg)
                self._falhas_seguidas.pop(mon.name, None)
            except Exception:  # noqa: BLE001 - um monitor com defeito não pode derrubar os outros
                self.registrar_erro(f"monitor {mon.name}")
                n = self._falhas_seguidas[mon.name] = self._falhas_seguidas.get(mon.name, 0) + 1
                if n >= MONITOR_REINICIA_APOS:
                    log.warning("Monitor %s falhou %d vezes seguidas: reiniciado", mon.name, n)
                    self._falhas_seguidas.pop(mon.name, None)
                    try:
                        mon.reset()
                    except Exception:  # noqa: BLE001
                        self.registrar_erro(f"reiniciar {mon.name}")

    def _talking(self) -> bool:
        if self.voice_activity is not None:
            return self.voice_activity.talking()
        return self.someone_talking

    def _quem_fala(self) -> str:
        va = self.voice_activity
        quem = [nome for nome, fn in (("voce", "user_talking"), ("call", "friends_talking"))
                if va is not None and hasattr(va, fn) and getattr(va, fn)()]
        return " e ".join(quem)

    def _quiet_for(self) -> float:
        va = self.voice_activity
        fn = getattr(va, "quiet_for", None)
        return fn() if fn is not None else 1e9

    def registrar_erro(self, onde: str) -> None:
        agora = time.monotonic()
        visto = self._erros.setdefault(onde, [0, -1e9])
        visto[0] += 1
        if agora - visto[1] >= ERRO_LOG_A_CADA_S:
            log.exception("Erro em %s (%d vez(es) desde o último registro)", onde, visto[0])
            visto[0], visto[1] = 0, agora

    def recently_spoke(self, now: float) -> bool:
        if self.speaker.busy(now) or any(m.retries for m in self.scheduler.queue):
            return True
        return now - self.last_speech_end < STOP_WINDOW_S

    def close(self) -> None:
        self._resumo_da_call()
        try:
            cur = getattr(self.report, "cur", None)
            if (cur is not None and cur.meta and cur.meta.get("tipo") == "corrida"
                    and self.ctx.race_start_t is not None and not self.ctx.over):
                cur.meta["abandono"] = True
            self.report.save(self.speaker.spoken)
        finally:
            self.report.close()

    def _guardar_ao_sair(self, now: float) -> None:
        if not self.fora_da_sessao:
            self._saiu_em, self._guardou_ao_sair = None, False
            return
        if self._saiu_em is None or now < self._saiu_em:
            self._saiu_em = now
        cur = getattr(self.report, "cur", None)
        if self._guardou_ao_sair or now - self._saiu_em < SAIU_S or cur is None:
            return
        self._guardou_ao_sair = True
        if cur.meta and cur.meta.get("tipo") != "corrida":
            self.report.save(self.speaker.spoken)

    def guardar_treino_aberto(self) -> None:
        f = self.ctx.frame
        if f is not None and f.session.kind is not SessionKind.RACE:
            self.report.save(self.speaker.spoken)

    def hush(self) -> None:
        self.speaker.stop()
        self.calado_ate = (self.ctx.frame.t if self.ctx.frame else time.perf_counter()) + CALADO_S
        self.scheduler.queue = [m for m in self.scheduler.queue
                                if m.priority is Priority.EMERGENCIA
                                or not (m.retries or m.key.startswith("resposta."))]

    def _em_call(self, now: float) -> bool:
        return now - self._call_t < EM_CALL_S

    def _espera_da_call(self, m: Message, now: float) -> None:
        if self._em_call(now):
            m.ttl = max(m.ttl, next((s for k, s in ESPERA_NA_CALL_S.items() if m.key.startswith(k)), 0))

    def _na_call(self, m: Message, now: float) -> str:
        if not self._em_call(now) or m.priority < Priority.NORMAL or m.key.startswith("resposta."):
            return m.text
        return m.short_text or encurtar(m.text, CURTA_NA_CALL)

    def _adiantar(self, now: float) -> None:
        fila = [m for m in self.scheduler.queue if m.is_valid(now) and m.level <= self.level]
        if not fila:
            return
        m = min(fila, key=lambda x: (x.priority, not x.fura_fila, x.created))
        texto = self._na_call(m, now)
        if texto != self._adiantado:
            self._adiantado = texto
            self.speaker.prefetch([texto])

    def _medir_silencio(self, now: float, talking: bool) -> None:
        if talking and not self._falavam:
            self._silencios.append(now - self._silencio_t)
        elif not talking and self._falavam:
            self._silencio_t = now
        self._falavam = talking

    def _resumo_da_call(self) -> None:
        s = [x for x in self._silencios if x > 0]
        if s:
            log.info("Call nesta sessão: %d pausas; %d de 1,5 s ou mais, %d de 3 s, %d de 6 s.", len(s),
                     *(sum(x >= n for x in s) for n in (1.5, 3.0, 6.0)))
        self._silencios.clear()

    def _continuar_depois(self, playing: Message, now: float, played: float) -> bool:
        resto = resto_da_fala(playing.text, played)
        if resto == playing.text:
            return False
        vale = playing.still_valid is None or playing.still_valid()
        limite = MAX_RETRIES_CALL if now - self._call_t < CALL_RECENTE_S else MAX_RETRIES
        if resto and vale and playing.retries < limite:
            self.scheduler.submit(Message(
                key=playing.key, text=L("Continuando. ", "Carrying on. ") + resto, priority=playing.priority,
                level=playing.level, created=now, ttl=max(playing.expires_at - now, CONTINUA_ATE_S),
                still_valid=playing.still_valid, post_race_ok=playing.post_race_ok, retries=playing.retries + 1,
                radio_fx=playing.radio_fx, fura_fila=playing.fura_fila))
        return True

    def _requeue(self, playing: Message, now: float, played: float) -> None:
        short = len(playing.text) <= SHORT_CHARS or playing.priority >= Priority.NORMAL
        delivered = DELIVERED_SHORT_AT if short else DELIVERED_AT
        limite = MAX_RETRIES_CALL if now - self._call_t < CALL_RECENTE_S else MAX_RETRIES
        if played >= delivered or playing.retries >= limite or not playing.is_valid(now):
            return
        self.scheduler.submit(Message(
            key=playing.key, text=playing.short_text or (
                encurtar(playing.text, CURTA_DE_NOVO) if self._em_call(now) else playing.text),
            priority=playing.priority, level=playing.level,
            created=now, still_valid=playing.still_valid,
            ttl=max(playing.expires_at - now, 8.0 if playing.key.startswith(PASSA_A_HORA) else VOLTA_ATE_S),
            post_race_ok=playing.post_race_ok, retries=playing.retries + 1, radio_fx=playing.radio_fx,
            fura_fila=playing.fura_fila))

    def _interrupt_for_voice(self, now: float) -> None:
        preparando = self.speaker.playing is None
        playing = self.speaker.playing or self.speaker.preparando
        if playing is None or playing.priority is Priority.EMERGENCIA:
            return
        if playing.key.startswith("resposta."):
            self._spoke_over_voice = True
            return
        if preparando:
            self.speaker.stop()
            if self.speaker.spoken and self.speaker.spoken[-1][1] is playing:
                self.speaker.spoken.pop()
            self.live.write("interrompido", playing.text, chave=playing.key, tocou=0.0, quem=self._quem_fala())
            if playing.is_valid(now):
                self.scheduler.submit(playing)
            return
        if self.speaker.remaining(now) <= TERMINA_SE_FALTA_S:
            return
        played = self.speaker.progress(now)
        self.speaker.stop()
        self.live.write("interrompido", playing.text, chave=playing.key, tocou=round(played, 2), quem=self._quem_fala())
        self._requeue(playing, now, played)

    def _maybe_speak(self, now: float) -> Message | None:
        ctx = self.ctx
        talking = self._talking() or time.perf_counter() < self.ouvir_ate
        amigos = getattr(self.voice_activity, "friends_talking", None)
        if amigos is not None and amigos():
            self._call_t = now
        self._medir_silencio(now, talking)
        speak_ctx = SpeakContext(
            now=now,
            level=self.level,
            on_straight=ctx.on_straight(),
            in_battle=ctx.in_battle(),
            someone_talking=talking,
            seconds_since_start=ctx.seconds_since_race_start(),
            post_race=ctx.over,
            quiet_for=self._quiet_for(),
            por_cima=getattr(self.settings, "falar_por_cima", True),
        )
        busy = self.speaker.busy(now)
        if self._was_busy and not busy:
            self.last_speech_end = self.speaker.ended_at(now)
        self._was_busy = busy
        urgent = [m for m in self.scheduler.queue if m.priority is Priority.EMERGENCIA]
        if busy:
            playing = self.speaker.playing
            cortam = [m for m in urgent if not m.key.startswith("guia.")]
            cortam += [m for m in self.scheduler.queue if m.fura_fila and m.priority is not Priority.EMERGENCIA
                       and m.level <= self.level]
            if cortam and playing is not None and self.scheduler.preempts(cortam[0], playing):
                if self.speaker.remaining(now) <= EMERGENCY_WAITS_S:
                    return None
                played = self.speaker.progress(now)
                self.speaker.stop()
                motivo = L("emergência", "emergency") if cortam[0].priority is Priority.EMERGENCIA else L("dano", "damage")
                self.live.write("interrompido", playing.text, chave=playing.key, motivo=motivo)
                if not self._continuar_depois(playing, now, played):
                    self._requeue(playing, now, played)
                self._was_busy = False
            elif (talking and not self._spoke_over_voice and (
                    self.speaker.preparando is not None
                    or (self.speaker.playing is not None and now - self.last_spoken_at > SPEAK_GRACE_S))):
                self._interrupt_for_voice(now)
                return None
            else:
                return None
        elif not urgent and now - self.last_speech_end < PAUSE_BETWEEN_S:
            return None
        n_dropped = self.scheduler.n_dropped
        allow = None
        if self.guided.active:
            self.guided.guardar(self.scheduler.queue, now)
            emergencia = any(m.priority is Priority.EMERGENCIA and not m.key.startswith("guia.") for m in self.scheduler.queue)

            def allow(m: Message) -> bool:
                return not emergencia if m.key.startswith("guia.") else self.guided.cabe(ctx, m, now)
        no_box = ctx.player.pit_mode if ctx.player is not None else PitMode.NONE
        if no_box in (PitMode.STOPPED, PitMode.GARAGE, PitMode.EXITING):
            antes = allow

            def allow(m: Message) -> bool:
                bloqueia = SO_NA_PISTA if no_box is not PitMode.EXITING else SO_NA_PISTA_SAINDO
                return not m.key.startswith(bloqueia) and (antes is None or antes(m))
        if now < self.pit_assist.contagem_ate:
            sem_contagem = allow

            def allow(m: Message) -> bool:
                passa = m.priority is Priority.EMERGENCIA or m.key.startswith(("pit.", "resposta."))
                return passa and (sem_contagem is None or sem_contagem(m))
        if self.strategy.indo_consertar(ctx):
            sem_conserto = allow

            def allow(m: Message) -> bool:
                passa = m.priority is Priority.EMERGENCIA or m.key.startswith(SO_CONSERTANDO)
                return passa and (sem_conserto is None or sem_conserto(m))
        if now < self.calado_ate:
            sem_silencio = allow

            def allow(m: Message) -> bool:
                passa = m.priority is Priority.EMERGENCIA or m.key.startswith(("resposta.", *IMPORTANTES))
                return passa and (sem_silencio is None or sem_silencio(m))
        msg = self.scheduler.next_message(speak_ctx, allow)
        if msg is None and talking:
            self._adiantar(now)
        novas = self.scheduler.n_dropped - n_dropped
        for m, why in self.scheduler.dropped[-novas:] if novas else ():
            self.live.write("descartou", m.text, motivo=why, chave=m.key)
        if msg is not None:
            curto = self._na_call(msg, now)
            if curto != msg.text:
                msg.text = curto
            por_cima = {"por_cima_de": self._quem_fala()} if talking else {}
            if msg.ao_falar is not None:
                msg.ao_falar()
            self.live.write("falou", msg.text, chave=msg.key, prioridade=msg.priority.name, **por_cima)
            self.speaker.speak(msg, now)
            self.last_spoken_at = now
            self._spoke_over_voice = talking
        return msg
