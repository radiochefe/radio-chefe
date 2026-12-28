from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field

from radiochefe.telemetry.model import PitMode

PISOU = 0.12
SOLTOU = 0.05
MIN_S = 0.35
MIN_PICO = 0.30
ANTES_M = 30.0
DEPOIS_M = 60.0
VIROU = 0.05
ESCORREGOU = 0.75
COMECOU_A_TRAVAR = 0.80
MIN_TRAVA_S = 0.1
MIN_MS = 12.0
LEVE_MAX = 0.86
LEVE_FOLGA = 0.05
NORMAL_PARTE = 0.02
NORMAL_MIN = 300
TORTO_GRAUS = 20.0
SALTO_M = 200.0
CALIBRAR = 40
GUARDA_M = 900.0
PASSO_M = 5.0
MIN_M = 3.0
SAIDA_M = 25.0


@dataclass(slots=True)
class _Leitura:
    t: float
    m: float
    freio: float
    v: float
    rps: tuple[float | None, ...]
    volante: float
    fora: bool
    torto: bool
    acel: float = 0.0


@dataclass(slots=True)
class _Aberta:
    n: int
    base: float
    de: float
    t0: float
    solta: float | None = None
    solta_t: float = 0.0


@dataclass
class Freadas:
    lidas: list[_Leitura] = field(default_factory=list)
    abertas: list[_Aberta] = field(default_factory=list)
    prontas: list[list] = field(default_factory=list)
    pisando: _Aberta | None = None
    raios: list[list[float]] = field(default_factory=lambda: [[], [], [], []])
    metro: float | None = None
    certo: float = 0.0

    def observe(self, f, p, n: int) -> None:
        car = f.car
        if not f.in_car or f.paused or p.lap_distance is None or car.speed is None:
            return
        pista = f.session.track_length or 0.0
        ult = self.lidas[-1] if self.lidas else None
        if ult is not None and f.t <= ult.t:
            if f.t < ult.t:
                self._zerar()
            return
        if ult is None or self.metro is None:
            m = self.certo = p.lap_distance
        else:
            anda = p.lap_distance - self.metro
            if pista and anda < -pista / 2:
                anda += pista
            if not -5 <= anda <= SALTO_M or f.t - ult.t > 1.5:
                self._zerar()
                ult = None
                m = self.certo = p.lap_distance
            elif anda == 0:
                m = ult.m + min(car.speed * (f.t - ult.t), 8.0)
            else:
                self.certo += anda
                m = max(ult.m, self.certo)
        self.metro = p.lap_distance
        rps = tuple(abs(x.rps) if x.rps is not None else None for x in car.tyres[:4])
        lado, frente = car.local_velocity or (0.0, car.speed)
        torto = math.degrees(math.atan2(abs(lado), frente)) > TORTO_GRAUS
        x = _Leitura(f.t, m, car.brake or 0.0, car.speed, rps, car.steering or 0.0,
                     p.pit_mode is not PitMode.NONE or bool(f.flags.full_course_yellow), torto,
                     car.foot or 0.0)
        if x.freio < 0.01 and x.v > 25 and abs(x.volante) < VIROU and not torto and not x.fora:
            for i, r in enumerate(rps):
                if r and r > 1 and len(self.raios[i]) < 400:
                    self.raios[i].append(x.v / r)
        self.lidas.append(x)
        if self.pisando is None:
            if x.freio >= PISOU and ult is not None:
                de = m
                if ult.freio < 0.1 and x.freio > ult.freio and ult.m < m:
                    de = ult.m + (m - ult.m) * (0.1 - ult.freio) / (x.freio - ult.freio)
                self.pisando = _Aberta(n, self.certo - p.lap_distance, de, f.t)
                self.abertas.append(self.pisando)
        elif x.freio < SOLTOU:
            self.pisando.solta, self.pisando.solta_t = m, f.t
            self.pisando = None
        for a in [a for a in self.abertas if a.solta is not None and m > a.solta + DEPOIS_M]:
            self._fechar(a)
        limite = min([m, *(a.de for a in self.abertas)]) - GUARDA_M / 3
        if len(self.lidas) > 50 and self.lidas[0].m < limite - GUARDA_M:
            self.lidas = [y for y in self.lidas if y.m >= limite]

    def _zerar(self) -> None:
        self.lidas, self.abertas, self.pisando = [], [], None

    def _fechar(self, a: _Aberta) -> None:
        self.abertas.remove(a)
        solta = a.solta if a.solta is not None else a.de
        trecho = [x for x in self.lidas if a.de - 3 <= x.m <= solta]
        janela = [x for x in self.lidas if a.de - ANTES_M <= x.m <= solta + DEPOIS_M]
        if (not trecho or a.solta_t - a.t0 < MIN_S or solta - a.de < MIN_M or max(x.freio for x in trecho) < MIN_PICO
                or any(x.fora for x in janela)):
            return
        vira = freio = None
        k = max(range(len(janela)), key=lambda i: abs(janela[i].volante))
        lado = 1 if janela[k].volante > 0 else -1
        if abs(janela[k].volante) > VIROU:
            while k > 0 and janela[k - 1].volante * lado > VIROU:
                k -= 1
            vira, freio = janela[k].m, janela[k].freio
        volante = max([x.volante * lado for x in trecho] + [0.0])
        rodas = [[x.t, x.m - a.base, x.v, x.rps] for x in trecho if x.v > MIN_MS and not x.torto]
        self.prontas.append([a.n, round(a.de - a.base, 1), round(solta - a.base, 1), round(trecho[0].v * 3.6),
                             None if vira is None else round(vira - a.base, 1), None if freio is None else round(freio, 2),
                             round(volante, 2), rodas,
                             [lado if vira is not None else 0, *_perfil(janela, a.de, max(solta, vira or 0) + SAIDA_M)]])

    def _limites(self, raio: list[float | None]) -> list[float]:
        out = []
        for w in range(4):
            giros = sorted(g for z in self.prontas for x in z[7] if (g := _giro(x, w, raio)) is not None)
            normal = giros[int(NORMAL_PARTE * len(giros))] if len(giros) >= NORMAL_MIN else 0.0
            out.append(min(LEVE_MAX, max(ESCORREGOU, normal - LEVE_FOLGA)))
        return out

    def dados(self, molhadas: set[int], valem: set[int] | None = None) -> str | None:
        raio = [statistics.median(r) if len(r) >= CALIBRAR else None for r in self.raios]
        medir = all(raio)
        limites = self._limites(raio) if medir else []
        saida = [[*z[:7], travadas(z[7], raio, limites) if medir else [], z[8]] for z in self.prontas
                 if valem is None or z[0] in valem]
        if not saida:
            return None
        return json.dumps({"f": saida, "molhadas": sorted(molhadas & {z[0] for z in saida})}, separators=(",", ":"))


def _perfil(janela: list[_Leitura], de: float, ate: float) -> tuple[list[int], list[int], list[int]]:
    freio, volante, acel, k = [], [], [], 0
    ate = min(ate, janela[-1].m)
    m = de
    while m <= ate:
        while k < len(janela) - 2 and janela[k + 1].m < m:
            k += 1
        a, b = janela[k], janela[min(k + 1, len(janela) - 1)]
        parte = min(1.0, max(0.0, (m - a.m) / (b.m - a.m))) if b.m > a.m else 0.0
        freio.append(round(100 * (a.freio + (b.freio - a.freio) * parte)))
        volante.append(round(100 * (a.volante + (b.volante - a.volante) * parte)))
        acel.append(round(100 * (a.acel + (b.acel - a.acel) * parte)))
        m += PASSO_M
    return freio, volante, acel


def _giro(leitura: list, w: int, raio: list[float | None]) -> float | None:
    _, _, v, rps = leitura
    r = raio[w]
    return None if r is None or len(rps) <= w or rps[w] is None else rps[w] * r / v


def travadas(rodas: list, raio: list[float | None], limites: list[float] | None = None) -> list[list]:
    out = []
    for w in range(4):
        if raio[w] is None:
            continue
        limite = limites[w] if limites else ESCORREGOU
        comeca = max(COMECOU_A_TRAVAR, limite + 0.03)
        ini, menor = None, 1.0
        for k, leitura in enumerate(rodas):
            t, m = leitura[0], leitura[1]
            giro = _giro(leitura, w, raio)
            preso = giro is not None and giro < comeca
            if preso:
                ini = k if ini is None else ini
                menor = min(menor, giro)
            if ini is not None and (not preso or k == len(rodas) - 1):
                if menor < limite and t - rodas[ini][0] >= MIN_TRAVA_S:
                    out.append([w, round(rodas[ini][1], 1), round(m, 1), round(menor, 2)])
                ini, menor = None, 1.0
    return out
