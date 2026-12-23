from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
from pathlib import Path

import numpy as np
import onnxruntime
from piper import PiperVoice, SynthesisConfig
from piper.config import PiperConfig
from piper.phonemize_espeak import ESPEAK_DATA_DIR, EspeakPhonemizer

from radiochefe.speech_out.pronunciation import _PROTEGIDOS

log = logging.getLogger(__name__)

PASTA_VOZES = Path("data/models/piper")
PASTA_CACHE = Path("data/tts_cache")
PASTA_ESPEAK_ASCII = Path("C:/ProgramData/radiochefe/espeak-ng-data")


VARIACAO = {"en_US-kristin-medium": (0.5, 0.333)}

RITMO = {"en_US-ryan-medium": 0.85, "pt_BR-miro-medium": 0.95}

CHIADO = {"pt_BR-miro-medium": (
    (0, 27.2), (43, 12.9), (86, 11.7), (129, 5.2), (172, -9.2), (215, -5.9), (301, -9.0), (388, -15.1),
    (495, -11.2), (646, -14.7), (818, -15.0), (1012, -13.9), (1206, -19.9), (1507, -18.4),
    (1809, -21.7), (2153, -21.4), (2498, -24.1), (3015, -19.7), (3510, -17.8), (4005, -30.2),
    (5017, -24.4), (6007, -21.9), (7019, -30.0), (8010, -22.2), (8505, -22.8), (9001, -24.4),
    (9496, -21.9), (10013, -19.6), (10508, -28.1), (11025, -26.0))}

SONS_PT = {"sêifiti car": (r"sˈeifˌitʃi k[ˈˌ]?aɾ", "sˈeɪfti kˈɑːɹ"), "setápi": (r"s[ˈˌ]?et[ˈˌ]?api", "sˈɛtɐp"),
           "istópi en gôu": (r"[ˈˌ]?ist[ˈˌ]?ɔpiʲ? [ˈˌ]?\S+ ɡ[ˈˌ]?o[uʊ]", "stˈɑːp ænd ɡˈoʊ")}

_INGLES = None


def fonemas_em_ingles(texto: str) -> list[list[str]]:
    global _INGLES
    if _INGLES is None:
        _INGLES = EspeakPhonemizer(_ascii_path(ESPEAK_DATA_DIR))
    return _INGLES.phonemize("en-us", texto)

JANELA, PASSO = 1024, 256
FORCA, PISO = 1.2, 0.3
GRAVE_HZ = 85


def tirar_chiado(audio: np.ndarray, sr: int, chiado: tuple[tuple[float, float], ...]) -> np.ndarray:
    if not audio.size:
        return audio
    janela = np.sqrt(np.hanning(JANELA + 1)[:-1])
    hz = np.fft.rfftfreq(JANELA, 1.0 / sr)
    ruido = FORCA * 10 ** (np.interp(hz, [f for f, _ in chiado], [db for _, db in chiado]) / 10)
    x = np.pad(audio.astype(np.float64), (JANELA, JANELA + PASSO))
    inicios = range(0, x.size - JANELA + 1, PASSO)
    espectro = np.fft.rfft(np.stack([x[i:i + JANELA] for i in inicios]) * janela, axis=1)
    ganhos = np.empty(espectro.shape)
    antes = np.zeros(hz.size)
    for i, potencia in enumerate(np.abs(espectro) ** 2):
        medido = potencia / ruido
        voz = 0.96 * antes + 0.04 * np.maximum(medido - 1, 0)
        ganhos[i] = np.maximum(voz / (1 + voz), PISO)
        antes = ganhos[i] ** 2 * medido
    ganhos = np.maximum(ganhos, np.vstack([ganhos[1:], ganhos[-1:]]))
    ganhos *= np.clip((hz - GRAVE_HZ / 2) / (GRAVE_HZ / 2), 0, 1)
    saida, soma = np.zeros(x.size), np.zeros(x.size)
    for i, quadro in zip(inicios, np.fft.irfft(espectro * ganhos, n=JANELA) * janela, strict=True):
        saida[i:i + JANELA] += quadro
        soma[i:i + JANELA] += janela ** 2
    y = (saida / np.maximum(soma, 1e-3))[JANELA:JANELA + audio.size]
    return (y / (float(np.max(np.abs(y))) or 1.0)).astype(np.float32)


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


def sons_da_voz(voz: str) -> dict[str, tuple[str, str]]:
    return SONS_PT if voz.startswith("pt_BR-") else {}


class _Voz(PiperVoice):

    sons: dict[str, tuple[str, str]] = {}
    ingles: bool = False

    def _com_ingles(self, text: str) -> list[list[str]]:
        frases: list[list[str]] = [[]]
        for i, parte in enumerate(_PROTEGIDOS.split(text)):
            if not parte:
                continue
            if parte[0].isspace() and frases[-1] and frases[-1][-1] != " ":
                frases[-1].append(" ")
            if not i % 2 and (sinal := re.match(r"\s*([,:;.!?]+)", parte)):
                frases[-1].extend(sinal.group(1))
                if sinal.group(1)[-1] in ".!?":
                    frases.append([])
                else:
                    frases[-1].append(" ")
                parte = parte[sinal.end():]
            if not parte.strip():
                continue
            lidas = fonemas_em_ingles(parte.strip()) if i % 2 else super().phonemize(parte)
            if lidas:
                frases[-1].extend(lidas[0])
                frases.extend(f[:] for f in lidas[1:])
            if parte.rstrip()[-1] in ".!?":
                frases.append([])
            elif parte[-1].isspace():
                frases[-1].append(" ")
        return [f for f in frases if f]

    def phonemize(self, text: str) -> list[list[str]]:
        frases = self._com_ingles(text) if self.ingles and _PROTEGIDOS.search(text) else super().phonemize(text)
        trocas = [t for palavra, t in self.sons.items() if palavra in text.lower()]
        for i, frase in enumerate(frases if trocas else []):
            s = "".join(frase)
            for velho, novo in trocas:
                s = re.sub(velho, novo, s)
            frases[i] = list(s)
        return frases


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
        self._voice = _Voz(
            config=PiperConfig.from_dict(config),
            session=onnxruntime.InferenceSession(str(model), sess_options=opts, providers=["CPUExecutionProvider"]),
            espeak_data_dir=_ascii_path(ESPEAK_DATA_DIR),
        )
        self._voice.sons = sons_da_voz(voice)
        self._voice.ingles = voice.startswith("pt_BR-")
        self.sample_rate = self._voice.config.sample_rate
        noise, noise_w = VARIACAO.get(voice, (None, None))
        self._syn = SynthesisConfig(length_scale=1.0 / max(speed * RITMO.get(voice, 1.0), 0.5), noise_scale=noise,
                                    noise_w_scale=noise_w, normalize_audio=True)
        self._chiado = CHIADO.get(voice)
        self._cache_dir = PASTA_CACHE / f"{voice}_v{speed:.2f}" if cache else None

    def _cache_path(self, text: str) -> Path | None:
        if self._cache_dir is None:
            return None
        for palavra, (_, novo) in self._voice.sons.items():
            if palavra in text.lower():
                text += novo
        if self._voice.ingles and _PROTEGIDOS.search(text):
            text += "|en-us1"
        h = hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:20]
        return self._cache_dir / f"{h}.npy"

    def synth(self, text: str) -> np.ndarray:
        path = self._cache_path(text)
        if path is not None and path.exists():
            try:
                return np.load(path).astype(np.float32)
            except (OSError, ValueError, EOFError):
                pass
        t0 = time.perf_counter()
        parts = [chunk.audio_float_array for chunk in self._voice.synthesize(text, syn_config=self._syn)]
        audio = np.concatenate(parts).astype(np.float32) if parts else np.zeros(0, np.float32)
        if self._chiado:
            audio = tirar_chiado(audio, self.sample_rate, self._chiado)
        log.debug("TTS %.0f ms: %s", 1000 * (time.perf_counter() - t0), text)
        if path is not None and audio.size:
            path.parent.mkdir(parents=True, exist_ok=True)
            prov = path.with_name(f"{path.stem}.{os.getpid()}.{threading.get_ident()}.tmp")
            try:
                with open(prov, "wb") as arq:
                    np.save(arq, audio.astype(np.float16))
                prov.replace(path)
            except OSError:
                prov.unlink(missing_ok=True)
        return audio
