from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import numpy as np

from radiochefe.speech_in.microfone import abrir
from radiochefe.speech_in.recognizer import SAMPLE_RATE

log = logging.getLogger(__name__)

DURACAO_S = 20.0
SEM_LEITURA_S = 3.0
PISO_DB, TETO_DB = -60.0, -12.0
BAIXO_DB = -42.0
VOZ_BLOCOS = 4
BLOCO = 1600
BLOCO_MIC_S = 0.02
FILA_MAX = SAMPLE_RATE // 4
APITO_DB, APITO_S = -9.0, 1.0
TALO, TALO_PARTE, TALO_BLOCOS = 32000, 0.004, 4
COLCHAO = SAMPLE_RATE // 25
COLCHAO_MAX = SAMPLE_RATE // 6
ECO_MIN_S, ECO_MAX_S = 0.06, 0.6
ECO_FORCA, ECO_VEZES = 8.0, 4
PAUSA_BLOCOS = 7
FRASE_MAX = 8 * SAMPLE_RATE
ANTES_DA_VOZ = 3
SOBRA_DO_SOM = SAMPLE_RATE * 6 // 10
MONITOR = ("nvidia", "amd high def", "hdmi", "displayport", "display audio", "monitor", "intel(r) display", "vídeo da intel")
PADRAO = "padrão do Windows"


def no_monitor(sd, saida: str | None) -> bool:
    nome = saida
    if not nome:
        try:
            nome = sd.query_devices(kind="output")["name"]
        except Exception as e:  # noqa: BLE001 - sem saber qual é, começa ao vivo: a microfonia é percebida do mesmo jeito
            log.info("Teste do microfone: não sei qual é o alto-falante padrão (%s)", e)
            return False
    return any(m in str(nome).lower() for m in MONITOR)


def volume_db(x: np.ndarray) -> float:
    return 20 * float(np.log10(np.sqrt(np.mean((x.astype(np.float64) / 32768.0) ** 2)) + 1e-9)) if x.size else -180.0


def barra(db: float) -> float:
    return round(min(max((db - PISO_DB) / (TETO_DB - PISO_DB), 0.0), 1.0), 3)


def atraso_do_eco(x: np.ndarray) -> int | None:
    y = x.astype(np.float64) * np.hanning(x.size)
    f = np.abs(np.fft.rfft(y, 1 << (2 * y.size - 1).bit_length())) ** 2
    c = np.fft.irfft(np.log(f + f.mean() * 1e-4 + 1e-9))
    de, ate = int(ECO_MIN_S * SAMPLE_RATE), int(ECO_MAX_S * SAMPLE_RATE)
    k = de + int(np.argmax(c[de:ate]))
    return k if c[k] > ECO_FORCA * float(np.std(c[de:ate])) else None


class Retorno:

    def __init__(self, sd, saida: str | None) -> None:
        from radiochefe.speech_out.saida import indice

        self._fila = np.zeros(0, np.int16)
        self._colchao, self._enchendo, self._acaba = COLCHAO, True, False
        self._trava = threading.Lock()
        self._stream = sd.OutputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", device=indice(sd, saida),
                                       latency="low", callback=self._tocar)
        try:
            self._stream.start()
        except Exception:
            self._stream.close()
            raise

    def por(self, x: np.ndarray) -> None:
        with self._trava:
            self._fila = np.concatenate([self._fila, x])[-FILA_MAX:]

    def tocar(self, x: np.ndarray) -> None:
        with self._trava:
            self._fila, self._enchendo, self._acaba = x.copy(), True, True

    def _tocar(self, out, quadros, _t, _s) -> None:
        with self._trava:
            if self._enchendo and self._fila.size < max(self._colchao, quadros) and not self._acaba:
                out[:] = 0
                return
            volta, self._enchendo = self._enchendo, False
            x, self._fila = self._fila[:quadros].copy(), self._fila[quadros:]
            if x.size < quadros:
                self._enchendo, self._colchao = True, min(self._colchao * 2, COLCHAO_MAX)
        n = min(64, x.size)
        if volta and n:
            x[:n] = (x[:n] * np.linspace(0, 1, n)).astype(np.int16)
        if x.size < quadros and n:
            x[-n:] = (x[-n:] * np.linspace(1, 0, n)).astype(np.int16)
        out[:] = 0
        out[:x.size, 0] = x

    def fechar(self) -> None:
        try:
            self._stream.abort()
            self._stream.close()
        except Exception as e:  # noqa: BLE001 - fone arrancado no meio do teste
            log.info("Teste do microfone: fechar o retorno falhou (%s)", e)


class TesteMicrofone:
    def __init__(self, abrir_mic: Callable = abrir, vad: Callable | None = None, relogio=time.monotonic,
                 retorno: Callable = Retorno) -> None:
        self._abrir, self._fazer_vad, self._relogio, self._fazer_retorno = abrir_mic, vad, relogio, retorno
        self._retorno = None
        self._trava = threading.RLock()
        self._vad = None
        self._stream = None
        self._pedido = 0
        self._zerar()

    def _zerar(self) -> None:
        self._resto = np.zeros(0, np.int16)
        self._chegou_som = False
        self._alto = 0
        self._apitou = False
        self._talo = 0
        self._trecho = np.zeros(0, np.int16)
        self._ecos: list[int] = []
        self._depois = False
        self._frase: list[np.ndarray] = []
        self._falou = self._calado = 0
        self._mudo = 0
        self._fase = "parado"
        self._db, self._voz_db, self._vozes = -180.0, -180.0, 0
        self._usou: str | None = None
        self._erro = False
        self._inicio = self._lido = 0.0

    def comecar(self, microfone: str | None, saida: str | None = None) -> dict:
        import sounddevice as sd

        self.parar()
        with self._trava:
            self._zerar()
            self._pedido += 1
            pedido, self._fase = self._pedido, "abrindo"
        try:
            vad = self._novo_vad()
            stream, rotulo = self._abrir(sd, microfone or None, lambda b: self._bloco(pedido, b), BLOCO_MIC_S, "low")
        except Exception as e:  # noqa: BLE001 - nenhum microfone abriu: a tela explica
            log.warning("Teste do microfone: nenhum abriu (%s)", e)
            with self._trava:
                if pedido == self._pedido:
                    self._fase, self._erro = "pronto", True
            return self.estado()
        retorno, monitor = None, no_monitor(sd, saida)
        try:
            retorno = self._fazer_retorno(sd, saida or None)
        except Exception as e:  # noqa: BLE001 - sem alto-falante: o teste do microfone continua valendo
            log.warning("Teste do microfone: sem retorno da voz (%s)", e)
        with self._trava:
            if pedido != self._pedido:
                velho = stream
            else:
                velho, self._stream, self._vad, self._retorno, retorno = None, stream, vad, retorno, None
                self._inicio = self._lido = self._relogio()
                self._fase, self._depois = "ouvindo", monitor
                self._usou = rotulo if rotulo != (microfone or PADRAO) else None
        if retorno is not None:
            retorno.fechar()
        if velho is not None:
            self._fechar(velho)
        else:
            threading.Thread(target=self._vigiar, args=(pedido,), name="teste-microfone", daemon=True).start()
        return self.estado()

    def estado(self) -> dict:
        with self._trava:
            self._lido = self._relogio()
            r = {"fase": self._fase, "nivel": barra(self._db) if self._fase == "ouvindo" else 0.0,
                 "ouviu": self._vozes >= VOZ_BLOCOS, "usou": self._usou, "apitou": self._apitou,
                 "depois": self._depois, "tocando": self._mudo > 0,
                 "resta": max(0.0, round(DURACAO_S - (self._lido - self._inicio), 1)) if self._fase == "ouvindo" else 0.0}
            if self._fase == "pronto":
                r["resultado"] = self._resultado()
            return r

    def parar(self) -> dict:
        with self._trava:
            stream, self._stream = self._stream, None
            retorno, self._retorno = self._retorno, None
            self._pedido += 1
            if self._fase in ("abrindo", "ouvindo"):
                self._fase = "pronto" if self._fase == "ouvindo" else "parado"
        if stream is not None:
            self._fechar(stream)
        if retorno is not None:
            retorno.fechar()
        return self.estado()

    def soltar(self) -> dict:
        self.parar()
        with self._trava:
            self._zerar()
        return {"ok": True}

    def com_audio_fechado(self, fazer: Callable[[], None]) -> bool:
        with self._trava:
            if self._fase in ("abrindo", "ouvindo"):
                return False
            fazer()
            return True

    def _novo_vad(self):
        if self._fazer_vad is not None:
            return self._fazer_vad()
        from radiochefe.ambient.vad import make_vad

        return make_vad()

    def _bloco(self, pedido: int, dados: bytes) -> None:
        x = np.frombuffer(dados, np.int16)
        with self._trava:
            if pedido != self._pedido or self._vad is None:
                return
            if self._mudo > 0:
                self._mudo -= x.size
                self._db, self._resto = -180.0, np.zeros(0, np.int16)
                return
            if self._retorno is not None and not self._depois:
                self._retorno.por(x)
            self._chegou_som = self._chegou_som or bool(x.any())
            self._resto = np.concatenate([self._resto, x])
            while self._resto.size >= BLOCO:
                b, self._resto = self._resto[:BLOCO], self._resto[BLOCO:]
                self._db = volume_db(b)
                self._talo += float(np.mean(np.abs(b.astype(np.int32)) >= TALO)) > TALO_PARTE
                self._alto = self._alto + 1 if self._db > APITO_DB else 0
                voz = self._vad.is_speech(b)
                if voz:
                    self._vozes += 1
                    self._voz_db = max(self._voz_db, self._db)
                if self._depois and self._retorno is not None and self._guardar(b, voz):
                    return
            if (self._retorno is not None and not self._depois
                    and (self._alto * BLOCO >= APITO_S * SAMPLE_RATE or self._tem_eco(x))):
                self._depois = self._apitou = True
                self._retorno.tocar(np.zeros(0, np.int16))
                self._mudo = SOBRA_DO_SOM

    def _guardar(self, b: np.ndarray, voz: bool) -> bool:
        self._frase.append(b)
        self._falou += voz
        self._calado = 0 if voz else self._calado + 1
        if not self._falou:
            self._frase = self._frase[-ANTES_DA_VOZ:]
            return False
        tam = len(self._frase) * BLOCO
        if self._calado < PAUSA_BLOCOS and tam < FRASE_MAX:
            return False
        valeu, frase = self._falou >= VOZ_BLOCOS, np.concatenate(self._frase)
        self._frase, self._falou, self._calado = [], 0, 0
        if not valeu or self._retorno is None:
            return False
        frase = frase[:frase.size - (PAUSA_BLOCOS - 2) * BLOCO] if tam < FRASE_MAX else frase
        self._retorno.tocar(frase)
        self._mudo, self._resto = frase.size + SOBRA_DO_SOM, np.zeros(0, np.int16)
        return True

    def _tem_eco(self, x: np.ndarray) -> bool:
        self._trecho = np.concatenate([self._trecho, x])
        if self._trecho.size < SAMPLE_RATE * 3 // 2:
            return False
        trecho, self._trecho = self._trecho, self._trecho[SAMPLE_RATE // 2:]
        if volume_db(trecho) > PISO_DB + 10 and (k := atraso_do_eco(trecho)) is not None:
            self._ecos.append(k)
        return sum(abs(k - e) <= SAMPLE_RATE // 500 for e in self._ecos for k in self._ecos[-1:]) >= ECO_VEZES

    def _vigiar(self, pedido: int) -> None:
        while True:
            time.sleep(0.1)
            with self._trava:
                if pedido != self._pedido:
                    return
                agora = self._relogio()
                acabou = agora - self._inicio >= DURACAO_S or agora - self._lido >= SEM_LEITURA_S
            if acabou:
                self.parar()
                return

    def _resultado(self) -> str:
        if self._erro:
            return "sem_microfone"
        if not self._chegou_som:
            return "silencio"
        if self._vozes < VOZ_BLOCOS:
            return "sem_voz"
        if self._talo >= TALO_BLOCOS:
            return "estourado"
        return "baixo" if self._voz_db < BAIXO_DB else "ok"

    @staticmethod
    def _fechar(stream) -> None:
        try:
            stream.stop()
            stream.close()
        except Exception as e:  # noqa: BLE001 - aparelho arrancado no meio do teste
            log.info("Teste do microfone: fechar falhou (%s)", e)
