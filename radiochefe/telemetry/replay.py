from __future__ import annotations

import json
import struct
import time
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from radiochefe.telemetry.recorder import _BLOCK_HDR, _TIME, MAGIC, xor_bytes


class RecordingError(Exception):
    pass


@dataclass(slots=True)
class RecordingInfo:
    header: dict
    frames: int
    duration_s: float
    truncated: bool


def read_header(f) -> dict:
    if f.read(len(MAGIC)) != MAGIC:
        raise RecordingError("não é um arquivo .rcrec do Rádio Chefe")
    (n,) = struct.unpack("<I", f.read(4))
    header = json.loads(f.read(n).decode("utf-8"))
    if header.get("formato") != 1:
        raise RecordingError(f"formato de gravação desconhecido: {header.get('formato')}")
    return header


def _iter_blocks(f, frame_size: int, state: dict) -> Iterator[tuple[float, bytes]]:
    rec_size = _TIME.size + frame_size
    while True:
        hdr = f.read(_BLOCK_HDR.size)
        if not hdr:
            return
        if len(hdr) < _BLOCK_HDR.size:
            state["truncated"] = True
            return
        n_frames, comp_len = _BLOCK_HDR.unpack(hdr)
        comp = f.read(comp_len)
        if len(comp) < comp_len:
            state["truncated"] = True
            return
        try:
            data = zlib.decompress(comp)
        except zlib.error:
            state["truncated"] = True
            return
        prev = bytes(frame_size)
        for i in range(n_frames):
            off = i * rec_size
            (t,) = _TIME.unpack_from(data, off)
            frame = xor_bytes(data[off + _TIME.size: off + rec_size], prev)
            prev = frame
            yield t, frame


def iter_frames(path: str | Path) -> Iterator[tuple[float, bytes]]:
    with open(path, "rb") as f:
        header = read_header(f)
        yield from _iter_blocks(f, header["tamanho_quadro"], {})


def recording_info(path: str | Path) -> RecordingInfo:
    state: dict = {}
    frames, last_t = 0, 0.0
    with open(path, "rb") as f:
        header = read_header(f)
        for t, _ in _iter_blocks(f, header["tamanho_quadro"], state):
            frames += 1
            last_t = t
    return RecordingInfo(header, frames, last_t, state.get("truncated", False))


class ReplaySource:

    def __init__(self, path: str | Path, speed: float = 1.0, clock=time.perf_counter) -> None:
        self.path = Path(path)
        self.speed = speed
        self._clock = clock
        self._f = None
        self._frames: Iterator[tuple[float, bytes]] | None = None
        self._pending: tuple[float, bytes] | None = None
        self._start_wall = 0.0
        self._offset = 0.0
        self.header: dict = {}
        self.finished = False
        self.position_s = 0.0

    @property
    def game(self) -> str:
        return self.header.get("jogo", "")

    def open(self) -> bool:
        if self._f is not None:
            return True
        if not self.path.exists():
            return False
        self._f = open(self.path, "rb")
        self.header = read_header(self._f)
        self._frames = _iter_blocks(self._f, self.header["tamanho_quadro"], {})
        self._start_wall = self._clock()
        return True

    def seek(self, t_s: float) -> None:
        self.close()
        self.open()
        for t, frame in self._frames:
            if t >= t_s:
                self._pending = (t, frame)
                break
        self._offset = t_s
        self._start_wall = self._clock()

    def _now_in_recording(self) -> float:
        return self._offset + (self._clock() - self._start_wall) * self.speed

    def read_raw(self) -> bytes | None:
        if self._f is None and not self.open():
            return None
        target = self._now_in_recording()
        latest = None
        while True:
            if self._pending is None:
                nxt = next(self._frames, None)
                if nxt is None:
                    self.finished = True
                    break
                self._pending = nxt
            t, frame = self._pending
            if t > target:
                break
            latest = frame
            self.position_s = t
            self._pending = None
        return latest

    def close(self) -> None:
        if self._f is not None:
            self._f.close()
        self._f = None
        self._frames = None
        self._pending = None
        self.finished = False
