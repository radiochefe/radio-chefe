from __future__ import annotations

import logging
import threading
from collections.abc import Callable

import numpy as np

from radiochefe.ambient.process_loopback import ProcessAudioCapture
from radiochefe.ambient.voice_apps import voice_app_roots

log = logging.getLogger(__name__)

SR = 16000
N = 512
PARTES = 14
PROCURA_S = 5.0
PASSO = 0.35
GANHO_MINIMO_DB = 1.5
PISO = 0.25
MEDE = 62
PPM_MAX = 400e-6
DESISTE = 250
ESPERA = SR * 3 // 20
SOBRA = SR // 10
SOBRA_MAX = SR // 5


class TiraJogo:

    def __init__(self) -> None:
        k = N + 1
        self._w = np.zeros((PARTES, k), np.complex64)
        self._a = np.zeros((PARTES, k), np.complex64)
        self._x = np.zeros((PARTES, k), np.complex64)
        self._ref = np.zeros(N, np.float32)
        self._forca = np.full(k, 1e-3, np.float32)
        self._e_mic = self._e_w = self._e_a = 1e-6
        self._sobra = np.ones(k, np.float32)
        self._antes = np.zeros(N, np.float32)
        self._cauda = np.zeros(N, np.float32)
        self._eco_antes = np.zeros(N, np.float32)
        self._mic_antes = np.zeros(N, np.float32)
        self._janela = np.sqrt(np.hanning(2 * N + 1)[:-1]).astype(np.float32)
        self.ganho_db = 0.0
        self.anda = 1.0
        self._foto: np.ndarray | None = None
        self._ruim = 0
        self._passos = 0
        lag = np.arange(-6, 6.01, 0.05)
        self._lags, self._giro = lag, np.exp(2j * np.pi * lag[:, None] * np.arange(k)[None] / (2 * N)).astype(np.complex64)

    def pulou(self) -> None:
        self._foto, self._passos = None, 0

    def _relogio(self) -> None:
        self._passos += 1
        if self._passos % MEDE:
            return
        agora = self._a
        if self._foto is not None and float((np.abs(self._foto) ** 2).sum()) > 1e-9:
            c = (agora * np.conj(self._foto) * np.sqrt(self._forca)).sum(axis=0)
            casa = (self._giro @ c).real
            i = int(casa.argmax())
            junto = casa[i] / (np.abs(c).sum() + 1e-12)
            if junto > 0.5 and 0 < i < len(casa) - 1:
                self.anda -= 0.6 * float(self._lags[i]) / (MEDE * N)
                self.anda = min(max(self.anda, 1 - PPM_MAX), 1 + PPM_MAX)
        self._foto = agora.copy()

    def passo(self, mic: np.ndarray, ref: np.ndarray) -> np.ndarray:
        junto = np.concatenate([self._ref, ref])
        self._ref = ref
        self._x = np.roll(self._x, 1, axis=0)
        self._x[0] = np.fft.rfft(junto)
        eco = np.fft.irfft((self._w * self._x).sum(axis=0))[N:]
        eco_a = np.fft.irfft((self._a * self._x).sum(axis=0))[N:]
        erro, erro_a = mic - eco, mic - eco_a
        p_mic, p_w, p_a = (float(np.mean(v * v)) for v in (mic, erro, erro_a))
        for nome, p in (("_e_mic", p_mic), ("_e_w", p_w), ("_e_a", p_a)):
            setattr(self, nome, 0.92 * getattr(self, nome) + 0.08 * p)
        self._forca = 0.9 * self._forca + 0.1 * (np.abs(self._x) ** 2).sum(axis=0).astype(np.float32)
        if float(np.mean(ref * ref)) > 1e-8:
            e = np.fft.rfft(np.concatenate([np.zeros(N, np.float32), erro_a]))
            passo = PASSO * min(1.0, 4.0 * self._e_w / (p_a + 1e-9))
            g = np.fft.irfft(np.conj(self._x) * (passo * e / (self._forca + 1e-3)), axis=1)
            g[:, N:] = 0.0
            self._a += np.fft.rfft(g, axis=1).astype(np.complex64)
        if self._e_a < 0.95 * self._e_w:
            self._w[:] = self._a
            self._e_w = self._e_a
        elif self._e_a > 2.0 * self._e_w:
            self._a[:] = self._w
            self._e_a = self._e_w
        self._ruim = self._ruim + 1 if self._e_w > 0.85 * self._e_mic and float(np.mean(ref * ref)) > 1e-6 else 0
        if self._e_w > 1.5 * self._e_mic or self._ruim >= DESISTE:
            self._w[:] = self._a[:] = 0.0
            self._e_w = self._e_a = self._e_mic
            self._ruim, self.anda = 0, 1.0
            self.pulou()
        self.ganho_db = 10 * float(np.log10((self._e_mic + 1e-10) / (self._e_w + 1e-10)))
        self._relogio()
        limpo = self._abaixa(erro.astype(np.float32), eco.astype(np.float32))
        cru, self._mic_antes = self._mic_antes, mic
        return limpo if self.ganho_db >= GANHO_MINIMO_DB else cru

    def _abaixa(self, erro: np.ndarray, eco: np.ndarray) -> np.ndarray:
        quadro = np.concatenate([self._antes, erro])
        self._antes = erro
        f = np.fft.rfft(quadro * self._janela)
        jogo, self._eco_antes = np.concatenate([self._eco_antes, eco]), eco
        r = np.abs(np.fft.rfft(jogo * self._janela)) ** 2 * 10 ** (-self.ganho_db / 10 + 0.3)
        g = np.clip(1.0 - r / (np.abs(f) ** 2 + 1e-9), PISO, 1.0).astype(np.float32)
        self._sobra = np.maximum(g, 0.5 * self._sobra + 0.5 * g)
        y = np.fft.irfft(f * self._sobra) * self._janela
        pronto = self._cauda + y[:N]
        self._cauda = y[N:].astype(np.float32)
        return pronto.astype(np.float32)


def _entre(x: np.ndarray, onde: np.ndarray) -> np.ndarray:
    i = onde.astype(np.int64)
    f = (onde - i).astype(np.float32)
    a, b, c, d = x[i - 1], x[i], x[i + 1], x[i + 2]
    return b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)))


class Limpador:

    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._fila = np.zeros(0, np.float32)
        self._recomeca()

    def _recomeca(self) -> None:
        self.tira: TiraJogo | None = None
        self._mic = self._ref = np.zeros(0, np.float32)
        self._parado, self._blocos, self._menor = 0, 0, SR
        self._deve = self._deve_blocos = 0
        self._onde = 1.0

    def jogo(self, bloco: np.ndarray) -> None:
        with self._trava:
            self._fila = np.concatenate([self._fila, bloco.astype(np.float32) / 32768.0])[-2 * SR:]

    def limpar(self, bloco: bytes) -> bytes:
        x = np.frombuffer(bloco, np.int16).astype(np.float32) / 32768.0
        ref = self._do_jogo(len(x))
        if ref is None:
            return bloco
        assert self.tira is not None
        self._mic, self._ref = np.concatenate([self._mic, x]), np.concatenate([self._ref, ref])
        out = []
        while len(self._ref) >= N:
            out.append(self.tira.passo(self._mic[:N], self._ref[:N]))
            self._mic, self._ref = self._mic[N:], self._ref[N:]
        y = np.concatenate(out) if out else np.zeros(0, np.float32)
        return (np.clip(y, -1.0, 1.0) * 32767).astype(np.int16).tobytes()

    def _do_jogo(self, n: int) -> np.ndarray | None:
        with self._trava:
            tem = len(self._fila)
            if self.tira is None:
                if tem < n // 2:
                    return None
                self.tira, self._mic = TiraJogo(), np.zeros(ESPERA, np.float32)
                tem = n + SOBRA
                self._fila = np.concatenate([np.zeros(tem, np.float32), self._fila])[-tem:]
            elif self._parado > 10:
                self._recomeca()
                self._fila = self._fila[:0]
                return None
            onde = self._onde + np.arange(n) * self.tira.anda
            falta = max(int(onde[-1]) + 3 - tem, 0)
            self._parado = self._parado + 1 if falta >= n - 3 else 0
            if falta:
                self._fila = np.concatenate([self._fila, np.zeros(falta, np.float32)])
                self._deve, self._deve_blocos = self._deve + falta, 0
            ref = _entre(self._fila, onde)
            fim = self._onde + n * self.tira.anda
            usou = int(fim) - 1
            self._fila, self._onde = self._fila[usou:], fim - usou
            if self._deve:
                self._deve_blocos += 1
                if len(self._fila) >= self._deve + SOBRA // 4:
                    self._fila = np.concatenate([self._fila[:3], self._fila[3 + self._deve:]])
                    self._deve = 0
                elif self._deve_blocos > 10:
                    self._deve = 0
            self._menor, self._blocos = min(self._menor, len(self._fila)), self._blocos + 1
            if self._blocos >= 20:
                if self._menor > SOBRA_MAX:
                    self._fila = self._fila[self._menor - SOBRA:]
                    self.tira.pulou()
                self._blocos, self._menor = 0, SR
            return ref


class SomDoJogo:

    def __init__(self, processos: tuple[str, ...], entregar: Callable[[np.ndarray], None]) -> None:
        self.processos, self.entregar = processos, entregar
        self._captura: ProcessAudioCapture | None = None
        self._falhas = 0
        self._parar = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, name="som-do-jogo", daemon=True).start()

    def stop(self) -> None:
        self._parar.set()

    def procurar(self) -> None:
        jogo = next(iter(voice_app_roots(self.processos)), None)
        c = self._captura
        if c is not None and (jogo is None or c.pid != jogo.pid or not c.alive):
            self._falhas = self._falhas + 1 if c.error else 0
            c.stop()
            self._captura = c = None
        if jogo is not None and c is None and self._falhas < 3:
            self._captura = ProcessAudioCapture(jogo.pid, self.entregar, jogo.name)
            self._captura.start()

    def _run(self) -> None:
        while not self._parar.is_set():
            try:
                self.procurar()
            except Exception:  # noqa: BLE001 - sem o som do jogo, a escuta só fica como era
                log.exception("Falha procurando o som do jogo")
            self._parar.wait(PROCURA_S)
        if self._captura is not None:
            self._captura.stop()
