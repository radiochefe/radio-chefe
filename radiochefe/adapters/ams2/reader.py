from __future__ import annotations

import ctypes as C
import ctypes.wintypes as W
import logging
import struct
import time

from radiochefe.adapters.ams2.enums import SHARED_MEMORY_NAME, SHARED_MEMORY_VERSION
from radiochefe.adapters.ams2.shared_memory import (
    SEQUENCE_OFFSET,
    SHARED_MEMORY_SIZE,
    SharedMemory,
)

log = logging.getLogger(__name__)

FILE_MAP_READ = 0x0004


class _MemoryBasicInformation(C.Structure):
    _fields_ = [
        ("BaseAddress", C.c_void_p),
        ("AllocationBase", C.c_void_p),
        ("AllocationProtect", W.DWORD),
        ("PartitionId", W.WORD),
        ("RegionSize", C.c_size_t),
        ("State", W.DWORD),
        ("Protect", W.DWORD),
        ("Type", W.DWORD),
    ]


_k32 = C.WinDLL("kernel32", use_last_error=True)
_k32.OpenFileMappingW.argtypes = [W.DWORD, W.BOOL, W.LPCWSTR]
_k32.OpenFileMappingW.restype = W.HANDLE
_k32.MapViewOfFile.argtypes = [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, C.c_size_t]
_k32.MapViewOfFile.restype = C.c_void_p
_k32.UnmapViewOfFile.argtypes = [C.c_void_p]
_k32.UnmapViewOfFile.restype = W.BOOL
_k32.CloseHandle.argtypes = [W.HANDLE]
_k32.CloseHandle.restype = W.BOOL
_k32.VirtualQuery.argtypes = [C.c_void_p, C.POINTER(_MemoryBasicInformation), C.c_size_t]
_k32.VirtualQuery.restype = C.c_size_t


def _short_pause() -> None:
    time.sleep(0.0005)


def read_consistent(read_seq, read_bytes, max_tries: int = 40, pause=_short_pause) -> tuple[bytes | None, int]:
    for attempt in range(max_tries):
        before = read_seq()
        if before % 2 == 0:
            data = read_bytes()
            if read_seq() == before:
                return data, attempt
        pause()
    return None, max_tries


class AMS2SharedMemoryReader:

    game = "ams2"

    def __init__(self) -> None:
        self._handle = None
        self._view = None
        self.retries = 0
        self.lost_frames = 0
        self._warned_version = False

    @property
    def is_open(self) -> bool:
        return self._view is not None

    def open(self) -> bool:
        if self.is_open:
            return True
        handle = _k32.OpenFileMappingW(FILE_MAP_READ, False, SHARED_MEMORY_NAME)
        if not handle:
            return False
        view = _k32.MapViewOfFile(handle, FILE_MAP_READ, 0, 0, 0)
        if not view:
            _k32.CloseHandle(handle)
            return False
        info = _MemoryBasicInformation()
        _k32.VirtualQuery(view, C.byref(info), C.sizeof(info))
        if info.RegionSize < SHARED_MEMORY_SIZE:
            log.error(
                "Memória do AMS2 menor que o esperado (%d < %d bytes). Versão do jogo incompatível?",
                info.RegionSize, SHARED_MEMORY_SIZE,
            )
            _k32.UnmapViewOfFile(view)
            _k32.CloseHandle(handle)
            return False
        self._handle, self._view = handle, view
        log.info("Memória compartilhada do AMS2 aberta (%d bytes).", SHARED_MEMORY_SIZE)
        return True

    def close(self) -> None:
        if self._view:
            _k32.UnmapViewOfFile(self._view)
        if self._handle:
            _k32.CloseHandle(self._handle)
        self._view = self._handle = None

    def _copy(self) -> bytes:
        return C.string_at(self._view, SHARED_MEMORY_SIZE)

    def _seq(self) -> int:
        return struct.unpack("<I", C.string_at(self._view + SEQUENCE_OFFSET, 4))[0]

    def read_raw(self) -> bytes | None:
        if not self.is_open and not self.open():
            return None
        data, extra = read_consistent(self._seq, self._copy)
        self.retries += extra
        if data is None:
            self.lost_frames += 1
        return data

    def read(self) -> SharedMemory | None:
        raw = self.read_raw()
        if raw is None:
            return None
        sm = SharedMemory.from_buffer_copy(raw)
        if sm.mVersion != SHARED_MEMORY_VERSION and not self._warned_version and sm.mVersion != 0:
            log.warning(
                "AMS2 informa memória compartilhada versão %d; o Rádio Chefe conhece a %d. "
                "Alguns dados podem vir errados.", sm.mVersion, SHARED_MEMORY_VERSION,
            )
            self._warned_version = True
        return sm

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()
