from __future__ import annotations

from dataclasses import dataclass

from radiochefe.idioma import L
from radiochefe.speech_out.assuntos import calado
from radiochefe.speech_out.message import Message, Priority

MIN_GAP_S = 2.0
MAX_WAIT_ALTA_S = 6.0
IMPORTANTES = ("dano.", "pit.", "bandeiras.", "combustivel.box", "sessao.fim")
SILENCIO_PARA_COMECAR_S = 1.5
SEM_ESPERAR_PAUSA = ("resposta.", "pit.", "guia.")
QUIET_FOR_BAIXA_S = 25.0
RETRY_QUIET_S = 2.0
NAO_CORTA_PELO_DANO = ("resposta.", "perigo.", "retorno.", "bandeiras.", "multiclasse.", "pit.", "azul.")
DEPOIS_DA_EMERGENCIA_S = 6.0
NAO_ESPERA_EMERGENCIA = ("resposta.", "pit.", "bandeiras.")
START_QUIET_S = 40.0


@dataclass(slots=True)
class SpeakContext:
    now: float
    level: int = 3
    on_straight: bool = True
    in_battle: bool = False
    someone_talking: bool = False
    seconds_since_start: float | None = None
    post_race: bool = False
    por_cima: bool = True
    quiet_for: float = 1e9


class Scheduler:
    def __init__(self, fora: tuple[str, ...] = ()) -> None:
        self.fora = fora
        self.queue: list[Message] = []
        self.last_spoken_at: float = -1e9
        self.emergencia_t: float = -1e9
        self.dropped: list[tuple[Message, str]] = []
        self.n_dropped = 0

    def submit(self, msg: Message) -> None:
        if msg.retries and any(m.key == msg.key and m.retries < msg.retries and m.is_valid(msg.created) for m in self.queue):
            return
        self.queue = [m for m in self.queue if m.key != msg.key]
        self.queue.append(msg)

    def clear(self) -> None:
        self.queue.clear()

    def _drop(self, msg: Message, why: str) -> None:
        self.queue.remove(msg)
        self.dropped.append((msg, why))
        del self.dropped[:-50]
        self.n_dropped += 1

    def next_message(self, ctx: SpeakContext, allow=None) -> Message | None:
        for m in list(self.queue):
            if not m.is_valid(ctx.now):
                self._drop(m, L("expirou", "expired"))
            elif m.level > ctx.level and m.priority is not Priority.EMERGENCIA:
                self._drop(m, L(f"nível de fala {ctx.level}", f"talk level {ctx.level}"))
            elif calado(m, self.fora):
                self._drop(m, L("assunto desligado", "topic off"))
            elif ctx.post_race and not m.post_race_ok:
                self._drop(m, L("corrida acabou", "race over"))
        if not self.queue:
            return None

        for m in sorted(self.queue, key=lambda x: (x.priority, not x.fura_fila, x.created)):
            if allow is not None and not allow(m):
                continue
            if self._can_play(m, ctx):
                self.queue.remove(m)
                self.last_spoken_at = ctx.now
                if m.priority is Priority.EMERGENCIA:
                    self.emergencia_t = ctx.now
                return m
        return None

    def _can_play(self, m: Message, ctx: SpeakContext) -> bool:
        if m.priority is Priority.EMERGENCIA:
            return ctx.por_cima or not ctx.someone_talking
        if ctx.now - self.last_spoken_at < MIN_GAP_S:
            return False
        if (m.retried and m.level > 1 and not m.key.startswith(NAO_ESPERA_EMERGENCIA)
                and ctx.now - self.emergencia_t < DEPOIS_DA_EMERGENCIA_S):
            return False
        if m.retried and not (ctx.por_cima and m.key.startswith(IMPORTANTES)):
            return not ctx.someone_talking and ctx.quiet_for >= RETRY_QUIET_S and (
                m.priority is Priority.ALTA or not ctx.in_battle or m.na_disputa)
        waited_max = ctx.now - m.created > MAX_WAIT_ALTA_S and (
            m.key.startswith("resposta.")
            or (ctx.por_cima and (m.level <= 1 or m.key.startswith(IMPORTANTES))))
        quieto = not ctx.someone_talking and (
            ctx.quiet_for >= SILENCIO_PARA_COMECAR_S or m.key.startswith(SEM_ESPERAR_PAUSA))
        if m.priority is Priority.ALTA:
            return quieto or waited_max
        if waited_max and ctx.someone_talking:
            return True
        if not quieto or (ctx.in_battle and not m.na_disputa) or not ctx.on_straight:
            return False
        if ctx.seconds_since_start is not None and ctx.seconds_since_start < START_QUIET_S:
            return False
        if m.priority is Priority.BAIXA and ctx.now - self.last_spoken_at < QUIET_FOR_BAIXA_S:
            return False
        return True

    def preempts(self, m: Message, playing: Message | None) -> bool:
        if m.key.startswith("guia."):
            return False
        if m.priority is Priority.EMERGENCIA:
            return playing is None or playing.priority is not Priority.EMERGENCIA
        return (m.fura_fila and m.priority <= Priority.ALTA and playing is not None
                and playing.priority is not Priority.EMERGENCIA and not playing.fura_fila
                and not (m.key.startswith("dano.") and playing.key == "estrategia.dano_box")
                and (playing.retried or not playing.key.startswith(NAO_CORTA_PELO_DANO)))
