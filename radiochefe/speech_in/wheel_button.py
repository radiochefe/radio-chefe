from __future__ import annotations

import ctypes
import ctypes.wintypes as W

JOY_RETURNBUTTONS = 0x80
JOYERR_NOERROR = 0


class JOYINFOEX(ctypes.Structure):
    _fields_ = [
        ("dwSize", W.DWORD), ("dwFlags", W.DWORD), ("dwXpos", W.DWORD), ("dwYpos", W.DWORD),
        ("dwZpos", W.DWORD), ("dwRpos", W.DWORD), ("dwUpos", W.DWORD), ("dwVpos", W.DWORD),
        ("dwButtons", W.DWORD), ("dwButtonNumber", W.DWORD), ("dwPOV", W.DWORD),
        ("dwReserved1", W.DWORD), ("dwReserved2", W.DWORD),
    ]


try:
    _winmm = ctypes.WinDLL("winmm")
    _winmm.joyGetPosEx.argtypes = [W.UINT, ctypes.POINTER(JOYINFOEX)]
    _winmm.joyGetPosEx.restype = W.UINT
    _winmm.joyGetNumDevs.restype = W.UINT
except (OSError, AttributeError):
    _winmm = None


def read_buttons(joy_id: int) -> int | None:
    if _winmm is None:
        return None
    info = JOYINFOEX()
    info.dwSize = ctypes.sizeof(JOYINFOEX)
    info.dwFlags = JOY_RETURNBUTTONS
    if _winmm.joyGetPosEx(joy_id, ctypes.byref(info)) != JOYERR_NOERROR:
        return None
    return int(info.dwButtons)


def connected_joysticks() -> list[int]:
    if _winmm is None:
        return []
    return [i for i in range(min(_winmm.joyGetNumDevs(), 16)) if read_buttons(i) is not None]


class WheelButton:

    def __init__(self, button: int, joy_id: int | None = None) -> None:
        self.button = button
        self.joy_id = joy_id
        self._was_down = False

    def _find(self) -> int | None:
        if self.joy_id is not None and read_buttons(self.joy_id) is not None:
            return self.joy_id
        ids = connected_joysticks()
        return ids[0] if ids else None

    def pressed(self) -> bool:
        joy = self._find()
        mask = read_buttons(joy) if joy is not None else None
        down = bool(mask and mask & (1 << (self.button - 1)))
        edge = down and not self._was_down
        self._was_down = down
        return edge
