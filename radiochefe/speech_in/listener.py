from __future__ import annotations

import logging
import queue
import re
import threading
import time
from collections.abc import Callable, Iterable

from radiochefe.speech_in.commands import CommandSet, Intent
from radiochefe.speech_in.recognizer import Recognizer

log = logging.getLogger(__name__)

LISTEN_WINDOW_S = 8.0
BLOCK = 1600
PAPO_FECHA = 2
CONVERSA_S, CONVERSA_FRASES = 15.0, 3
PAPO_S = 60.0
DE_QUEM_S = 14.0
PROCURAR_S = 5.0
MUTE_MAX_S = 15.0
UNMUTE_AFTER_S = 0.8


FIRME_S = 1.2
_CALA = re.compile(r"\b(cala a boca|cala a cala|cala a calado|cala boca|para de falar|parar de falar|stop talking)\b")


def pedidos_de_calar(texto: str) -> int:
    from radiochefe.speech_in.commands import normalize

    return len(_CALA.findall(normalize(texto)))


class VoiceListener:
    def __init__(self, commands: CommandSet, on_intent: Callable[[Intent], None],
                 is_speaking: Callable[[], bool], on_listen_start: Callable[[], None],
                 on_heard: Callable[[str, Intent | None], None] | None = None,
                 device: int | str | None = None, wheel=None,
                 on_audio: Callable[[bytes], None] | None = None, mute_button=None, call_mute=None,
                 on_mute_change: Callable[[bool], None] | None = None) -> None:
        self.on_audio = on_audio
        self.limpar: Callable[[bytes], bytes] | None = None
        self.on_reload = None
        self.mute_button = mute_button
        self.call_mute = call_mute
        self.on_mute_change = on_mute_change or (lambda muted: None)
        self.mute_until = 0.0
        self.answered_at: float | None = None
        self._last_refresh = 0.0
        self.commands = commands
        self.on_intent = on_intent
        self.is_speaking = is_speaking
        self.on_listen_start = on_listen_start
        self.on_heard = on_heard or (lambda text, intent: None)
        self.device = device
        self.wheel = wheel
        self.awake_until = 0.0
        self.escuta_parcial = False
        self.error: str | None = None
        self.microfone: str | None = None
        self.on_problema: Callable[[str], None] = lambda tipo: None
        self.reabrir_som: Callable[[], object] = lambda: None
        self.piloto_falou: Callable[[], bool] | None = None
        self.on_botao: Callable[[], None] = lambda: None
        self._q: queue.Queue[bytes] = queue.Queue(maxsize=50)
        self._stop = threading.Event()
        self._rec = Recognizer(["[unk]"])
        commands.check_vocabulary(self._rec.knows_word)
        self._rec.set_grammar(commands.grammar())
        self._thread = threading.Thread(target=self._run, name="escuta", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def reload_commands(self, commands: CommandSet) -> None:
        commands.check_vocabulary(self._rec.knows_word)
        commands.pilotos, commands.pilotos_certos = self._apelidos(commands)
        self.commands = commands
        self._rec.set_grammar(commands.grammar())

    _nomes: tuple[str, ...] = ()
    _nomes_novos: tuple[str, ...] | None = None
    _vocab = None

    def set_pilotos(self, nomes: Iterable[str]) -> None:
        self._nomes_novos = tuple(nomes)

    def _apelidos(self, commands: CommandSet) -> tuple[dict[str, list[str]], set[str]]:
        if not self._nomes:
            return {}, set()
        from radiochefe import idioma
        from radiochefe.speech_in import pilotos

        try:
            if self._vocab is None:
                self._vocab = pilotos.Vocabulario(pilotos.ler_palavras(idioma.modelo_vosk()))
            return pilotos.apelidos(self._nomes, self._vocab, commands.palavras())
        except Exception:  # noqa: BLE001 - sem os nomes, os outros comandos seguem valendo
            log.exception("Não consegui preparar os nomes dos pilotos")
            return {}, set()

    def check_pilotos(self, now: float) -> bool:
        novos = self._nomes_novos
        if novos is None or now < self.awake_until or self._rec.no_meio_da_frase():
            return False
        self._nomes_novos = None
        if set(novos) == set(self._nomes):
            return False
        self._nomes = novos
        self.commands.pilotos, self.commands.pilotos_certos = self._apelidos(self.commands)
        self._rec.set_grammar(self.commands.grammar())
        log.info("Nomes na escuta: %d pilotos, %d jeitos de falar.", len(novos), len(self.commands.pilotos))
        return True

    def _procurar_piloto(self, text: str, intent: Intent | None) -> Intent | None:
        cs = self.commands
        if not cs.pilotos or (intent is not None and intent.number):
            return intent
        conversa = cs.chamada_parcial(text) or len(cs.strip_wake(text).split()) > 1
        if not cs.pede_piloto(text) and (intent is not None or conversa):
            return intent
        de_novo = self._rec.ouvir_de_novo(cs.grammar_pilotos())
        achou = cs.match(de_novo) if de_novo else None
        return achou if achou is not None and achou.pilotos else intent

    RELOAD_CHECK_S = 2.0

    def _commands_mtime(self) -> float | None:
        from radiochefe import idioma

        try:
            return idioma.arquivo_comandos_usuario().stat().st_mtime
        except OSError:
            return None

    def check_reload(self, now: float) -> bool:
        if now - getattr(self, "_reload_t", 0.0) < self.RELOAD_CHECK_S:
            return False
        self._reload_t = now
        mt = self._commands_mtime()
        if not hasattr(self, "_cmd_mtime"):
            self._cmd_mtime = mt
            return False
        if mt == self._cmd_mtime:
            return False
        self._cmd_mtime = mt
        try:
            self.reload_commands(CommandSet())
        except Exception:  # noqa: BLE001 - arquivo pela metade/errado: fica com os comandos de antes
            log.exception("Não consegui recarregar os comandos")
            return False
        log.info("Comandos de voz recarregados.")
        if self.on_reload is not None:
            self.on_reload()
        return True

    def wake(self, now: float, parcial: bool = False) -> None:
        self.awake_until = now + LISTEN_WINDOW_S
        self.escuta_parcial = parcial
        self._papo_na_janela = 0
        self.on_listen_start()

    botao_ate = 0.0
    soando: Callable[[], bool] | None = None
    tocando: Callable[[], bool] | None = None
    _firme_texto, _firme_t = "", 0.0

    def aperta(self, now: float) -> None:
        rec = getattr(self, "_rec", None)
        if rec is not None:
            rec.flush()
        self._firme_texto = ""
        self.botao_ate = now + LISTEN_WINDOW_S
        getattr(self, "on_botao", lambda: None)()
        self.wake(now)

    def _eco(self, text: str, now: float) -> bool:
        piloto_falou = getattr(self, "piloto_falou", None)
        if piloto_falou is None or pedidos_de_calar(text) or not (self.soando or self.is_speaking)():
            return False
        if now < self.botao_ate and not (self.tocando is not None and self.tocando()):
            return False
        return not piloto_falou()

    def sem_pausa(self, now: float) -> str | None:
        parcial = self._rec.parcial()
        if parcial != self._firme_texto:
            self._firme_texto, self._firme_t = parcial, now
        botao = now < self.botao_ate
        acabou = botao and self.botao_ate - now < 0.3
        if not parcial:
            return None
        if not acabou:
            if now - self._firme_t < FIRME_S:
                return None
            chamou = re.match(r"(rádio chefe|radio chef)\b", parcial) is not None
            if not (botao or chamou or now < self.awake_until) or self.commands.match(parcial, janela=not chamou) is None:
                return None
        self._firme_texto = ""
        return self._rec.flush()

    _calou = 0

    def calar_no_meio(self, parcial: str) -> bool:
        n = pedidos_de_calar(parcial)
        if n <= self._calou or not self.is_speaking():
            return False
        self._calou = n
        intent = Intent("parar_fala", parcial)
        self.on_heard(parcial, intent)
        self.on_intent(intent)
        return True

    _papo_na_janela = 0
    _de_quem_ate = 0.0
    _soltas: tuple[float, ...] = ()

    def em_conversa(self, now: float) -> bool:
        return sum(1 for t in self._soltas if now - t <= CONVERSA_S) >= CONVERSA_FRASES

    def _chefe_e_papo(self, text: str, now: float) -> bool:
        soltas = [now - t for t in self._soltas]
        return (self.commands.chamada_parcial(text)
                and (sum(1 for x in soltas if x <= PAPO_S) >= CONVERSA_FRASES or sum(1 for x in soltas if x <= CONVERSA_S) >= 2))

    def _na_conversa(self, text: str) -> Intent | None:
        achou = self.commands.match(text, estrito=True)
        return None if achou is not None and achou.pilotos and self.commands.chamada_parcial(text) else achou

    def handle_text(self, text: str, now: float) -> Intent | None:
        cs = self.commands
        intent: Intent | None = None
        ja_calou, self._calou = self._calou, 0
        if ja_calou and pedidos_de_calar(text) <= ja_calou:
            return None
        if self._eco(text, now):
            log.info("Ignorado (era o eco do próprio rádio no microfone): %s", text)
            return None
        de_quem, self._de_quem_ate = now < self._de_quem_ate, 0.0
        parcial = False
        if de_quem and (intent := cs.resposta_de_quem(text)) is not None:
            pass
        elif now < self.botao_ate:
            if (intent := self._procurar_piloto(text, cs.match(text, janela=True))) is not None:
                self.botao_ate = 0.0
        elif cs.has_wake(text) and not self._chefe_e_papo(text, now):
            conversa = self.em_conversa(now)
            intent = self._na_conversa(text) if conversa else self._procurar_piloto(text, cs.match(text))
            parcial = conversa or cs.chamada_parcial(text)
            if intent is None and (not parcial or not cs.strip_wake(text)) and not cs.chamada_no_meio(text):
                self.wake(now, parcial=parcial)
        elif now < self.awake_until:
            parcial = self.escuta_parcial
            papo = self._papo_na_janela > 0
            if not (papo and cs.sobra_de_conversa(text)):
                intent = self._procurar_piloto(text, cs.match(text, estrito=self.escuta_parcial or papo, janela=True))
            if intent is None and len(text) > 2:
                self._papo_na_janela += 1
                if self._papo_na_janela >= PAPO_FECHA:
                    self.awake_until = 0.0
        elif self.is_speaking() or pedidos_de_calar(text):
            intent = cs.match(text, only_always_on=True)
        if de_quem and intent is None:
            self._de_quem_ate = now + DE_QUEM_S / 2
        if intent is None and len(text) > 2 and cs.strip_wake(text):
            self._soltas = (*self._soltas[1 - CONVERSA_FRASES:], now)
        self.on_heard(text, intent)
        if intent is not None:
            self.awake_until = 0.0
            intent.parcial = parcial
            if intent.sem_piloto:
                self._de_quem_ate = now + DE_QUEM_S
            self.on_intent(intent)
            cm = getattr(self, "call_mute", None)
            if cm is not None and cm.muted:
                self.answered_at = now
        return intent

    def press_mute(self, now: float) -> None:
        cm = self.call_mute
        if cm is None:
            return
        if cm.muted:
            self.unmute_call()
            return
        cm.mute()
        self.mute_until = now + MUTE_MAX_S
        self.answered_at = None
        self.on_mute_change(True)
        self.aperta(now)

    def unmute_call(self) -> None:
        if self.call_mute is not None and self.call_mute.muted:
            self.call_mute.unmute()
            self.answered_at = None
            self.on_mute_change(False)

    def check_mute(self, now: float) -> None:
        cm = self.call_mute
        if cm is None or not cm.muted:
            return
        speaking = self.is_speaking()
        answered = self.answered_at is not None and now - self.answered_at > UNMUTE_AFTER_S and not speaking
        no_command = self.answered_at is None and now > self.awake_until + 1.0 and not speaking
        if answered or no_command or now > self.mute_until:
            self.unmute_call()
        elif now - self._last_refresh > 1.0:
            self._last_refresh = now
            cm.refresh()

    def _entregar(self, block: bytes) -> None:
        try:
            self._q.put_nowait(block)
        except queue.Full:
            pass

    def _limpo(self, block: bytes) -> bytes:
        if self.limpar is None:
            return block
        try:
            return self.limpar(block)
        except Exception:  # noqa: BLE001 - a limpeza nunca pode deixar o rádio surdo
            log.exception("A limpeza do microfone falhou; segue com o som como veio")
            self.limpar = None
            return block

    def _run(self) -> None:
        import sounddevice as sd

        from radiochefe.speech_in.microfone import Vigia, abrir

        avisou = False
        while not self._stop.is_set():
            vigia = Vigia(self.device)
            try:
                stream, rotulo = abrir(sd, self.device, self._entregar)
            except Exception as e:  # noqa: BLE001 - sem microfone o programa continua, só sem escuta
                if not avisou:
                    self.error = str(e)
                    log.error("Microfone indisponível (o Rádio Chefe segue falando, mas sem escutar): %s", e)
                    self.on_problema("sem_microfone")
                    avisou = True
                self._stop.wait(PROCURAR_S)
                self.reabrir_som()
                continue
            if avisou:
                self.on_problema("voltou")
            self.error, self.microfone, avisou = None, rotulo, False
            log.info("Escuta ligada (microfone: %s).", rotulo)
            motivo = self._escutar(vigia)
            try:
                stream.abort()
                stream.close()
            except Exception as e:  # noqa: BLE001 - o aparelho já não está lá
                log.info("Microfone fechado à força: %s", e)
            if motivo:
                log.warning("Microfone: %s. Abrindo de novo.", motivo)
                avisou = motivo == "parou de mandar som"
                if avisou:
                    self.on_problema("caiu")
                self.reabrir_som()

    def _escutar(self, vigia) -> str:
        from radiochefe.speech_in.microfone import Silencio

        silencio = Silencio()
        while not self._stop.is_set():
            if self.wheel is not None and self.wheel.pressed():
                self.aperta(time.monotonic())
            if self.mute_button is not None and self.mute_button.pressed():
                self.press_mute(time.monotonic())
            self.check_mute(time.monotonic())
            self.check_reload(time.monotonic())
            self.check_pilotos(time.monotonic())
            try:
                block = self._q.get(timeout=0.1)
            except queue.Empty:
                if vigia.vazio():
                    return "parou de mandar som"
                continue
            motivo = vigia.chegou(time.monotonic())
            if motivo:
                return motivo
            if silencio.ver(block):
                log.warning("O microfone abriu, mas só chega silêncio absoluto (privacidade do Windows?).")
                self.on_problema("silencio")
            block = self._limpo(block)
            if not block:
                continue
            if self.on_audio is not None:
                self.on_audio(block)
            text = self._rec.feed(block) or self.sem_pausa(time.monotonic())
            if text:
                self.handle_text(text, time.monotonic())
            elif self.is_speaking():
                self.calar_no_meio(self._rec.parcial())
        return ""
