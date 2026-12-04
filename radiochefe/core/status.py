from __future__ import annotations

import json
import time
from pathlib import Path

from radiochefe.core.control import RUN

ARQ = RUN / "status.json"


def build(engine) -> dict:
    ctx = engine.ctx
    f, p = ctx.frame, ctx.player
    if f is None or p is None:
        return {"estado": "esperando"}
    fuel = f.car.fuel_l
    per_lap = None
    try:
        per_lap = engine.fuel.per_lap(ctx)
    except Exception:  # noqa: BLE001 - status nunca derruba nada
        pass
    ahead, behind = ctx.gaps()
    multi = ctx.multiclass()
    laps_left = None
    try:
        laps_left = ctx.laps_remaining()
    except Exception:  # noqa: BLE001
        pass
    competidores = [c for c in f.cars if c.name]
    return {
        "estado": "pista" if f.in_car else "menu",
        "assistindo": getattr(engine, "watching", None),
        "pista": f.session.track_name, "pista_id": f.session.track_id,
        "carro": p.car_name, "classe": p.car_class, "sessao": f.session.kind.value, "fase": f.session.phase.value,
        "posicao": p.position, "carros": len(competidores),
        "posicao_classe": ctx.class_position() if multi else None,
        "carros_classe": len([c for c in competidores if c.race_class == p.race_class]) if multi else None,
        "volta": p.laps_completed + 1, "voltas_total": f.session.laps_total,
        "tempo_restante": f.session.time_remaining, "voltas_restantes": laps_left,
        "ultima_volta": p.last_lap, "melhor_volta": p.best_lap,
        "gap_frente": ahead, "gap_tras": behind,
        "combustivel": fuel, "tanque": f.car.fuel_capacity_l, "consumo": per_lap,
        "voltas_combustivel": (fuel / per_lap) if fuel is not None and per_lap else None,
        "pneu_desgaste": ctx.tyre_wear_max(),
        "pit": p.pit_mode.value, "bandeira": f.flags.player.value if f.flags.player else None,
        "safety_car": bool(f.flags.full_course_yellow),
    }


class StatusWriter:
    def __init__(self, path: Path = ARQ, every_s: float = 1.0) -> None:
        self.path = path
        self.every_s = every_s
        self._last = -1e9

    def __call__(self, engine, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last < self.every_s:
            return
        self._last = now
        try:
            dados = {"hora": time.time(), **build(engine)}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dados, ensure_ascii=False, default=str), encoding="utf-8")
            tmp.replace(self.path)
        except (OSError, ValueError):
            pass

    def clear(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass


def read(path: Path = ARQ, max_age_s: float = 5.0) -> dict | None:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if time.time() - float(d.get("hora", 0)) <= max_age_s else None
