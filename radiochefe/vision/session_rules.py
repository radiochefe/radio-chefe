from __future__ import annotations

import re
from dataclasses import dataclass, field, fields
from difflib import SequenceMatcher

from radiochefe.speech_in.commands import normalize
from radiochefe.vision.screen_ocr import OcrLine

ROW_TOLERANCE = 9
MAX_VALUE_DISTANCE = 480
LABEL_SIMILARITY = 0.84


@dataclass
class SessionRules:
    track_limits_max: int | None = None
    pit_speed_kmh: int | None = None
    mandatory_pit: bool | None = None
    min_tyres: int | None = None
    refuel_allowed: bool | None = None
    rolling_start: bool | None = None
    formation_lap: bool | None = None
    scheduled_sc: bool | None = None
    sc_momento: int | None = None
    fcy_with_sc: bool | None = None
    weather_progression: bool | None = None
    drive_through_penalty: bool | None = None
    duration: str | None = None
    start_time: str | None = None
    time_progression: int | None = None
    weather_rate: int | None = None
    race_weather: tuple[str, ...] | None = None
    practice_weather: tuple[str, ...] | None = None
    practice_rate: int | None = None
    quali_weather: tuple[str, ...] | None = None
    quali_rate: int | None = None
    livetrack: str | None = None
    raw: dict[str, str] = field(default_factory=dict)

    def merge(self, other: SessionRules) -> None:
        for f in fields(self):
            if f.name == "raw":
                continue
            v = getattr(other, f.name)
            if v is not None:
                setattr(self, f.name, v)
        self.raw.update(other.raw)

    def known(self) -> bool:
        return any(getattr(self, f.name) is not None for f in fields(self) if f.name != "raw")

    def present(self) -> set[str]:
        return {f.name for f in fields(self) if f.name != "raw" and getattr(self, f.name) is not None}

    def conflicts(self, other: SessionRules, same_screen: bool) -> list[str]:
        out = []
        for name in self.present() & other.present():
            kind = next((k for _, (fname, k) in LABELS.items() if fname == name), "")
            if kind == "text" and not same_screen:
                continue
            if name in CLIMA_DA_TELA:
                continue
            if getattr(self, name) != getattr(other, name):
                out.append(name)
        return out


CLIMA_DA_TELA = {"race_weather", "weather_rate", "practice_weather", "practice_rate", "quali_weather", "quali_rate", "livetrack"}

LABELS: dict[str, tuple[str, str]] = {
    "avisos de limite de pista antes de punicao": ("track_limits_max", "int"),
    "velocidade no pit km h": ("pit_speed_kmh", "int"),
    "pit stop obrigatorio": ("mandatory_pit", "bool"),
    "min de pneus": ("min_tyres", "int"),
    "permitir reabastecimento": ("refuel_allowed", "bool"),
    "largada em movimento": ("rolling_start", "bool"),
    "volta de formacao": ("formation_lap", "bool"),
    "sc programado": ("scheduled_sc", "bool"),
    "b amarela com safety car": ("fcy_with_sc", "bool"),
    "progressao do clima": ("weather_progression", "bool"),
    "penalidade de drive through": ("drive_through_penalty", "bool"),
    "duracao": ("duration", "text"),
    "hora de inicio": ("start_time", "text"),
    "progressao de tempo": ("time_progression", "int"),
    "livetrack": ("livetrack", "text"),
    "pre ajuste do livetrack": ("livetrack", "text"),
}
LIVETRACK = {"evolucao padrao": "padrao", "progressao padrao": "padrao", "padrao": "padrao", "molhado": "molhado",
             "umido": "umido", "sem borracha": "sem_borracha", "leve": "leve", "borracha leve": "leve", "medio": "medio",
             "borracha media": "medio", "pesado": "pesado", "borracha pesada": "pesado"}

_FIX = str.maketrans({"1": "i", "0": "o", "|": "i", "!": "i"})


def _norm(text: str) -> str:
    return normalize(text.replace("-", " ").replace(".", " "))


def parse_bool(value: str) -> bool | None:
    v = _norm(value).translate(_FIX)
    if v.startswith(("sim", "si", "ligad", "on")) or v in {"s1m", "sm"}:
        return True
    if v.startswith(("nao", "na", "desl", "desab", "off")):
        return False
    return None


def parse_int(value: str) -> int | None:
    v = value.strip()
    if len(v) <= 3:
        v = v.replace("O", "0").replace("o", "0")
    m = re.search(r"\d+", v)
    return int(m.group()) if m and len(m.group()) <= 3 else None


def _match_label(text: str) -> tuple[str, str, str] | None:
    t = _norm(text)
    best = None
    for label, (field_name, kind) in LABELS.items():
        head = t[:len(label)]
        ratio = SequenceMatcher(None, head, label).ratio()
        if ratio >= LABEL_SIMILARITY and (best is None or ratio > best[0]):
            rest = t[len(label):].strip()
            best = (ratio, field_name, kind, rest)
    return (best[1], best[2], best[3]) if best else None


def _parse_progressao(value: str) -> bool | None:
    v = _norm(value)
    if parse_bool(value) is False or SequenceMatcher(None, v, "desligado").ratio() >= 0.7:
        return False
    if parse_bool(value) or re.match(r"x\s*\d|\d+\s*x|tempo|sinc", v) or parse_vezes(value) == -1:
        return True
    return None


VEZES = (2, 5, 10, 15, 20, 25, 30, 40, 50, 60)


def parse_vezes(value: str) -> int | None:
    v = _norm(value)
    if SequenceMatcher(None, v, "desligado").ratio() >= 0.7:
        return 0
    if SequenceMatcher(None, v, "tempo real").ratio() >= 0.7:
        return 1
    if v.startswith("sinc") or v.endswith(("corrida", "sessao")):
        return -1
    m = re.fullmatch(r"x?\s*(\d{1,2})\s*x?", v)
    return int(m.group(1)) if m and int(m.group(1)) in VEZES else None


def parse_sc(value: str) -> tuple[bool, int | None] | None:
    v = _norm(value)
    m = re.search(r"\b(\d{1,2})\s*%", value)
    if m and 0 < int(m.group(1)) < 100:
        return True, int(m.group(1))
    if m := re.match(r"\s*(25|50|75)\s*(?:0/0|o/o|°/|/0|0/|$)", value.lower()):
        return True, int(m.group(1))
    if v and SequenceMatcher(None, v.split()[0], "aleatorio").ratio() >= 0.7:
        return True, -1
    b = parse_bool(value)
    return None if b is None else (b, None)


def parse_livetrack(value: str) -> str | None:
    v = _norm(value)
    nota, nome = max((SequenceMatcher(None, v, k).ratio(), n) for k, n in LIVETRACK.items())
    return nome if nota >= 0.8 else None


def _parse_value(name: str, kind: str, value: str):
    if name == "weather_progression":
        return _parse_progressao(value)
    if name == "time_progression":
        v = parse_vezes(value)
        return None if v == -1 else v
    if name == "scheduled_sc":
        sc = parse_sc(value)
        return None if sc is None else sc[0]
    if kind == "bool":
        return parse_bool(value)
    if kind == "int":
        return parse_int(value)
    if name == "livetrack":
        return parse_livetrack(value)
    v = value.strip()
    if name == "duration" and not re.search(r"\d", v):
        return None
    if name == "start_time" and not re.search(r"\d{1,2}:\d{2}", v):
        return None
    return v or None


def parse_duration(text: str | None) -> tuple[int | None, int | None, bool]:
    if not text:
        return None, None, False
    t = _norm(text)
    m = re.search(r"(\d{1,2})\s*:\s*(\d{2})", text)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2)), None, True
    m = re.search(r"(\d+)\s*min", t)
    if m:
        return int(m.group(1)), None, True
    for m in re.finditer(r"(\+\s*)?(\d+)\s*volta", text.lower()):
        if not m.group(1):
            return None, int(m.group(2)), False
    return None, None, "tempo" in t


def duration_spoken(text: str | None) -> str | None:
    from radiochefe.idioma import L
    from radiochefe.speech_out import numeros as N
    if not text:
        return None
    mins, laps, _ = parse_duration(text)
    extra = re.search(r"\+\s*(\d+)\s*(?:volta|lap)", text.lower())
    if mins:
        h, m = divmod(mins, 60)
        partes = [N.quantidade(h, L("hora", "hour"), L("horas", "hours"), feminino=True)] if h else []
        if m:
            partes.append(N.quantidade(m, L("minuto", "minute"), L("minutos", "minutes")))
        base = L(" e ", " and ").join(partes)
    elif laps:
        base = N.quantidade(laps, L("volta", "lap"), L("voltas", "laps"), feminino=True)
    else:
        return None
    if extra:
        n = int(extra.group(1))
        base += L(" mais ", " plus ") + N.quantidade(n, L("volta", "lap"), L("voltas", "laps"), feminino=True)
    return base


def missing_values(lines: list[OcrLine], rules: SessionRules) -> list[tuple[str, str, OcrLine]]:
    out = []
    for ln in race_column(lines):
        m = _match_label(ln.text)
        if m and getattr(rules, m[0]) is None and m[1] in ("int", "bool"):
            out.append((m[0], m[1], ln))
    return out


def parse_value(name: str, kind: str, value: str):
    return _parse_value(name, kind, value)


_SESSAO = re.compile(r"^(?:\S{1,2}\s+)?(treino|qualificacao|aquecimento|corrida(?:\s*[\dil|])?)$")
TITULO_ATE_CLIMA = 320
COLUMN_MARGIN = 60


def race_column(lines: list[OcrLine]) -> list[OcrLine]:
    titulos = sorted(((m.group(1), ln) for ln in lines if (m := _SESSAO.match(_norm(ln.text)))),
                     key=lambda t: t[1].x)
    corridas = [i for i, (nome, _) in enumerate(titulos) if nome.startswith("corrida")]
    if not corridas:
        return _coluna_pelos_campos(lines)
    i = corridas[0]
    ini = titulos[i][1].x - COLUMN_MARGIN
    fim = titulos[i + 1][1].x - COLUMN_MARGIN if i + 1 < len(titulos) else float("inf")
    so_dela = [ln.x for ln in lines if (m := _match_label(ln.text)) and m[0] in SO_DA_CORRIDA]
    if so_dela and not ini <= min(so_dela) < fim:
        return _coluna_pelos_campos(lines)
    topo = min(ln.y for _, ln in titulos) - 10
    return [ln for ln in lines if ini <= ln.x < fim and ln.y >= topo]


SO_DA_CORRIDA = {"rolling_start", "formation_lap", "mandatory_pit", "scheduled_sc", "min_tyres"}
COLUNA_MIN_DX = 150


def _coluna_pelos_campos(lines: list[OcrLine]) -> list[OcrLine]:
    rotulos = [(m[0], ln) for ln in lines if (m := _match_label(ln.text))]
    inicios = sorted(ln.x for nome, ln in rotulos if nome == "duration")
    colunas: list[float] = []
    for x in inicios:
        if not colunas or x - colunas[-1] > COLUNA_MIN_DX:
            colunas.append(x)
    corrida = [ln.x for nome, ln in rotulos if nome in SO_DA_CORRIDA]
    if len(colunas) < 2 or not corrida:
        return lines
    xc = min(corrida)
    i = max((k for k, x in enumerate(colunas) if x - COLUMN_MARGIN <= xc), default=0)
    ini = colunas[i] - COLUMN_MARGIN
    fim = colunas[i + 1] - COLUMN_MARGIN if i + 1 < len(colunas) else float("inf")
    return [ln for ln in lines if ini <= ln.x < fim]


def parse(lines: list[OcrLine]) -> SessionRules:
    rules = SessionRules()
    lines = race_column(lines)
    for ln in lines:
        m = _match_label(ln.text)
        if not m:
            continue
        name, kind, rest = m
        if getattr(rules, name) is not None:
            continue
        candidates: list[str] = [rest] if rest else []
        same_row = sorted((o for o in lines if o is not ln and abs(o.y - ln.y) <= ROW_TOLERANCE
                           and ln.x + 20 < o.x < ln.x + MAX_VALUE_DISTANCE and not _match_label(o.text)),
                          key=lambda o: o.x)
        below = sorted((o for o in lines if o is not ln and abs(o.x - ln.x) <= 30
                        and 0 < o.y - ln.y <= 2.2 * max(ln.h, 12) and not _match_label(o.text)),
                       key=lambda o: o.y)
        candidates += [o.text for o in same_row[:1]] + [o.text for o in below[:1]]
        for value in candidates:
            parsed = _parse_value(name, kind, value)
            if parsed is not None:
                setattr(rules, name, parsed)
                rules.raw[name] = value
                if name == "scheduled_sc":
                    rules.sc_momento = (parse_sc(value) or (None, None))[1]
                if name == "start_time" and re.search(r"\d{1,2}/\d{1,2}/\d{4}", value):
                    rules.raw["data"] = value
                break
    return rules


def read_weather(img, lines: list[OcrLine], rules: SessionRules) -> None:
    from radiochefe.vision.weather_icons import colunas, le_climas

    achadas = colunas(lines, img.height)
    if not achadas:
        return
    titulos = sorted(((m.group(1), ln.x) for ln in lines if (m := _SESSAO.match(_norm(ln.text)))), key=lambda t: t[1])
    na_corrida = [c for c in achadas if any(c.titulo is ln for ln in race_column(lines))]
    for col in achadas:
        if len(na_corrida) == 1 and col is na_corrida[0]:
            campos = ("race_weather", "weather_rate")
        else:
            antes = [nome for nome, x in titulos if 0 <= col.titulo.x - x + COLUMN_MARGIN <= TITULO_ATE_CLIMA * col.escala]
            campos = {"treino": ("practice_weather", "practice_rate"),
                      "qualificacao": ("quali_weather", "quali_rate")}.get(antes[-1] if antes else "", ())
        if not campos:
            continue
        setattr(rules, campos[0], le_climas(img, col))
        valores = [parse_vezes(ln.text) for ln in lines if abs(ln.y - col.titulo.y - 100 * col.escala) <= 10 * col.escala
                   and -30 * col.escala <= ln.x - col.titulo.x <= 90 * col.escala]
        setattr(rules, campos[1], next((v for v in valores if v is not None), None))
