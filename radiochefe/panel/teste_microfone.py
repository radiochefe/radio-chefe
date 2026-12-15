from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import numpy as np

from radiochefe.speech_in.microfone import abrir
from radiochefe.speech_in.recognizer import SAMPLE_RATE

log = logging.getLogger(__name__)

DURACAO_S = 8.0
SEM_LEITURA_S = 3.0
PISO_DB, TETO_DB = -60.0, -12.0
BAIXO_DB = -42.0
VOZ_BLOCOS = 4
PADRAO = "padrão do Windows"


def volume_db(x: np.ndarray) -> float:
    return 20 * float(np.log10(np.sqrt(np.mean((x.astype(np.float64) / 32768.0) ** 2)) + 1e-9)) if x.size else -180.0


def barra(db: float) -> float:
    return round(min(max((db - PISO_DB) / (TETO_DB - PISO_DB), 0.0), 1.0), 3)


class TesteMicrofone:
    def __init__(self, abrir_mic: Callable = abrir, vad: Callable | None = None, relogio=time.monotonic) -> None:
        self._abrir, self._fazer_vad, self._relogio = abrir_mic, vad, relogio
        self._trava = threading.RLock()
        self._vad = None
        self._stream = None
        self._pedido = 0
        self._zerar()

    def _zerar(self) -> None:
        self._blocos: list[np.ndarray] = []
        self._fase = "parado"
        self._db, self._voz_db, self._vozes = -180.0, -180.0, 0
        self._usou: str | None = None
        self._erro = False
        self._inicio = self._lido = 0.0

    def comecar(self, microfone: str | None) -> dict:
        import sounddevice as sd

        self.parar()
        self.calar()
        with self._trava:
            self._zerar()
            self._pedido += 1
            pedido, self._fase = self._pedido, "abrindo"
        try:
            vad = self._novo_vad()
            stream, rotulo = self._abrir(sd, microfone or None, lambda b: self._bloco(pedido, b))
        except Exception as e:  # noqa: BLE001 - nenhum microfone abriu: a tela explica
            log.warning("Teste do microfone: nenhum abriu (%s)", e)
            with self._trava:
                if pedido == self._pedido:
                    self._fase, self._erro = "pronto", True
            return self.estado()
        with self._trava:
            if pedido != self._pedido:
                velho = stream
            else:
                velho, self._stream, self._vad = None, stream, vad
                self._inicio = self._lido = self._relogio()
                self._fase = "ouvindo"
                self._usou = rotulo if rotulo != (microfone or PADRAO) else None
        if velho is not None:
            self._fechar(velho)
        else:
            threading.Thread(target=self._vigiar, args=(pedido,), name="teste-microfone", daemon=True).start()
        return self.estado()

    def estado(self) -> dict:
        with self._trava:
            self._lido = self._relogio()
            r = {"fase": self._fase, "nivel": barra(self._db) if self._fase == "ouvindo" else 0.0,
                 "ouviu": self._vozes >= VOZ_BLOCOS, "usou": self._usou,
                 "resta": max(0.0, round(DURACAO_S - (self._lido - self._inicio), 1)) if self._fase == "ouvindo" else 0.0}
            if self._fase == "pronto":
                r["resultado"] = self._resultado()
                r["tem_audio"] = r["resultado"] in ("ok", "baixo", "sem_voz")
            return r

    def parar(self) -> dict:
        with self._trava:
            stream, self._stream = self._stream, None
            self._pedido += 1
            if self._fase in ("abrindo", "ouvindo"):
                self._fase = "pronto" if self._fase == "ouvindo" else "parado"
        if stream is not None:
            self._fechar(stream)
        return self.estado()

    def ouvir(self, saida: str | None = None) -> dict:
        import sounddevice as sd

        from radiochefe.speech_out.saida import indice

        with self._trava:
            if self._fase != "pronto" or not self._blocos:
                return {"ok": False}
            som = np.concatenate(self._blocos)
            try:
                sd.play(som, SAMPLE_RATE, device=indice(sd, saida))
            except Exception as e:  # noqa: BLE001 - sem saída de áudio: o teste do microfone continua valendo
                log.warning("Teste do microfone: não tocou (%s)", e)
                return {"ok": False}
        return {"ok": True, "segundos": round(som.size / SAMPLE_RATE, 1)}

    def calar(self) -> None:
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:  # noqa: BLE001 - nada tocando
            pass

    def soltar(self) -> dict:
        self.parar()
        self.calar()
        with self._trava:
            self._zerar()
        return {"ok": True}

    def com_audio_fechado(self, fazer: Callable[[], None]) -> bool:
        import sounddevice as sd

        with self._trava:
            if self._fase in ("abrindo", "ouvindo") or self._tocando(sd):
                return False
            self.calar()
            fazer()
            return True

    @staticmethod
    def _tocando(sd) -> bool:
        try:
            return bool(sd.get_stream().active)
        except Exception:  # noqa: BLE001 - nada tocou ainda, ou já fechou
            return False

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
            self._blocos.append(x)
            self._db = volume_db(x)
            if self._vad.is_speech(x):
                self._vozes += 1
                self._voz_db = max(self._voz_db, self._db)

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
        if not any(b.any() for b in self._blocos):
            return "silencio"
        if self._vozes < VOZ_BLOCOS:
            return "sem_voz"
        return "baixo" if self._voz_db < BAIXO_DB else "ok"

    @staticmethod
    def _fechar(stream) -> None:
        try:
            stream.stop()
            stream.close()
        except Exception as e:  # noqa: BLE001 - aparelho arrancado no meio do teste
            log.info("Teste do microfone: fechar falhou (%s)", e)
