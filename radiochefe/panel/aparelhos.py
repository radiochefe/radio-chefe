from __future__ import annotations

import ctypes
import logging
import sys
import threading

log = logging.getLogger(__name__)

_trava = threading.Lock()
_visto: tuple | None = None


class _Entrada(ctypes.Structure):
    _fields_ = [("wMid", ctypes.c_uint16), ("wPid", ctypes.c_uint16), ("versao", ctypes.c_uint32),
                ("nome", ctypes.c_wchar * 32), ("formatos", ctypes.c_uint32), ("canais", ctypes.c_uint16),
                ("reservado", ctypes.c_uint16)]


class _Saida(ctypes.Structure):
    _fields_ = [*_Entrada._fields_, ("suporte", ctypes.c_uint32)]


def do_windows() -> tuple:
    if sys.platform != "win32":
        return ()
    w = ctypes.windll.winmm
    out = []
    for quantos, ler, tipo in ((w.waveInGetNumDevs, w.waveInGetDevCapsW, _Entrada),
                               (w.waveOutGetNumDevs, w.waveOutGetDevCapsW, _Saida)):
        nomes = []
        for i in range(quantos()):
            cap = tipo()
            if ler(ctypes.c_size_t(i), ctypes.byref(cap), ctypes.sizeof(cap)) == 0:
                nomes.append(cap.nome)
        out.append(tuple(nomes))
    return tuple(out)


def atualizar(locutor, teste, agora=do_windows) -> bool:
    global _visto
    with _trava:
        try:
            atual = agora()
        except Exception as e:  # noqa: BLE001 - sem saber, fica a lista que já tem
            log.info("Não consegui ver os aparelhos de som: %s", e)
            return False
        if _visto is None or atual == _visto:
            _visto = atual
            return False
        if not (locutor.com_audio_fechado(lambda: teste.com_audio_fechado(_reabrir))):
            return False
        _visto = atual
        log.info("Aparelhos de som mudaram: lista atualizada")
        return True


def _reabrir() -> None:
    import sounddevice as sd

    sd._terminate()
    sd._initialize()
