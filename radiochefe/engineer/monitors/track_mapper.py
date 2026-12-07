from __future__ import annotations

import logging
from pathlib import Path

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.speech_out.message import Message
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode
from radiochefe.tracks.detect import detect_from_laps, sentido
from radiochefe.tracks.model import Corner, TrackMap, save_track
from radiochefe.tracks.names import circuito

log = logging.getLogger(__name__)

LAPS_NEEDED = 3
MAX_LAPS = 6
SIMILAR = 1.06
LONGA_M = 10_000
SALTO_M = 300
PAROU = 8.0
RASCUNHOS = Path("data/pistas_detectadas")


class TrackMapperMonitor(Monitor):
    name = "mapa"

    def __init__(self, phrases, game: str = "ams2", on_mapped=None) -> None:
        super().__init__(phrases)
        self.game = game
        self.on_mapped = on_mapped
        self.done: set[str] = set()
        self._checked: dict[str, bool] = {}
        self.reset()

    def reset(self) -> None:
        self.path: list[tuple[float, float, float, float]] = []
        self.clean_laps: list[tuple[float, list[tuple[float, float, float, float]]]] = []
        self.lap_start_t: float | None = None
        self.dirty = True
        self.last_laps: int | None = None
        self.last_d: float | None = None

    def needs_map(self, track_id: str) -> bool:
        if not track_id or track_id in self.done:
            return False
        if track_id not in self._checked:
            from radiochefe.tracks.model import file_name

            name = file_name(track_id)
            self._checked[track_id] = not ((Path("rules/tracks") / self.game / name).exists()
                                           or (RASCUNHOS / self.game / name).exists())
        return self._checked[track_id]

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or p.lap_distance is None or not f.session.track_length:
            return []
        tid = f.session.track_id
        if not self.needs_map(tid):
            return []
        longa = f.session.track_length >= LONGA_M
        if longa and not f.in_car:
            return []
        if p.pit_mode is not PitMode.NONE or f.flags.full_course_yellow or not f.in_car:
            self.dirty = True
        crossed = self.last_laps is not None and p.laps_completed > self.last_laps
        self.last_laps = p.laps_completed
        if longa:
            antes, self.last_d, total = self.last_d, p.lap_distance, f.session.track_length
            crossed = antes is not None and antes > 0.9 * total and p.lap_distance < 0.1 * total
            pulou = antes is not None and not crossed and not -50 <= p.lap_distance - antes <= SALTO_M
            if antes == 0 and p.lap_distance > 0:
                self.path, self.dirty, self.lap_start_t = [], False, f.t
            if pulou or f.car.speed < PAROU:
                self.dirty = True
        if crossed:
            clean = not self.dirty and len(self.path) > 200
            path, self.path, self.dirty = self.path, [], bool(p.lap_invalid) and not longa
            took = f.t - self.lap_start_t if self.lap_start_t is not None else None
            self.lap_start_t = f.t
            if clean and took:
                self.clean_laps.append((took, path))
                laps = [path] if longa else self.similar_laps()
                if laps is not None:
                    self.clean_laps = []
                    self._map(tid, laps, f.session.track_length)
            return []
        if p.lap_invalid and not longa:
            self.dirty = True
        if p.world_pos:
            self.path.append((p.lap_distance, p.world_pos[0], p.world_pos[2], f.car.speed))
        return []

    def similar_laps(self):
        if len(self.clean_laps) < LAPS_NEEDED:
            return None
        best = min(t for t, _ in self.clean_laps)
        good = [p for t, p in self.clean_laps if t <= best * SIMILAR]
        if len(good) >= LAPS_NEEDED:
            return good[-LAPS_NEEDED:]
        if len(self.clean_laps) >= MAX_LAPS:
            return [p for _, p in sorted(self.clean_laps, key=lambda x: x[0])[:LAPS_NEEDED]]
        return None

    def _map(self, track_id: str, laps, length: float) -> None:
        found = detect_from_laps(laps, length)
        if len(found) < 3:
            log.info("Volta limpa em %s, mas só %d curvas detectadas: não salvei.", track_id, len(found))
            return
        track = TrackMap(track_id=track_id, circuito=circuito(track_id), fonte="auto (rascunho)",
                         comprimento_m=round(length),
                         corners=[Corner(n=i + 1, nome=f"Curva {i + 1}", inicio_m=c.inicio_m, fim_m=c.fim_m,
                                         sentido=sentido(c)) for i, c in enumerate(found)])
        save_track(track, self.game, pasta=RASCUNHOS,
                   header="# Rascunho: curvas detectadas numa volta limpa. Os nomes reais entram depois de conferidos.")
        self.done.add(track_id)
        log.info("Mapeei %d curvas em %s (rascunho).", len(found), track_id)
        if self.on_mapped:
            self.on_mapped(track)
