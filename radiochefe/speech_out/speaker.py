from __future__ import annotations

import logging
import queue
import threading

from radiochefe.speech_out.message import Message

log = logging.getLogger(__name__)

SECONDS_PER_CHAR = 0.065


class Speaker:
    def __init__(self, voice: str = "pt_BR-cadu-medium", speed: float = 1.0, volume: float = 0.8,
                 radio: bool = True, mute: bool = False, saida: str | None = None) -> None:
        self.mute = mute
        self.saida = saida
        self.radio = radio
        self.volume = volume
        self.playing: Message | None = None
        self.spoken: list[tuple[float, Message]] = []
        self._fake_end = -1e9
        self._fake_start = -1e9
        self._play_started = 0.0
        self._play_len = 0.0
        self._q: queue.Queue[tuple[int, Message] | None] = queue.Queue()
        self._synthesizing = threading.Event()
        self._vez = 0
        self._trava = threading.Lock()
        self.preparando: Message | None = None
        self.marcar_palavras = False
        self.palavras: list[float] = []
        self.erro: str | None = None
        if not mute:
            try:
                self._abrir_audio(voice, speed, volume)
            except Exception as e:  # noqa: BLE001 - sem voz ou sem saída de áudio o rádio liga calado, não fecha
                log.error("Rádio sem voz, segue calado (grava e analisa a corrida): %s", e)
                self.erro = str(e)
                self.mute = True

    def _abrir_audio(self, voice: str, speed: float, volume: float) -> None:
        from radiochefe.speech_out.player import AudioPlayer
        from radiochefe.speech_out.pronunciation import Pronunciation
        from radiochefe.speech_out.tts_piper import PiperTTS, vozes_instaladas

        try:
            self.tts = PiperTTS(voice, speed=speed)
        except FileNotFoundError:
            outras = sorted((v for v in vozes_instaladas() if v != voice), key=lambda v: v[:2] != voice[:2])
            if not outras:
                raise
            log.warning("Voz %s não encontrada; usando %s", voice, outras[0])
            self.tts = PiperTTS(outras[0], speed=speed)
        self.player = AudioPlayer(volume=volume)
        self.usar_saida(self.saida)
        self.pronunciation = Pronunciation()
        self._thread = threading.Thread(target=self._worker, name="locutor", daemon=True)
        self._thread.start()

    def usar_saida(self, nome: str | None) -> None:
        import sounddevice as sd

        from radiochefe.speech_out.saida import indice

        self.saida = nome
        self.player.device, self.player.nome = indice(sd, nome), nome or None

    def reabrir(self) -> None:
        if not self.mute and self.player.reabrir():
            self.usar_saida(self.saida)

    def set_volume(self, volume: float) -> None:
        from radiochefe.speech_out.player import VOLUME_MAX

        self.volume = min(max(volume, 0.1), VOLUME_MAX)
        if not self.mute:
            self.player.volume = self.volume

    def beep_listen(self) -> None:
        if self.mute or self.player.is_playing or self._synthesizing.is_set():
            return
        import numpy as np

        sr = self.tts.sample_rate
        t = np.arange(int(sr * 0.06)) / sr
        tone = lambda f: (0.3 * np.sin(2 * np.pi * f * t)).astype(np.float32)  # noqa: E731
        gap = np.zeros(int(sr * 0.03), np.float32)
        self.player.play(np.concatenate([tone(880), gap, tone(1320)]), sr)

    def beep_unmuted(self) -> None:
        if self.mute or self.player.is_playing or self._synthesizing.is_set():
            return
        import numpy as np

        sr = self.tts.sample_rate
        t = np.arange(int(sr * 0.09)) / sr
        self.player.play((0.25 * np.sin(2 * np.pi * 520 * t)).astype(np.float32), sr)

    def warmup(self) -> None:
        if not self.mute:
            self.tts.synth("Rádio pronto.")
            for w in ("cinco", "quatro", "três", "dois", "um", "agora!"):
                self.tts.synth(self.pronunciation.apply(w))

    def busy(self, now: float) -> bool:
        if self.mute:
            return now < self._fake_end
        return self._synthesizing.is_set() or not self._q.empty() or self.player.is_playing

    def progress(self, now: float) -> float:
        import time

        if self.mute:
            total = self._fake_end - self._fake_start
            return min(max((now - self._fake_start) / total, 0.0), 1.0) if total > 0 else 1.0
        if self._play_len <= 0:
            return 0.0
        return min(max((time.perf_counter() - self._play_started) / self._play_len, 0.0), 1.0)

    def prefetch(self, texts) -> None:
        if self.mute:
            return

        def run():
            for t in texts:
                try:
                    self.tts.synth(self.pronunciation.apply(t))
                except Exception:  # noqa: BLE001
                    log.exception("Falha ao preparar a frase: %s", t)

        threading.Thread(target=run, name="prefetch", daemon=True).start()

    def ended_at(self, now: float) -> float:
        return min(self._fake_end, now) if self.mute else now

    def remaining(self, now: float) -> float:
        import time

        if self.mute:
            return max(self._fake_end - now, 0.0)
        if self._synthesizing.is_set() and not self.player.is_playing:
            return 5.0
        if not self.player.is_playing:
            return 0.0
        return max(self._play_len - (time.perf_counter() - self._play_started), 0.0)

    def speak(self, msg: Message, now: float) -> None:
        self.spoken.append((now, msg))
        log.info("FALA [%s] %s", msg.key, msg.text)
        if self.mute:
            self.playing = msg
            self._fake_start = now
            self._fake_end = now + 0.6 + SECONDS_PER_CHAR * len(msg.text)
            return
        with self._trava:
            self._synthesizing.set()
            self.playing, self.preparando = None, msg
            self._q.put((self._vez, msg))

    def interromper(self) -> None:
        if self.mute:
            self._fake_end = -1e9
            return
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        self.stop()

    def stop(self) -> None:
        if self.mute:
            self._fake_end = -1e9
            self.playing = None
            return
        with self._trava:
            self._vez += 1
            self.player.stop()
            self.playing = self.preparando = None

    def close(self) -> None:
        if not self.mute:
            self._q.put(None)
            self.player.stop()

    def _worker(self) -> None:
        from radiochefe.speech_out.palavras import tempos
        from radiochefe.speech_out.radio_fx import ANTES_DA_VOZ, aparar_silencio, wrap_transmission

        while True:
            item = self._q.get()
            if item is None:
                return
            vez, msg = item
            self._synthesizing.set()
            try:
                if vez != self._vez:
                    continue
                audio = self.tts.synth(self.pronunciation.apply(msg.text))
                sr = self.tts.sample_rate
                out = wrap_transmission(audio, sr, radio=self.radio) if msg.radio_fx else aparar_silencio(audio, sr)
                if self.marcar_palavras:
                    self.palavras = [round(t + ANTES_DA_VOZ, 2) for t in tempos(msg.text.split(), audio, sr)]
                import time

                with self._trava:
                    if vez != self._vez:
                        continue
                    self._play_started, self._play_len = time.perf_counter(), out.size / sr
                    self.player.play(out, sr)
                    self.playing, self.preparando = msg, None
            except Exception:  # noqa: BLE001 - erro de áudio não pode derrubar o programa no meio da corrida
                log.exception("Falha ao falar: %s", msg.text)
            finally:
                if self.preparando is msg:
                    self.preparando = None
                self._synthesizing.clear()
