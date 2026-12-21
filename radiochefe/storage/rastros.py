from __future__ import annotations

from dataclasses import dataclass, field

from radiochefe.telemetry.model import PitMode

PASSO_M = 25.0
SALTO_M = 150.0
PAUSA_S = 1.5


@dataclass(slots=True)
class _Volta:
    t0: float
    ts: list[float] = field(default_factory=list)
    vale: bool = True


class Rastros:
    def __init__(self) -> None:
        self.ultimo: dict[int, tuple[float, float, str]] = {}
        self.aberta: dict[int, _Volta] = {}
        self.melhor: dict[str, dict] = {}

    def observe(self, f, classe: str | None) -> None:
        pista = f.session.track_length
        if not pista or pista < 500:
            return
        for c in f.cars:
            if not c.name or c.lap_distance is None or c.race_class != classe:
                continue
            i, m, t = c.index, c.lap_distance, f.t
            antes = self.ultimo.get(i)
            if antes is not None and antes[1] == m and t - antes[0] < PAUSA_S:
                continue
            self.ultimo[i] = (t, m, c.name)
            if antes is None or antes[2] != c.name or t <= antes[0]:
                self.aberta.pop(i, None)
                continue
            t1, m1, _ = antes
            v = self.aberta.get(i)
            if m < m1 - pista / 2:
                andou = m + pista - m1
                if not 0 < andou < SALTO_M or t - t1 > PAUSA_S:
                    self.aberta.pop(i, None)
                    continue
                linha = t1 + (t - t1) * (pista - m1) / andou
                if v is not None:
                    self._ate(v, t1, m1, linha, pista)
                    self._fechar(c, v, linha - v.t0, pista)
                v = self.aberta[i] = _Volta(linha)
                t1, m1 = linha, 0.0
            if v is None:
                continue
            if c.pit_mode is not PitMode.NONE or c.lap_invalid or t - t1 > PAUSA_S or not -5 < m - m1 < SALTO_M:
                v.vale = False
            if v.vale:
                self._ate(v, t1, m1, t, m)

    @staticmethod
    def _ate(v: _Volta, t1: float, m1: float, t2: float, m2: float) -> None:
        while m2 > m1 and (alvo := (len(v.ts) + 1) * PASSO_M) <= m2:
            v.ts.append(max(t1 + (t2 - t1) * (alvo - m1) / (m2 - m1) - v.t0, v.ts[-1] if v.ts else 0.0))

    def _fechar(self, c, v: _Volta, tempo: float, pista: float) -> None:
        if not v.vale or len(v.ts) < int(pista // PASSO_M) - 1:
            return
        antes = self.melhor.get(c.name)
        if antes is None or tempo < antes["tempo"]:
            self.melhor[c.name] = {"voce": bool(c.is_player), "tempo": round(tempo, 3), "n": c.laps_completed,
                                   "t": [round(x * 1000) for x in v.ts]}

    def dados(self) -> dict | None:
        if len(self.melhor) < 2:
            return None
        return {"passo": PASSO_M, "pilotos": [{"nome": n, **x} for n, x in self.melhor.items()]}
