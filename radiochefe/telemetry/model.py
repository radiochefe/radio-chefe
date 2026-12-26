from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

DIA_TESTE = "dia_teste"
MODOS_DE_TEMPO = ("time_attack", DIA_TESTE)


class SessionKind(Enum):
    UNKNOWN = "desconhecida"
    PRACTICE = "treino"
    QUALIFY = "classificacao"
    WARMUP = "warmup"
    RACE = "corrida"
    TIME_ATTACK = "time_attack"


class SessionPhase(Enum):
    UNKNOWN = "desconhecida"
    MENU = "menu"
    RESTARTING = "reiniciando"
    GARAGE = "garagem"
    FORMATION = "volta_de_apresentacao"
    COUNTDOWN = "aguardando_largada"
    GREEN = "em_andamento"
    CHEQUERED = "bandeirada"
    FINISHED = "encerrada"


class CarStatus(Enum):
    UNKNOWN = "desconhecido"
    RACING = "correndo"
    IN_PIT_LANE = "pit_lane"
    IN_GARAGE = "garagem"
    FINISHED = "terminou"
    DNF = "abandonou"
    DQ = "desclassificado"


class PitMode(Enum):
    NONE = "fora_do_pit"
    ENTERING = "entrando"
    STOPPED = "parado_no_box"
    EXITING = "saindo"
    GARAGE = "garagem"


class Flag(Enum):
    NONE = "nenhuma"
    GREEN = "verde"
    BLUE = "azul"
    WHITE = "branca"
    YELLOW = "amarela"
    DOUBLE_YELLOW = "amarela_dupla"
    RED = "vermelha"
    BLACK = "preta"
    BLACK_WHITE = "preta_e_branca"
    MEATBALL = "preta_circulo_laranja"
    CHEQUERED = "quadriculada"


class Cap:

    TYRE_WEAR = "tyre_wear"
    TYRE_TEMP_ZONES = "tyre_temp_zones"
    TYRE_PRESSURE = "tyre_pressure"
    BRAKE_TEMP = "brake_temp"
    RIVAL_SECTORS = "rival_sectors"
    RIVAL_COMPOUND = "rival_compound"
    RAIN = "rain"
    FORECAST = "forecast"
    TRACK_LIMITS = "track_limits"
    TRACK_LIMIT_WARNINGS = "track_limit_warnings"
    MULTICLASS = "multiclass"
    PIT_SPEED_LIMIT = "pit_speed_limit"
    SAFETY_CAR = "safety_car"


@dataclass(slots=True)
class SessionInfo:
    kind: SessionKind = SessionKind.UNKNOWN
    phase: SessionPhase = SessionPhase.UNKNOWN
    laps_total: int | None = None
    time_total: float | None = None
    time_remaining: float | None = None
    extra_laps_after_time: int = 0
    track_id: str = ""
    track_name: str = ""
    track_length: float | None = None
    num_sectors: int = 3
    pit_speed_limit: float | None = None
    is_private: bool | None = None

    @property
    def test_day(self) -> bool:
        return self.kind is SessionKind.PRACTICE and not self.time_total and not self.laps_total

    @property
    def modo(self) -> str:
        return DIA_TESTE if self.test_day else self.kind.value


@dataclass(slots=True)
class CarState:
    index: int
    name: str = ""
    car_name: str = ""
    car_class: str = ""
    is_player: bool = False
    position: int | None = None
    laps_completed: int = 0
    current_lap: int = 0
    lap_distance: float | None = None
    sector: int | None = None
    status: CarStatus = CarStatus.UNKNOWN
    pit_mode: PitMode = PitMode.NONE
    last_lap: float | None = None
    best_lap: float | None = None
    current_sectors: tuple[float | None, ...] = ()
    best_sectors: tuple[float | None, ...] = ()
    lap_invalid: bool | None = None
    speed: float | None = None
    nationality: int | None = None
    tyre_compound: str | None = None
    world_pos: tuple[float, float, float] | None = None
    heading: float | None = None

    @property
    def race_class(self) -> str:
        return class_family(self.car_class)


def class_family(cls: str | None) -> str:
    return re.sub(r"_(LD|HD)$", "", cls or "")


@dataclass(slots=True)
class TyreState:
    temp_c: float | None = None
    temp_inner_c: float | None = None
    temp_mid_c: float | None = None
    temp_outer_c: float | None = None
    carcass_c: float | None = None
    wear: float | None = None
    pressure_kpa: float | None = None
    compound: str | None = None
    attached: bool | None = None
    inflated: bool | None = None
    on_ground: bool | None = None
    terrain: str | None = None
    rps: float | None = None


@dataclass(slots=True)
class DamageState:
    aero: float | None = None
    engine: float | None = None
    suspension: tuple[float | None, ...] = ()
    brakes: tuple[float | None, ...] = ()
    crash: str | None = None


@dataclass(slots=True)
class PlayerTelemetry:
    speed: float = 0.0
    rpm: float = 0.0
    max_rpm: float | None = None
    gear: int = 0
    throttle: float = 0.0
    throttle_pedal: float | None = None
    brake: float = 0.0
    clutch: float = 0.0
    clutch_pedal: float | None = None
    steering: float = 0.0
    yaw_rate: float | None = None
    local_velocity: tuple[float, float] | None = None
    fuel_l: float | None = None
    fuel_capacity_l: float | None = None
    tyres: tuple[TyreState, ...] = ()
    brakes_temp_c: tuple[float | None, ...] = ()
    damage: DamageState = field(default_factory=DamageState)
    engine_running: bool | None = None
    pit_limiter: bool | None = None
    pit_requested: bool = False
    abs_active: bool | None = None
    brake_bias: float | None = None
    tc_setting: int | None = None
    abs_setting: int | None = None
    last_collision_magnitude: float | None = None
    last_collision_index: int | None = None
    odometer_km: float | None = None
    lap_time: float | None = None
    split_ahead_s: float | None = None
    split_behind_s: float | None = None

    @property
    def foot(self) -> float:
        return self.throttle if self.throttle_pedal is None else self.throttle_pedal


@dataclass(slots=True)
class FlagState:
    player: Flag = Flag.NONE
    reason: str | None = None
    full_course_yellow: bool = False
    safety_car_phase: str | None = None


@dataclass(slots=True)
class PenaltyState:
    drive_through: bool = False
    stop_go: bool = False
    track_limits: float | None = None
    track_limits_max: float | None = None
    track_limits_source: str | None = None
    track_limit_warning_now: bool = False


@dataclass(slots=True)
class WeatherState:
    air_c: float | None = None
    track_c: float | None = None
    rain: float | None = None
    snow: float | None = None
    wind_mps: float | None = None
    track_wetness: float | None = None
    forecast: tuple = ()


@dataclass(slots=True)
class TelemetryFrame:
    game: str
    t: float
    session: SessionInfo
    player_index: int
    cars: list[CarState]
    car: PlayerTelemetry
    flags: FlagState
    penalties: PenaltyState
    weather: WeatherState
    capabilities: frozenset[str] = frozenset()
    in_car: bool = True
    menu_open: bool = False
    paused: bool = False
    spectating: str | None = None

    @property
    def player(self) -> CarState | None:
        for c in self.cars:
            if c.is_player:
                return c
        return None


_FLOAT_FIELDS: dict[type, list[tuple[str, bool, bool]]] = {}


def _campos(cls: type) -> list[tuple[str, bool, bool]]:
    if cls not in _FLOAT_FIELDS:
        from dataclasses import fields
        out = []
        for f in fields(cls):
            tipo = str(f.type)
            if "float" in tipo or "tuple" in tipo:
                out.append((f.name, "tuple" in tipo and "float" in tipo, "None" in tipo))
        _FLOAT_FIELDS[cls] = out
    return _FLOAT_FIELDS[cls]


_VETORES = frozenset({"world_pos", "local_velocity"})
_DANO = frozenset({"suspension", "brakes"})


def _ok(x) -> bool:
    return x is None or not isinstance(x, float) or x - x == 0.0


def limpar(obj) -> None:
    if obj is None or not hasattr(obj, "__dataclass_fields__"):
        return
    for nome, tupla, opcional in _campos(type(obj)):
        v = getattr(obj, nome)
        if isinstance(v, float):
            if not _ok(v):
                setattr(obj, nome, None if opcional else 0.0)
        elif isinstance(v, tuple) and v:
            if hasattr(v[0], "__dataclass_fields__"):
                for x in v:
                    limpar(x)
            elif tupla and (not all(_ok(x) for x in v) or (nome in _VETORES or nome in _DANO) and None in v):
                if nome in _VETORES:
                    setattr(obj, nome, None)
                else:
                    vazio = 0.0 if nome in _DANO else None
                    setattr(obj, nome, tuple(x if _ok(x) else vazio for x in v))
    if isinstance(getattr(obj, "sector", None), int) and obj.sector not in (1, 2, 3):
        obj.sector = None
    for sub in ("session", "car", "flags", "penalties", "weather", "damage"):
        if hasattr(obj, sub) and hasattr(getattr(obj, sub), "__dataclass_fields__"):
            limpar(getattr(obj, sub))
    if isinstance(getattr(obj, "cars", None), list):
        for c in obj.cars:
            limpar(c)
