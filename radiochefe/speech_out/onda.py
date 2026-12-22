from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes

import numpy as np

MAPPER = 0xFFFFFFFF
_CALLBACK_EVENT = 0x00050000
_DONE = 0x1
_TIME_SAMPLES = 0x2


class _Formato(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", wintypes.WORD), ("canais", wintypes.WORD), ("taxa", wintypes.DWORD), ("bytes_s", wintypes.DWORD),
                ("alinha", wintypes.WORD), ("bits", wintypes.WORD), ("extra", wintypes.WORD)]


class _Cabeca(ctypes.Structure):
    _fields_ = [("dados", ctypes.c_void_p), ("tamanho", wintypes.DWORD), ("gravado", wintypes.DWORD),
                ("usuario", ctypes.c_size_t), ("flags", wintypes.DWORD), ("voltas", wintypes.DWORD),
                ("proximo", ctypes.c_void_p), ("reservado", ctypes.c_size_t)]


class _Tempo(ctypes.Structure):
    _fields_ = [("tipo", wintypes.UINT), ("valor", wintypes.DWORD), ("sobra", wintypes.DWORD)]


class _Aparelho(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("mid", wintypes.WORD), ("pid", wintypes.WORD), ("versao", wintypes.UINT), ("nome", ctypes.c_wchar * 32),
                ("formatos", wintypes.DWORD), ("canais", wintypes.WORD), ("reservado", wintypes.WORD),
                ("suporte", wintypes.DWORD)]


def disponivel() -> bool:
    return sys.platform == "win32"


def _mm():
    mm = ctypes.WinDLL("winmm")
    h = ctypes.c_void_p
    mm.waveOutOpen.argtypes = [ctypes.POINTER(h), wintypes.UINT, ctypes.POINTER(_Formato), ctypes.c_size_t,
                               ctypes.c_size_t, wintypes.DWORD]
    mm.waveOutGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.POINTER(_Aparelho), wintypes.UINT]
    for nome in ("waveOutPrepareHeader", "waveOutWrite", "waveOutUnprepareHeader"):
        getattr(mm, nome).argtypes = [h, ctypes.POINTER(_Cabeca), wintypes.UINT]
    mm.waveOutGetPosition.argtypes = [h, ctypes.POINTER(_Tempo), wintypes.UINT]
    for nome in ("waveOutReset", "waveOutClose", "waveOutPause", "waveOutRestart"):
        getattr(mm, nome).argtypes = [h]
    return mm


def aparelho(nome: str | None) -> int:
    if not nome:
        return MAPPER
    mm = _mm()
    for i in range(mm.waveOutGetNumDevs()):
        cap = _Aparelho()
        if mm.waveOutGetDevCapsW(i, ctypes.byref(cap), ctypes.sizeof(cap)) == 0 and cap.nome[:31] == nome[:31]:
            return i
    raise OSError(f"alto-falante não encontrado: {nome}")


class Onda:

    def __init__(self, audio: np.ndarray, sr: int, nome: str | None, ao_acabar) -> None:
        self._mm, self.sr, self._ao_acabar = _mm(), sr, ao_acabar
        self._trava, self._fechada, self.duracao = threading.Lock(), False, len(audio) / sr
        self._pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
        k32 = ctypes.WinDLL("kernel32")
        k32.CreateEventW.restype = ctypes.c_void_p
        k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        k32.CloseHandle.argtypes = k32.SetEvent.argtypes = [ctypes.c_void_p]
        self._k32, self._evento = k32, k32.CreateEventW(None, False, False, None)
        self._h = ctypes.c_void_p()
        fmt = _Formato(1, 1, sr, sr * 2, 2, 16, 0)
        erro = self._mm.waveOutOpen(ctypes.byref(self._h), aparelho(nome), ctypes.byref(fmt), self._evento or 0, 0,
                                    _CALLBACK_EVENT)
        if erro:
            k32.CloseHandle(self._evento)
            raise OSError(f"waveOutOpen {erro}")
        self._cab = _Cabeca(dados=ctypes.cast(ctypes.c_char_p(self._pcm), ctypes.c_void_p), tamanho=len(self._pcm))
        n = ctypes.sizeof(self._cab)
        erro = (self._mm.waveOutPrepareHeader(self._h, ctypes.byref(self._cab), n)
                or self._mm.waveOutWrite(self._h, ctypes.byref(self._cab), n))
        if erro:
            self._fechar()
            raise OSError(f"waveOutWrite {erro}")
        threading.Thread(target=self._espera, name="fim-da-fala", daemon=True).start()

    def _espera(self) -> None:
        while not self._fechada and not self._cab.flags & _DONE:
            self._k32.WaitForSingleObject(self._evento, 200)
        self._fechar()
        with self._trava:
            self._k32.CloseHandle(self._evento)
            self._evento = None
        self._ao_acabar()

    def _fechar(self) -> None:
        with self._trava:
            if self._fechada:
                return
            self._fechada = True
            self._mm.waveOutReset(self._h)
            self._mm.waveOutUnprepareHeader(self._h, ctypes.byref(self._cab), ctypes.sizeof(self._cab))
            self._mm.waveOutClose(self._h)

    def cortar(self) -> None:
        self._fechar()
        with self._trava:
            if self._evento:
                self._k32.SetEvent(self._evento)

    def pausar(self, sim: bool) -> None:
        with self._trava:
            if not self._fechada:
                (self._mm.waveOutPause if sim else self._mm.waveOutRestart)(self._h)

    def posicao(self) -> float:
        with self._trava:
            if self._fechada:
                return self.duracao
            t = _Tempo(tipo=_TIME_SAMPLES)
            self._mm.waveOutGetPosition(self._h, ctypes.byref(t), ctypes.sizeof(t))
            return min(t.valor / self.sr, self.duracao)
