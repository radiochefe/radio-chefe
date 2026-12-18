from __future__ import annotations

import logging
import threading
import time
from collections import deque

import numpy as np

from radiochefe.ambient.process_loopback import ProcessAudioCapture
from radiochefe.ambient.vad import make_vad
from radiochefe.ambient.voice_apps import BROWSERS, DEFAULT_APPS, usando_o_microfone, voice_app_roots

NAVEGADORES = frozenset(b.lower() for b in BROWSERS)

log = logging.getLogger(__name__)

HANGOVER_S = 0.7
RESCAN_S = 5.0


class VoiceActivity:
    def __init__(self, apps: tuple[str, ...] | list[str] = DEFAULT_APPS, clock=time.monotonic) -> None:
        self.apps = tuple(apps)
        self.clock = clock
        self._lock = threading.Lock()
        self.friend_last = -1e9
        self.user_last = -1e9
        self._mic_vad = make_vad()
        self._eco: deque[float] = deque(maxlen=self.ECO_JANELA)
        self._radio_ate = -1e9
        self.radio_speaking = None
        self.wait_friends = True
        self._captures: dict[int, ProcessAudioCapture] = {}
        self._achados: set[str] = set()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def friends_talking(self) -> bool:
        return self.clock() - self.friend_last < HANGOVER_S

    def user_talking(self) -> bool:
        return self.clock() - self.user_last < HANGOVER_S

    def talking(self) -> bool:
        if not self.wait_friends:
            return self.user_talking()
        return self.friends_talking() or self.user_talking()

    def quiet_for(self) -> float:
        last = max(self.friend_last, self.user_last) if self.wait_friends else self.user_last
        return self.clock() - last

    def listening_to(self) -> list[str]:
        return [f"{c.name} ({pid})" for pid, c in self._captures.items() if c.alive]

    MIC_LOUD_DBFS = -32.0
    ECO_MARGEM_DB = 8.0
    ECO_MINIMO = 10
    ECO_JANELA = 300
    ECO_RABO_S = 0.6

    def _eco_limiar(self) -> float | None:
        if len(self._eco) < self.ECO_MINIMO:
            return None
        return max(self.MIC_LOUD_DBFS, float(np.percentile(self._eco, 90)) + self.ECO_MARGEM_DB)

    def feed_mic(self, block: np.ndarray | bytes) -> None:
        if isinstance(block, bytes):
            block = np.frombuffer(block, np.int16)
        speech = self._mic_vad.is_speech(block)
        agora = self.clock()
        falando = self.radio_speaking is not None and self.radio_speaking()
        if falando:
            self._radio_ate = agora
        if falando or agora - self._radio_ate < self.ECO_RABO_S:
            x = block.astype(np.float32) / 32768.0
            db = 20 * np.log10(float(np.sqrt(np.mean(x * x))) + 1e-9)
            limiar = self._eco_limiar()
            if speech:
                speech = limiar is not None and db >= limiar
            if falando and not speech:
                self._eco.append(db)
        if speech:
            with self._lock:
                self.user_last = agora

    def piloto_falou(self, ha_s: float) -> bool:
        return self.clock() - self.user_last < ha_s

    def _friend_callback(self, vad):
        def on_audio(block: np.ndarray) -> None:
            if vad.is_speech(block):
                with self._lock:
                    self.friend_last = self.clock()
        return on_audio

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="calls", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        for c in self._captures.values():
            c.stop()

    def apps_agora(self) -> tuple[str, ...]:
        if self.apps != DEFAULT_APPS:
            return self.apps
        agora = set(usando_o_microfone())
        self._achados.update(agora - NAVEGADORES)
        return (*(a for a in self.apps if a.lower() not in NAVEGADORES or a.lower() in agora), *self._achados)

    def rescan(self) -> None:
        roots = {p.pid: p for p in voice_app_roots(self.apps_agora())}
        for pid in [pid for pid, c in self._captures.items() if pid not in roots or not c.alive]:
            self._captures.pop(pid).stop()
        for pid, proc in roots.items():
            if pid not in self._captures:
                cap = ProcessAudioCapture(pid, self._friend_callback(make_vad()), proc.name)
                cap.start()
                self._captures[pid] = cap
                log.info("Escutando chamadas em %s (pid %d).", proc.name, pid)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.rescan()
            except Exception:  # noqa: BLE001 - erro aqui nunca derruba o rádio
                log.exception("Falha procurando apps de voz")
            self._stop.wait(RESCAN_S)
