from __future__ import annotations

import json

from radiochefe.telemetry.model import PitMode, SessionKind

SUBIU_L = 0.005


class Tanque:
    def __init__(self) -> None:
        self.voltas: dict[int, dict] = {}
        self.antes: float | None = None

    def observe(self, ctx, lap: int) -> None:
        f, p = ctx.frame, ctx.player
        litros = f.car.fuel_l
        for n in [n for n in self.voltas if n > lap]:
            del self.voltas[n]
        if litros is None or p is None:
            return
        no_grid = f.session.kind is SessionKind.RACE and ctx.race_start_t is None and not p.laps_completed
        v = self.voltas.get(lap)
        if v is None or no_grid:
            v = self.voltas[lap] = {"ini": litros, "fim": litros}
        elif self.antes is not None and litros - self.antes > SUBIU_L and p.pit_mode is not PitMode.NONE:
            v.setdefault("box", [self.antes, litros])[1] = litros
        v["fim"] = self.antes = litros

    def da_volta(self, n: int) -> str | None:
        v = self.voltas.get(n)
        if v is None:
            return None
        return json.dumps({k: [round(x, 2) for x in y] if isinstance(y, list) else round(y, 2) for k, y in v.items()})
