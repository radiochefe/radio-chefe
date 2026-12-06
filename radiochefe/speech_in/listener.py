from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable

from radiochefe.speech_in.commands import CommandSet, Intent
from radiochefe.speech_in.recognizer import SAMPLE_RATE, Recognizer

log = logging.getLogger(__name__)

LISTEN_WINDOW_S = 6.0
BLOCK = 1600
MUTE_MAX_S = 15.0
UNMUTE_AFTER_S = 0.8


class VoiceListener:
    def __init__(self, commands: CommandSet, on_intent: Callable[[Intent], None],
                 is_speaking: Callable[[], bool], on_listen_start: Callable[[], None],
                 on_heard: Callable[[str, Intent | None], None] | None = None,
                 device: int | str | None = None, wheel=None,
                 on_audio: Callable[[bytes], None] | None = None, mute_button=None, call_mute=None,
                 on_mute_change: Callable[[bool], None] | None = None) -> None:
        self.on_audio = on_audio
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
        self.error: str | None = None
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
        self.commands = commands
        commands.check_vocabulary(self._rec.knows_word)
        self._rec.set_grammar(commands.grammar())

    RELOAD_CHECK_S = 2.0

    def _commands_mtime(self) -> float | None:
        from radiochefe.speech_in.commands import USUARIO

        try:
            return USUARIO.stat().st_mtime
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

    def wake(self, now: float) -> None:
        self.awake_until = now + LISTEN_WINDOW_S
        self.on_listen_start()

    def handle_text(self, text: str, now: float) -> Intent | None:
        cs = self.commands
        intent: Intent | None = None
        if cs.has_wake(text):
            intent = cs.match(text)
            if intent is None and (not cs.chamada_parcial(text) or not cs.strip_wake(text)):
                self.wake(now)
        elif now < self.awake_until:
            intent = cs.match(text)
        elif self.is_speaking():
            intent = cs.match(text, only_always_on=True)
        self.on_heard(text, intent)
        if intent is not None:
            self.awake_until = 0.0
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
        self.wake(now)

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

    def _callback(self, indata, frames, _time, status) -> None:
        try:
            self._q.put_nowait(bytes(indata))
        except queue.Full:
            pass

    def _run(self) -> None:
        import sounddevice as sd

        try:
            stream = sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=BLOCK, channels=1, dtype="int16",
                                       device=self.device, callback=self._callback)
            stream.start()
        except Exception as e:  # noqa: BLE001 - sem microfone o programa continua, só sem escuta
            self.error = str(e)
            log.error("Microfone indisponível (o Rádio Chefe segue falando, mas sem escutar): %s", e)
            return
        log.info("Escuta ligada (microfone: %s).", self.device or "padrão do Windows")
        with stream:
            while not self._stop.is_set():
                if self.wheel is not None and self.wheel.pressed():
                    self.wake(time.monotonic())
                if self.mute_button is not None and self.mute_button.pressed():
                    self.press_mute(time.monotonic())
                self.check_mute(time.monotonic())
                self.check_reload(time.monotonic())
                try:
                    block = self._q.get(timeout=0.1)
                except queue.Empty:
                    continue
                if self.on_audio is not None:
                    self.on_audio(block)
                text = self._rec.feed(block)
                if text:
                    self.handle_text(text, time.monotonic())
