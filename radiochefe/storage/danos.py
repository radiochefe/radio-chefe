from __future__ import annotations

import json
import statistics

INTEIRO = 0.005
PASSO_S = 0.5
HUD_VALE_S = 5.0
VERDE, LARANJA, VERMELHO = 105.0, 35.0, -13.0


def dano_pela_cor(matiz: float) -> float:
    m = matiz - 360 if matiz > 300 else matiz
    if m >= VERDE:
        return 0.0
    if m >= LARANJA:
        return 0.05 + 0.25 * (VERDE - m) / (VERDE - LARANJA)
    return min(1.0, 0.30 + 0.70 * (LARANJA - m) / (LARANJA - VERMELHO))


class Danos:
    def __init__(self) -> None:
        self.voltas: dict[int, dict] = {}
        self.t = -1e9
        self.hud: list[tuple[float, float, float]] = []

    def observe(self, ctx, lap: int) -> None:
        f = ctx.frame
        d = f.car.damage
        if not f.in_car or d.aero is None or f.t - self.t < PASSO_S:
            return
        self.t = f.t
        for n in [n for n in self.voltas if n > lap]:
            del self.voltas[n]
        v = self.voltas.setdefault(lap, {"aero": 0.0, "motor": 0.0, "susp": [0.0] * 4, "asas": [0.0, 0.0], "hud": False})
        v["aero"] = max(v["aero"], d.aero)
        v["motor"] = max(v["motor"], d.engine or 0.0)
        for i, x in enumerate(d.suspension[:4]):
            v["susp"][i] = max(v["susp"][i], x or 0.0)
        lida = ctx.asas_hud
        if lida is not None and (not self.hud or lida[0] != self.hud[-1][0]):
            self.hud = [*self.hud[-2:], (lida[0], *(dano_pela_cor(m) for m in lida[1]))]
        nova = len(self.hud) == 3 and f.t - self.hud[0][0] <= 2 * HUD_VALE_S and f.t - self.hud[-1][0] <= HUD_VALE_S
        if d.aero >= INTEIRO and nova:
            v["hud"] = True
            v["asas"] = [max(v["asas"][k], statistics.median(h[k + 1] for h in self.hud)) for k in (0, 1)]

    def da_volta(self, lap: int) -> str | None:
        v = self.voltas.get(lap)
        if v is None:
            return None
        def pct(x: float) -> int:
            return round(100 * min(max(x, 0.0), 1.0))
        aero, asas = pct(v["aero"]), None
        if v["aero"] < INTEIRO:
            asas = [0, 0]
        elif v["hud"] and max(v["asas"]) > 0:
            pior = 0 if v["asas"][0] >= v["asas"][1] else 1
            asas = [aero if k == pior or v["asas"][k] == v["asas"][pior] else min(aero, pct(v["asas"][k])) for k in (0, 1)]
        return json.dumps({"aero": aero, "motor": pct(v["motor"]), "susp": [pct(x) for x in v["susp"]], "asas": asas})
