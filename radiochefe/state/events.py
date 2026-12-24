from __future__ import annotations

from dataclasses import dataclass

from radiochefe.telemetry.model import Flag


@dataclass(frozen=True, slots=True)
class Event:
    t: float


@dataclass(frozen=True, slots=True)
class SessionReset(Event):
    reason: str


@dataclass(frozen=True, slots=True)
class RaceStarted(Event):
    position: int | None


@dataclass(frozen=True, slots=True)
class SessionFinished(Event):
    position: int | None


@dataclass(frozen=True, slots=True)
class GridReady(Event):
    rolling: bool


@dataclass(frozen=True, slots=True)
class PlayerRetired(Event):
    disqualified: bool
    position: int | None


@dataclass(frozen=True, slots=True)
class LapCompleted(Event):
    number: int
    time: float | None
    fuel_used: float | None
    valid: bool
    pit: bool
    green: bool
    first: bool


@dataclass(frozen=True, slots=True)
class PersonalRecord(Event):
    time: float
    old: float


@dataclass(frozen=True, slots=True)
class FlagChanged(Event):
    new: Flag
    old: Flag
    reason: str | None
    player_caused: bool


@dataclass(frozen=True, slots=True)
class TrackLimitWarning(Event):
    count: int


@dataclass(frozen=True, slots=True)
class SafetyCarChanged(Event):
    active: bool
    phase: str | None


@dataclass(frozen=True, slots=True)
class DriveThroughReceived(Event):
    lap: int


@dataclass(frozen=True, slots=True)
class DriveThroughServed(Event):
    pass


@dataclass(frozen=True, slots=True)
class StopGoReceived(Event):
    pass


@dataclass(frozen=True, slots=True)
class DamageTaken(Event):
    aero: float
    engine: float
    suspension: tuple[float, ...]
    brakes: tuple[float, ...]
    direction: str | None
    hard: bool


@dataclass(frozen=True, slots=True)
class DamageRepaired(Event):
    pass


@dataclass(frozen=True, slots=True)
class PitEntered(Event):
    pass


@dataclass(frozen=True, slots=True)
class PitExited(Event):
    lane_time: float
    stopped_time: float | None
    fuel_added: float | None
    compound_before: str | None
    compound_after: str | None
    tyres_changed: int | None = None
    tyres: tuple[int, ...] = ()
    onde: tuple[float, float | None, float] | None = None
    servicos: dict | None = None
    consertou: tuple[str, ...] = ()
