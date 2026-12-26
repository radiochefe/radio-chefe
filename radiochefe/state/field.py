from __future__ import annotations

import re
from collections.abc import Iterable

from radiochefe.idioma import L
from radiochefe.telemetry.model import CarState, CarStatus, TelemetryFrame, class_family

SAFETY_CAR_CLASSES = {"safetycar", "safety car", "pacecar", "pace car"}


def is_competitor(c: CarState) -> bool:
    cls = (c.car_class or "").strip().lower()
    return cls not in SAFETY_CAR_CLASSES and not (c.name or "").lower().startswith("safety car")


def competitors(f: TelemetryFrame | None) -> list[CarState]:
    return [c for c in f.cars if is_competitor(c)] if f else []


def classes(f: TelemetryFrame | None) -> set[str]:
    return {c.race_class for c in competitors(f) if c.car_class}


def is_multiclass(f: TelemetryFrame | None) -> bool:
    return len(classes(f)) >= 2


def class_cars(f: TelemetryFrame | None, cls: str) -> list[CarState]:
    fam = class_family(cls)
    cars = [c for c in competitors(f) if c.race_class == fam and c.position]
    return sorted(cars, key=lambda c: c.position)


def class_position(f: TelemetryFrame | None, car: CarState) -> int | None:
    if not car.position:
        return None
    return 1 + sum(1 for c in competitors(f) if c.race_class == car.race_class and c.position
                   and c.position < car.position and c.index != car.index)


def class_neighbor(f: TelemetryFrame | None, car: CarState, offset: int) -> CarState | None:
    cars = class_cars(f, car.race_class)
    idx = next((i for i, c in enumerate(cars) if c.index == car.index), None)
    if idx is None or not 0 <= idx + offset < len(cars):
        return None
    return cars[idx + offset]


def class_leader(f: TelemetryFrame | None, cls: str) -> CarState | None:
    cars = class_cars(f, cls)
    return cars[0] if cars else None


def distancia_confiavel(c: CarState) -> bool:
    return c.lap_distance is not None and not (c.lap_distance == 0.0 and (c.speed or 0.0) > 5.0)


def running(c: CarState) -> bool:
    return c.status not in (CarStatus.DNF, CarStatus.DQ, CarStatus.FINISHED)


def class_best_laps(cars: Iterable[CarState]) -> dict[str, float]:
    best: dict[str, float] = {}
    for c in cars:
        if c.car_class and c.best_lap and c.best_lap > 0 and is_competitor(c):
            best[c.race_class] = min(best.get(c.race_class, c.best_lap), c.best_lap)
    return best


def spoken_name(name: str) -> str:
    n = name or ""
    if "|" in n:
        n = n.split("|")[-1]
    n = re.sub(r"[\[\(\{].*?[\]\)\}]", " ", n)
    n = re.sub(r"[:;=][-']?[\]\[()DPp|/\\]+(?=\s|$)", " ", n)
    n = re.sub(r"[_#*~^=+<>]", " ", n)
    n = re.sub(r"\s+", " ", n).strip(" .-")
    return n if sum(ch.isalpha() for ch in n) >= 2 else ""


def da_ia(name: str) -> bool:
    from radiochefe.storage.sala import pilotos_ia

    return (name or "").strip().lower().removesuffix(" (ai)") in pilotos_ia()


def class_label(cls: str, names: dict[str, str] | None = None) -> str:
    if names and cls in names:
        return names[cls]
    label = re.sub(r"_?Gen\d+$", "", cls or "", flags=re.IGNORECASE)
    label = re.sub(r"_(LD|HD)$", "", label)
    label = re.sub(r"[\s_-]*(19|20)\d\d$", "", label)
    return label.replace("_", " ").replace("-", " ").strip() or L("outra classe", "another class")
