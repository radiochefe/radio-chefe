from __future__ import annotations

import numpy as np

_RNG = np.random.default_rng(7)

BIPE_S, RESPIRO_MS = 0.07, 60
ANTES_DA_VOZ = BIPE_S + RESPIRO_MS / 1000


def _fade(x: np.ndarray, sr: int, ms: float = 4.0) -> np.ndarray:
    n = min(int(sr * ms / 1000), len(x) // 2)
    if n > 0:
        ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
        x[:n] *= ramp
        x[-n:] *= ramp[::-1]
    return x


def bandpass(audio: np.ndarray, sr: int, low: float = 320.0, high: float = 3300.0) -> np.ndarray:
    if audio.size == 0:
        return audio
    spec = np.fft.rfft(audio)
    freqs = np.fft.rfftfreq(audio.size, 1.0 / sr)
    gain = np.clip((freqs - low * 0.7) / (low * 0.3), 0, 1) * np.clip((high * 1.25 - freqs) / (high * 0.25), 0, 1)
    return np.fft.irfft(spec * gain, n=audio.size).astype(np.float32)


def comprimir(x: np.ndarray, sr: int, ratio: float = 3.0, limiar_db: float = -24.0, janela_ms: float = 15.0) -> np.ndarray:
    n = max(1, int(sr * janela_ms / 1000))
    env = np.sqrt(np.convolve(x.astype(np.float64) ** 2, np.ones(n) / n, mode="same")) + 1e-9
    acima = np.maximum(20 * np.log10(env) - limiar_db, 0.0)
    return (x * 10 ** (-(acima * (1 - 1 / ratio)) / 20)).astype(np.float32)


def radio_voice(audio: np.ndarray, sr: int, drive: float = 2.2, noise: float = 0.012) -> np.ndarray:
    if audio.size == 0:
        return audio
    x = bandpass(audio, sr, high=3800.0)
    pico = float(np.max(np.abs(x))) or 1.0
    x = comprimir(x / pico, sr)
    pico = float(np.max(np.abs(x))) or 1.0
    x = 1.6 * x / pico
    x = np.tanh(drive * x) / np.tanh(drive)
    x = x + noise * bandpass(_RNG.standard_normal(x.size).astype(np.float32), sr, 800, 3000)
    peak = float(np.max(np.abs(x))) or 1.0
    return (0.9 * x / peak).astype(np.float32)


def beep_open(sr: int) -> np.ndarray:
    t = np.arange(int(sr * BIPE_S)) / sr
    tone = 0.35 * np.sin(2 * np.pi * 1450 * t)
    return _fade(tone.astype(np.float32), sr)


def squelch_close(sr: int) -> np.ndarray:
    n = int(sr * 0.09)
    hiss = bandpass(_RNG.standard_normal(n).astype(np.float32), sr, 1500, 3300) * 0.18
    hiss *= np.linspace(1.0, 0.0, n, dtype=np.float32)
    t = np.arange(int(sr * 0.05)) / sr
    tone = _fade((0.25 * np.sin(2 * np.pi * 950 * t)).astype(np.float32), sr)
    return np.concatenate([_fade(hiss, sr), tone])


def aparar_silencio(audio: np.ndarray, sr: int, limiar: float = 0.02, folga_ms: float = 20.0) -> np.ndarray:
    som = np.flatnonzero(np.abs(audio) > limiar)
    if not som.size:
        return audio
    folga = int(sr * folga_ms / 1000)
    return audio[max(int(som[0]) - folga, 0):int(som[-1]) + folga + 1]


def silence(sr: int, ms: float) -> np.ndarray:
    return np.zeros(int(sr * ms / 1000), np.float32)


def wrap_transmission(voice: np.ndarray, sr: int, radio: bool = True) -> np.ndarray:
    body = radio_voice(voice, sr) if radio else voice
    return np.concatenate([beep_open(sr), silence(sr, RESPIRO_MS), body, silence(sr, 40), squelch_close(sr)])
