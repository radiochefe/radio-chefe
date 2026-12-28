from __future__ import annotations

import json

from radiochefe.state.race_context import MAPA_ALTO
from radiochefe.telemetry.model import PitMode, SessionKind

PULOU_L = 0.2
GASTO_L_S = 0.2
SUBIU_L = 0.005


class Tanque:
    def __init__(self) -> None:
        self.voltas: dict[int, dict] = {}
        self.antes: float | None = None
        self.t = -1e9
        self.salto = 0.0

    def observe(self, ctx, lap: int) -> None:
        f, p = ctx.frame, ctx.player
        litros = f.car.fuel_l
        for n in [n for n in self.voltas if n > lap]:
            del self.voltas[n]
        if litros is None or p is None:
            return
        self.salto = litros - self.antes if self.antes is not None else 0.0
        if -GASTO_L_S * (f.t - self.t) <= self.salto < 0:
            self.salto = 0.0
        self.t = f.t
        no_grid = f.session.kind is SessionKind.RACE and ctx.race_start_t is None and not p.laps_completed
        v = self.voltas.get(lap)
        if v is None or no_grid:
            v = self.voltas[lap] = {"ini": litros, "fim": litros}
        elif v.get("largou") or self._largou_o_carro(v, p.pit_mode):
            v["largou"], self.antes = True, litros
            return
        elif p.pit_mode is PitMode.GARAGE:
            tinha = v.setdefault("tinha", v["ini"])
            v.pop("box", None)
            if litros - tinha > SUBIU_L:
                v["box"] = [tinha, litros]
            else:
                v["ini"] = litros
        elif self.antes is not None and litros - self.antes > SUBIU_L and p.pit_mode is not PitMode.NONE:
            if v.get("andou") and not v.get("parou"):
                if "box" in v:
                    v["ini"] = v.pop("box")[1]
                v["parou"] = True
            v.setdefault("box", [self.antes, litros])[1] = litros
        elif p.pit_mode is PitMode.NONE:
            v["andou"] = True
        v["fim"] = self.antes = litros
        if (nivel := getattr(ctx, "mapa_nivel", None)) is not None and p.pit_mode is PitMode.NONE:
            mapas = v.setdefault("mapas", {})
            mapas[nivel >= MAPA_ALTO] = mapas.get(nivel >= MAPA_ALTO, 0) + 1

    def _largou_o_carro(self, v: dict, box: PitMode) -> bool:
        if not v.get("andou"):
            return False
        return box is PitMode.GARAGE or (box is PitMode.NONE and abs(self.salto) > PULOU_L)

    def encheu_na_garagem(self, n: int) -> bool:
        v = self.voltas.get(n)
        return v is not None and "box" in v and not v.get("parou")

    def da_volta(self, n: int) -> str | None:
        v = self.voltas.get(n)
        if v is None:
            return None
        mapas = v.get("mapas") or {}
        return json.dumps({k: [round(x, 2) for x in y] if isinstance(y, list) else round(y, 2) for k, y in v.items()
                           if k in ("ini", "fim", "box")}
                          | ({"poupou": 1} if mapas.get(False, 0) > 2 * mapas.get(True, 0) else {}))
