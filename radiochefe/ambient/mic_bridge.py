from __future__ import annotations

import logging
import threading
from collections import deque

import numpy as np

log = logging.getLogger(__name__)

SR = 48000
BLOCK = 480
TARGET_BUFFER_S = 0.05
MAX_BUFFER_S = 0.15
OUT_LATENCY_S = 0.04
RAMP_S = 0.01
CABLE_NAME = "CABLE Input"
HOSTAPIS = ("Windows WASAPI", "MME")


def _same_device(a: str, b: str) -> bool:
    a, b = a.lower().strip(), b.lower().strip()
    n = min(len(a), len(b), 31)
    return n > 5 and a[:n] == b[:n]


def find_devices(mic: int | str | None = None):
    import sounddevice as sd

    devices = sd.query_devices()
    if isinstance(mic, int):
        mic_name = devices[mic]["name"]
    elif isinstance(mic, str):
        mic_name = mic
    else:
        mic_name = devices[sd.default.device[0]]["name"]
    if "cable" in mic_name.lower():
        log.warning("O microfone padrão do Windows é o cabo virtual; use o headset como padrão.")
        return None
    apis = sd.query_hostapis()
    for api_name in HOSTAPIS:
        api = next((i for i, a in enumerate(apis) if a["name"] == api_name), None)
        if api is None:
            continue
        out = next((i for i, d in enumerate(devices) if d["hostapi"] == api and d["max_output_channels"] > 0
                    and CABLE_NAME.lower() in d["name"].lower()), None)
        inp = next((i for i, d in enumerate(devices) if d["hostapi"] == api and d["max_input_channels"] > 0
                    and "cable" not in d["name"].lower() and _same_device(d["name"], mic_name)), None)
        if out is not None and inp is not None:
            return inp, out, api_name
    return None


class BridgeCore:

    def __init__(self, inp: int, out: int, api_name: str) -> None:
        self.inp, self.out, self.api_name = inp, out, api_name
        self.muted = False
        self._gain = 1.0
        self._buf: deque[np.ndarray] = deque()
        self._buffered = 0
        self._lock = threading.Lock()
        self._streams = []
        self.error: str | None = None
        self._priming = True
        self.underruns = 0

    def push(self, block: np.ndarray) -> None:
        with self._lock:
            self._buf.append(block.copy())
            self._buffered += block.size
            while self._buffered > MAX_BUFFER_S * SR and len(self._buf) > 1:
                old = self._buf.popleft()
                self._buffered -= old.size

    def pull(self, frames: int) -> np.ndarray:
        out = np.zeros(frames, np.float32)
        with self._lock:
            if self._priming:
                if self._buffered < TARGET_BUFFER_S * SR:
                    return out
                self._priming = False
            if self._buffered < frames:
                self.underruns += 1
                self._priming = True
            n = 0
            while n < frames and self._buf:
                b = self._buf[0]
                take = min(frames - n, b.size)
                out[n:n + take] = b[:take]
                n += take
                if take == b.size:
                    self._buf.popleft()
                else:
                    self._buf[0] = b[take:]
                self._buffered -= take
        target = 0.0 if self.muted else 1.0
        if self._gain != target or target == 0.0:
            ramp = np.clip(self._gain + (np.arange(1, frames + 1) / (RAMP_S * SR)) * (1 if target > self._gain else -1),
                           0.0, 1.0)
            out *= ramp
            self._gain = float(ramp[-1])
        return out

    def start(self) -> bool:
        import sounddevice as sd

        extra = sd.WasapiSettings(auto_convert=True) if self.api_name == "Windows WASAPI" else None

        def on_in(indata, frames, _t, _status):
            self.push(indata[:, 0])

        def on_out(outdata, frames, _t, _status):
            outdata[:, 0] = self.pull(frames)

        try:
            self._streams = [
                sd.InputStream(device=self.inp, samplerate=SR, blocksize=BLOCK, channels=1, dtype="float32",
                               callback=on_in, latency="low", extra_settings=extra),
                sd.OutputStream(device=self.out, samplerate=SR, blocksize=BLOCK, channels=1, dtype="float32",
                                callback=on_out, latency=OUT_LATENCY_S, extra_settings=extra),
            ]
            for s in self._streams:
                s.start()
        except Exception as e:  # noqa: BLE001 - sem ponte o rádio segue normal
            self.error = str(e)
            log.error("Ponte da call não abriu: %s", e)
            self.stop()
            return False
        log.info("Ponte da call ligada (%s): mic %d -> CABLE %d.", self.api_name, self.inp, self.out)
        return True

    def stop(self) -> None:
        for s in self._streams:
            try:
                s.stop()
                s.close()
            except Exception:  # noqa: BLE001
                pass
        self._streams = []

    def mute(self) -> int:
        self.muted = True
        return 1

    def unmute(self) -> None:
        self.muted = False


class MicBridge:

    def __init__(self, inp: int, out: int, api_name: str) -> None:
        self.inp, self.out, self.api_name = inp, out, api_name
        self.muted = False
        self.error: str | None = None
        self._proc = None

    @classmethod
    def create(cls, mic: int | str | None = None) -> MicBridge | None:
        found = find_devices(mic)
        return cls(*found) if found else None

    def start(self) -> bool:
        import subprocess
        import sys

        try:
            self._proc = subprocess.Popen(
                [sys.executable, "-m", "radiochefe.ambient.mic_bridge", str(self.inp), str(self.out), self.api_name],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            self.error = str(e)
            self._proc = None
            return False
        first = self._proc.stdout.readline().strip()
        if first != "OK":
            self.error = first or "a ponte fechou ao abrir"
            self.stop()
            return False
        log.info("Ponte da call ligada (%s, processo %d): mic %d -> CABLE %d.", self.api_name, self._proc.pid,
                 self.inp, self.out)
        return True

    def religar(self, mic: int | str | None) -> bool:
        self.stop()
        achou = find_devices(mic)
        if not achou:
            return False
        (self.inp, self.out, self.api_name), self.muted = achou, False
        return self.start()

    def _send(self, cmd: str) -> None:
        try:
            if self._proc is not None and self._proc.poll() is None:
                self._proc.stdin.write(cmd + chr(10))
                self._proc.stdin.flush()
        except OSError:
            pass

    def stop(self) -> None:
        if self._proc is None:
            return
        self._send("q")
        try:
            self._proc.wait(3)
        except Exception:  # noqa: BLE001
            self._proc.kill()
        self._proc = None

    def mute(self) -> int:
        self.muted = True
        self._send("m")
        return 1

    def unmute(self) -> None:
        self.muted = False
        self._send("u")

    def refresh(self) -> None:
        pass


def _run_child(inp: int, out: int, api_name: str) -> int:
    import ctypes
    import sys

    try:
        k32 = ctypes.windll.kernel32
        k32.SetPriorityClass(k32.GetCurrentProcess(), 0x8000)
    except (AttributeError, OSError):
        pass
    core = BridgeCore(inp, out, api_name)
    if not core.start():
        print(f"ERRO {core.error}", flush=True)
        return 1
    print("OK", flush=True)
    for line in sys.stdin:
        cmd = line.strip()
        if cmd == "m":
            core.mute()
        elif cmd == "u":
            core.unmute()
        elif cmd == "q":
            break
    core.stop()
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(_run_child(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]))
