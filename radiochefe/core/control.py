from __future__ import annotations

import ctypes
import os
import sys
import time
from pathlib import Path

RUN = Path("data/run")
PID = RUN / "radio.pid"
STOP = RUN / "parar"
STILL_ACTIVE = 259


def process_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)
    if not h:
        return False
    try:
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        return bool(ok) and code.value == STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def write_pid(run: Path = RUN) -> None:
    run.mkdir(parents=True, exist_ok=True)
    (run / "radio.pid").write_text(str(os.getpid()), encoding="utf-8")
    (run / "parar").unlink(missing_ok=True)


def clear_pid(run: Path = RUN) -> None:
    p = run / "radio.pid"
    try:
        if p.read_text(encoding="utf-8").strip() == str(os.getpid()):
            p.unlink()
    except OSError:
        pass


def running_pid(run: Path = RUN) -> int | None:
    try:
        pid = int((run / "radio.pid").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return pid if process_alive(pid) else None


def request_stop(run: Path = RUN, motivo: str = "pedido do painel") -> None:
    run.mkdir(parents=True, exist_ok=True)
    (run / "parar").write_text(motivo or "pedido do painel", encoding="utf-8")


class StopRequest:

    def __init__(self, run: Path = RUN, every_s: float = 0.5) -> None:
        self.path = run / "parar"
        self.every_s = every_s
        self._last = -1e9
        self.motivo = ""

    def __call__(self) -> bool:
        now = time.monotonic()
        if now - self._last < self.every_s:
            return False
        self._last = now
        if self.path.exists():
            try:
                self.motivo = self.path.read_text(encoding="utf-8").strip()
            except OSError:
                self.motivo = ""
            self.motivo = self.motivo if self.motivo not in ("", "1") else "pedido do painel"
            self.path.unlink(missing_ok=True)
            return True
        return False
