from __future__ import annotations

import ctypes
import ctypes.wintypes as W
import logging
import threading
import time
from collections.abc import Callable

import comtypes
import numpy as np
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

log = logging.getLogger(__name__)

VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK = "VAD\\Process_Loopback"
AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK = 1
PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE = 0
AUDCLNT_SHAREMODE_SHARED = 0
AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM = 0x80000000
AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY = 0x08000000
AUDCLNT_BUFFERFLAGS_SILENT = 0x2
VT_BLOB = 65
WAVE_FORMAT_PCM = 1

SAMPLE_RATE = 16000
CHANNELS = 1
BITS = 16

IID_IAudioClient = GUID("{1CB9AD4C-DBFA-4c32-B178-C2F568A703B2}")
IID_IAudioCaptureClient = GUID("{C8ADBD64-E71E-48a0-A4DE-185C395CD317}")


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [("wFormatTag", W.WORD), ("nChannels", W.WORD), ("nSamplesPerSec", W.DWORD),
                ("nAvgBytesPerSec", W.DWORD), ("nBlockAlign", W.WORD), ("wBitsPerSample", W.WORD),
                ("cbSize", W.WORD)]


class AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS(ctypes.Structure):
    _fields_ = [("TargetProcessId", W.DWORD), ("ProcessLoopbackMode", ctypes.c_int)]


class AUDIOCLIENT_ACTIVATION_PARAMS(ctypes.Structure):
    _fields_ = [("ActivationType", ctypes.c_int), ("ProcessLoopbackParams", AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS)]


class BLOB(ctypes.Structure):
    _fields_ = [("cbSize", W.ULONG), ("pBlobData", ctypes.c_void_p)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", W.USHORT), ("wReserved1", W.WORD), ("wReserved2", W.WORD), ("wReserved3", W.WORD),
                ("blob", BLOB)]


class IAudioCaptureClient(IUnknown):
    _iid_ = IID_IAudioCaptureClient
    _methods_ = [
        COMMETHOD([], HRESULT, "GetBuffer", (["out"], ctypes.POINTER(ctypes.POINTER(ctypes.c_byte)), "ppData"),
                  (["out"], ctypes.POINTER(ctypes.c_uint32), "pNumFramesToRead"),
                  (["out"], ctypes.POINTER(W.DWORD), "pdwFlags"),
                  (["out"], ctypes.POINTER(ctypes.c_uint64), "pu64DevicePosition"),
                  (["out"], ctypes.POINTER(ctypes.c_uint64), "pu64QPCPosition")),
        COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], ctypes.c_uint32, "NumFramesRead")),
        COMMETHOD([], HRESULT, "GetNextPacketSize", (["out"], ctypes.POINTER(ctypes.c_uint32), "pNumFramesInNextPacket")),
    ]


class IAudioClient(IUnknown):
    _iid_ = IID_IAudioClient
    _methods_ = [
        COMMETHOD([], HRESULT, "Initialize", (["in"], ctypes.c_int, "ShareMode"), (["in"], W.DWORD, "StreamFlags"),
                  (["in"], ctypes.c_longlong, "hnsBufferDuration"), (["in"], ctypes.c_longlong, "hnsPeriodicity"),
                  (["in"], ctypes.POINTER(WAVEFORMATEX), "pFormat"), (["in"], ctypes.POINTER(GUID), "AudioSessionGuid")),
        COMMETHOD([], HRESULT, "GetBufferSize", (["out"], ctypes.POINTER(ctypes.c_uint32), "pNumBufferFrames")),
        COMMETHOD([], HRESULT, "GetStreamLatency", (["out"], ctypes.POINTER(ctypes.c_longlong), "phnsLatency")),
        COMMETHOD([], HRESULT, "GetCurrentPadding", (["out"], ctypes.POINTER(ctypes.c_uint32), "pNumPaddingFrames")),
        COMMETHOD([], HRESULT, "IsFormatSupported", (["in"], ctypes.c_int, "ShareMode"),
                  (["in"], ctypes.POINTER(WAVEFORMATEX), "pFormat"), (["out"], ctypes.POINTER(ctypes.c_void_p), "ppClosest")),
        COMMETHOD([], HRESULT, "GetMixFormat", (["out"], ctypes.POINTER(ctypes.c_void_p), "ppDeviceFormat")),
        COMMETHOD([], HRESULT, "GetDevicePeriod", (["out"], ctypes.POINTER(ctypes.c_longlong), "phnsDefault"),
                  (["out"], ctypes.POINTER(ctypes.c_longlong), "phnsMinimum")),
        COMMETHOD([], HRESULT, "Start"),
        COMMETHOD([], HRESULT, "Stop"),
        COMMETHOD([], HRESULT, "Reset"),
        COMMETHOD([], HRESULT, "SetEventHandle", (["in"], W.HANDLE, "eventHandle")),
        COMMETHOD([], HRESULT, "GetService", (["in"], ctypes.POINTER(GUID), "riid"),
                  (["out"], ctypes.POINTER(ctypes.POINTER(IUnknown)), "ppv")),
    ]


class IActivateAudioInterfaceAsyncOperation(IUnknown):
    _iid_ = GUID("{72A22D78-CDE4-431D-B8CC-843A71199B6D}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetActivateResult", (["out"], ctypes.POINTER(HRESULT), "activateResult"),
                  (["out"], ctypes.POINTER(ctypes.POINTER(IUnknown)), "activatedInterface")),
    ]


class IActivateAudioInterfaceCompletionHandler(IUnknown):
    _iid_ = GUID("{41D949AB-9862-444A-80F6-C261334DA5EB}")
    _methods_ = [
        COMMETHOD([], HRESULT, "ActivateCompleted",
                  (["in"], ctypes.POINTER(IActivateAudioInterfaceAsyncOperation), "activateOperation")),
    ]


class IAgileObject(IUnknown):
    _iid_ = GUID("{94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90}")
    _methods_ = []


class _CompletionHandler(comtypes.COMObject):
    _com_interfaces_ = [IActivateAudioInterfaceCompletionHandler, IAgileObject]

    def __init__(self) -> None:
        super().__init__()
        self.done = threading.Event()
        self.hr: int | None = None
        self.client = None

    def IActivateAudioInterfaceCompletionHandler_ActivateCompleted(self, this, operation):
        try:
            hr, unk = operation.GetActivateResult()
            self.hr = hr
            if hr == 0 and unk:
                self.client = unk.QueryInterface(IAudioClient)
        except Exception as e:  # noqa: BLE001
            log.error("Ativação do process loopback falhou: %s", e)
        finally:
            self.done.set()
        return 0


_mmdevapi = ctypes.WinDLL("Mmdevapi")
_mmdevapi.ActivateAudioInterfaceAsync.argtypes = [
    W.LPCWSTR, ctypes.POINTER(GUID), ctypes.POINTER(PROPVARIANT), ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_mmdevapi.ActivateAudioInterfaceAsync.restype = HRESULT


def _activate(pid: int) -> IAudioClient:
    params = AUDIOCLIENT_ACTIVATION_PARAMS(
        AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK,
        AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS(pid, PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE))
    pv = PROPVARIANT()
    pv.vt = VT_BLOB
    pv.blob.cbSize = ctypes.sizeof(params)
    pv.blob.pBlobData = ctypes.cast(ctypes.pointer(params), ctypes.c_void_p)
    handler = _CompletionHandler()
    handler_ptr = handler.QueryInterface(IActivateAudioInterfaceCompletionHandler)
    op = ctypes.c_void_p()
    _mmdevapi.ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, ctypes.byref(IID_IAudioClient),
                                          ctypes.byref(pv), handler_ptr, ctypes.byref(op))
    if not handler.done.wait(5.0) or handler.client is None:
        raise OSError(f"não consegui ativar a captura do processo {pid} (hr={handler.hr})")
    return handler.client


class ProcessAudioCapture:

    def __init__(self, pid: int, on_audio: Callable[[np.ndarray], None], name: str = "") -> None:
        self.pid = pid
        self.name = name or str(pid)
        self.on_audio = on_audio
        self.error: str | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name=f"captura-{self.name}", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def join(self, timeout: float | None = None) -> None:
        self._thread.join(timeout)

    @property
    def alive(self) -> bool:
        return self._thread.is_alive()

    def _run(self) -> None:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        client = None
        try:
            client = _activate(self.pid)
            fmt = WAVEFORMATEX(WAVE_FORMAT_PCM, CHANNELS, SAMPLE_RATE, SAMPLE_RATE * CHANNELS * BITS // 8,
                               CHANNELS * BITS // 8, BITS, 0)
            flags = AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY
            client.Initialize(AUDCLNT_SHAREMODE_SHARED, flags, 2_000_000, 0, ctypes.byref(fmt), None)
            capture = client.GetService(ctypes.byref(IID_IAudioCaptureClient)).QueryInterface(IAudioCaptureClient)
            client.Start()
            log.info("Escutando o áudio de %s (pid %d).", self.name, self.pid)
            while not self._stop.is_set():
                time.sleep(0.02)
                while capture.GetNextPacketSize() > 0:
                    data, frames, flg, _, _ = capture.GetBuffer()
                    if frames:
                        if flg & AUDCLNT_BUFFERFLAGS_SILENT:
                            block = np.zeros(frames * CHANNELS, np.int16)
                        else:
                            block = np.ctypeslib.as_array(
                                ctypes.cast(data, ctypes.POINTER(ctypes.c_int16)), shape=(frames * CHANNELS,)).copy()
                        capture.ReleaseBuffer(frames)
                        self.on_audio(block)
                    else:
                        capture.ReleaseBuffer(0)
            client.Stop()
        except Exception as e:  # noqa: BLE001 - sem captura, o rádio segue (só não percebe as calls)
            self.error = str(e)
            log.warning("Captura de %s parou: %s", self.name, e)
        finally:
            client = None
            comtypes.CoUninitialize()
