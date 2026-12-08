from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from pathlib import Path

import numpy as np
import onnxruntime
from piper import PiperVoice, SynthesisConfig
from piper.config import PiperConfig
from piper.phonemize_espeak import ESPEAK_DATA_DIR

log = logging.getLogger(__name__)

PASTA_VOZES = Path("data/models/piper")
PASTA_CACHE = Path("data/tts_cache")
PASTA_ESPEAK_ASCII = Path("C:/ProgramData/radiochefe/espeak-ng-data")


VOZES_CALMAS = {"en_US-norman-medium": (0.5, 0.333)}

VOZES_ABAFADAS = {"pt_BR-jeff-medium": ((0, 0.0), (170, 3.5), (425, -2.5), (775, -1.0), (1225, -3.5), (1730, 8.0),
                                        (2325, 6.0), (3030, 1.0), (3735, -2.0), (5700, 2.5), (9400, 8.0))}


def equalizar(audio: np.ndarray, sr: int, curva: tuple[tuple[float, float], ...]) -> np.ndarray:
    if not audio.size:
        return audio
    ganho = np.interp(np.fft.rfftfreq(audio.size, 1.0 / sr), [f for f, _ in curva], [db for _, db in curva])
    x = np.fft.irfft(np.fft.rfft(audio) * 10 ** (ganho / 20), n=audio.size)
    return (x / (float(np.max(np.abs(x))) or 1.0)).astype(np.float32)


def _ascii_path(path: Path) -> Path:
    if str(path).isascii():
        return path
    import ctypes

    buf = ctypes.create_unicode_buffer(1024)
    if ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, 1024) and buf.value.isascii():
        return Path(buf.value)
    if not PASTA_ESPEAK_ASCII.exists():
        import shutil

        shutil.copytree(path, PASTA_ESPEAK_ASCII)
    return PASTA_ESPEAK_ASCII


def vozes_instaladas() -> list[str]:
    return sorted(p.stem for p in PASTA_VOZES.glob("*.onnx"))


class PiperTTS:
    def __init__(self, voice: str, speed: float = 1.0, threads: int = 1, cache: bool = True) -> None:
        if not re.fullmatch(r"[\w-]+(\.[\w-]+)*", voice or ""):
            raise FileNotFoundError(f"Nome de voz inválido: {voice!r}")
        model = PASTA_VOZES / f"{voice}.onnx"
        if not model.exists():
            raise FileNotFoundError(
                f"Voz '{voice}' não encontrada em {PASTA_VOZES}. Reinstale o Rádio Chefe (as vozes vêm no instalador)."
            )
        opts = onnxruntime.SessionOptions()
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        config = json.loads(model.with_suffix(".onnx.json").read_text(encoding="utf-8"))
        self.voice_name = voice
        self._voice = PiperVoice(
            config=PiperConfig.from_dict(config),
            session=onnxruntime.InferenceSession(str(model), sess_options=opts, providers=["CPUExecutionProvider"]),
            espeak_data_dir=_ascii_path(ESPEAK_DATA_DIR),
        )
        self.sample_rate = self._voice.config.sample_rate
        noise, noise_w = VOZES_CALMAS.get(voice, (None, None))
        self._syn = SynthesisConfig(length_scale=1.0 / max(speed, 0.5), noise_scale=noise, noise_w_scale=noise_w,
                                    normalize_audio=True)
        self._curva = VOZES_ABAFADAS.get(voice)
        sufixo = "_calma" if voice in VOZES_CALMAS else "_clara" if self._curva else ""
        self._cache_dir = PASTA_CACHE / f"{voice}_v{speed:.2f}{sufixo}" if cache else None

    def _cache_path(self, text: str) -> Path | None:
        if self._cache_dir is None:
            return None
        h = hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:20]
        return self._cache_dir / f"{h}.npy"

    def synth(self, text: str) -> np.ndarray:
        path = self._cache_path(text)
        if path is not None and path.exists():
            try:
                return np.load(path).astype(np.float32)
            except (OSError, ValueError):
                pass
        t0 = time.perf_counter()
        parts = [chunk.audio_float_array for chunk in self._voice.synthesize(text, syn_config=self._syn)]
        audio = np.concatenate(parts).astype(np.float32) if parts else np.zeros(0, np.float32)
        if self._curva:
            audio = equalizar(audio, self.sample_rate, self._curva)
        log.debug("TTS %.0f ms: %s", 1000 * (time.perf_counter() - t0), text)
        if path is not None and audio.size:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, audio.astype(np.float16))
        return audio
