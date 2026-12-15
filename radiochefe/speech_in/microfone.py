from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from radiochefe.speech_in.recognizer import SAMPLE_RATE, to_pcm16

log = logging.getLogger(__name__)

FALSOS = ("mapeador", "mapper", "cable", "vb-audio", "stereo mix", "mixagem est", "what u hear")
ORDEM_API = ("MME", "Windows DirectSound", "Windows WASAPI")


@dataclass
class Opcao:
    device: int | str | None
    taxa: int
    canais: int
    rotulo: str


def falso(nome: str) -> bool:
    n = nome.lower()
    return any(f in n for f in FALSOS)


def candidatos(dispositivos: list[dict], apis: list[dict], preferido: int | str | None) -> list[Opcao]:
    out: list[Opcao] = []
    if preferido not in (None, ""):
        n = next((i for i, d in enumerate(dispositivos) if d.get("name") == preferido
                  and d.get("max_input_channels", 0) > 0 and apis[d["hostapi"]]["name"] == "MME"), preferido)
        out.append(Opcao(n, SAMPLE_RATE, 1, str(preferido)))
    out.append(Opcao(None, SAMPLE_RATE, 1, "padrão do Windows"))
    entradas = [(i, d) for i, d in enumerate(dispositivos)
                if d.get("max_input_channels", 0) > 0 and not falso(d.get("name", ""))]
    for api in ORDEM_API:
        for i, d in entradas:
            if apis[d["hostapi"]]["name"] != api:
                continue
            if api == "MME":
                out.append(Opcao(i, SAMPLE_RATE, 1, d["name"]))
            else:
                taxa = int(d.get("default_samplerate") or 48000)
                canais = max(1, min(2, int(d["max_input_channels"])))
                out.append(Opcao(i, taxa, canais, f"{d['name']} ({api})"))
    return out


def conversor(opcao: Opcao) -> Callable[[np.ndarray], bytes]:
    def converter(bloco: np.ndarray) -> bytes:
        mono = bloco.mean(axis=1) if bloco.ndim == 2 else bloco
        return to_pcm16(mono.astype(np.float64), opcao.taxa)
    return converter


def abrir(sd, preferido: int | str | None, entrega: Callable[[bytes], None], bloco_s: float = 0.1,
          latencia: str | None = None):
    try:
        lista = candidatos(list(sd.query_devices()), list(sd.query_hostapis()), preferido)
    except Exception as e:  # noqa: BLE001 - nem listar deu: tenta só o padrão
        log.warning("Não consegui listar os microfones: %s", e)
        lista = [Opcao(None, SAMPLE_RATE, 1, "padrão do Windows")]
    erros: list[str] = []
    for op in lista:
        blocksize = int(op.taxa * bloco_s)
        try:
            if op.taxa == SAMPLE_RATE and op.canais == 1:
                def cb(indata, frames, t, status):
                    entrega(bytes(indata))
                stream = sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=blocksize, channels=1, dtype="int16",
                                           device=op.device, latency=latencia, callback=cb)
            else:
                conv = conversor(op)

                def cb(indata, frames, t, status, conv=conv):
                    entrega(conv(indata))
                stream = sd.InputStream(samplerate=op.taxa, blocksize=blocksize, channels=op.canais,
                                        dtype="float32", device=op.device, latency=latencia, callback=cb)
            stream.start()
        except Exception as e:  # noqa: BLE001 - aparelho recusou: tenta o próximo
            erros.append(f"{op.rotulo}: {e}")
            log.info("Microfone %s não abriu: %s", op.rotulo, e)
            continue
        if erros:
            log.warning("Microfone aberto pelo plano B (%s) depois de %d falha(s): %s", op.rotulo, len(erros),
                        " | ".join(erros))
        return stream, op.rotulo
    raise RuntimeError("; ".join(erros) or "nenhum microfone no Windows")


class Silencio:

    def __init__(self, segundos: float = 20.0) -> None:
        self.blocos_para_avisar = int(segundos * 10)
        self.zerados = 0
        self.avisou = False
        self.ouviu_algo = False

    def ver(self, bloco: bytes) -> bool:
        if self.avisou or self.ouviu_algo:
            return False
        if any(bloco):
            self.ouviu_algo = True
            return False
        self.zerados += 1
        if self.zerados >= self.blocos_para_avisar:
            self.avisou = True
            return True
        return False
