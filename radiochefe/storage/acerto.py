from __future__ import annotations

import json
import math
from collections import Counter

RODOU_GRAUS = 75.0
RODOU_MS = 6.0
ENTRE_RODADAS_S = 8.0
ANTES_S = 1.2
BATEU_S = 2.0


class Acerto:
    def __init__(self) -> None:
        self.voltas: dict[int, Counter] = {}
        self.rodou_t = -1e9
        self.toque: tuple[float | None, int | None] = (None, None)
        self.toque_t = -1e9
        self.pes: list[tuple[float, float, float]] = []

    def observe(self, ctx, lap: int) -> None:
        f = ctx.frame
        novas, ctx.anotados = ctx.anotados, []
        for n in [n for n in self.voltas if n > lap]:
            del self.voltas[n]
        acc = self.voltas.setdefault(lap, Counter())
        acc.update(novas)
        car = f.car
        if not f.in_car or car.local_velocity is None:
            return
        t, (lado, frente) = f.t, car.local_velocity
        toque = (car.last_collision_magnitude, car.last_collision_index)
        if toque != self.toque:
            self.toque_t = t if self.toque != (None, None) else self.toque_t
            self.toque = toque
        torto = math.degrees(math.atan2(abs(lado), frente))
        if torto < 15:
            self.pes = [x for x in self.pes if t - x[0] <= ANTES_S] + [(t, car.brake, car.foot)]
        elif torto >= RODOU_GRAUS and math.hypot(lado, frente) >= RODOU_MS and t - self.rodou_t > ENTRE_RODADAS_S:
            self.rodou_t = t
            if t - self.toque_t > BATEU_S:
                freio = max((x[1] for x in self.pes), default=0.0)
                pe = max((x[2] for x in self.pes), default=0.0)
                acc["rodou"] += 1
                acc["rodou_freando" if freio >= 0.25 else "rodou_acelerando" if pe >= 0.4 else "rodou_solto"] += 1

    def da_volta(self, n: int) -> str | None:
        acc = self.voltas.get(n)
        return None if acc is None else json.dumps(dict(acc))
