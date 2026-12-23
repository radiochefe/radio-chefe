from __future__ import annotations

import json
import statistics

import numpy as np

INTEIRO = 0.005
PASSO_S = 0.5
HUD_VALE_S = 5.0
VERDE, LARANJA, VERMELHO = 105.0, 35.0, -13.0


def na_hud(x: float) -> int:
    return int(100 * min(max(x, 0.0), 1.0) + 1e-4)


def dano_pela_cor(matiz: float) -> float:
    m = matiz - 360 if matiz > 300 else matiz
    if m >= VERDE:
        return 0.0
    if m >= LARANJA:
        return 0.05 + 0.25 * (VERDE - m) / (VERDE - LARANJA)
    return min(1.0, 0.30 + 0.70 * (LARANJA - m) / (LARANJA - VERMELHO))


LEITURAS = 3
PARECIDO = 0.6


def _cabe_na_cor(matiz: float) -> slice:
    m = matiz - 360 if matiz > 300 else matiz
    return slice(0, 31) if m >= VERDE else slice(10, 101) if m >= 15 else slice(45, 101)


class Danos:
    def __init__(self) -> None:
        self.voltas: dict[int, dict] = {}
        self.t = -1e9
        self.lidas: dict[int, dict[int, list]] = {}
        self.t_lida = -1e9
        self.hud: list[tuple[float, float, float]] = []

    def observe(self, ctx, lap: int) -> None:
        f = ctx.frame
        d = f.car.damage
        if not f.in_car or d.aero is None or f.t - self.t < PASSO_S:
            return
        self.t = f.t
        for n in [n for n in self.voltas if n > lap]:
            del self.voltas[n]
            self.lidas.pop(n, None)
        v = self.voltas.setdefault(lap, {"aero": 0.0, "motor": 0.0, "susp": [0.0] * 4, "asas": [0.0, 0.0],
                                         "hud": False, "caiu": False})
        v["aero"] = max(v["aero"], d.aero)
        v["motor"] = max(v["motor"], d.engine or 0.0)
        for i, x in enumerate(d.suspension[:4]):
            v["susp"][i] = max(v["susp"][i], x or 0.0)
        v["caiu"] = v["caiu"] or getattr(ctx, "asa_caiu", False)
        self._ler_numeros(ctx, lap, d.aero)
        lida = ctx.asas_hud
        if lida is not None and (not self.hud or lida[0] != self.hud[-1][0]):
            self.hud = [*self.hud[-2:], (lida[0], *(dano_pela_cor(m) for m in lida[1]))]
        nova = len(self.hud) == 3 and f.t - self.hud[0][0] <= 2 * HUD_VALE_S and f.t - self.hud[-1][0] <= HUD_VALE_S
        if d.aero >= INTEIRO and nova:
            v["hud"] = True
            v["asas"] = [max(v["asas"][k], statistics.median(h[k + 1] for h in self.hud)) for k in (0, 1)]

    def _ler_numeros(self, ctx, lap: int, aero: float) -> None:
        lida, cor = getattr(ctx, "asas_numeros", None), ctx.asas_hud
        if lida is None or cor is None or lida[0] == self.t_lida or ctx.frame.t - lida[0] > 1.0 or aero < INTEIRO:
            return
        self.t_lida = lida[0]
        soma = self.lidas.setdefault(lap, {}).setdefault(round(aero * 1000), [0, np.zeros(101), np.zeros(101)])
        soma[0] += 1
        for k in (0, 1):
            cabe = _cabe_na_cor(cor[1][k])
            nota = np.full(101, -1.0)
            nota[cabe] = lida[1][k][cabe]
            soma[k + 1] += nota

    def _numeros(self, lap: int) -> list[int] | None:
        boas = [(s[1] / s[0], s[2] / s[0]) for s in self.lidas.get(lap, {}).values() if s[0] >= LEITURAS]
        boas = [b for b in boas if min(b[0].max(), b[1].max()) >= PARECIDO]
        return [max(int(b[k].argmax()) for b in boas) for k in (0, 1)] if boas else None

    def piorou(self, lap: int, antes: int | None) -> bool:
        v, a = self.voltas.get(lap), self.voltas.get(antes) if antes is not None else None
        if v is None:
            return False
        velho = [a["aero"], a["motor"], *a["susp"]] if a else [0.0] * 6
        return any(x - y >= INTEIRO for x, y in zip([v["aero"], v["motor"], *v["susp"]], velho, strict=True))

    def da_volta(self, lap: int) -> str | None:
        v = self.voltas.get(lap)
        if v is None:
            return None
        pct = na_hud
        aero, asas = pct(v["aero"]), None
        if v["aero"] < INTEIRO:
            asas = [0, 0]
        else:
            asas = self._numeros(lap) or ([pct(x) for x in v["asas"]] if v["hud"] else None)
            if asas is not None and max(asas) == 0:
                asas = None
            if asas is None and v["caiu"]:
                asas = [max(0, aero - 33), 100]
        return json.dumps({"aero": aero, "motor": pct(v["motor"]), "susp": [pct(x) for x in v["susp"]], "asas": asas})
