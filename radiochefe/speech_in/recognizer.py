from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np

from radiochefe import idioma

log = logging.getLogger(__name__)

MODELO = Path("data/models/vosk-model-small-pt-0.3")
SAMPLE_RATE = 16000
GUARDA_S = 8


def to_pcm16(audio: np.ndarray, sr: int) -> bytes:
    if sr != SAMPLE_RATE and audio.size:
        n = int(audio.size * SAMPLE_RATE / sr)
        audio = np.interp(np.linspace(0, audio.size - 1, n), np.arange(audio.size), audio)
    return (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()


class Recognizer:
    def __init__(self, grammar: list[str], model_path: Path | None = None) -> None:
        import vosk

        model_path = model_path or idioma.modelo_vosk()

        vosk.SetLogLevel(-1)
        if not model_path.exists():
            raise FileNotFoundError(f"Modelo Vosk não encontrado em {model_path}. "
                                    "Reinstale o Rádio Chefe (o modelo de voz vem no instalador).")
        self._vosk = vosk
        self._model = vosk.Model(str(model_path))
        self.set_grammar(grammar)

    def knows_word(self, word: str) -> bool:
        return self._model.vosk_model_find_word(word) >= 0

    def set_grammar(self, grammar: list[str]) -> None:
        self._rec = self._vosk.KaldiRecognizer(self._model, SAMPLE_RATE, json.dumps(grammar, ensure_ascii=False))
        self._trecho = bytearray()
        self._ultimo = b""

    def parcial(self) -> str:
        return json.loads(self._rec.PartialResult()).get("partial", "").strip()

    def no_meio_da_frase(self) -> bool:
        return bool(self.parcial())

    def ouvir_de_novo(self, grammar: list[str]) -> str | None:
        if not self._ultimo:
            return None
        rec = self._vosk.KaldiRecognizer(self._model, SAMPLE_RATE, json.dumps(grammar, ensure_ascii=False))
        partes = [json.loads(rec.Result()).get("text", "")] if rec.AcceptWaveform(self._ultimo) else []
        partes.append(json.loads(rec.FinalResult()).get("text", ""))
        return " ".join(p for p in partes if p).strip() or None

    def feed(self, pcm16: bytes) -> str | None:
        self._trecho += pcm16
        if len(self._trecho) > GUARDA_S * SAMPLE_RATE * 2:
            del self._trecho[:len(self._trecho) - GUARDA_S * SAMPLE_RATE * 2]
        if self._rec.AcceptWaveform(pcm16):
            self._ultimo, self._trecho = bytes(self._trecho), bytearray()
            text = json.loads(self._rec.Result()).get("text", "").strip()
            return text or None
        return None

    def flush(self) -> str | None:
        self._ultimo, self._trecho = bytes(self._trecho), bytearray()
        text = json.loads(self._rec.FinalResult()).get("text", "").strip()
        return text or None
