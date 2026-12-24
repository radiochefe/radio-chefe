from __future__ import annotations

from collections import deque

from radiochefe.telemetry.model import PitMode, TelemetryFrame

JANELA_S = 20.0
LENTO = 0.68
SALTO_S = 3.0
FIRME_S = 60.0


class FilaDoSafetyCar:
    def __init__(self) -> None:
        self.ponto: float | None = None
        self._ritmo: float | None = None
        self._quem: int | None = None
        self._pontos: deque[tuple[float, float]] = deque()
        self._fim: tuple[float, int] | None = None
        self._desde: float | None = None
        self._talvez = 0.0

    def observe(self, f: TelemetryFrame) -> tuple[str, float, float] | None:
        if not f.flags.full_course_yellow:
            de, fim = self.ponto if self.ponto is not None or self._desde is None else self._talvez, self._fim
            if de is not None or self._ritmo is not None:
                self.__init__()                          # type: ignore[misc]
            return ("saiu", de - fim[1], max(fim[0], de) - fim[1]) if de is not None and fim is not None else None
        metros, lider = f.session.track_length, next((c for c in f.cars if c.position == 1), None)
        eu = f.player
        if f.paused or not metros or lider is None or lider.lap_distance is None or eu is None or eu.lap_distance is None:
            return None
        aqui = lider.laps_completed + lider.lap_distance / metros
        atras = round(aqui - eu.laps_completed - eu.lap_distance / metros)
        self._fim = (aqui, atras)
        if self.ponto is not None:
            return None
        volta = lider.last_lap or lider.best_lap
        if self._ritmo is None and volta and volta > 0:
            self._ritmo = metros / volta
        pts = self._pontos
        if lider.index != self._quem or lider.pit_mode is not PitMode.NONE or (
                pts and (f.t - pts[-1][0] > SALTO_S or not -0.01 <= aqui - pts[-1][1] < 0.2)):
            pts.clear()
            if lider.index != self._quem or lider.pit_mode is not PitMode.NONE:
                self._desde = None
            self._quem = lider.index
        if lider.pit_mode is not PitMode.NONE or self._ritmo is None:
            return None
        pts.append((f.t, aqui))
        while len(pts) > 2 and f.t - pts[1][0] >= JANELA_S:
            pts.popleft()
        dt = f.t - pts[0][0]
        if dt < JANELA_S:
            return None
        if (aqui - pts[0][1]) * metros / dt > LENTO * self._ritmo:
            self._desde = None
            return None
        if self._desde is None:
            self._desde, self._talvez = f.t, pts[len(pts) // 2][1]
        if f.t - self._desde < FIRME_S:
            return None
        self.ponto = self._talvez
        return "fila", self.ponto - atras, self.ponto - atras
