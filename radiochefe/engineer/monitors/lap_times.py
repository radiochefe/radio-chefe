from __future__ import annotations

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import SessionKind

MIN_LAP = 3
MIN_PB_GAIN = 0.05
MIN_SECTOR_GAIN = 0.10
SECTOR_HOLD_S = 2.5


class LapTimesMonitor(Monitor):
    name = "tempos"

    def __init__(self, phrases) -> None:
        super().__init__(phrases)
        self.reset()

    def reset(self) -> None:
        self.best_own: float | None = None
        self.best_sectors: tuple[float | None, ...] = ()
        self.last_timing_t = -1e9
        self.pending_sector: tuple[float, int, float] | None = None

    def _min_lap(self, ctx: RaceContext) -> int:
        f = ctx.frame
        return MIN_LAP if f and f.session.kind is SessionKind.RACE else 1

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        f, p = ctx.frame, ctx.player
        rec = next((e for e in events if isinstance(e, ev.PersonalRecord)), None)
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
            elif isinstance(e, ev.LapCompleted) and f is not None and not ctx.over \
                    and f.session.kind is SessionKind.RACE:
                m = self._lap(ctx, e)
                if m is not None and rec is not None:
                    m.text += " " + self.phrases.montar("recorde_junto", ganho=N.segundos(rec.old - rec.time))
                    rec = None
                out.append(m)
        if rec is not None and f is not None:
            out.append(self.msg(ctx, "recorde", "recorde_pessoal", Priority.NORMAL, level=3, ttl=40,
                                tempo=N.tempo_volta(rec.time), ganho=N.segundos(rec.old - rec.time)))
        if f is None or p is None or ctx.over or f.session.kind is not SessionKind.RACE:
            return out

        if p.best_sectors:
            if self.best_sectors and len(self.best_sectors) == len(p.best_sectors):
                for i, (old, new) in enumerate(zip(self.best_sectors, p.best_sectors, strict=False)):
                    if old and new and old - new >= MIN_SECTOR_GAIN and ctx.laps_completed >= self._min_lap(ctx):
                        self.pending_sector = (f.t, i + 1, old - new)
            self.best_sectors = tuple(p.best_sectors)
        if self.pending_sector and f.t - self.pending_sector[0] >= SECTOR_HOLD_S:
            t0, n, gain = self.pending_sector
            self.pending_sector = None
            quali = f.session.kind is SessionKind.QUALIFY
            if self.last_timing_t < t0 - 1.0 and not quali:
                self.last_timing_t = f.t
                out.append(self.msg(ctx, "setor", "setor_melhorou", Priority.NORMAL, level=3, ttl=20,
                                    setor=N.extenso(n), ganho=N.segundos(gain)))
        return out

    def _lap(self, ctx: RaceContext, e: ev.LapCompleted) -> Message | None:
        if not e.valid or e.pit or not e.time:
            return None
        prev_best = self.best_own
        if prev_best is None or e.time < prev_best:
            self.best_own = e.time
        if e.number < self._min_lap(ctx) or prev_best is None:
            return None
        others = [c.best_lap for c in ctx.frame.cars if not c.is_player and c.best_lap]
        tempo = N.tempo_volta(e.time)
        if e.time < prev_best and (not others or e.time < min(others)):
            self.last_timing_t = ctx.frame.t
            return self.msg(ctx, "volta", "melhor_volta_corrida", Priority.NORMAL, level=2, ttl=25, tempo=tempo)
        if e.time < prev_best - MIN_PB_GAIN:
            self.last_timing_t = ctx.frame.t
            return self.msg(ctx, "volta", "melhor_volta_pessoal", Priority.NORMAL, level=3, ttl=25, tempo=tempo,
                            ganho=N.segundos(prev_best - e.time))
        return None
