from __future__ import annotations

import json
import struct
import time
import zlib
from datetime import datetime
from pathlib import Path

MAGIC = b"RCREC\n"
FORMAT_VERSION = 1
FRAMES_PER_BLOCK = 150
_BLOCK_HDR = struct.Struct("<II")
_TIME = struct.Struct("<d")


def xor_bytes(a: bytes, b: bytes) -> bytes:
    n = len(a)
    return (int.from_bytes(a, "little") ^ int.from_bytes(b, "little")).to_bytes(n, "little")


class Recorder:

    def __init__(self, path: str | Path, game: str, frame_size: int, extra: dict | None = None,
                 frames_per_block: int = FRAMES_PER_BLOCK, clock=time.perf_counter) -> None:
        self.path = Path(path)
        self.game = game
        self.frame_size = frame_size
        self.frames_per_block = frames_per_block
        self._clock = clock
        self._t0: float | None = None
        self._block: list[tuple[float, bytes]] = []
        self.frames_written = 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(self.path, "wb")
        header = {
            "formato": FORMAT_VERSION,
            "jogo": game,
            "tamanho_quadro": frame_size,
            "criado_em": datetime.now().isoformat(timespec="seconds"),
            **(extra or {}),
        }
        data = json.dumps(header, ensure_ascii=False).encode("utf-8")
        self._f.write(MAGIC + struct.pack("<I", len(data)) + data)
        self._f.flush()

    def write(self, frame: bytes, t: float | None = None) -> None:
        if len(frame) != self.frame_size:
            raise ValueError(f"quadro com {len(frame)} bytes, esperado {self.frame_size}")
        now = self._clock() if t is None else t
        if self._t0 is None:
            self._t0 = now
        self._block.append((now - self._t0, frame))
        self.frames_written += 1
        if len(self._block) >= self.frames_per_block:
            self._flush_block()

    def _flush_block(self) -> None:
        if not self._block:
            return
        prev = bytes(self.frame_size)
        parts = []
        for t, frame in self._block:
            parts.append(_TIME.pack(t))
            parts.append(xor_bytes(frame, prev))
            prev = frame
        compressed = zlib.compress(b"".join(parts), 1)
        self._f.write(_BLOCK_HDR.pack(len(self._block), len(compressed)) + compressed)
        self._f.flush()
        self._block = []

    @property
    def size_bytes(self) -> int:
        return self._f.tell()

    def close(self) -> None:
        if self._f.closed:
            return
        self._flush_block()
        self._f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
