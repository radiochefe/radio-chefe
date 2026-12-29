from __future__ import annotations

import logging
import threading

import numpy as np
import sounddevice as sd

from radiochefe.speech_out import onda

log = logging.getLogger(__name__)
FOLGA_S = 0.25


VOLUME_MAX = 1.5
TETO = 0.98
BLOCO_S, VIZINHOS = 0.0015, 4


def com_volume(audio: np.ndarray, volume: float, sr: int) -> np.ndarray:
    x = np.asarray(audio, np.float32) * volume
    if volume <= 1.0 or not len(x) or np.abs(x).max() <= TETO:
        return np.clip(x, -1.0, 1.0).astype(np.float32)
    n = max(1, int(sr * BLOCO_S))
    picos = np.abs(np.pad(x, (0, -len(x) % n))).reshape(-1, n).max(axis=1)
    ganho = np.minimum(1.0, TETO / np.maximum(picos, 1e-6))
    k = VIZINHOS
    perto = np.lib.stride_tricks.sliding_window_view(np.pad(ganho, k + 1, mode="edge"), 2 * k + 3).min(axis=1)
    peso = np.hanning(2 * k + 3)[1:-1]
    suave = np.convolve(np.pad(perto, k, mode="edge"), peso / peso.sum(), mode="valid")
    curva = np.interp(np.arange(len(x)), (np.arange(len(suave)) + 0.5) * n, suave)
    return np.clip(x * curva, -1.0, 1.0).astype(np.float32)


class AudioPlayer:
    def __init__(self, volume: float = 0.8, device: int | str | None = None) -> None:
        self.volume = volume
        self.device = device
        self.nome: str | None = None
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
            try:
                self._onda = onda.Onda(data, sr, self.nome, done.set)
            except OSError as e:
                if not self.nome:
                    raise
                log.warning("Alto-falante escolhido não abriu (%s): esta fala sai pelo padrão do Windows", e)
                self._onda = onda.Onda(data, sr, None, done.set)
            return True
        except Exception as e:  # noqa: BLE001 - alto-falante sumiu ou recusou
            log.warning("Fala direta pelo Windows não abriu (%s): tentando do outro jeito", e)
            return False

    def play(self, audio: np.ndarray, sr: int) -> None:
        self.stop()
        data = com_volume(audio, self.volume, sr).reshape(-1, 1)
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

    def reabrir(self, sd=sd) -> bool:
        with self._lock:
            if self._stream is not None and not self._done.is_set():
                return False
            if self._stream is not None:
                self._stream.close()
                self._stream = None
            sd._terminate()
            sd._initialize()
            return True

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
