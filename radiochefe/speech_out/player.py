from __future__ import annotations

import logging
import threading

import numpy as np
import sounddevice as sd

from radiochefe.speech_out import onda

log = logging.getLogger(__name__)
FOLGA_S = 0.25


class AudioPlayer:
    def __init__(self, volume: float = 0.8, device: int | str | None = None) -> None:
        self.volume = volume
        self.device = device
        self._lock = threading.Lock()
        self._done = threading.Event()
        self._done.set()
        self._stream: sd.OutputStream | None = None
        self._onda: onda.Onda | None = None
        self._pausado = False
        self._posicao = 0.0

    @property
    def is_playing(self) -> bool:
        return not self._done.is_set()

    @property
    def pausado(self) -> bool:
        return self._pausado

    @pausado.setter
    def pausado(self, sim: bool) -> None:
        self._pausado = sim
        if self._onda is not None:
            self._onda.pausar(sim)

    @property
    def posicao(self) -> float:
        return self._onda.posicao() if self._onda is not None else self._posicao

    def _tocar_inteira(self, data: np.ndarray, sr: int, done: threading.Event) -> bool:
        if not onda.disponivel():
            return False
        try:
            nome = None if self.device is None else sd.query_devices(self.device)["name"]
            self._onda = onda.Onda(data, sr, nome, done.set)
            return True
        except Exception as e:  # noqa: BLE001 - alto-falante sumiu ou recusou
            log.warning("Fala direta pelo Windows não abriu (%s): tentando do outro jeito", e)
            return False

    def play(self, audio: np.ndarray, sr: int) -> None:
        self.stop()
        data = np.clip(audio * self.volume, -1.0, 1.0).astype(np.float32).reshape(-1, 1)
        pos = 0
        done = threading.Event()
        self._pausado, self._posicao = False, 0.0

        def callback(outdata, frames, _time, _status):
            nonlocal pos
            if self._pausado:
                outdata[:] = 0
                return
            chunk = data[pos:pos + frames]
            outdata[:len(chunk)] = chunk
            if len(chunk) < frames:
                outdata[len(chunk):] = 0
                raise sd.CallbackStop
            pos += frames
            self._posicao = pos / sr

        with self._lock:
            self._done = done
            if self._tocar_inteira(data[:, 0], sr, done):
                return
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
                                 callback=callback, finished_callback=done.set, latency=FOLGA_S)
        try:
            stream.start()
        except Exception:
            stream.close()
            done.clear()
            raise
        return stream

    def stop(self) -> None:
        with self._lock:
            if self._onda is not None:
                self._onda.cortar()
                self._onda = None
            if self._stream is not None:
                self._stream.abort()
                self._stream.close()
                self._stream = None
            self._done.set()

    def wait(self, timeout: float | None = None) -> bool:
        return self._done.wait(timeout)
