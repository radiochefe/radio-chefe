from __future__ import annotations

import re
import struct
from datetime import datetime
from pathlib import Path

from radiochefe import __version__
from radiochefe.idioma import L
from radiochefe.telemetry.model import SessionPhase, TelemetryFrame
from radiochefe.telemetry.recorder import Recorder

PASTA = Path("data/recordings")
FECHAR_APOS_S = 30.0


def nome_arquivo(track_id: str, sessao: str, pasta: Path = PASTA) -> Path:
    pista = re.sub(r"[^\w-]+", "_", track_id.split(":")[-1] or "pista").strip("_")
    return pasta / f"{datetime.now():%Y-%m-%d_%H%M}_{pista}_{sessao}.rcrec"


class SessionRecorder:
    def __init__(self, game: str, frame_size: int, seq_offset: int | None, extra: dict | None = None,
                 hz: int = 15, pasta: Path = PASTA, on_event=None) -> None:
        self.game, self.frame_size, self.seq_offset = game, frame_size, seq_offset
        self.extra, self.hz, self.pasta = dict(extra or {}), hz, pasta
        self.on_event = on_event or (lambda _txt: None)
        self.rec: Recorder | None = None
        self.key = None
        self.last_seq = None
        self.last_session_t = 0.0

    def feed(self, raw: bytes | None, frame: TelemetryFrame | None, now: float) -> None:
        in_session = frame is not None and frame.session.phase is not SessionPhase.MENU
        if in_session:
            self.last_session_t = now
            key = (frame.session.track_id, frame.session.kind)
            if key != self.key:
                self.close()
                p = frame.player
                self.rec = Recorder(
                    nome_arquivo(frame.session.track_id, frame.session.kind.value, self.pasta),
                    game=self.game, frame_size=self.frame_size,
                    extra={**self.extra, "hz": self.hz,
                           "pista": frame.session.track_name or frame.session.track_id,
                           "carro": p.car_name if p else "", "sessao": frame.session.kind.value,
                           "radiochefe": __version__})
                self.key, self.last_seq = key, None
                self.on_event(L(f"gravando em {self.rec.path}", f"recording to {self.rec.path}"))
            seq = struct.unpack_from("<I", raw, self.seq_offset)[0] if self.seq_offset is not None else None
            if seq is None or seq != self.last_seq:
                self.rec.write(raw, now)
                self.last_seq = seq
        elif self.rec is not None and now - self.last_session_t > FECHAR_APOS_S:
            self.close()

    def close(self) -> None:
        if self.rec is not None:
            self.rec.close()
            self.on_event(L(f"gravação salva: {self.rec.path} ({self.rec.frames_written} quadros)",
                            f"recording saved: {self.rec.path} ({self.rec.frames_written} frames)"))
            self.rec, self.key = None, None
