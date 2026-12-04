from __future__ import annotations

from pathlib import Path

import numpy as np

SR = 16000
SILERO_MODEL = Path("data/models/silero_vad.onnx")


class EnergyVAD:
    FRAME = 480

    def __init__(self, margin_db: float = 12.0, min_dbfs: float = -48.0, band_ratio: float = 0.45) -> None:
        self.margin_db = margin_db
        self.min_dbfs = min_dbfs
        self.band_ratio = band_ratio
        self.noise_db = -60.0
        self._buf = np.zeros(0, np.float32)
        self._streak = 0

    def _frame_is_speech(self, x: np.ndarray) -> bool:
        rms = float(np.sqrt(np.mean(x * x))) + 1e-9
        db = 20 * np.log10(rms)
        self.noise_db = db if db < self.noise_db else self.noise_db + 0.02 * (db - self.noise_db)
        if db < self.min_dbfs or db < self.noise_db + self.margin_db:
            return False
        spec = np.abs(np.fft.rfft(x * np.hanning(x.size))) ** 2
        freqs = np.fft.rfftfreq(x.size, 1 / SR)
        voice = spec[(freqs >= 300) & (freqs <= 3400)].sum()
        return voice / (spec.sum() + 1e-12) >= self.band_ratio

    def is_speech(self, block: np.ndarray) -> bool:
        self._buf = np.concatenate([self._buf, block.astype(np.float32) / 32768.0])
        speech = False
        while self._buf.size >= self.FRAME:
            f, self._buf = self._buf[:self.FRAME], self._buf[self.FRAME:]
            self._streak = self._streak + 1 if self._frame_is_speech(f) else 0
            speech = speech or self._streak >= 2
        return speech


class SileroVAD:
    FRAME = 512

    def __init__(self, path: Path = SILERO_MODEL, threshold: float = 0.5) -> None:
        import onnxruntime

        opts = onnxruntime.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        self._sess = onnxruntime.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
        self.threshold = threshold
        self._state = np.zeros((2, 1, 128), np.float32)
        self._context = np.zeros(64, np.float32)
        self._buf = np.zeros(0, np.float32)
        self._sr = np.array(SR, dtype=np.int64)

    def is_speech(self, block: np.ndarray) -> bool:
        self._buf = np.concatenate([self._buf, block.astype(np.float32) / 32768.0])
        speech = False
        while self._buf.size >= self.FRAME:
            f, self._buf = self._buf[:self.FRAME], self._buf[self.FRAME:]
            x = np.concatenate([self._context, f])[None, :]
            out, self._state = self._sess.run(None, {"input": x, "state": self._state, "sr": self._sr})
            self._context = f[-64:]
            speech = speech or float(out[0][0]) >= self.threshold
        return speech


def make_vad(prefer_silero: bool = True):
    if prefer_silero and SILERO_MODEL.exists():
        try:
            return SileroVAD()
        except Exception:  # noqa: BLE001 - modelo com problema: usa o de energia
            pass
    return EnergyVAD()
