from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes

GAMES = {
    "ams2": {"processos": ("AMS2AVX.exe", "AMS2.exe"), "steam_id": 1066890, "nome": "AMS2"},
}

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def process_names() -> set[str]:
    if sys.platform != "win32":
        return set()
    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return set()
    out: set[str] = set()
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            out.add(entry.szExeFile.lower())
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return out


def game_running(game: str = "ams2", names: set[str] | None = None) -> bool:
    names = process_names() if names is None else names
    return any(p.lower() in names for p in GAMES[game]["processos"])


def launch_game(game: str = "ams2") -> bool:
    sid = GAMES[game]["steam_id"]
    try:
        os.startfile(f"steam://rungameid/{sid}")       # noqa: S606 - é o atalho do próprio Steam
        return True
    except OSError:
        return False


class GameWatcher:

    def __init__(self, game: str = "ams2", every_s: float = 5.0, names_fn=process_names, clock=time.monotonic):
        self.game, self.every_s, self.names_fn, self.clock = game, every_s, names_fn, clock
        self._last = -1e9
        self._running = True

    def closed(self) -> bool:
        now = self.clock()
        if now - self._last >= self.every_s:
            self._last = now
            names = self.names_fn()
            self._running = game_running(self.game, names) if names else True
        return not self._running
