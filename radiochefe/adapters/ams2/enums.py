from enum import IntEnum, IntFlag

SHARED_MEMORY_NAME = "$pcars2$"
SHARED_MEMORY_VERSION = 14
STRING_LENGTH_MAX = 64
STORED_PARTICIPANTS_MAX = 64
TYRE_COMPOUND_NAME_LENGTH_MAX = 40
TYRE_MAX = 4
VEC_MAX = 3


class GameState(IntEnum):
    EXITED = 0
    FRONT_END = 1
    INGAME_PLAYING = 2
    INGAME_PAUSED = 3
    INGAME_INMENU_TIME_TICKING = 4
    INGAME_RESTARTING = 5
    INGAME_REPLAY = 6
    FRONT_END_REPLAY = 7


class SessionState(IntEnum):
    INVALID = 0
    PRACTICE = 1
    TEST = 2
    QUALIFY = 3
    FORMATION_LAP = 4
    RACE = 5
    TIME_ATTACK = 6


class RaceState(IntEnum):
    INVALID = 0
    NOT_STARTED = 1
    RACING = 2
    FINISHED = 3
    DISQUALIFIED = 4
    RETIRED = 5
    DNF = 6


class FlagColour(IntEnum):
    NONE = 0
    GREEN = 1
    BLUE = 2
    WHITE_SLOW_CAR = 3
    WHITE_FINAL_LAP = 4
    RED = 5
    YELLOW = 6
    DOUBLE_YELLOW = 7
    BLACK_AND_WHITE = 8
    BLACK_ORANGE_CIRCLE = 9
    BLACK = 10
    CHEQUERED = 11


class FlagReason(IntEnum):
    NONE = 0
    SOLO_CRASH = 1
    VEHICLE_CRASH = 2
    VEHICLE_OBSTRUCTION = 3


class PitMode(IntEnum):
    NONE = 0
    DRIVING_INTO_PITS = 1
    IN_PIT = 2
    DRIVING_OUT_OF_PITS = 3
    IN_GARAGE = 4
    DRIVING_OUT_OF_GARAGE = 5


class PitSchedule(IntEnum):
    NONE = 0
    PLAYER_REQUESTED = 1
    ENGINEER_REQUESTED = 2
    DAMAGE_REQUESTED = 3
    MANDATORY = 4
    DRIVE_THROUGH = 5
    STOP_GO = 6
    PITSPOT_OCCUPIED = 7


class CarFlags(IntFlag):
    HEADLIGHT = 1 << 0
    ENGINE_ACTIVE = 1 << 1
    ENGINE_WARNING = 1 << 2
    SPEED_LIMITER = 1 << 3
    ABS = 1 << 4
    HANDBRAKE = 1 << 5
    TCS = 1 << 6
    SCS = 1 << 7


class TyreFlags(IntFlag):
    ATTACHED = 1 << 0
    INFLATED = 1 << 1
    IS_ON_GROUND = 1 << 2


class Terrain(IntEnum):
    ROAD = 0
    LOW_GRIP_ROAD = 1
    BUMPY_ROAD1 = 2
    BUMPY_ROAD2 = 3
    BUMPY_ROAD3 = 4
    MARBLES = 5
    GRASSY_BERMS = 6
    GRASS = 7
    GRAVEL = 8
    BUMPY_GRAVEL = 9
    RUMBLE_STRIPS = 10
    DRAINS = 11
    TYREWALLS = 12
    CEMENTWALLS = 13
    GUARDRAILS = 14
    SAND = 15
    BUMPY_SAND = 16
    DIRT = 17
    BUMPY_DIRT = 18
    DIRT_ROAD = 19
    BUMPY_DIRT_ROAD = 20
    PAVEMENT = 21
    DIRT_BANK = 22
    WOOD = 23
    DRY_VERGE = 24
    EXIT_RUMBLE_STRIPS = 25
    GRASSCRETE = 26
    LONG_GRASS = 27
    SLOPE_GRASS = 28
    COBBLES = 29
    SAND_ROAD = 30
    BAKED_CLAY = 31
    ASTROTURF = 32
    SNOWHALF = 33
    SNOWFULL = 34
    DAMAGED_ROAD1 = 35
    TRAIN_TRACK_ROAD = 36
    BUMPYCOBBLES = 37
    ARIES_ONLY = 38
    ORION_ONLY = 39
    B1RUMBLES = 40
    B2RUMBLES = 41
    ROUGH_SAND_MEDIUM = 42
    ROUGH_SAND_HEAVY = 43
    SNOWWALLS = 44
    ICE_ROAD = 45
    RUNOFF_ROAD = 46
    ILLEGAL_STRIP = 47
    PAINT_CONCRETE = 48
    PAINT_CONCRETE_ILLEGAL = 49
    RALLY_TARMAC = 50


class CrashState(IntEnum):
    NONE = 0
    OFFTRACK = 1
    LARGE_PROP = 2
    SPINNING = 3
    ROLLING = 4


class DrsState(IntFlag):
    INSTALLED = 1 << 0
    ZONE_RULES = 1 << 1
    AVAILABLE_NEXT = 1 << 2
    AVAILABLE_NOW = 1 << 3
    ACTIVE = 1 << 4


class YellowFlagState(IntEnum):
    INVALID = -1
    NONE = 0
    PENDING = 1
    PITS_CLOSED = 2
    PIT_LEAD_LAP = 3
    PITS_OPEN = 4
    PITS_OPEN2 = 5
    LAST_LAP = 6
    RESUME = 7
    RACE_HALT = 8


class LaunchStage(IntEnum):
    INVALID = -1
    OFF = 0
    REV = 1
    ON = 2


def enum_or_raw(enum_cls, value):
    try:
        return enum_cls(value)
    except ValueError:
        return value
