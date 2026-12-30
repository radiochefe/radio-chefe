from __future__ import annotations

import json
import statistics
from collections import Counter
from dataclasses import dataclass, field

from radiochefe.telemetry.model import CarStatus, PitMode

SEG_M = 60.0
LEITURA_S = 0.19
LONGE_M = 250.0
PERTO_S = 1.3
LIVRE_S = 1.6
MIN_LIVRES = 3
MAX_TRECHO_S = 4.0
ARRANCADA_M = 300.0
POUCOS_LIVRES, BASTANTES_LIVRES = 8, 20
VIZINHAS = 4
PISTA_MUDOU = 0.04
FORA = {CarStatus.FINISHED, CarStatus.DNF, CarStatus.DQ, CarStatus.IN_GARAGE}


@dataclass(slots=True)
class _Trecho:
    s: float = 0.0
    m: float = 0.0
    lidas: int = 0
    perto: Counter = field(default_factory=Counter)
    folga: float = 99.0
    sujo: bool = False


class Transito:
    def __init__(self) -> None:
        self.voltas: dict[int, dict[int, _Trecho]] = {}
        self.classe: dict[str, str] = {}
        self.disputa: dict[str | tuple[int, str], Counter] = {}
        self.ult: tuple[float, float, int] | None = None

    def observe(self, f, p, n: int) -> None:
        pista = f.session.track_length
        if not pista or p.lap_distance is None or not f.in_car or (self.ult and 0 <= f.t - self.ult[0] < LEITURA_S):
            return
        antes, self.ult = self.ult, (f.t, p.lap_distance, n)
        if antes is None or antes[2] != n:
            return
        dt, dm = f.t - antes[0], p.lap_distance - antes[1]
        if not 0 < dt < 1.5 or not 0 <= dm < 200 or f.paused:
            return
        x = self.voltas.setdefault(n, {}).setdefault(int(p.lap_distance // SEG_M), _Trecho())
        x.s += dt
        x.m += dm
        x.sujo = (x.sujo or p.pit_mode is not PitMode.NONE or bool(f.flags.full_course_yellow)
                  or (n == 1 and p.lap_distance < ARRANCADA_M))
        frente = None
        for c in f.cars:
            if c is p or c.is_player or not c.name or c.lap_distance is None or c.pit_mode is not PitMode.NONE \
                    or c.status in FORA:
                continue
            d = (c.lap_distance - p.lap_distance) % pista
            if 0.5 < d < LONGE_M and (frente is None or d < frente[0]):
                frente = (d, c)
        x.lidas += 1
        if frente is None or f.car.speed < 5:
            return
        d, c = frente
        folga = d / max(f.car.speed, 10.0)
        x.folga = min(x.folga, folga)
        if folga < PERTO_S:
            x.perto[c.name] += 1
            self.classe[c.name] = c.race_class
            briga = c.race_class == p.race_class and bool(c.position and p.position and c.position < p.position)
            for quem in (c.name, (n, c.name)):
                self.disputa.setdefault(quem, Counter())[briga] += 1

    def dados(self, valem: set[int], molhadas: set[int]) -> str | None:
        voltas = {n: q for n, q in self.voltas.items() if n in valem}
        base = {**self._normal({n: q for n, q in voltas.items() if n not in molhadas}, False),
                **self._normal({n: q for n, q in voltas.items() if n in molhadas}, True)}
        ritmo = self._ritmo(voltas, base, molhadas)
        total = max((k for q in voltas.values() for k in q), default=-1) + 1
        onde = [0.0] * total
        por: dict[int, list[float]] = {}
        carros: dict[str, dict[int, float]] = {}
        for n, q in sorted(voltas.items()):
            if n not in ritmo:
                continue
            da_volta: dict[str, float] = {}
            for k, x in q.items():
                normal = base.get((n in molhadas, k))
                if normal is None or x.sujo or x.m < SEG_M * 0.4 or not x.perto or sum(x.perto.values()) * 2 < x.lidas:
                    continue
                perdeu = x.s - normal * ritmo[n] * x.m
                if perdeu > MAX_TRECHO_S:
                    continue
                nome = x.perto.most_common(1)[0][0]
                da_volta[nome] = da_volta.get(nome, 0.0) + perdeu
                onde[k] += perdeu
            por[n] = [0.0, 0.0]
            for nome, s in da_volta.items():
                if s >= 0.05:
                    por[n][0 if self._briga((n, nome)) else 1] += s
                    carros.setdefault(nome, {})[n] = round(s, 2)
        if not por or not carros:
            return None
        lista = [{"nome": nome, "classe": self.classe.get(nome, ""), "disputa": self._briga(nome), "s": round(sum(v.values()), 2),
                  "v": v} for nome, v in carros.items()]
        return json.dumps({"por": {n: [round(a, 2), round(b, 2)] for n, (a, b) in por.items()},
                           "sem": sorted(n for n in voltas if n not in ritmo),
                           "carros": sorted(lista, key=lambda c: -c["s"])[:20], "seg": SEG_M,
                           "onde": [round(max(x, 0.0), 2) for x in onde]}, ensure_ascii=False, separators=(",", ":"))

    def _briga(self, nome: str | tuple[int, str]) -> bool:
        c = self.disputa.get(nome) or Counter()
        return c[True] > c[False]

    @staticmethod
    def _livre(x: _Trecho) -> bool:
        return not x.sujo and x.m >= SEG_M * 0.4 and x.folga > LIVRE_S

    def _normal(self, voltas: dict, molhado: bool) -> dict[tuple[bool, int], float]:
        por: dict[int, list[float]] = {}
        for n, q in voltas.items():
            if n > 1:
                for k, x in q.items():
                    if self._livre(x):
                        por.setdefault(k, []).append(x.s / x.m)
        return {(molhado, k): statistics.median(v) for k, v in por.items() if len(v) >= MIN_LIVRES}

    def _ritmo(self, voltas: dict, base: dict, molhadas: set[int]) -> dict[int, float]:
        seu, livres = {}, {}
        for n, q in voltas.items():
            ls = [(x.s, base[(n in molhadas, k)] * x.m) for k, x in q.items() if (n in molhadas, k) in base and self._livre(x)]
            if len(ls) >= POUCOS_LIVRES:
                seu[n], livres[n] = statistics.median(a / b for a, b in ls), len(ls)
        out = {}
        for n in voltas:
            if livres.get(n, 0) >= BASTANTES_LIVRES:
                out[n] = seu[n]
                continue
            iguais = [k for k in seu if (k in molhadas) == (n in molhadas) and 0 < abs(k - n) <= VIZINHAS]
            antes, depois = sorted((k for k in iguais if k < n), reverse=True)[:3], sorted(k for k in iguais if k > n)[:3]
            ra, rd = (statistics.median(seu[k] for k in lado) if lado else None for lado in (antes, depois))
            if ra is not None and rd is not None:
                if abs(ra - rd) <= PISTA_MUDOU:
                    out[n] = ra + (rd - ra) * (n - antes[0]) / (depois[0] - antes[0])
            elif (r := ra if ra is not None else rd) is not None and n not in molhadas:
                out[n] = r
            if n in seu:
                out[n] = (out[n] + seu[n]) / 2 if n in out else seu[n]
        return out
