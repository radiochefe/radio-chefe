from __future__ import annotations

import math
import re
from datetime import date

CONGELOU_S = 1.0
ACELERADO = 5
LATITUDES = {
    "adelaide": -34.9, "azure": 43.7, "barcelona": 41.6, "bathurst": -33.4, "brandshatch": 51.4, "brasilia": -15.8,
    "cadwellpark": 53.3, "cascais": 38.8, "cascavel": -25.0, "curvelo": -18.8, "daytona": 29.2, "donington": 52.8,
    "goiania": -16.7, "guapore": -28.8, "hockenheim": 49.3, "imola": 44.3, "indianapolis": 39.8, "interlagos": -23.7,
    "jacarepagua": -23.0, "kansai": 34.8, "la_sarthe": 47.9, "laguna_seca": 36.6, "long_beach": 33.8, "montreal": 45.5,
    "monza": 45.6, "mosport": 44.1, "nurburgring": 50.3, "oultonpark": 53.2, "road_america": 43.8, "road_atlanta": 34.1,
    "santacruz": -29.7, "sebring": 27.5, "silverstone": 52.1, "snetterton": 52.5, "spafrancorchamps": 50.4,
    "spielberg": 47.2, "taruma": -30.0, "velocitta": -22.2, "velopark": -29.8, "watkins_glen": 42.3,
}
DIA_PADRAO = (6.0, 18.3)
ERRO_CERTO_S = 120.0
SEM_HORARIO_DE_VERAO = ("kansai",)


def sol(track_id: str, dia: date) -> tuple[float, float]:
    pista = (track_id or "").lower()
    chave = next((k for k in LATITUDES if pista.startswith(k)), None)
    if chave is None:
        return DIA_PADRAO
    lat = LATITUDES[chave]
    inclinacao = math.radians(23.44) * math.sin(2 * math.pi * (284 + dia.timetuple().tm_yday) / 365)
    x = -math.tan(math.radians(lat)) * math.tan(inclinacao)
    meio_dia_s = math.degrees(math.acos(max(-1.0, min(1.0, x)))) / 15.0 + 0.1
    meio_dia = 12.1 + (1.0 if lat > 25 and 4 <= dia.month <= 10 and chave not in SEM_HORARIO_DE_VERAO else 0.0)
    return meio_dia - meio_dia_s, meio_dia + meio_dia_s


def data_da_tela(texto: str | None) -> date | None:
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto or "")
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
    except ValueError:
        return None


def sol_sem_data(track_id: str) -> tuple[float, float, float]:
    ano = [sol(track_id, date(2026, m, 21)) for m in range(1, 13)]
    nasce, poe = [a for a, _ in ano], [b for _, b in ano]
    erro = max(max(nasce) - min(nasce), max(poe) - min(poe)) / 2
    return (max(nasce) + min(nasce)) / 2, (max(poe) + min(poe)) / 2, erro or 2.0


class DayClock:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.andou_s = 0.0
        self.andou_tudo_s = 0.0
        self._antes: tuple | None = None
        self._t: float | None = None
        self._mudou_t: float | None = None
        self.inicio: float | None = None
        self.vezes: int | None = None
        self.nascer, self.por = DIA_PADRAO
        self.erro_h = 0.0

    def update(self, f, rules) -> None:
        w = f.weather
        agora = (w.track_c, w.air_c, w.wind_mps)
        dt = f.t - self._t if self._t is not None else 0.0
        self._t = f.t
        if self._antes is not None and agora != self._antes:
            self._mudou_t = f.t
        self._antes = agora
        if 0 < dt < 5:
            if self._mudou_t is not None and f.t - self._mudou_t < CONGELOU_S:
                self.andou_s += dt
            if not f.paused and (self._mudou_t is not None or f.in_car):
                self.andou_tudo_s += dt
        m = re.search(r"(\d{1,2}):(\d{2})", getattr(rules, "start_time", None) or "")
        self.vezes = getattr(rules, "time_progression", None)
        inicio = int(m.group(1)) + int(m.group(2)) / 60 if m else None
        if inicio != self.inicio:
            self.inicio = inicio
            dia = data_da_tela((getattr(rules, "raw", None) or {}).get("data"))
            if dia is not None:
                self.nascer, self.por = sol(f.session.track_id, dia)
                self.erro_h = 0.0
            else:
                self.nascer, self.por, self.erro_h = sol_sem_data(f.session.track_id)

    @property
    def acelerado(self) -> bool:
        return (self.vezes or 0) >= ACELERADO

    def corridas(self) -> float | None:
        if self.inicio is None or self.vezes is None:
            return None
        return self.inicio + (self.andou_s if self.acelerado else self.andou_tudo_s) * self.vezes / 3600.0

    def noite(self) -> bool | None:
        h = self.corridas()
        return None if h is None else not self.nascer <= h % 24 < self.por

    def proxima(self) -> tuple[str, int, float] | None:
        h = self.corridas()
        if h is None or not self.vezes or self.erro_h * 3600.0 / self.vezes > ERRO_CERTO_S:
            return None
        dia, hora = int(h // 24), h % 24
        if hora < self.nascer:
            qual, falta = "dia", self.nascer - hora
        elif hora < self.por:
            qual, falta = "noite", self.por - hora
        else:
            qual, dia, falta = "dia", dia + 1, self.nascer + 24 - hora
        return qual, dia, falta * 3600.0 / self.vezes
