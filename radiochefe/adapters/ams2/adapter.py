from __future__ import annotations

import math

from radiochefe.adapters.ams2 import enums as E
from radiochefe.adapters.ams2.shared_memory import SharedMemory
from radiochefe.telemetry.model import (
    Cap,
    CarState,
    CarStatus,
    DamageState,
    Flag,
    FlagState,
    PenaltyState,
    PitMode,
    PlayerTelemetry,
    SessionInfo,
    SessionKind,
    SessionPhase,
    TelemetryFrame,
    TyreState,
    WeatherState,
    limpar,
)

GAME_ID = "ams2"

CAPABILITIES = frozenset({
    Cap.TYRE_WEAR, Cap.TYRE_TEMP_ZONES, Cap.TYRE_PRESSURE, Cap.BRAKE_TEMP,
    Cap.RIVAL_SECTORS, Cap.RAIN, Cap.MULTICLASS, Cap.SAFETY_CAR, Cap.TRACK_LIMIT_WARNINGS,
})

_SESSION_KIND = {
    E.SessionState.PRACTICE: SessionKind.PRACTICE,
    E.SessionState.TEST: SessionKind.PRACTICE,
    E.SessionState.QUALIFY: SessionKind.QUALIFY,
    E.SessionState.FORMATION_LAP: SessionKind.RACE,
    E.SessionState.RACE: SessionKind.RACE,
    E.SessionState.TIME_ATTACK: SessionKind.TIME_ATTACK,
}

_PIT_MODE = {
    E.PitMode.NONE: PitMode.NONE,
    E.PitMode.DRIVING_INTO_PITS: PitMode.ENTERING,
    E.PitMode.IN_PIT: PitMode.STOPPED,
    E.PitMode.DRIVING_OUT_OF_PITS: PitMode.EXITING,
    E.PitMode.IN_GARAGE: PitMode.GARAGE,
    E.PitMode.DRIVING_OUT_OF_GARAGE: PitMode.EXITING,
}

_FLAG = {
    E.FlagColour.NONE: Flag.NONE,
    E.FlagColour.GREEN: Flag.GREEN,
    E.FlagColour.BLUE: Flag.BLUE,
    E.FlagColour.WHITE_SLOW_CAR: Flag.WHITE,
    E.FlagColour.WHITE_FINAL_LAP: Flag.WHITE,
    E.FlagColour.RED: Flag.RED,
    E.FlagColour.YELLOW: Flag.YELLOW,
    E.FlagColour.DOUBLE_YELLOW: Flag.DOUBLE_YELLOW,
    E.FlagColour.BLACK_AND_WHITE: Flag.BLACK_WHITE,
    E.FlagColour.BLACK_ORANGE_CIRCLE: Flag.MEATBALL,
    E.FlagColour.BLACK: Flag.BLACK,
    E.FlagColour.CHEQUERED: Flag.CHEQUERED,
}

_FLAG_REASON = {
    E.FlagReason.SOLO_CRASH: "batida_individual",
    E.FlagReason.VEHICLE_CRASH: "batida_entre_carros",
    E.FlagReason.VEHICLE_OBSTRUCTION: "carro_obstruindo",
}

_CRASH = {
    E.CrashState.OFFTRACK: "fora_da_pista",
    E.CrashState.LARGE_PROP: "bateu_em_objeto",
    E.CrashState.SPINNING: "rodando",
    E.CrashState.ROLLING: "capotando",
}

_YELLOW_ACTIVE = {
    E.YellowFlagState.PENDING, E.YellowFlagState.PITS_CLOSED, E.YellowFlagState.PIT_LEAD_LAP,
    E.YellowFlagState.PITS_OPEN, E.YellowFlagState.PITS_OPEN2, E.YellowFlagState.LAST_LAP,
    E.YellowFlagState.RESUME, E.YellowFlagState.RACE_HALT,
}

_PIT_REQUESTS = {E.PitSchedule.PLAYER_REQUESTED, E.PitSchedule.DAMAGE_REQUESTED, E.PitSchedule.MANDATORY}

_IN_CAR_STATES = {E.GameState.INGAME_PLAYING, E.GameState.INGAME_INMENU_TIME_TICKING}


DESGASTE_NA_HUD = 2.0
IA_PNEU_C = 80.0


def text(raw) -> str:
    if not isinstance(raw, bytes):
        raw = raw.value
    return raw.split(b"\0", 1)[0].decode("utf-8", errors="replace").strip()


def _comprimento(value: float) -> float | None:
    v = pos_or_none(value)
    return v if v is not None and v <= 100_000 else None


def pos_or_none(value: float) -> float | None:
    return float(value) if value > 0 else None


def pressure_kpa(value: float) -> float | None:
    return float(value) if value > 0 else None


def _car_status(race_state: int, pit_mode: int) -> CarStatus:
    rs = E.enum_or_raw(E.RaceState, race_state)
    if rs == E.RaceState.FINISHED:
        return CarStatus.FINISHED
    if rs in (E.RaceState.DNF, E.RaceState.RETIRED):
        return CarStatus.DNF
    if rs == E.RaceState.DISQUALIFIED:
        return CarStatus.DQ
    pm = E.enum_or_raw(E.PitMode, pit_mode)
    if pm in (E.PitMode.IN_GARAGE, E.PitMode.DRIVING_OUT_OF_GARAGE):
        return CarStatus.IN_GARAGE
    if pm in (E.PitMode.DRIVING_INTO_PITS, E.PitMode.IN_PIT, E.PitMode.DRIVING_OUT_OF_PITS):
        return CarStatus.IN_PIT_LANE
    if rs in (E.RaceState.RACING, E.RaceState.NOT_STARTED):
        return CarStatus.RACING
    return CarStatus.UNKNOWN


def _session_phase(sm: SharedMemory) -> SessionPhase:
    game = E.enum_or_raw(E.GameState, sm.mGameState)
    if game in (E.GameState.EXITED, E.GameState.FRONT_END, E.GameState.FRONT_END_REPLAY):
        return SessionPhase.MENU
    if game == E.GameState.INGAME_RESTARTING:
        return SessionPhase.RESTARTING
    session = E.enum_or_raw(E.SessionState, sm.mSessionState)
    if session == E.SessionState.FORMATION_LAP:
        return SessionPhase.FORMATION
    if E.enum_or_raw(E.PitMode, sm.mPitMode) == E.PitMode.IN_GARAGE:
        return SessionPhase.GARAGE
    race = E.enum_or_raw(E.RaceState, sm.mRaceState)
    if race == E.RaceState.NOT_STARTED:
        return SessionPhase.COUNTDOWN
    if race == E.RaceState.RACING:
        return SessionPhase.GREEN
    if race in (E.RaceState.FINISHED, E.RaceState.DNF, E.RaceState.RETIRED, E.RaceState.DISQUALIFIED):
        return SessionPhase.CHEQUERED
    return SessionPhase.UNKNOWN


def _desgaste(sm: SharedMemory, i: int) -> float:
    com_a_ia = all(sm.mTyreTemp[k] == IA_PNEU_C for k in range(4))
    return min(max(float(sm.mTyreWear[i]) * (1.0 if com_a_ia else DESGASTE_NA_HUD), 0.0), 1.0)


def _tyre(sm: SharedMemory, i: int) -> TyreState:
    flags = E.TyreFlags(sm.mTyreFlags[i] & 0x7)
    left_wheel = i in (0, 2)
    t_left = pos_or_none(sm.mTyreTempLeft[i])
    t_right = pos_or_none(sm.mTyreTempRight[i])
    terrain = E.enum_or_raw(E.Terrain, sm.mTerrain[i])
    carcass_k = sm.mTyreCarcassTemp[i]
    return TyreState(
        temp_c=pos_or_none(sm.mTyreTemp[i]),
        temp_inner_c=t_right if left_wheel else t_left,
        temp_mid_c=pos_or_none(sm.mTyreTempCenter[i]),
        temp_outer_c=t_left if left_wheel else t_right,
        carcass_c=(carcass_k - 273.15) if carcass_k > 0 else None,
        wear=_desgaste(sm, i),
        pressure_kpa=pressure_kpa(sm.mAirPressure[i]),
        compound=text(sm.mTyreCompound[i]) or None,
        attached=bool(flags & E.TyreFlags.ATTACHED),
        inflated=bool(flags & E.TyreFlags.INFLATED),
        on_ground=bool(flags & E.TyreFlags.IS_ON_GROUND),
        terrain=terrain.name if isinstance(terrain, E.Terrain) else str(terrain),
        rps=float(sm.mTyreRPS[i]),
    )


def track_display_name(location: str, variation: str) -> str:
    location, variation = location.strip(), variation.strip()
    if not location or not variation:
        return location or variation
    if variation.casefold().startswith(location.casefold()):
        return variation
    return f"{location} {variation}"


class _Me:
    name: str | None = None
    provisional: str | None = None
    sessao: tuple | None = None


_me = _Me()


def reset_identity() -> None:
    _me.name = _me.provisional = None
    _me.sessao = None
    _ids.clear()


def _nova_sessao(sm: SharedMemory) -> None:
    chave = (text(sm.mTrackLocation), text(sm.mTrackVariation), int(sm.mSessionState))
    if chave != _me.sessao:
        _me.name = _me.provisional = None
        _me.sessao = chave
        _ids.clear()


_ids: dict[str, int] = {}
_SEM_NOME = 1000


def _stable_ids(sm: SharedMemory, n: int) -> list[int]:
    out, usados = [], set()
    for i in range(n):
        nome = text(sm.mParticipantInfo[i].mName)
        sid = _ids.get(nome) if nome else None
        if nome and sid is None:
            sid = _ids[nome] = len(_ids)
        if sid is None or sid in usados:
            sid = _SEM_NOME + i
        usados.add(sid)
        out.append(sid)
    return out


def _own_index(sm: SharedMemory, n: int, viewed: int, game_state) -> tuple[int, str | None]:
    viewed_name = text(sm.mParticipantInfo[viewed].mName)
    if (_me.name is None and game_state == E.GameState.INGAME_PLAYING and viewed_name
            and sm.mRaceStates[viewed] != E.RaceState.FINISHED):
        _me.name = viewed_name
        return viewed, None
    me = _me.name or _me.provisional
    if me is None:
        _me.provisional = viewed_name or None
        return viewed, None
    if viewed_name == me:
        return viewed, None
    for i in range(n):
        p = sm.mParticipantInfo[i]
        if p.mIsActive and text(p.mName) == me:
            return i, viewed_name
    return viewed, None


def convert_raw(raw: bytes, t: float) -> TelemetryFrame | None:
    return convert(SharedMemory.from_buffer_copy(raw), t)


def convert(sm: SharedMemory, t: float) -> TelemetryFrame | None:
    game_state = E.enum_or_raw(E.GameState, sm.mGameState)
    n = min(max(sm.mNumParticipants, 0), E.STORED_PARTICIPANTS_MAX)
    if game_state == E.GameState.EXITED or n == 0:
        return None
    if game_state in (E.GameState.INGAME_REPLAY, E.GameState.FRONT_END_REPLAY):
        return None

    viewed = sm.mViewedParticipantIndex if 0 <= sm.mViewedParticipantIndex < n else 0
    _nova_sessao(sm)
    player_index, spectating = _own_index(sm, n, viewed, game_state)
    session_state = E.enum_or_raw(E.SessionState, sm.mSessionState)

    laps_total = int(sm.mLapsInEvent) or None
    time_total = float(sm.mSessionDuration) if sm.mSessionDuration > 0 and not laps_total else None
    session = SessionInfo(
        kind=_SESSION_KIND.get(session_state, SessionKind.UNKNOWN),
        phase=_session_phase(sm),
        laps_total=laps_total,
        time_total=time_total,
        time_remaining=float(sm.mEventTimeRemaining) if sm.mEventTimeRemaining >= 0 else None,
        extra_laps_after_time=max(int(sm.mSessionAdditionalLaps), 0),
        track_id=f"{text(sm.mTrackLocation)}:{text(sm.mTrackVariation)}",
        track_name=track_display_name(text(sm.mTranslatedTrackLocation), text(sm.mTranslatedTrackVariation)),
        track_length=_comprimento(sm.mTrackLength),
        num_sectors=sm.mNumSectors if sm.mNumSectors > 0 else 3,
        is_private=bool(sm.mSessionIsPrivate),
    )

    cars: list[CarState] = []
    ids = _stable_ids(sm, n)
    esperando_a_volta = (E.enum_or_raw(E.SessionState, sm.mSessionState) == E.SessionState.TIME_ATTACK
                         and sm.mCurrentTime < 0)
    for i in range(n):
        p = sm.mParticipantInfo[i]
        if not p.mIsActive:
            continue
        is_player = i == player_index
        cars.append(CarState(
            index=ids[i],
            name=text(p.mName),
            car_name=text(sm.mCarNames[i]),
            car_class=text(sm.mCarClassNames[i]),
            is_player=is_player,
            position=int(p.mRacePosition) or None,
            laps_completed=int(p.mLapsCompleted),
            current_lap=int(p.mCurrentLap),
            lap_distance=float(p.mCurrentLapDistance) if p.mCurrentLapDistance >= 0 else None,
            sector=int(p.mCurrentSector) + 1 if p.mCurrentSector >= 0 else None,
            status=_car_status(sm.mRaceStates[i], sm.mPitModes[i]),
            pit_mode=_PIT_MODE.get(E.enum_or_raw(E.PitMode, sm.mPitModes[i]), PitMode.NONE),
            last_lap=pos_or_none(sm.mLastLapTimes[i]),
            best_lap=pos_or_none(sm.mFastestLapTimes[i]),
            current_sectors=(
                pos_or_none(sm.mCurrentSector1Times[i]),
                pos_or_none(sm.mCurrentSector2Times[i]),
                pos_or_none(sm.mCurrentSector3Times[i]),
            ),
            best_sectors=(
                pos_or_none(sm.mFastestSector1Times[i]),
                pos_or_none(sm.mFastestSector2Times[i]),
                pos_or_none(sm.mFastestSector3Times[i]),
            ),
            lap_invalid=bool(sm.mLapsInvalidated[i]) and not (is_player and esperando_a_volta),
            speed=float(sm.mSpeeds[i]),
            nationality=int(sm.mNationalities[i]),
            tyre_compound=text(sm.mTyreCompound[0]) or None if is_player else None,
            world_pos=tuple(p.mWorldPosition),
            heading=float(sm.mOrientations[i][1]) + math.pi,
        ))

    car_flags = E.CarFlags(sm.mCarFlags & 0xFF)
    crash = E.enum_or_raw(E.CrashState, sm.mCrashState)
    capacity = pos_or_none(sm.mFuelCapacity)
    car = PlayerTelemetry(
        speed=float(sm.mSpeed),
        rpm=float(sm.mRpm),
        max_rpm=pos_or_none(sm.mMaxRPM),
        gear=int(sm.mGear),
        throttle=float(sm.mThrottle),
        throttle_pedal=float(sm.mUnfilteredThrottle),
        lap_time=float(sm.mCurrentTime) if sm.mCurrentTime >= 0 else None,
        brake=float(sm.mBrake),
        clutch=float(sm.mClutch),
        clutch_pedal=float(sm.mUnfilteredClutch),
        steering=float(sm.mSteering),
        yaw_rate=float(sm.mAngularVelocity[1]),
        local_velocity=(float(sm.mLocalVelocity[0]), -float(sm.mLocalVelocity[2])),
        fuel_l=(sm.mFuelLevel * capacity) if capacity else None,
        fuel_capacity_l=capacity,
        tyres=tuple(_tyre(sm, i) for i in range(E.TYRE_MAX)),
        brakes_temp_c=tuple(float(x) for x in sm.mBrakeTempCelsius),
        damage=DamageState(
            aero=float(sm.mAeroDamage),
            engine=float(sm.mEngineDamage),
            suspension=tuple(float(x) for x in sm.mSuspensionDamage),
            brakes=tuple(float(x) for x in sm.mBrakeDamage),
            crash=_CRASH.get(crash),
        ),
        engine_running=bool(car_flags & E.CarFlags.ENGINE_ACTIVE),
        pit_limiter=bool(car_flags & E.CarFlags.SPEED_LIMITER),
        pit_requested=E.enum_or_raw(E.PitSchedule, sm.mPitSchedule) in _PIT_REQUESTS,
        abs_active=bool(sm.mAntiLockActive),
        brake_bias=float(sm.mBrakeBias) if sm.mBrakeBias >= 0 else None,
        tc_setting=sm.mTractionControlSetting if sm.mTractionControlSetting >= 0 else None,
        abs_setting=sm.mAntiLockSetting if sm.mAntiLockSetting >= 0 else None,
        last_collision_magnitude=float(sm.mLastOpponentCollisionMagnitude),
        last_collision_index=ids[sm.mLastOpponentCollisionIndex] if 0 <= sm.mLastOpponentCollisionIndex < n else None,
        odometer_km=pos_or_none(sm.mOdometerKM),
        split_ahead_s=pos_or_none(sm.mSplitTimeAhead),
        split_behind_s=pos_or_none(sm.mSplitTimeBehind),
    )

    yellow = E.enum_or_raw(E.YellowFlagState, sm.mYellowFlagState)
    flags = FlagState(
        player=_FLAG.get(E.enum_or_raw(E.FlagColour, sm.mHighestFlagColour), Flag.NONE),
        reason=_FLAG_REASON.get(E.enum_or_raw(E.FlagReason, sm.mHighestFlagReason)),
        full_course_yellow=yellow in _YELLOW_ACTIVE,
        safety_car_phase=yellow.name.lower() if yellow in _YELLOW_ACTIVE else None,
    )

    schedule = E.enum_or_raw(E.PitSchedule, sm.mPitSchedule)
    penalties = PenaltyState(
        drive_through=schedule == E.PitSchedule.DRIVE_THROUGH,
        stop_go=schedule == E.PitSchedule.STOP_GO,
        track_limit_warning_now=E.enum_or_raw(E.FlagColour, sm.mHighestFlagColour) == E.FlagColour.BLACK_AND_WHITE,
    )

    weather = WeatherState(
        air_c=float(sm.mAmbientTemperature),
        track_c=float(sm.mTrackTemperature),
        rain=float(sm.mRainDensity),
        snow=float(sm.mSnowDensity),
        wind_mps=float(sm.mWindSpeed),
    )

    frame = TelemetryFrame(
        game=GAME_ID,
        t=t,
        session=session,
        player_index=player_index,
        cars=cars,
        car=car,
        flags=flags,
        penalties=penalties,
        weather=weather,
        capabilities=CAPABILITIES,
        in_car=game_state in _IN_CAR_STATES and spectating is None,
        paused=game_state == E.GameState.INGAME_PAUSED,
        menu_open=game_state == E.GameState.INGAME_INMENU_TIME_TICKING,
        spectating=spectating,
    )
    limpar(frame)
    return frame
