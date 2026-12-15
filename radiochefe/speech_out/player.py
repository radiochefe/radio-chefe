from __future__ import annotations

import logging
import threading

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)


class AudioPlayer:
    def __init__(self, volume: float = 0.8, device: int | str | None = None) -> None:
        self.volume = volume
        self.device = device
        self._lock = threading.Lock()
        self._done = threading.Event()
        self._done.set()
        self._stream: sd.OutputStream | None = None
        self.pausado = False
        self.posicao = 0.0

    @property
    def is_playing(self) -> bool:
        return not self._done.is_set()

    def play(self, audio: np.ndarray, sr: int) -> None:
        self.stop()
        data = np.clip(audio * self.volume, -1.0, 1.0).astype(np.float32).reshape(-1, 1)
        pos = 0
        done = threading.Event()
        self.pausado, self.posicao = False, 0.0

        def callback(outdata, frames, _time, _status):
            nonlocal pos
            if self.pausado:
                outdata[:] = 0
                return
            chunk = data[pos:pos + frames]
            outdata[:len(chunk)] = chunk
            if len(chunk) < frames:
                outdata[len(chunk):] = 0
                raise sd.CallbackStop
            pos += frames
            self.posicao = pos / sr

        with self._lock:
            self._done = done
            try:
                self._stream = self._abrir(sr, callback, done)
            except Exception as e:  # noqa: BLE001 - o alto-falante escolhido sumiu ou recusou: fala pelo padrão
                if self.device is None:
                    done.set()
                    raise
                log.warning("Alto-falante escolhido não abriu (%s): usando o padrão do Windows", e)
                self.device = None
                self._stream = self._abrir(sr, callback, done)

    def _abrir(self, sr: int, callback, done: threading.Event) -> sd.OutputStream:
        stream = sd.OutputStream(samplerate=sr, channels=1, dtype="float32", device=self.device,
                                 callback=callback, finished_callback=done.set, latency="low")
        try:
            stream.start()
        except Exception:
            stream.close()
            done.clear()
            raise
        return stream

    def stop(self) -> None:
        with self._lock:
            if self._stream is not None:
                self._stream.abort()
                self._stream.close()
                self._stream = None
            self._done.set()

    def wait(self, timeout: float | None = None) -> bool:
        return self._done.wait(timeout)
