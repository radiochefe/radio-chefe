from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from radiochefe.core.arquivo import gravar_inteiro
from radiochefe.state import events as ev
from radiochefe.state import field, parada
from radiochefe.state.day_clock import DayClock
from radiochefe.telemetry.model import (
    CarState,
    Flag,
    PitMode,
    SessionKind,
    SessionPhase,
    TelemetryFrame,
)
from radiochefe.tracks import entrada_box

TIME_TRIAL_VALE_S = 3600.0
LAP_TIME_DELAY_S = 1.5
CONTADOR_S = 1.0
CONTATO_MESMO_S = 2.0


@dataclass
class Contato:
    t: float
    t_fim: float
    nome: str
    volta: int
    forca: float

STRAIGHT_STEER_MAX = 0.12
STRAIGHT_THROTTLE_MIN = 0.85
STRAIGHT_HOLD_S = 1.0
BATTLE_GAP_S = 1.0
PLAYER_STOPPED_SPEED = 4.0
SPIN_YAW_RATE = 0.8
OFFTRACK_SLOW_SPEED = 25.0
PLAYER_CAUSED_WINDOW_S = 8.0


DAMAGE_MIN_STEP = 0.01
HARD_HIT_AERO = 0.12
LADO_MIN_AERO = 0.08
ASA_CAIU = 1 / 3
LADO_CLARO = 1.5
HARD_HIT_SUSP = 0.15
HARD_HIT_ENGINE = 0.08
IMPACT_ACCEL = 6.0


TL_DEBOUNCE_S = 5.0
GAP_MINIMO_S = 0.05
GAP_LONGE_M = 500.0
NEARBY_M = 40.0
PAUSE_GAP_S = 1.0
TYRE_BOUND_MARGIN_S = 3.0


@dataclass(slots=True)
class LapRecord:
    number: int
    end_t: float
    time: float | None
    fuel_used: float | None
    valid: bool
    pit: bool
    green: bool
    first: bool
    top_speed: float | None = None
    sectors: tuple[float | None, ...] = ()
    damaged: bool = False
    wear: float | None = None
    wear_avg: float | None = None
    full_throttle: float | None = None
    stopped: bool = False
    wot_per_rev: float | None = None
    partial: bool = False
    rain: float = 0.0
    wet: bool = False
    eco: bool = False


VOLTA_CALMA = 1.06
MAPA_ALTO = 0.98
PISTA_GRANDE_M = 10_000.0
WOT_MIN_S = 20.0
WOT_WINDOW_S = 30.0
CAP_WINDOW_S = 5.0
DEFAULT_PIT_ENTRY_FRACTION = 0.85
TYRE_CHANGED_DROP = 0.008
DEFAULT_PIT_LOSS_S = 25.0
GUIA_LONGA_S = 4.0
GUIA_MIN_S = 2.0
SOLTOU_S = 0.5
FORMATION_END_WARN_M = 700.0
VAGA_DO_GRID_M = 8.0
SOLTO_LONGE_M = 250.0
GRID_APRESENTACAO_M = 100.0
GRID_STILL_S = 1.0
DEFAULT_BOX_BRAKE_LEAD_M = 30.0
RACE_PACE_FACTOR = 1.02
PACE_LAPS = 5
PACE_OUTLIER = 1.04
PACE_LAPS_CHUVA = 3
PACE_OUTLIER_CHUVA = 1.15
CHOVEU_ACIMA = 0.1
SC_TEMPO = 0.5
SC_ECONOMIA, SC_ECONOMIA_MAXIMA = 0.10, 0.45
SC_MEDE_M, SC_TRECHO_M = 3000.0, 1000.0
SC_FILA_MS = 36.0
SC_MS = 30.0
RITMO_PIOR_MAX = 1.03
VOLTA_DUVIDOSA = 0.35
CHUVA_FORTE, TROCA_NA_CHUVA_S = 0.28, 400.0
TROCA_MINIMA_S = 10.0
PIT_LANE_MINIMO_S = 12.0
SC_ABRE_S, SC_ABERTO_S, SC_TARDE = 30.0, 120.0, 0.8
SC_ABRE_ONDE = {"Interlagos": 0.09, "Silverstone": 0.91, "Cascais": 0.94, "ImolaAMS2": 0.91, "La_Sarthe": 0.99}
SC_ABRE_PADRAO = 0.95
VAGAS_NO_GRID = 0.6
SEM_GASTAR_M = 1500.0
MEDIDO_NA_SALA_S = 45 * 60
CONFERE_1X = 1.3
CONSUMO_IGUAL = (0.65, 1.5)
MOLHADA_ACIMA = 0.28
MOLHADA_VOLTOU = 1.05
CHUVA_RITMO = 1.10
CHUVA_CONSUMO = 0.97
CHUVA_VOLTAS_MIN = 3
CHUVA_APRENDE = 1.05


DT_APAGA_S = 5.0
RAIO_GIRO2 = 1.7
RODANDO_RAD_S = 1.0
PONTA_M = 1.2


def _tranco(a: tuple, b: tuple, rodando: bool) -> tuple[float, float, float, float]:
    (t0, _v0, (x0, f0), rumo0, giro0), (t1, _v1, (x1, f1), rumo1, giro1) = a, b
    if rodando and rumo0 is not None and rumo1 is not None:
        ang = rumo1 - rumo0
        x1, f1 = x1 * math.cos(ang) - f1 * math.sin(ang), x1 * math.sin(ang) + f1 * math.cos(ang)
    giro = giro1 - giro0 if rodando and giro0 is not None and giro1 is not None else 0.0
    return t1 - t0, x1 - x0, f1 - f0, giro


def pace_of(times: list[float], chuva: bool = False) -> float | None:
    vals = [t for t in times if t and t > 0][-(PACE_LAPS_CHUVA if chuva else PACE_LAPS):]
    if not vals:
        return None
    if chuva:
        med = sorted(vals)[len(vals) // 2]
        kept = sorted(t for t in vals if t <= med * PACE_OUTLIER_CHUVA)
        meio = len(kept) // 2
        return kept[meio] if len(kept) % 2 else (kept[meio - 1] + kept[meio]) / 2
    best = min(vals)
    kept = sorted(t for t in vals if t <= best * PACE_OUTLIER)
    return kept[len(kept) // 2]


def sem_extremos(vals: list[float]) -> list[float]:
    v = [x for x in vals if x and x > 0]
    if len(v) >= 3:
        med = sorted(v)[len(v) // 2]
        return [x for x in v if 0.6 * med <= x <= 1.3 * med]
    if len(v) == 2 and max(v) > 1.4 * min(v):
        return [min(v)]
    return v


DRIVE_THROUGH_NAO_PAGO_S = 21.0


class RaceContext:
    def __init__(self) -> None:
        self.frame: TelemetryFrame | None = None
        self.mapa_nivel: float | None = None
        self.economizou = False
        self.track_limit_max: float | None = None
        self.pit_entry_by_track: dict[str, float] = {}
        self.reference_by_track_car: dict[tuple[str, str], dict[str, float]] = {}
        self.ritmo_by_track_car: dict[tuple[str, str], float] = {}
        from radiochefe.vision.session_rules import SessionRules

        self.session_rules = SessionRules()
        self._linha: dict[str, tuple[float, float]] = {}
        self.box_obs_by_track: dict[str, dict[int, float]] = {}
        self.box_brake_leads: list[float] = []
        self.refuel_rates_by_class: dict[str, list[float]] = {}
        self.tyre_change_s_by_class: dict[str, float] = {}
        self.trocas_by_class: dict[str, list[float]] = {}
        self.tyre_normal_by_class: dict[str, list[float]] = {}
        self.pit_lane_loss_by_track: dict[str, list[float]] = {}
        self.fuel_by_track_car: dict[str, list[float]] = {}
        self.wet_by_car: dict[str, list[list[float]]] = {}
        self.fuel_dist_by_track_car: dict[str, list[float]] = {}
        self._sem_gastar: dict[str, tuple[float, float]] = {}
        self._andou_aqui: dict[str, list[float]] = {}
        self.consumo_normal: dict[str, float] = {}
        self.consumo_em: dict[str, float] = {}
        self.mapa_baixo_por_carro: dict[str, list[list[float]]] = {}
        self.economia_sc_por_carro: dict[str, float] = {}
        self._fd_prev: tuple[float, float] | None = None
        self.track_lengths: dict[str, float] = {}
        self.records: dict[str, float] = {}
        self.fuel_estimated = False
        self.learned_path: Path | None = None
        self.class_best_by_track: dict[str, dict[str, float]] = {}
        self._class_best_t = -1e9
        self.garage_box: dict[str, tuple[float, str]] = {}
        self._time_trials: dict[tuple, tuple] = {}
        self._tt_indice = 0
        self._reset_state()

    def reference(self) -> dict[str, float] | None:
        f, p = self.frame, self.player
        if not f or not p:
            return None
        return self.reference_by_track_car.get((f.session.track_id, p.car_name))

    def pit_entry_distance(self) -> tuple[float | None, bool]:
        f = self.frame
        if not f or not f.session.track_length:
            return None, False
        known = self.pit_entry_by_track.get(f.session.track_id) or entrada_box.linha(f.session.track_id)
        if known is not None:
            return known, True
        return DEFAULT_PIT_ENTRY_FRACTION * f.session.track_length, False

    def laps_to_next_pit_entry(self) -> float | None:
        f, p = self.frame, self.player
        entry, _ = self.pit_entry_distance()
        if not f or not p or entry is None or p.lap_distance is None:
            return None
        length = f.session.track_length
        d = p.lap_distance
        dist = entry - d if d < entry else entry + length - d
        return dist / length

    def _reset_state(self) -> None:
        self.session_key: tuple | None = None
        self.tt_anterior: LapRecord | None = None
        self.contatos: list[Contato] = []
        self._toque_antes: float | None = None
        self.prev: TelemetryFrame | None = None
        self.laps: list[LapRecord] = []
        self.race_start_t: float | None = None
        self.sc_previsto = 0.0
        self.start_position: int | None = None
        self.finished = False
        self.retired = False
        self._engrossou_t: float | None = None
        self._paradas_antes_da_chuva: dict[int, int] = {}
        self.choveu = False
        self.grid_announced = False
        self._formation_seen = False
        self._soltou_a: float | None = None
        self._formation_m = 0.0
        self._grid_still_t: float | None = None
        self.track_limits = 0
        self.minhas_paradas: list[int] = []
        self._volta_da_parada = 0
        self.stops_done = 0
        self.fuel_at_lap_start: float | None = None
        self._pela_metade = False
        self._lap_fuel_added = 0.0
        self._sc_volta_lider: int | None = None
        self._sc_aberto: tuple[float, float | None] | None = None
        self._sc_verde: int | None = None
        self._sc_trecho: tuple[float, float, float] | None = None
        self._sc_medido = [0.0, 0.0]
        self._sc_volta: int | None = None
        self._consumo_outro: list[float] = []
        self.fuel_at_race_start: float | None = None
        self._lap_rain = 0.0
        self.track_temp_at_start: float | None = None
        self.day = DayClock()
        self.lap_invalid = False
        self.lap_pit = False
        self.lap_green = True
        self._pending_laps: list[LapRecord] = []
        self._speed_hist: deque[tuple] = deque(maxlen=8)
        self._last_damage_t: float | None = None
        self._lap_top = 0.0
        self._lap_stopped = False
        self._cruzou: tuple[float, float | None] | None = None
        self._lap_ft = [0, 0]
        self._sector_times: list[float | None] = [None, None, None]
        self._dmg_prev: tuple | None = None
        self.damaged_since_lap: int | None = None
        self.damage_direction: str | None = None
        self.start_class_position: int | None = None
        self._last_tl_t = -1e9
        self.penalties: dict[str, float] = {}
        self.time_penalty_s = 0.0
        self.damage_zones: list[str] = []
        self.asa_caiu = False
        self.rival_lap_tops: dict[int, list[float]] = {}
        self._rival_top_now: dict[int, float] = {}
        self._rival_laps_prev: dict[int, int] = {}
        self._pit_enter_t: float | None = None
        self._pit_stop_t: float | None = None
        self._pit_parado = 0.0
        self._pit_pausa = 0.0
        self._pit_fuel_in: float | None = None
        self._pit_compound_in: tuple[str | None, ...] = ()
        self._dt_active = False
        self._dt_suspended = False
        self._dt_check_at: float | None = None
        self._saiu_do_pit_t: float | None = None
        self.dt_received_lap: int | None = None
        self._stopped_t: float | None = None
        self._straight_since: float | None = None
        self._saw_time_left = False
        self.leader_target_laps: int | None = None
        self.rival_laps: dict[int, list[tuple[int, float, bool]]] = {}
        self.voltas_na_fila: dict[int, set[int]] = {}
        self._rival_pending: dict[int, tuple[float, int, bool]] = {}
        self._rival_lap_pit: dict[int, bool] = {}
        self.tyre_stops: list[int] = []
        self._pit_wear_in: tuple[float | None, ...] | None = None
        self._pit_tanque: list[float] | None = None
        self._pit_dano: list[dict[str, float]] = [{}, {}]
        self._pit_metros: list[float | None] | None = None
        self.tyre_set_start_lap = 0
        self.tyre_set_wear0 = 0.0
        self._box_approach: list[tuple[float, float, float]] = []
        self.jogo_guia = False
        self.jogo_solta_ja = False
        self._solto = False
        self._anda_t: float | None = None
        self._guia_t = 0.0
        self._grid_apresentacao: dict[int, int] = {}
        self._grid_apresentacao_classe: int | None = None
        self._grid_parado: dict[int, int] = {}
        self._grid_parado_classe: int | None = None
        self.grid_positions: dict[int, int] = {}
        self._stop_fuel: list[tuple[float, float, float]] = []
        self.cor_hud: tuple[float, tuple[float, ...]] | None = None
        self.asas_hud: tuple[float, tuple[float, float]] | None = None
        self.asas_numeros: tuple[float, tuple] | None = None
        self.anotados: list[str] = []
        self.cars_stopped: set[int] = set()
        self._rival_entrou: dict[int, int] = {}
        self.rival_stops: dict[int, list[int]] = {}
        self.pit_losses: list[float] = []
        self.my_box_seen: float | None = None
        self.joined_late = False
        self.lap_cross: dict[int, tuple[int, float]] = {}
        self.car_stops: dict[int, list[int]] = {}
        self._andou: set[int] = set()
        self.best_sector_any: dict[int, list[float | None]] = {}
        self.best_lap_sectors: dict[int, list[float]] = {}
        self.car_lap_sectors: dict[int, dict[int, list]] = {}
        self._sector_prev: dict[int, tuple[int, bool, bool]] = {}
        self._sector_pending: dict[int, list] = {}
        self._cross_prev: dict[int, int] = {}
        self._in_pit: dict[int, bool] = {}
        self._car_done: set[int] = set()
        self._finished_seen: dict[int, float] = {}
        self.my_name: str | None = None
        self.fuel_at_join: float | None = None
        self.laps_at_join: int | None = None
        self._lap_wot = [0.0, 0.0, 0.0]
        self._wot_win: deque[tuple[float, float, float]] = deque()
        self._cap_win: deque[tuple[float, float]] = deque()
        self.wot_seconds = 0.0

    @property
    def player(self) -> CarState | None:
        return self.frame.player if self.frame else None

    @property
    def over(self) -> bool:
        return self.finished or self.retired

    @property
    def in_race(self) -> bool:
        f = self.frame
        return bool(f and f.session.kind is SessionKind.RACE and f.session.phase is SessionPhase.GREEN
                    and not self.finished)

    @property
    def laps_completed(self) -> int:
        p = self.player
        return p.laps_completed if p else 0

    def lap_fraction(self) -> float:
        f, p = self.frame, self.player
        if not f or not p or not f.session.track_length or p.lap_distance is None:
            return 0.0
        return min(max(p.lap_distance / f.session.track_length, 0.0), 1.0)

    def seconds_since_race_start(self) -> float | None:
        if self.race_start_t is None or self.frame is None:
            return None
        return self.frame.t - self.race_start_t

    def on_straight(self) -> bool:
        return self._straight_since is not None and self.frame is not None and \
            self.frame.t - self._straight_since >= STRAIGHT_HOLD_S

    def drive_through_pending(self) -> bool:
        return self._dt_active or self._dt_suspended

    def punicao_no_fim(self) -> float:
        return self.time_penalty_s + (DRIVE_THROUGH_NAO_PAGO_S if self.drive_through_pending() else 0.0)

    def pagando_drive_through(self) -> bool:
        if self.player is None or self.frame is None or self.player.pit_mode is not PitMode.NONE:
            return True
        return self._dt_check_at is not None or (
            self._saiu_do_pit_t is not None and self.frame.t - self._saiu_do_pit_t <= DT_APAGA_S)

    def player_stopped_recently(self, window: float = PLAYER_CAUSED_WINDOW_S) -> bool:
        return self._stopped_t is not None and self.frame is not None and self.frame.t - self._stopped_t <= window

    def gaps(self) -> tuple[float | None, float | None]:
        f, p = self.frame, self.player
        if not f or not p or not p.position or not f.session.track_length or p.lap_distance is None:
            return None, None
        length = f.session.track_length
        my = p.laps_completed * length + p.lap_distance
        agora = max(f.car.speed, 20.0)
        voltas = sorted(lap.time for lap in self.laps[-5:] if lap.time and not lap.pit and lap.green)
        media = length / voltas[len(voltas) // 2] if voltas else None

        def segundos(metros: float) -> float:
            metros = max(metros, 0.0)
            return metros / (media if media and metros > GAP_LONGE_M else agora)

        ahead = behind = None
        front, back = field.class_neighbor(f, p, -1), field.class_neighbor(f, p, +1)
        if front is not None and front.lap_distance is not None:
            ahead = segundos(front.laps_completed * length + front.lap_distance - my)
        if back is not None and back.lap_distance is not None:
            behind = segundos(my - back.laps_completed * length - back.lap_distance)
        jogo, volta = f.car, (voltas[len(voltas) // 2] if voltas else 60.0)

        def do_jogo(medido: float | None, conta: float | None, viz: CarState, lado: int) -> float | None:
            if medido is None or conta is None or viz.position != p.position + lado:
                return conta
            if p.pit_mode is not PitMode.NONE or viz.pit_mode is not PitMode.NONE or abs(medido - conta) > volta / 2:
                return conta
            return medido

        if front is not None:
            ahead = do_jogo(jogo.split_ahead_s, ahead, front, -1)
        if back is not None:
            behind = do_jogo(jogo.split_behind_s, behind, back, +1)
        return ahead, behind

    def class_position(self, car: CarState | None = None) -> int | None:
        car = car or self.player
        return field.class_position(self.frame, car) if car else None

    def class_neighbor(self, offset: int) -> CarState | None:
        p = self.player
        return field.class_neighbor(self.frame, p, offset) if p else None

    def multiclass(self) -> bool:
        return field.is_multiclass(self.frame)

    def car_nearby(self, metres: float = NEARBY_M) -> bool:
        f, p = self.frame, self.player
        if not f or not p or p.lap_distance is None or not f.session.track_length:
            return False
        length = f.session.track_length
        for c in field.competitors(f):
            if c.is_player or c.lap_distance is None or c.pit_mode is not PitMode.NONE:
                continue
            d = abs(c.lap_distance - p.lap_distance)
            if min(d, length - d) < metres:
                return True
        return False

    def in_battle(self, gap_s: float = BATTLE_GAP_S) -> bool:
        if self.frame is not None and self.frame.session.kind is SessionKind.TIME_ATTACK:
            return False
        bandeira = self.frame.flags if self.frame is not None else None
        if bandeira is not None and bandeira.full_course_yellow and bandeira.safety_car_phase in ("pending", "pits_open"):
            return False
        ahead, behind = self.gaps()
        close = (ahead is not None and ahead < gap_s) or (behind is not None and behind < gap_s)
        return close or (self.multiclass() and self.car_nearby())

    def green_lap_records(self) -> list[LapRecord]:
        return [lap for lap in self.laps if not lap.pit and lap.green and not lap.first and lap.fuel_used]

    def avg_lap_time(self) -> float | None:
        tempos = [lap.time for lap in self.laps if lap.time and not lap.pit and lap.green and not lap.first]
        if not tempos:
            return None
        tempos.sort()
        return tempos[len(tempos) // 2]

    def fastest_lap_time(self) -> float | None:
        tempos = [lap.time for lap in self.laps if lap.time and not lap.pit]
        if not tempos:
            return None
        best = (self.reference() or {}).get("best_lap")
        if best and all(lap.first for lap in self.laps if lap.time and not lap.pit):
            tempos.append(best * RACE_PACE_FACTOR)
        return min(tempos)

    def my_pace(self) -> float | None:
        voltas = [(lap.number, lap.time) for lap in self.laps if lap.time and not lap.pit and lap.green and not lap.first]
        fila = sum(not lap.green for lap in self.laps[-PACE_LAPS:])
        return pace_of(self._recentes(voltas, self.laps_completed - fila), self.choveu)

    def car_pace(self, car: CarState) -> float | None:
        if car.is_player:
            return self.my_pace()
        lentas = self.voltas_na_fila.get(car.index, set())
        laps = [(n, t) for n, t, pit in self.rival_laps.get(car.index, []) if not pit and n > 1 and n not in lentas]
        return pace_of(self._recentes(laps, car.laps_completed - sum(n > car.laps_completed - PACE_LAPS for n in lentas)),
                       self.choveu)

    def _ritmo_ou(self, car: CarState | None) -> float | None:
        if car is not None and (ritmo := self.car_pace(car)) is not None:
            return ritmo
        if self.choveu and car is not None and self.frame is not None:
            classe = sorted(r for c in field.competitors(self.frame)
                            if c.race_class == car.race_class and c.index != car.index and (r := self.car_pace(c)))
            if len(classe) >= 3:
                return classe[len(classe) // 2]
            minhas = [lap.time for lap in self.laps if lap.time and not lap.pit and lap.green and not lap.first]
            if minhas:
                return pace_of(minhas, True)
        return self.fastest_lap_time()

    def _recentes(self, voltas: list[tuple[int, float]], feitas: int) -> list[float]:
        if not self.choveu:
            return [t for _, t in voltas]
        return [t for n, t in voltas if n > feitas - PACE_LAPS_CHUVA]

    def progress(self, car: CarState) -> float | None:
        f = self.frame
        if not f or not f.session.track_length or car.lap_distance is None:
            return None
        return car.laps_completed + min(max(car.lap_distance / f.session.track_length, 0.0), 0.999)

    def da_ia(self, car: CarState) -> bool:
        if field.da_ia(car.name):
            return True
        cars = self.frame.cars if self.frame else []
        return len(cars) > 1 and all(c.nationality == 0 for c in cars)

    def nome_de(self, car: CarState) -> str:
        return "" if self.da_ia(car) else field.spoken_name(car.name)

    def retardatario(self, lado: int, max_m: float = 800.0) -> tuple[float, CarState] | None:
        f, p, meu = self.frame, self.player, self.class_position()
        if (f is None or p is None or p.lap_distance is None or not f.session.track_length or not meu
                or f.session.kind is not SessionKind.RACE):
            return None
        pista, melhor, minhas = f.session.track_length, None, self.progress(p)
        for c in field.class_cars(f, p.car_class):
            pos, dele = self.class_position(c), self.progress(c)
            if c.is_player or not c.lap_distance or c.pit_mode is not PitMode.NONE or pos is None or (pos - meu) * lado < 0:
                continue
            if minhas is None or dele is None or (minhas - dele) * lado < 0.5:
                continue
            d = (c.lap_distance - p.lap_distance) * lado % pista
            if d <= max_m and (melhor is None or d < melhor[0]):
                melhor = (d, c)
        return melhor

    def leader(self) -> CarState | None:
        cars = [c for c in field.competitors(self.frame) if c.position]
        return min(cars, key=lambda c: c.position) if cars else None

    @staticmethod
    def _lap_margin(laps_ahead: float) -> float:
        return 0.03 + 0.005 * max(laps_ahead, 0.0)

    def voltas_de_sc(self) -> float:
        f, p = self.frame, self.player
        if not f or not p or self._sc_volta is None or f.session.kind is not SessionKind.RACE or self.race_start_t is None:
            return 0.0
        lider = self.leader()
        prog, meu = self.progress(lider) if lider is not None else None, self.progress(p)
        if (verde := self.volta_da_relargada()) is not None and prog is not None and meu is not None:
            atras = (prog - meu) % 1.0
            return max(verde - prog, 0.0) + (atras if atras < 0.25 else 0.0)
        return self._voltas_lentas(p.laps_completed, self.lap_fraction(), self._sc_volta)

    def _fase_do_sc(self, f: TelemetryFrame) -> None:
        fase = f.flags.safety_car_phase if f.flags.full_course_yellow else None
        if fase is None:
            self._sc_aberto = self._sc_verde = None
            return
        lider = self.leader()
        prog = self.progress(lider) if lider is not None else None
        if fase == "pits_open" and self._sc_aberto is None:
            self._sc_aberto = (f.t, f.session.time_remaining)
        elif fase in ("last_lap", "resume") and self._sc_verde is None and prog is not None:
            self._sc_verde = math.floor(prog + (0.1 if fase == "last_lap" else 0.0)) + 1

    def sc_abre_em(self) -> float | None:
        f, lider = self.frame, self.leader()
        prog = self.progress(lider) if lider is not None else None
        if (f is None or prog is None or not f.flags.full_course_yellow or f.flags.safety_car_phase != "pending"
                or not f.session.track_length):
            return None
        onde = SC_ABRE_ONDE.get((f.session.track_id or "").split(":")[0], SC_ABRE_PADRAO)
        return ((onde - prog) % 1.0) * (self._ritmo_ate_o_fim(lider) or f.session.track_length / 45.0)

    def acaba_no_sc(self) -> bool:
        f, lider = self.frame, self.leader()
        verde, ritmo = self.volta_da_relargada(), self._ritmo_ate_o_fim(lider)
        if f is None or lider is None or verde is None or not ritmo:
            return False
        fim = self._bandeirada(lider, ritmo) if not f.session.laps_total and self.leader_target_laps is None else None
        alvo = f.session.laps_total or self.leader_target_laps or (fim[0] if fim is not None else None)
        return alvo is not None and verde >= alvo

    def volta_da_relargada(self) -> float | None:
        f, lider = self.frame, self.leader()
        prog = self.progress(lider) if lider is not None else None
        fase = f.flags.safety_car_phase if f is not None and f.flags.full_course_yellow else None
        if self._sc_verde is not None:
            return self._sc_verde
        if f is None or prog is None or not f.session.track_length or fase not in ("pending", "pits_open"):
            return None
        falta = SC_ABERTO_S
        if fase == "pending":
            prog += (self.sc_abre_em() or 0.0) / (self._ritmo_ate_o_fim(lider) or f.session.track_length / 45.0)
        elif self._sc_aberto is not None:
            t0, resta = self._sc_aberto
            agora = f.session.time_remaining
            falta -= resta - agora if resta and agora else f.t - t0
        no_aviso = prog + max(falta, 0.0) * SC_MS / f.session.track_length
        return math.floor(no_aviso) + (2 if no_aviso % 1.0 > SC_TARDE else 1)

    def _voltas_lentas(self, feitas: int, parte: float, quando_entrou: int) -> float:
        resto = 1.0 - parte
        if self.frame is not None and self.frame.flags.safety_car_phase == "last_lap":
            return resto + 1.0 if resto < 0.1 else resto
        return min(max(quando_entrou + 2 - feitas - parte, resto), 1.0)

    def _tempo_do_sc(self, ritmo: float) -> float:
        pista = self.frame.session.track_length if self.frame else None
        return max(pista / SC_MS / ritmo - 1.0, 0.0) if pista and ritmo else SC_TEMPO

    def sc_do_lider(self, ritmo: float) -> float:
        lider = self.leader()
        prog = self.progress(lider) if lider is not None else None
        if prog is None or lider is None or self._sc_volta_lider is None or not self.voltas_de_sc():
            return 0.0
        if (verde := self.volta_da_relargada()) is not None:
            if self.frame is not None and self.frame.flags.safety_car_phase == "pending":
                prog += (self.sc_abre_em() or 0.0) / ritmo
            return max(verde - prog, 0.0) * self._tempo_do_sc(ritmo)
        lentas = self._voltas_lentas(lider.laps_completed, prog - lider.laps_completed, self._sc_volta_lider)
        return lentas * self._tempo_do_sc(ritmo)

    def _mede_gasto_na_fila(self, f: TelemetryFrame, p: CarState) -> None:
        volta, litros, onde = f.session.track_length, f.car.fuel_l, p.lap_distance
        if (f.session.kind is not SessionKind.RACE or not f.flags.full_course_yellow or p.pit_mode is not PitMode.NONE
                or not volta or not litros or onde is None):
            self._sc_trecho = None
            return
        m, antes = p.laps_completed * volta + onde, self._sc_trecho
        if antes is None or not -5.0 <= m - antes[1] <= 2 * SC_TRECHO_M or litros > antes[2] + 0.02:
            self._sc_trecho = (f.t, m, litros)
            return
        if m - antes[1] < SC_TRECHO_M:
            return
        self._sc_trecho = (f.t, m, litros)
        if f.t <= antes[0] or (m - antes[1]) / (f.t - antes[0]) > SC_FILA_MS:
            return
        self._sc_medido[0] += m - antes[1]
        self._sc_medido[1] += antes[2] - litros
        normais = sorted(r.fuel_used for r in self.laps if r.green and not r.pit and not r.first and r.fuel_used)
        if self._sc_medido[0] < SC_MEDE_M or not normais:
            return
        gasto = self._sc_medido[1] / self._sc_medido[0] * volta / normais[len(normais) // 2]
        self.economia_sc_por_carro[self._car_base(p.car_name or "")] = min(max(0.9 * (1.0 - gasto), 0.0), SC_ECONOMIA_MAXIMA)

    def economia_do_sc(self) -> float:
        lentas, lider, p = self.voltas_de_sc(), self.leader(), self.player
        if not lentas and self.frame is not None and not self.frame.flags.full_course_yellow:
            return self.sc_previsto
        if lentas and lider is not None and self.frame is not None and self.frame.flags.safety_car_phase == "pending":
            lentas = max(lentas - (self.sc_abre_em() or 0.0) / (self._ritmo_ate_o_fim(lider) or 90.0), 0.0)
        parte = self.economia_sc_por_carro.get(self._car_base(p.car_name or ""), SC_ECONOMIA) if p is not None else SC_ECONOMIA
        if not lentas or lider is None or p is None or lider.index == p.index:
            return parte * lentas
        dele, meu = self.progress(lider), self.progress(p)
        ritmo = self._ritmo_ate_o_fim(lider)
        atraso = self._tempo_do_sc(ritmo) if ritmo else SC_TEMPO
        if dele is None or meu is None or atraso <= 0:
            return parte * lentas
        ate_alcancar = ((dele - meu) % 1.0) * (1.0 + atraso) / atraso
        return parte * max(lentas - ate_alcancar, 0.0)

    def tempo_das_paradas(self, car: CarState, ritmo: float) -> float:
        f, p = self.frame, self.player
        if (f is None or p is None or f.session.laps_total or not f.session.time_remaining or self.joined_late
                or f.session.kind is not SessionKind.RACE or car.race_class != p.race_class):
            return 0.0
        r, cap, prog = self.session_rules, f.car.fuel_capacity_l, self.progress(car)
        gastos = sorted(x.fuel_used for x in self.laps if x.fuel_used and x.green and not x.pit and not x.first)
        uso = gastos[len(gastos) // 2] if gastos else self.known_fuel_per_lap() if self.medido_na_sala() else None
        precisa, litros = 1 if r.mandatory_pit else 0, 0.0
        if cap and uso and prog is not None and r.refuel_allowed is not False:
            total = prog + f.session.time_remaining / ritmo - 1.0
            litros = max(total * uso - cap, 0.0)
            precisa = max(precisa, math.ceil(litros / cap))
        fez = len(self.rival_stops.get(car.index, ())) if not car.is_player else self.stops_done
        falta = max(precisa - max(fez, 1 if car.index in self.cars_stopped else 0), 0)
        if car.pit_mode not in (PitMode.NONE, PitMode.ENTERING, PitMode.STOPPED):
            return 0.0
        taxas = sorted(self.refuel_rates_by_class.get(self._my_class(), []))
        parado = litros / precisa / taxas[len(taxas) // 2] if taxas and precisa else 0.0
        medida = self.pit_lane_loss()
        lane = PIT_LANE_MINIMO_S if medida is None else medida
        if car.pit_mode is PitMode.STOPPED and not car.is_player:
            return lane / 2 + TROCA_MINIMA_S / 2
        perde = falta * (lane + parado) * (0.5 if f.flags.full_course_yellow else 1.0)
        if self._engrossou_t is not None and f.t - self._engrossou_t < TROCA_NA_CHUVA_S \
                and (f.weather.rain or 0.0) >= CHUVA_FORTE and fez <= self._paradas_antes_da_chuva.get(car.index, 0):
            perde = max(perde, lane + self.tyre_change_s_by_class.get(p.car_class, TROCA_MINIMA_S))
        return perde

    def _chuva_engrossou(self, f: TelemetryFrame) -> None:
        chuva = f.weather.rain or 0.0
        if chuva < MOLHADA_ACIMA:
            self._engrossou_t, self._paradas_antes_da_chuva = None, {}
            return
        if not self._paradas_antes_da_chuva:
            self._paradas_antes_da_chuva = {c.index: self.stops_done if c.is_player else len(self.rival_stops.get(c.index, ()))
                                            for c in f.cars}
        if chuva >= CHUVA_FORTE and self._engrossou_t is None:
            self._engrossou_t = f.t

    def volta_duvidosa(self) -> bool:
        f, lider = self.frame, self.leader()
        ritmo = self._ritmo_ate_o_fim(lider)
        if f is None or lider is None or not ritmo or f.session.laps_total or f.flags.full_course_yellow:
            return False
        fim = self._bandeirada(lider, ritmo)
        return fim is not None and fim[2] % 1.0 < VOLTA_DUVIDOSA

    def _bandeirada(self, lider: CarState, ritmo: float) -> tuple[int, float, float] | None:
        s = self.frame.session if self.frame else None
        if s is None or not s.time_remaining or s.time_remaining <= 0:
            return None
        lentas, melhor = self.sc_do_lider(ritmo), None
        outros = [c for c in field.competitors(self.frame) if c.race_class == lider.race_class and c.index != lider.index]
        for c in [lider, *outros]:
            prog = self.progress(c)
            if prog is None:
                continue
            perde = self.tempo_das_paradas(c, ritmo)
            anda = max((s.time_remaining - perde) / ritmo - lentas, 0.0)
            if melhor is None or prog + anda > melhor[0] + 0.001:
                melhor = (prog + anda, anda, prog, perde)
            if c.index == lider.index and not perde:
                break
        if melhor is None:
            return None
        fim, anda, prog, perde = melhor
        alvo = math.floor(fim + self._lap_margin(anda)) + 1 + s.extra_laps_after_time
        return alvo, max(alvo - prog, 0.0) * ritmo + perde, fim

    def race_time_left(self) -> float | None:
        f, lead = self.frame, self.leader()
        if not f or not lead:
            return None
        prog = self.progress(lead)
        lap = self._ritmo_ate_o_fim(lead)
        if prog is None or not lap:
            return None
        s = f.session
        if s.laps_total:
            return max(s.laps_total - prog, 0.0) * lap
        target = self.leader_target_laps
        if target is None:
            fim = self._bandeirada(lead, lap)
            return fim[1] if fim is not None else None
        return max(target - prog, 0.0) * lap

    def quando_o_lider(self, volta: float, exato: bool = False) -> float | None:
        p, lider = self.player, self.leader()
        if p is None or lider is None or lider.is_player:
            return None
        meu, dele = self.progress(p), self.progress(lider)
        ritmo_dele, ritmo = self._ritmo_ate_o_fim(lider), self._ritmo_ate_o_fim(p)
        if meu is None or dele is None or not ritmo_dele or not ritmo or dele <= meu:
            return None
        faltam = max(volta - dele, 0.0)
        lentas = min(self.voltas_de_sc(), faltam)
        tempo = (faltam - lentas) * ritmo_dele
        if not exato:
            if lider.race_class == p.race_class:
                ritmo = min(ritmo, ritmo_dele * RITMO_PIOR_MAX)
            if faltam > 2 and not self.rival_stops.get(lider.index) and lider.index not in self.cars_stopped:
                tempo += (self.pit_lane_loss() or PIT_LANE_MINIMO_S) + TROCA_MINIMA_S
        return meu + lentas + tempo / ritmo

    def _minha_volta_final(self, total: int, mine: float, exato: bool) -> float:
        lider = self.leader()
        dele = self.progress(lider) if lider is not None else None
        if (self.frame is None or self.frame.session.kind is not SessionKind.RACE or self.race_start_t is None
                or lider is None or lider.is_player or dele is None or mine >= total):
            return total
        if dele >= total:
            return min(math.ceil(mine), total)
        if (fim := self.quando_o_lider(total, exato)) is None:
            return total
        fim += self._lap_margin(total - dele)
        if not exato and self.session_rules.scheduled_sc and all(x.green for x in self.laps):
            fim += (dele - mine) % 1.0
        return min(max(math.ceil(fim), math.ceil(mine)), total)

    def laps_remaining(self, exato: bool = False) -> float | None:
        f, p = self.frame, self.player
        if not f or not p:
            return None
        s = f.session
        mine = self.laps_completed + self.lap_fraction()
        if s.laps_total:
            return max(self._minha_volta_final(s.laps_total, mine, exato) - mine, 0.0)
        if exato and s.kind is not SessionKind.RACE and s.time_remaining:
            meu = p.best_lap or self._ritmo_ate_o_fim(p)
            return max(math.ceil(mine + s.time_remaining / meu) - mine, 0.0) if meu else None
        left = self.race_time_left()
        if left is None:
            return None
        lider = self.leader()
        lead_lap = self._ritmo_ate_o_fim(lider)
        fim = self._bandeirada(lider, lead_lap) if lider is not None and lead_lap and self.leader_target_laps is None else None
        if p.position == 1:
            if fim is not None:
                return max(fim[0] - mine, 0.0)
            return max(left / lead_lap, 0.0) if lead_lap else None
        if left <= 0:
            return max(math.ceil(mine) - mine, 0.0)
        my_lap = self._ritmo_ate_o_fim(p)
        if not my_lap:
            return None
        if not exato and lead_lap and lider is not None and lider.race_class == p.race_class:
            my_lap = min(my_lap, lead_lap * RITMO_PIOR_MAX)
        ahead = max(left - self.tempo_das_paradas(p, my_lap), 0.0) / my_lap
        lead = self.leader()
        prog = self.progress(lead) if lead is not None else None
        if not exato or prog is None or not lead_lap:
            final = math.ceil(mine + ahead + self._lap_margin(ahead))
            if prog is not None and lead_lap and mine <= prog:
                final = min(final, max(fim[0] if fim is not None else round(prog + left / lead_lap), math.ceil(mine)))
            return max(final - mine, 0.0)
        alvo = fim[0] if fim is not None else round(prog + left / lead_lap)
        vantagem = alvo - (mine + ahead)
        inteiras = max(math.floor(vantagem), 0)
        if inteiras >= 1 and vantagem - inteiras < self._lap_margin(ahead):
            inteiras -= 1
        return max(alvo - inteiras - mine, 0.0)

    def pit_lane_key(self) -> str:
        f = self.frame
        tid = f.session.track_id if f else ""
        kmh = self.session_rules.pit_speed_kmh
        return f"{tid}@{kmh}" if kmh else tid

    def pit_lane_loss(self) -> float | None:
        vals = sorted(self.pit_lane_loss_by_track.get(self.pit_lane_key(), [])) if self.frame else []
        return vals[len(vals) // 2] if vals else None

    def pit_loss(self) -> float:
        lane = self.pit_lane_loss()
        if lane is not None:
            p = self.player
            return lane + (self.tyre_change_s_by_class.get(p.car_class, 15.0) if p else 15.0)
        vals = sorted(self.pit_losses)
        return vals[len(vals) // 2] if vals else DEFAULT_PIT_LOSS_S

    def finish_projection(self, stops_left: dict[int, int] | None = None,
                          loss: float | None = None) -> dict[int, float]:
        f, p = self.frame, self.player
        left = self.race_time_left()
        if not f or not p or left is None:
            return {}
        stops_left = stops_left or {}
        loss = self.pit_loss() if loss is None else loss
        out: dict[int, float] = {}
        for c in f.cars:
            if c.race_class != p.race_class or c.position is None:
                continue
            prog, pace = self.progress(c), self.car_pace(c)
            if prog is None:
                continue
            driving = max(left - stops_left.get(c.index, 0) * loss, 0.0)
            out[c.index] = prog + (driving / pace if pace else 0.0)
        return out

    def tyre_wear_max(self, f: TelemetryFrame | None = None) -> float | None:
        f = f or self.frame
        tyres = f.car.tyres if f else ()
        vals = [t.wear for t in tyres if t.wear is not None]
        return max(vals) if vals else None

    def tyre_wear_avg(self, f: TelemetryFrame | None = None) -> float | None:
        f = f or self.frame
        tyres = f.car.tyres if f else ()
        vals = [t.wear for t in tyres if t.wear is not None]
        return sum(vals) / len(vals) if len(vals) == 4 else None

    def tyre_set_laps(self) -> list[LapRecord]:
        return [lap for lap in self.laps if lap.number > self.tyre_set_start_lap and not lap.pit]

    def tyre_wear_per_lap(self) -> float | None:
        laps = [lap for lap in self.tyre_set_laps() if lap.wear is not None]
        if not laps:
            return None
        return max((laps[-1].wear - self.tyre_set_wear0) / len(laps), 0.0)

    def tyre_pace_loss(self) -> float | None:
        times = [lap.time for lap in self.tyre_set_laps() if lap.time and lap.green and not lap.first]
        if len(times) < 4:
            return None
        start, recent = min(times[:3]), pace_of(times[-3:])
        return recent - start if recent else None

    def _track_wot(self, f: TelemetryFrame, prev: TelemetryFrame) -> None:
        p, pp = f.player, prev.player
        if (p.pit_mode is not PitMode.NONE or f.car.speed < 20 or f.car.foot < 0.98 or f.flags.full_course_yellow
                or f.car.fuel_l is None or prev.car.fuel_l is None or not f.car.rpm
                or p.lap_distance is None or p.lap_distance == pp.lap_distance):
            return
        d, dt = prev.car.fuel_l - f.car.fuel_l, f.t - prev.t
        if not (0.0 < dt < 0.5):
            return
        self._cap_win.append((dt, f.car.throttle))
        self.wot_seconds += dt
        while sum(x[0] for x in self._cap_win) > CAP_WINDOW_S:
            self._cap_win.popleft()
        if not 0.0 <= d < 0.05:
            return
        rev = f.car.rpm / 60.0 * dt
        self._lap_wot[0] += d
        self._lap_wot[1] += rev
        self._lap_wot[2] += dt
        self._wot_win.append((d, rev, dt))
        while sum(x[2] for x in self._wot_win) > WOT_WINDOW_S:
            self._wot_win.popleft()

    def throttle_cap(self) -> float | None:
        if sum(x[0] for x in self._cap_win) < CAP_WINDOW_S - 1:
            return None
        return max(x[1] for x in self._cap_win)

    def recent_wot_per_rev(self) -> float | None:
        secs = sum(x[2] for x in self._wot_win)
        revs = sum(x[1] for x in self._wot_win)
        if secs < WOT_WINDOW_S - 5 or revs <= 0:
            return None
        return sum(x[0] for x in self._wot_win) / revs

    def stopped_before_join(self, use: float | None) -> bool:
        cap = self.frame.car.fuel_capacity_l if self.frame else None
        if not self.joined_late or self.fuel_at_join is None or not cap or not use or self.laps_at_join is None:
            return False
        return self.fuel_at_join > cap - use * self.laps_at_join + 2 * use

    def mandatory_tyres_done(self, min_tyres: int | None) -> bool:
        if min_tyres == 0:
            return True
        need = min_tyres or 1
        return any(n >= need for n in self.tyre_stops)

    def _learn_box(self, car: CarState, d: float) -> None:
        f = self.frame
        g = self.grid_positions.get(car.index)
        if g is None or not f or not f.session.track_id or f.session.kind is not SessionKind.RACE or self.multiclass():
            return
        obs = self.box_obs_by_track.setdefault(f.session.track_id, {})
        if obs.get(g) is None or abs(obs[g] - d) > 1.0:
            obs[g] = d
            self.save_learned()

    def box_layout(self) -> tuple[float, float, int | None] | None:
        f = self.frame
        obs = self.box_obs_by_track.get(f.session.track_id, {}) if f else {}
        if len(obs) < 3:
            return None
        pts = sorted(obs.items())
        slopes = sorted((d2 - d1) / (g2 - g1) for i, (g1, d1) in enumerate(pts) for g2, d2 in pts[i + 1:])
        spacing = slopes[len(slopes) // 2]
        if not 4.0 <= spacing <= 30.0:
            return None
        firsts = sorted(d - spacing * (g - 1) for g, d in pts)
        first = firsts[len(firsts) // 2]
        fits = [g for g, d in pts if abs(d - (first + spacing * (g - 1))) < spacing / 3]
        if len(fits) < 3 or len(fits) < VAGAS_NO_GRID * len(pts):
            return None
        capacity = None
        for g, d in pts:
            k = round((d - first) / spacing) + 1
            if g not in fits and 1 <= k < g:
                capacity = g - k
        return first, spacing, capacity

    def _my_grid_slot(self) -> int | None:
        p = self.player
        g = self.grid_positions.get(p.index) if p else None
        layout = self.box_layout()
        if g is None:
            return None
        cap = layout[2] if layout else None
        return ((g - 1) % cap) + 1 if cap else g

    def my_box(self) -> tuple[float | None, bool]:
        if self.my_box_seen is not None:
            return self.my_box_seen, True
        f = self.frame
        g = self.garage_box.get(f.session.track_id) if f else None
        if g is not None and (not g[1] or self.player is None or g[1] == self.player.car_name):
            return g[0], True
        if self.multiclass():
            return None, False
        layout, slot = self.box_layout(), self._my_grid_slot()
        if layout is None or slot is None:
            return None, False
        first, spacing, _ = layout
        return first + spacing * (slot - 1), False

    def my_box_rank(self) -> int | None:
        layout = self.box_layout()
        box, _ = self.my_box()
        if layout is None or box is None:
            return None
        first, spacing, _ = layout
        return max(1, round((box - first) / spacing) + 1)

    def box_brake_lead(self) -> float:
        leads = sorted(self.box_brake_leads)
        return leads[len(leads) // 2] if leads else DEFAULT_BOX_BRAKE_LEAD_M

    def distance_to(self, target: float) -> float | None:
        f, p = self.frame, self.player
        if not f or not p or p.lap_distance is None or not f.session.track_length:
            return None
        return (target - p.lap_distance) % f.session.track_length

    def _guardar_time_trial(self, t: float) -> None:
        key = self.session_key
        if key is None or len(key) < 2 or key[1] is not SessionKind.TIME_ATTACK:
            return
        voltas = [r for r in (*self.laps, self.tt_anterior) if r is not None and r.time and r.valid and not r.pit]
        i = self._tt_indice
        self._time_trials[key] = (t, min(voltas, key=lambda r: r.time or 1e9, default=None),
                                  self.best_sector_any.get(i), self.best_lap_sectors.get(i))

    def _retomar_time_trial(self, f: TelemetryFrame) -> None:
        visto = self._time_trials.get(self.session_key or ())
        if visto is None or f.player is None or not 0 <= f.t - visto[0] <= TIME_TRIAL_VALE_S:
            return
        _, self.tt_anterior, setores, da_melhor = visto
        if setores:
            self.best_sector_any[f.player.index] = list(setores)
        if da_melhor:
            self.best_lap_sectors[f.player.index] = list(da_melhor)

    def _melhor_de_antes(self, f: TelemetryFrame) -> None:
        p, r = f.player, self.tt_anterior
        if p is None or f.session.kind is not SessionKind.TIME_ATTACK:
            return
        self._tt_indice = p.index
        if r is not None and r.time and (not p.best_lap or r.time < p.best_lap):
            p.best_lap = r.time
            if len(r.sectors) >= 3 and all(r.sectors[:3]):
                p.best_sectors = tuple(r.sectors[:3])

    def session_duration_s(self) -> float | None:
        s = self.frame.session if self.frame else None
        if not s:
            return None
        if s.time_total:
            return s.time_total
        lap = self.avg_lap_time()
        return s.laps_total * lap if s.laps_total and lap else None

    def update(self, f: TelemetryFrame) -> list[ev.Event]:
        out: list[ev.Event] = []
        t = f.t
        if f.session.phase is SessionPhase.RESTARTING:
            if self.session_key is not None:
                out.append(ev.SessionReset(t, "reinicio"))
            self._guardar_time_trial(t)
            self._reset_state()
            self.frame = f
            return out
        if f.player is None:
            self.frame = f
            return out
        if f.session.phase is SessionPhase.MENU and self.race_start_t is not None and not self.over:
            self.retired = True
            out.append(ev.PlayerRetired(t, False, f.player.position))
            self.frame = f
            return out

        key: tuple = (f.session.track_id, f.session.kind)
        if f.session.kind is SessionKind.TIME_ATTACK or f.session.kind is SessionKind.PRACTICE and f.session.test_day:
            antes = self.session_key[2] if self.session_key is not None and len(self.session_key) == 3 else ""
            key = (*key, f.player.car_name if f.in_car and f.player.car_name else antes or f.player.car_name or "")
        if (key == self.session_key and f.session.kind is SessionKind.RACE and self.race_start_t is not None
                and f.session.phase in (SessionPhase.FORMATION, SessionPhase.COUNTDOWN)
                and f.player.laps_completed == 0):
            self.session_key = ("outra corrida",)
        if key != self.session_key:
            if self.session_key is not None:
                out.append(ev.SessionReset(t, "nova_sessao"))
            self._guardar_time_trial(t)
            self._reset_state()
            self.session_key = key
            self._retomar_time_trial(f)
            self.track_limit_max = None
            tl = f.session.track_length
            if f.session.track_id and tl and abs(self.track_lengths.get(f.session.track_id, 0.0) - tl) > 1.0:
                self.track_lengths[f.session.track_id] = float(tl)
                self.save_learned()
        self.frame = f
        self._melhor_de_antes(f)
        self._lap_rain = max(self._lap_rain, f.weather.rain or 0.0)
        if (f.weather.rain or 0.0) >= CHOVEU_ACIMA:
            self.choveu = True
        self._chuva_engrossou(f)
        prev = self.prev
        self.prev = f
        if prev is None or prev.player is None:
            self._pela_metade = self._ja_andando(f)
            self.fuel_at_lap_start = None if self._pela_metade else f.car.fuel_l
            self._guardar_velocidade(f, t)
            self._toque_antes = f.car.last_collision_magnitude
            self._track_damage(f, t)
            return out
        self.day.update(f, self.session_rules)

        p, pp = f.player, prev.player
        racing = f.session.phase is SessionPhase.GREEN
        self._track_contato(f, t)
        if self.track_limit_max is None and self.session_rules.track_limits_max:
            self.track_limit_max = self.session_rules.track_limits_max

        if f.in_car and abs(f.car.steering) < STRAIGHT_STEER_MAX and f.car.throttle > STRAIGHT_THROTTLE_MIN:
            if self._straight_since is None:
                self._straight_since = t
        else:
            self._straight_since = None
        saida = f.session.phase is SessionPhase.COUNTDOWN and f.session.kind is not SessionKind.RACE
        if (racing or saida) and f.in_car and p.pit_mode is PitMode.NONE:
            spinning = f.car.yaw_rate is not None and abs(f.car.yaw_rate) > SPIN_YAW_RATE
            off_slow = f.car.damage.crash is not None and f.car.speed < OFFTRACK_SLOW_SPEED
            if f.car.speed < PLAYER_STOPPED_SPEED or spinning or off_slow:
                self._stopped_t = t

        if f.session.track_id and f.cars and t - self._class_best_t > 2.0:
            self._class_best_t = t
            bests = field.class_best_laps(field.competitors(f))
            if bests:
                guard = self.class_best_by_track.setdefault(f.session.track_id, {})
                for k, v in bests.items():
                    guard[k] = min(guard.get(k, v), v)
        self._largada_e_fases(f, prev, out)
        self._bandeiras_e_punicoes(f, prev, out)
        self._box(f, prev, out)

        self._learn_fuel_distance(f)
        self._guardar_velocidade(f, t)
        out.extend(self._track_damage(f, t))

        if f.in_car:
            self._lap_top = max(self._lap_top, f.car.speed)
            if f.car.speed < 3.0:
                self._lap_stopped = True
            if p.pit_mode is PitMode.NONE and f.car.speed > 15:
                self._lap_ft[0] += f.car.foot > 0.95
                self._lap_ft[1] += 1
            self._track_wot(f, prev)
        if p.sector and pp.sector and p.sector != pp.sector and p.current_sectors:
            idx = pp.sector - 1
            if 0 <= idx < len(p.current_sectors) and idx < 3:
                self._sector_times[idx] = p.current_sectors[idx]
        self._track_rival_speeds(f)
        self._track_classification(f)
        self._aprende_linha(f, prev)

        self._voltas(f, prev, out)
        return out

    def _aprende_linha(self, f: TelemetryFrame, prev: TelemetryFrame) -> None:
        s = f.session
        if (s.track_id in self._linha or not s.track_length or s.phase is not SessionPhase.GREEN
                or prev.session.track_id != s.track_id):
            return
        antes = {c.index: c for c in prev.cars}
        for c in f.cars:
            a = antes.get(c.index)
            if (a is not None and a.world_pos and c.world_pos and a.lap_distance and c.lap_distance
                    and a.lap_distance > s.track_length - 60 and c.lap_distance < 60):
                self._linha[s.track_id] = (c.world_pos[0], c.world_pos[2])
                return

    def sem_apresentacao(self) -> bool:
        lida = self.session_rules.formation_lap
        if lida is not None:
            return lida is False
        return (self.session_rules.rolling_start is not False and self._soltou_a is not None
                and self._soltou_a > SOLTO_LONGE_M)

    def _quem_guia(self, f: TelemetryFrame) -> None:
        if self._solto or f.car.speed < 8.0:
            return
        if self._anda_t is None:
            self._anda_t = self._guia_t = f.t
        if f.car.clutch > 0.9 and f.car.clutch_pedal is not None and f.car.clutch_pedal < 0.1:
            self._guia_t = f.t
            self.jogo_guia = self.jogo_guia or f.t - self._anda_t >= GUIA_LONGA_S
            self.jogo_solta_ja = not self.jogo_guia
        elif f.t - self._anda_t >= GUIA_MIN_S and f.t - self._guia_t >= SOLTOU_S:
            self._solto, self.jogo_guia, self.jogo_solta_ja = True, False, False

    def _largada_e_fases(self, f: TelemetryFrame, prev: TelemetryFrame, out: list[ev.Event]) -> None:
        t, p = f.t, f.player
        racing = f.session.phase is SessionPhase.GREEN
        is_race_session = f.session.kind is SessionKind.RACE
        if f.session.phase is SessionPhase.FORMATION:
            self._formation_seen = True
        if is_race_session and f.session.phase is SessionPhase.COUNTDOWN and f.in_car and f.car.speed > 8.0:
            self._formation_seen = True
        if not (is_race_session and f.session.phase is SessionPhase.COUNTDOWN and f.car.speed < 1.0):
            self._grid_still_t = None
        elif self._grid_still_t is None and f.in_car and not f.menu_open:
            self._grid_still_t = t
        if (is_race_session and self.race_start_t is None and f.in_car and p.pit_mode is PitMode.NONE
                and f.session.phase in (SessionPhase.COUNTDOWN, SessionPhase.FORMATION)):
            linha = self._linha.get(f.session.track_id)
            if self._soltou_a is None and linha and p.world_pos and any(p.world_pos) and p.position and f.car.speed < 1.0:
                self._soltou_a = (math.hypot(p.world_pos[0] - linha[0], p.world_pos[2] - linha[1])
                                  - VAGA_DO_GRID_M * p.position)
            self._formation_m += f.car.speed * min(max(t - prev.t, 0.0), 0.5)
            self._quem_guia(f)
            if f.car.speed < 1.0 and p.position:
                self._grid_parado = {c.index: c.position for c in f.cars if c.position}
                self._grid_parado_classe = field.class_position(f, p)
            if not self._grid_apresentacao and self._formation_m >= GRID_APRESENTACAO_M and p.position:
                self._grid_apresentacao = {c.index: c.position for c in f.cars if c.position}
                self._grid_apresentacao_classe = field.class_position(f, p)
        if is_race_session and not self.grid_announced and self.race_start_t is None:
            comp = f.session.track_length
            ending_formation = (prev.session.phase is SessionPhase.FORMATION and
                                f.session.phase is not SessionPhase.FORMATION and f.in_car and not f.menu_open) or (
                self._formation_seen and self.session_rules.rolling_start is not False and bool(comp)
                and self._formation_m >= comp - FORMATION_END_WARN_M and f.in_car and not f.menu_open
                and f.session.phase in (SessionPhase.COUNTDOWN, SessionPhase.FORMATION))
            on_grid = (f.session.phase is SessionPhase.COUNTDOWN and not self._formation_seen
                       and p.pit_mode is PitMode.NONE and not self.session_rules.formation_lap
                       and not self.session_rules.rolling_start
                       and self._grid_still_t is not None and t - self._grid_still_t >= GRID_STILL_S)
            if ending_formation or on_grid:
                self.grid_announced = True
                out.append(ev.GridReady(t, rolling=ending_formation))

        if is_race_session and self.race_start_t is not None and not self.finished and not self.retired:
            from radiochefe.telemetry.model import CarStatus
            if p.status in (CarStatus.DNF, CarStatus.DQ) or p.pit_mode is PitMode.GARAGE:
                self.retired = True
                out.append(ev.PlayerRetired(t, p.status is CarStatus.DQ, p.position))

        if racing and is_race_session and self.race_start_t is None and not self.over and (
                p.laps_completed >= 1 or (f.session.time_total and f.session.time_remaining is not None
                                          and f.session.time_total - f.session.time_remaining > 20)):
            elapsed = (f.session.time_total - f.session.time_remaining) if (
                f.session.time_total and f.session.time_remaining is not None) else 0.0
            self.race_start_t = t - max(elapsed, 0.0)
            self.joined_late = True
            self.fuel_at_join = f.car.fuel_l
            self.laps_at_join = p.laps_completed

        if f.session.phase != prev.session.phase:
            if racing and self.race_start_t is None and f.session.kind is SessionKind.RACE:
                self.race_start_t = t
                grid = self._grid_apresentacao or self._grid_parado
                self.start_position = grid.get(p.index, p.position)
                self.start_class_position = (self._grid_apresentacao_classe if self._grid_apresentacao
                                             else self._grid_parado_classe) or field.class_position(f, p)
                self.fuel_at_race_start = f.car.fuel_l
                self.fuel_at_lap_start, self._lap_fuel_added = f.car.fuel_l, 0.0
                self._pela_metade = False
                self.track_temp_at_start = f.weather.track_c
                self.grid_positions = {c.index: grid.get(c.index, c.position) for c in f.cars if c.position}
                out.append(ev.RaceStarted(t, p.position))
            elif f.session.phase is SessionPhase.CHEQUERED and not self.finished:
                self.finished = True
                out.append(ev.SessionFinished(t, p.position))

        if not is_race_session and not self.finished and f.session.phase is SessionPhase.GARAGE and prev.player is not None:
            from radiochefe.telemetry.model import CarStatus
            if p.status is CarStatus.FINISHED and prev.player.status is not CarStatus.FINISHED:
                self.finished = True
                out.append(ev.SessionFinished(t, p.position))

        if racing and is_race_session and self.leader_target_laps is None:
            tr = f.session.time_remaining
            if tr is not None and tr > 0:
                self._saw_time_left = True
            elif self._saw_time_left:
                lead = self.leader()
                if lead is not None:
                    self.leader_target_laps = lead.laps_completed + 1 + f.session.extra_laps_after_time

    def _bandeiras_e_punicoes(self, f: TelemetryFrame, prev: TelemetryFrame, out: list[ev.Event]) -> None:
        t, p = f.t, f.player
        pp = prev.player
        if f.flags.player != prev.flags.player:
            if (f.flags.player is Flag.BLACK_WHITE and f.session.kind is SessionKind.RACE
                    and t - self._last_tl_t > TL_DEBOUNCE_S):
                self._last_tl_t = t
                self.track_limits += 1
                out.append(ev.TrackLimitWarning(t, self.track_limits))
            out.append(ev.FlagChanged(t, f.flags.player, prev.flags.player, f.flags.reason,
                                      self.player_stopped_recently()))
        if f.flags.full_course_yellow != prev.flags.full_course_yellow or \
                f.flags.safety_car_phase != prev.flags.safety_car_phase:
            out.append(ev.SafetyCarChanged(t, f.flags.full_course_yellow, f.flags.safety_car_phase))
        if f.flags.full_course_yellow:
            self.lap_green = False
            if self._sc_volta is None:
                self._sc_volta = p.laps_completed
                lider = self.leader()
                self._sc_volta_lider = lider.laps_completed if lider is not None else None
        else:
            self._sc_volta = self._sc_volta_lider = None
        self._fase_do_sc(f)
        self._mede_gasto_na_fila(f, p)

        dt = f.penalties.drive_through
        if dt and not self._dt_active:
            if self._dt_suspended:
                self._dt_suspended, self._dt_check_at = False, None
            else:
                self.dt_received_lap = p.laps_completed
                out.append(ev.DriveThroughReceived(t, p.laps_completed))
            self._dt_active = True
        elif not dt and self._dt_active:
            self._dt_active, self._dt_suspended, self._dt_check_at = False, True, None
        if p.pit_mode is PitMode.NONE and pp.pit_mode is not PitMode.NONE:
            self._saiu_do_pit_t = t
        if self._dt_suspended and self._dt_check_at is None and p.pit_mode is PitMode.NONE \
                and self._saiu_do_pit_t is not None and t - self._saiu_do_pit_t <= DT_APAGA_S:
            self._dt_check_at = t + 2.0
        if self._dt_suspended and self._dt_check_at is not None and t >= self._dt_check_at:
            self._dt_suspended, self._dt_check_at = False, None
            self.dt_received_lap = None
            out.append(ev.DriveThroughServed(t))
        if f.penalties.stop_go and not prev.penalties.stop_go:
            out.append(ev.StopGoReceived(t))

    def _box(self, f: TelemetryFrame, prev: TelemetryFrame, out: list[ev.Event]) -> None:
        t, p = f.t, f.player
        pp = prev.player
        if self._pit_enter_t is not None and (f.paused or t - prev.t > PAUSE_GAP_S):
            self._pit_pausa += t - prev.t
        if pp.pit_mode is PitMode.STOPPED and not f.paused and 0 < t - prev.t <= PAUSE_GAP_S:
            self._pit_parado += t - prev.t
            if f.car.fuel_l is not None and prev.car.fuel_l is not None and f.car.fuel_l > prev.car.fuel_l + 0.005:
                if self._pit_tanque is None:
                    self._pit_tanque = [self._pit_parado - (t - prev.t), 0.0]
                self._pit_tanque[1] = self._pit_parado
            if p.pit_mode is PitMode.STOPPED:
                self._pit_dano[1] = self._dano_por_parte(f)
        if p.pit_mode is not PitMode.NONE:
            self.lap_pit = True
        if p.pit_mode != pp.pit_mode:
            if p.pit_mode is PitMode.ENTERING and self._pit_enter_t is None:
                self._pit_enter_t, self._volta_da_parada = t, p.laps_completed + 1
                if p.lap_distance and p.lap_distance > 0 and f.session.track_id:
                    self.pit_entry_by_track[f.session.track_id] = p.lap_distance
                    self.save_learned()
                self._pit_fuel_in = f.car.fuel_l
                self._pit_compound_in = tuple(ty.compound for ty in f.car.tyres)
                self._pit_wear_in = tuple(ty.wear for ty in f.car.tyres)
                self._pit_parado, self._pit_pausa, self._pit_tanque = 0.0, 0.0, None
                self._pit_metros = [p.lap_distance, None] if p.lap_distance is not None else None
                self._box_approach = []
                out.append(ev.PitEntered(t))
            elif p.pit_mode is PitMode.STOPPED:
                self._pit_stop_t = t
                self._pit_dano = [self._dano_por_parte(prev), self._dano_por_parte(f)]
                if self._pit_metros and p.lap_distance is not None:
                    self._pit_metros[1] = p.lap_distance
                self._learn_my_box(f, p)
                self._remember_garage(f, p)
            elif p.pit_mode is PitMode.NONE and self._pit_enter_t is not None:
                added = None
                if self._pit_fuel_in is not None and f.car.fuel_l is not None and f.car.fuel_l > self._pit_fuel_in + 0.5:
                    added = f.car.fuel_l - self._pit_fuel_in
                changed, quais, partes = None, (), []
                if self._pit_stop_t:
                    self.stops_done += 1
                    self.minhas_paradas.append(self._volta_da_parada)
                    quais = self._quais_pneus(f)
                    changed = len(quais)
                    partes = parada.consertados(*self._pit_dano)
                    self._learn_stop_times(changed, bool(partes))
                    self.tyre_stops.append(changed)
                    if changed:
                        self.tyre_set_start_lap = p.laps_completed
                        self.tyre_set_wear0 = self.tyre_wear_max() or 0.0
                m, onde = self._pit_metros, None
                if m and m[0] is not None and p.lap_distance is not None:
                    onde = (m[0], m[1], p.lap_distance)
                serv = None
                if self._pit_stop_t:
                    serv = parada.servicos(self._pit_parado, (self._pit_tanque[0], self._pit_tanque[1])
                                           if added and self._pit_tanque else None, changed or 0, self._troca_s(), partes)
                k = quais[0] if quais else 0
                out.append(ev.PitExited(
                    t, t - self._pit_enter_t - self._pit_pausa, self._pit_parado if self._pit_stop_t else None, added,
                    self._pit_compound_in[k] if self._pit_compound_in else None,
                    f.car.tyres[k].compound if f.car.tyres else None, changed,
                    quais, onde, serv, tuple(partes)))
                self._pit_enter_t = self._pit_stop_t = None
        if p.pit_mode is PitMode.GARAGE:
            self._pit_metros = None
        if p.pit_mode is PitMode.STOPPED and f.car.fuel_l is not None and f.in_car:
            d = f.car.damage
            self._stop_fuel.append((t, f.car.fuel_l, (d.aero or 0) + (d.engine or 0) + sum(d.suspension or ())))
        if p.pit_mode is PitMode.ENTERING and p.lap_distance is not None:
            self._box_approach.append((p.lap_distance, f.car.brake, f.car.speed))
        if self.grid_positions:
            for c in f.cars:
                if c.pit_mode is PitMode.NONE:
                    self._rival_entrou.pop(c.index, None)
                else:
                    self._rival_entrou.setdefault(c.index, c.laps_completed + 1)
                if not c.is_player and c.pit_mode is PitMode.STOPPED and c.lap_distance and \
                        c.speed is not None and c.speed < 0.5:
                    self._learn_box(c, c.lap_distance)
                    self.cars_stopped.add(c.index)
                    paradas = self.rival_stops.setdefault(c.index, [])
                    volta = self._rival_entrou.get(c.index, c.laps_completed + 1)
                    if not paradas or paradas[-1] < volta:
                        paradas.append(volta)

    def _voltas(self, f: TelemetryFrame, prev: TelemetryFrame, out: list[ev.Event]) -> None:
        t, p = f.t, f.player
        pp = prev.player
        if p.pit_mode is not PitMode.NONE and f.car.fuel_l is not None and prev.car.fuel_l is not None:
            entrou = f.car.fuel_l - prev.car.fuel_l
            if entrou > 0.005 or (p.pit_mode is PitMode.GARAGE and entrou < -0.5):
                self._lap_fuel_added += entrou
        if p.lap_invalid:
            self.lap_invalid = True
        self._volta_de_saida(f, prev)
        if p.laps_completed > pp.laps_completed:
            self._cruzou = None
            used = None
            if self.fuel_at_lap_start is not None and f.car.fuel_l is not None:
                used = self.fuel_at_lap_start + self._lap_fuel_added - f.car.fuel_l
                if used < 0:
                    used = None
            first = len(self.laps) + len(self._pending_laps) == 0 and f.session.kind is SessionKind.RACE
            self._pending_laps.append(LapRecord(
                p.laps_completed, t, None, used, not self.lap_invalid, self.lap_pit, self.lap_green, first,
                top_speed=self._lap_top or None, sectors=tuple(self._sector_times),
                damaged=self.damaged_since_lap is not None,
                wear=self.tyre_wear_max(prev), wear_avg=self.tyre_wear_avg(prev),
                full_throttle=self._lap_ft[0] / self._lap_ft[1] if self._lap_ft[1] >= 50 else None,
                stopped=self._lap_stopped, rain=self._lap_rain, eco=self.economizou,
                wot_per_rev=self._lap_wot[0] / self._lap_wot[1] if self._lap_wot[2] >= WOT_MIN_S else None,
                partial=self._pela_metade))
            self._pela_metade = False
            self._lap_stopped = self.economizou = False
            self._lap_rain = 0.0
            self._lap_wot = [0.0, 0.0, 0.0]
            self._lap_ft = [0, 0]
            self.fuel_at_lap_start, self._lap_fuel_added = f.car.fuel_l, 0.0
            self.lap_invalid = bool(p.lap_invalid)
            self.lap_pit = p.pit_mode is not PitMode.NONE
            self.lap_green = not f.flags.full_course_yellow
            self._lap_top = 0.0
            self._sector_times = [None, None, None]
        for rec in list(self._pending_laps):
            if t >= rec.end_t + LAP_TIME_DELAY_S:
                self._pending_laps.remove(rec)
                rec.time = p.last_lap
                rec.wet = self._volta_molhada(rec)
                self.laps.append(rec)
                self._update_reference(f, rec)
                self._learn_fuel(f, rec)
                old = self._check_record(rec)
                if old is not None:
                    out.append(ev.PersonalRecord(t, rec.time, old))
                out.append(ev.LapCompleted(t, rec.number, rec.time, rec.fuel_used, rec.valid, rec.pit, rec.green,
                                           rec.first))

    @staticmethod
    def _ja_andando(f: TelemetryFrame) -> bool:
        p = f.player
        if p is None or p.pit_mode is not PitMode.NONE or p.lap_distance is None or f.car.speed < 5:
            return False
        if f.session.kind is SessionKind.RACE and not p.laps_completed:
            return False
        return p.lap_distance > 0.02 * (f.session.track_length or 5000.0)

    def _volta_de_saida(self, f: TelemetryFrame, prev: TelemetryFrame) -> None:
        p, pp = f.player, prev.player
        if f.session.kind is SessionKind.RACE or p.pit_mode is not PitMode.NONE or p.laps_completed != pp.laps_completed:
            self._cruzou = None
            return
        volta = f.session.track_length
        if (volta and p.lap_distance is not None and pp.lap_distance is not None and pp.pit_mode is PitMode.NONE
                and pp.lap_distance > 0.9 * volta and p.lap_distance < 0.1 * volta
                and not any(f.t - r.end_t < 2 * CONTADOR_S for r in self._pending_laps + self.laps[-1:])):
            self._cruzou = (f.t, f.car.fuel_l)
        if self._cruzou is None or f.t - self._cruzou[0] < CONTADOR_S:
            return
        self.fuel_at_lap_start, self._cruzou = self._cruzou[1], None
        self._pela_metade = False
        self._lap_fuel_added, self._lap_rain, self._lap_top = 0.0, 0.0, 0.0
        self._lap_wot, self._lap_ft = [0.0, 0.0, 0.0], [0, 0]
        self._sector_times = [None, None, None]
        self._lap_stopped = self.lap_pit = False
        self.lap_invalid, self.lap_green = bool(p.lap_invalid), not f.flags.full_course_yellow

    def tyres_changed_now(self) -> int:
        if self.frame is None or self._pit_wear_in is None or self._pit_stop_t is None:
            return 0
        return self._tyres_changed(self.frame)

    def _tyres_changed(self, f: TelemetryFrame) -> int:
        return len(self._quais_pneus(f))

    def _quais_pneus(self, f: TelemetryFrame) -> tuple[int, ...]:
        return tuple(i for i, (a, ty) in enumerate(zip(self._pit_wear_in or (), f.car.tyres, strict=False))
                     if a is not None and ty.wear is not None and a - ty.wear >= TYRE_CHANGED_DROP)

    def _learn_stop_times(self, tyres_changed: int, consertou: bool = False) -> None:
        stop, self._stop_fuel = self._stop_fuel, []
        if len(stop) < 2:
            return
        fuel = [(t, x) for t, x, _d in stop]
        repaired = consertou or stop[-1][2] < stop[0][2] - 0.01
        if any(b[0] - a[0] > PAUSE_GAP_S for a, b in zip(stop, stop[1:], strict=False)):
            self.save_learned()
            return
        t0, f0 = fuel[0]
        t1, f1 = fuel[-1]
        rising = [(t, x) for t, x in fuel if x > f0 + 0.05]
        fuel_time = 0.0
        if f1 - f0 >= 3.0 and rising:
            end = next(t for t, x in fuel if x >= f1 - 0.05)
            fuel_time = end - rising[0][0]
            if fuel_time > 1.0:
                rates = self.refuel_rates_by_class.setdefault(self._my_class(), [])
                rates.append((f1 - f0) / fuel_time)
                del rates[:-10]
        duration = t1 - t0
        p = self.player
        tyre_bound = fuel_time == 0.0 or duration - fuel_time >= TYRE_BOUND_MARGIN_S
        if tyres_changed >= 4 and p is not None and not repaired and tyre_bound and duration < 60:
            trocas = self.trocas_by_class.setdefault(p.car_class, [])
            trocas.append(duration - 0.3)
            del trocas[:-8]
            self.tyre_change_s_by_class[p.car_class] = sorted(trocas)[len(trocas) // 4]
        self.save_learned()

    @staticmethod
    def _dano_por_parte(f: TelemetryFrame) -> dict[str, float]:
        d = f.car.damage
        return {"suspensao": max((x or 0.0 for x in d.suspension or ()), default=0.0), "motor": d.engine or 0.0,
                "carroceria": d.aero or 0.0, "freios": max((x or 0.0 for x in d.brakes or ()), default=0.0)}

    def _troca_s(self) -> float:
        classe = self._my_class()
        return self.tyre_change_s_by_class.get(classe) or (5.0 if (classe or "").upper().startswith("F-") else 15.0)

    def _my_class(self) -> str:
        p = self.player
        return p.car_class if p else ""

    def refuel_rate(self, default: float, car_class: str | None = None) -> float:
        rates = sorted(self.refuel_rates_by_class.get(self._my_class() if car_class is None else car_class, []))
        return rates[len(rates) // 2] if rates else default

    def load_learned(self, path: Path) -> None:
        import json

        self.learned_path = path
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for key, v in (data.get("consumo") or {}).items():
            if isinstance(v, list):
                self.fuel_by_track_car[key] = [float(x) for x in v][-12:]
        for key, v in {**{k: sorted(x)[len(x) // 2] for k, x in self.fuel_by_track_car.items() if len(x) >= 3},
                       **(data.get("consumo_normal") or {})}.items():
            if isinstance(v, int | float):
                self.consumo_normal[key] = float(v)
        for key, v in (data.get("mapa_baixo") or {}).items():
            if isinstance(v, list):
                pares = [x for x in v if isinstance(x, list) and len(x) == 2]
                self.mapa_baixo_por_carro[key] = [[float(a), float(b)] for a, b in pares][-8:]
        for key, v in (data.get("economia_sc") or {}).items():
            if isinstance(v, int | float):
                self.economia_sc_por_carro[key] = min(max(float(v), 0.0), SC_ECONOMIA_MAXIMA)
        for key, v in (data.get("consumo_em") or {}).items():
            if isinstance(v, int | float):
                self.consumo_em[key] = float(v)
        for key, v in (data.get("na_chuva") or {}).items():
            if isinstance(v, list):
                self.wet_by_car[key] = [[float(x[0]), float(x[1])] for x in v if isinstance(x, list) and len(x) == 2][-20:]
        for tid, v in (data.get("perda_pit_lane") or {}).items():
            if isinstance(v, list):
                self.pit_lane_loss_by_track[tid] = [float(x) for x in v][-12:]
        for tid, v in (data.get("pit") or {}).items():
            if not isinstance(v, dict):
                continue
            if v.get("entrada") is not None:
                self.pit_entry_by_track[tid] = float(v["entrada"])
            vagas = v.get("vagas") or {}
            if isinstance(vagas, dict):
                self.box_obs_by_track[tid] = {int(g): float(d) for g, d in vagas.items()}
        if isinstance(data.get("freada_vaga_m"), list):
            self.box_brake_leads = [float(x) for x in data["freada_vaga_m"]][-12:]
        for tid, v in (data.get("comprimentos") or {}).items():
            if isinstance(v, int | float) and v > 0:
                self.track_lengths[tid] = float(v)
        for key, v in (data.get("recordes") or {}).items():
            if isinstance(v, int | float) and v > 0:
                self.records[key] = min(float(v), self.records.get(key, float(v)))
        for key, v in (data.get("referencia") or {}).items():
            tid, _, car = key.partition("|")
            if isinstance(v, dict) and tid:
                self.reference_by_track_car[(tid, car)] = {k: float(x) for k, x in v.items()
                                                           if isinstance(x, int | float)}
        for cls, v in (data.get("pneus_normais") or {}).items():
            if isinstance(v, list) and len(v) == 4:
                self.tyre_normal_by_class[cls] = [float(x) for x in v]
        for cls, v in (data.get("paradas") or {}).items():
            if v.get("troca_pneus_s"):
                self.tyre_change_s_by_class[cls] = float(v["troca_pneus_s"])
                self.trocas_by_class[cls] = [float(x) for x in v.get("trocas_s") or [v["troca_pneus_s"]]][-8:]
            if v.get("taxas_abastecimento"):
                self.refuel_rates_by_class[cls] = [float(x) for x in v["taxas_abastecimento"]][-10:]

    def save_learned(self) -> None:
        if self.learned_path is None:
            return
        import json

        classes = set(self.tyre_change_s_by_class) | set(self.refuel_rates_by_class)
        data = {"paradas": {c: {"troca_pneus_s": self.tyre_change_s_by_class.get(c),
                                "trocas_s": [round(x, 1) for x in self.trocas_by_class.get(c, [])],
                                "taxas_abastecimento": [round(x, 2) for x in self.refuel_rates_by_class.get(c, [])]}
                            for c in sorted(classes) if c},
                "pneus_normais": {c: [round(x, 1) for x in v] for c, v in sorted(self.tyre_normal_by_class.items()) if c},
                "perda_pit_lane": {t: [round(x, 1) for x in v] for t, v in sorted(self.pit_lane_loss_by_track.items())
                                   if t},
                "consumo_normal": {k: round(v, 2) for k, v in sorted(self.consumo_normal.items()) if k},
                "economia_sc": {k: round(v, 3) for k, v in sorted(self.economia_sc_por_carro.items()) if k},
                "mapa_baixo": {k: [[round(a, 3), round(b, 3)] for a, b in v]
                               for k, v in sorted(self.mapa_baixo_por_carro.items()) if k},
                "consumo_em": {k: round(v) for k, v in sorted(self.consumo_em.items()) if k},
                "consumo": {k: [round(x, 2) for x in v] for k, v in sorted(self.fuel_by_track_car.items()) if k},
                "na_chuva": {k: [[round(a, 3), round(b, 3)] for a, b in v] for k, v in sorted(self.wet_by_car.items())},
                "pit": {t: {"entrada": round(self.pit_entry_by_track[t], 1) if t in self.pit_entry_by_track else None,
                            "vagas": {str(g): round(d, 1) for g, d in sorted(self.box_obs_by_track.get(t, {}).items())}}
                        for t in sorted(set(self.pit_entry_by_track) | set(self.box_obs_by_track)) if t},
                "freada_vaga_m": [round(x, 1) for x in self.box_brake_leads[-12:]],
                "comprimentos": {t: round(v, 1) for t, v in sorted(self.track_lengths.items()) if t},
                "recordes": {k: round(v, 3) for k, v in sorted(self.records.items()) if k},
                "referencia": {f"{t}|{c}": {k: round(x, 3) for k, x in v.items()}
                               for (t, c), v in sorted(self.reference_by_track_car.items()) if t and v}}
        try:
            gravar_inteiro(self.learned_path, json.dumps(data, ensure_ascii=False, indent=2))
        except OSError:
            pass

    def _remember_garage(self, f: TelemetryFrame, p: CarState) -> None:
        if p.lap_distance and f.session.track_id:
            self.garage_box[f.session.track_id] = (p.lap_distance, p.car_name)

    def _learn_my_box(self, f: TelemetryFrame, p: CarState) -> None:
        d, length = p.lap_distance, f.session.track_length
        if d is None or not length or not f.session.track_id:
            return
        self.my_box_seen = d
        self.cars_stopped.add(p.index)
        self._learn_box(p, d)
        for ld, brake, _speed in self._box_approach:
            dist = (d - ld) % length
            if brake > 0.3 and dist < 80.0:
                self.box_brake_leads.append(dist)
                break
        self._box_approach = []

    def _impact_direction(self) -> str | None:
        h = list(self._speed_hist)
        if len(h) < 3:
            return None
        if all(x[2] is not None for x in h[-5:]):
            best = None
            ult = [x for x in h[-6:] if x[2] is not None]
            rodando = max(abs(x[4] or 0.0) for x in ult) >= RODANDO_RAD_S
            passos = [_tranco(a, b, rodando) for a, b in zip(ult, ult[1:], strict=False)]
            for i, (dt, dx, df, giro) in enumerate(passos):
                if dt <= 0 or i < len(passos) - 4:
                    continue
                mag = (dx * dx + df * df) ** 0.5 / dt
                if i > 0 and passos[i - 1][0] > 0:
                    pdt, pdx, pdf, _ = passos[i - 1]
                    dx, df = dx - pdx * dt / pdt, df - pdf * dt / pdt
                if best is None or mag > best[0]:
                    best = (mag, dx, df, giro)
            if best is None or best[0] < IMPACT_ACCEL * 3:
                return None
            _mag, dx, df, giro = best
            if abs(df) >= LADO_CLARO * abs(dx):
                return "frente" if df < 0 else "traseira"
            ponta = RAIO_GIRO2 * giro / dx if dx else 0.0
            if abs(dx) < LADO_CLARO * abs(df):
                return None if abs(ponta) < PONTA_M else "frente" if ponta > 0 else "traseira"
            return "lateral" if abs(ponta) < PONTA_M else "frente" if ponta > 0 else "traseira"
        if len(h) < 5:
            return None
        (t0, v0), (t1, v1), (t2, v2) = h[-5][:2], h[-3][:2], h[-1][:2]
        if t1 - t0 <= 0 or t2 - t1 <= 0:
            return None
        before = (v1 - v0) / (t1 - t0)
        now = (v2 - v1) / (t2 - t1)
        jump = now - before
        if jump < -IMPACT_ACCEL:
            return "frente"
        if jump > IMPACT_ACCEL:
            return "traseira"
        return None

    def _guardar_velocidade(self, f: TelemetryFrame, t: float) -> None:
        eu = next((c for c in f.cars if c.is_player), None)
        self._speed_hist.append((t, f.car.speed, f.car.local_velocity, eu.heading if eu else None, f.car.yaw_rate))

    def _track_contato(self, f: TelemetryFrame, t: float) -> None:
        c = f.car
        if c.last_collision_magnitude == self._toque_antes:
            return
        self._toque_antes = c.last_collision_magnitude
        forca = c.last_collision_magnitude or 0.0
        if c.last_collision_index is None or forca <= 0.0:
            return
        alvo = next((x for x in f.cars if x.index == c.last_collision_index and not x.is_player), None)
        if alvo is None or not alvo.name:
            return
        ult = self.contatos[-1] if self.contatos else None
        if ult is not None and ult.nome == alvo.name and t - ult.t_fim <= CONTATO_MESMO_S:
            ult.t_fim, ult.forca = t, max(ult.forca, forca)
            return
        p = f.player
        self.contatos.append(Contato(t, t, alvo.name, (p.laps_completed + 1) if p else 0, forca))

    def ultimo_contato(self, desde: float | None = None) -> Contato | None:
        c = self.contatos[-1] if self.contatos else None
        return c if c is not None and (desde is None or c.t_fim >= desde) else None

    def _track_damage(self, f: TelemetryFrame, t: float) -> list[ev.Event]:
        d = f.car.damage
        if d.aero is None:
            return []
        cur = (d.aero or 0.0, d.engine or 0.0, tuple(d.suspension or ()), tuple(d.brakes or ()))
        prev = self._dmg_prev
        self._dmg_prev = cur
        if prev is None:
            return []
        aero, eng = cur[0] - prev[0], cur[1] - prev[1]
        susp = tuple(c - p for c, p in zip(cur[2], prev[2], strict=False))
        brk = tuple(c - p for c, p in zip(cur[3], prev[3], strict=False))
        total_now = cur[0] + cur[1] + sum(cur[2]) + sum(cur[3])
        total_before = prev[0] + prev[1] + sum(prev[2]) + sum(prev[3])
        if total_before > 0.02 and total_now < 0.3 * total_before:
            self.damaged_since_lap = None
            self.damage_direction = None
            self.damage_zones = []
            self.asa_caiu = False
            return [ev.DamageRepaired(t)]
        if max([aero, eng, *susp, *brk, 0.0]) < DAMAGE_MIN_STEP:
            return []
        same_hit = self._last_damage_t is not None and t - self._last_damage_t < 1.0
        self._last_damage_t = t
        direction = self._impact_direction() if aero >= LADO_MIN_AERO and not same_hit else None
        if abs(aero - ASA_CAIU) < 0.001:
            direction = "traseira"
        if direction == "traseira" and cur[0] >= ASA_CAIU - 0.001:
            self.asa_caiu = True
        if direction:
            self.damage_direction = direction
            if direction not in self.damage_zones:
                self.damage_zones.append(direction)
        if self.damaged_since_lap is None:
            self.damaged_since_lap = self.laps_completed + 1
        hard = aero >= HARD_HIT_AERO or max(susp, default=0) >= HARD_HIT_SUSP or eng >= HARD_HIT_ENGINE
        return [ev.DamageTaken(t, aero, eng, susp, brk, direction, hard)]

    def _track_rival_speeds(self, f: TelemetryFrame) -> None:
        for c in f.cars:
            if c.is_player or c.speed is None:
                continue
            i = c.index
            if c.pit_mode is PitMode.NONE:
                self._rival_top_now[i] = max(self._rival_top_now.get(i, 0.0), c.speed)
            if c.pit_mode is not PitMode.NONE:
                self._rival_lap_pit[i] = True
            if f.flags.full_course_yellow:
                self.voltas_na_fila.setdefault(i, set()).add(c.laps_completed + 1)
            last = self._rival_laps_prev.get(i)
            if last is not None and c.laps_completed > last:
                if self._rival_top_now.get(i):
                    self.rival_lap_tops.setdefault(i, []).append(self._rival_top_now[i])
                    self._rival_top_now[i] = 0.0
                self._rival_pending[i] = (f.t + LAP_TIME_DELAY_S, c.laps_completed, self._rival_lap_pit.get(i, False))
                self._rival_lap_pit[i] = c.pit_mode is not PitMode.NONE
            pend = self._rival_pending.get(i)
            if pend is not None and f.t >= pend[0]:
                del self._rival_pending[i]
                if c.last_lap:
                    self.rival_laps.setdefault(i, []).append((pend[1], c.last_lap, pend[2]))
                    pace = self.car_pace(c)
                    if pend[2] and pace and i in self.cars_stopped and 8.0 < c.last_lap - pace < 120.0:
                        self.pit_losses.append(c.last_lap - pace)
            self._rival_laps_prev[i] = c.laps_completed

    def _track_classification(self, f: TelemetryFrame) -> None:
        from radiochefe.telemetry.model import CarStatus
        if self.my_name is None and f.in_car and f.player is not None and f.player.name:
            self.my_name = f.player.name
        for c in f.cars:
            i = c.index
            if i in self._car_done:
                continue
            last = self._cross_prev.get(i)
            if last is not None and c.laps_completed > last:
                self.lap_cross[i] = (c.laps_completed, f.t)
            self._cross_prev[i] = c.laps_completed
            if c.status is CarStatus.FINISHED:
                first = self._finished_seen.setdefault(i, f.t)
                if f.t - first > 5.0:
                    self._car_done.add(i)
            self._track_sectors(c)
            if c.speed is not None and c.speed > 10.0 and c.pit_mode is PitMode.NONE:
                self._andou.add(i)
            if c.pit_mode is PitMode.NONE:
                self._in_pit[i] = False
            elif c.speed is not None and c.speed < 1.0 and not self._in_pit.get(i) and i in self._andou:
                self._in_pit[i] = True
                stops = self.car_stops.setdefault(i, [])
                lap = c.laps_completed + 1
                if not stops or stops[-1] != lap:
                    stops.append(lap)

    def _track_sectors(self, c: CarState) -> None:
        if not c.sector:
            return
        prev = self._sector_prev.get(c.index)
        fora_do_pit = c.pit_mode is PitMode.NONE
        self._sector_prev[c.index] = (c.sector, bool(c.lap_invalid), fora_do_pit)
        pend = self._sector_pending.setdefault(c.index, [None, None, None, False])
        if c.lap_invalid:
            pend[3] = True
        if prev is None or prev[0] == c.sector or c.sector != prev[0] % 3 + 1:
            return
        k = prev[0] - 1
        v = c.current_sectors[k] if len(c.current_sectors) > k else None
        if prev[1]:
            pend[3] = True
        if v and v >= 5.0 and prev[2] and fora_do_pit:
            pend[k] = v
        if k == 2:
            self.car_lap_sectors.setdefault(c.index, {})[c.laps_completed] = [
                round(x, 3) if x else None for x in pend[:3]]
            if not pend[3]:
                best = self.best_sector_any.setdefault(c.index, [None, None, None])
                for i in range(3):
                    if pend[i] and (best[i] is None or pend[i] < best[i]):
                        best[i] = pend[i]
                if all(pend[:3]):
                    antes = self.best_lap_sectors.get(c.index)
                    if antes is None or sum(pend[:3]) < sum(antes):
                        self.best_lap_sectors[c.index] = [round(x, 3) for x in pend[:3]]
            self._sector_pending[c.index] = [None, None, None, bool(c.lap_invalid)]

    def class_rivals_top_speed(self) -> float | None:
        f, p = self.frame, self.player
        if not f or not p:
            return None
        same_class = {c.index for c in f.cars if not c.is_player and c.race_class == p.race_class}
        tops = sorted(max(v) for i, v in self.rival_lap_tops.items() if i in same_class and v)
        return tops[len(tops) // 2] if tops else None

    def _fuel_key(self) -> str:
        f, p = self.frame, self.player
        return f"{f.session.track_id}|{p.car_name}" if f and p else ""

    def _secas(self) -> list[LapRecord]:
        return [x for x in self.laps if x.time and x.fuel_used and not (x.wet or x.pit or x.first or x.stopped) and x.green]

    def volta_inteira_na_chuva(self) -> bool:
        return any(b.wet and a.wet and a.number == b.number - 1 and not b.pit and b.time
                   for a, b in zip(self.laps, self.laps[1:], strict=False))

    def _volta_molhada(self, rec: LapRecord) -> bool:
        if rec.rain >= MOLHADA_ACIMA:
            return True
        secas = [x.time for x in self._secas() if x.time]
        return bool(self.laps and self.laps[-1].wet and (not secas or not rec.time or rec.time > min(secas) * MOLHADA_VOLTOU))

    def _aprender_na_chuva(self, rec: LapRecord) -> None:
        secas = self._secas()
        if len(secas) < 2 or not rec.time or not rec.fuel_used or self.player is None:
            return
        consumo = rec.fuel_used / sorted(x.fuel_used or 0.0 for x in secas)[len(secas) // 2]
        tempo = rec.time / min(x.time or 1e9 for x in secas)
        if 0.7 <= consumo <= 1.1 and CHUVA_APRENDE <= tempo <= 1.4:
            vals = self.wet_by_car.setdefault(self._car_base(self.player.car_name or ""), [])
            vals.append([consumo, tempo])
            del vals[:-20]

    def na_chuva(self) -> tuple[float, float]:
        vals = [x for x in self.wet_by_car.get(self._car_base(self.player.car_name or ""), []) if x[1] >= CHUVA_APRENDE] \
            if self.player else []
        if len(vals) < CHUVA_VOLTAS_MIN:
            return CHUVA_CONSUMO, CHUVA_RITMO
        consumo, tempo = sorted(a for a, _ in vals), sorted(b for _, b in vals)
        return min(consumo[int(0.75 * len(consumo))], 1.0), min(max(tempo[len(tempo) // 4], 1.0), 1.15)

    def mapa_baixo_deste_carro(self) -> tuple[float | None, float | None]:
        f, p = self.frame, self.player
        if f is None or p is None:
            return None, None
        aqui = self.mapa_baixo_por_carro.get(self._fuel_key())
        if aqui:
            return median(a for a, _ in aqui), median(b for _, b in aqui)
        base, grande = self._car_base(p.car_name or ""), (f.session.track_length or 0.0) >= PISTA_GRANDE_M
        outras = [(k.partition("|")[0], x) for k, v in self.mapa_baixo_por_carro.items()
                  if self._car_base(k.partition("|")[2]) == base for x in v]
        custo = [x[1] for tid, x in outras if tid in self.track_lengths and (self.track_lengths[tid] >= PISTA_GRANDE_M) == grande]
        return median(x[0] for _, x in outras) if outras else None, median(custo) if custo else None

    def anotar(self, chave: str) -> None:
        if len(self.anotados) < 200:
            self.anotados.append(chave)

    def chuva_na_conta(self) -> float:
        from radiochefe.state import weather_plan

        return 0.0 if self.session_rules.refuel_allowed is False else weather_plan.parte_com_chuva(self)

    def _ritmo_ate_o_fim(self, car: CarState | None) -> float | None:
        ritmo, rapida = self._ritmo_ou(car), self.fastest_lap_time()
        if not ritmo or not rapida or car is None or self.player is None or car.race_class != self.player.race_class:
            return ritmo
        parte = self.chuva_na_conta()
        if parte <= 0:
            return ritmo
        molhado = max(ritmo, rapida * self.na_chuva()[1])
        return 1.0 / ((1 - parte) / ritmo + parte / molhado)

    def volta_calma(self, rec: LapRecord) -> bool:
        f = self.frame
        if f is None or f.session.kind is SessionKind.RACE or not rec.time or rec.wet:
            return False
        melhor = min((lap.time for lap in self.laps if lap.time and not lap.wet and not lap.first), default=None)
        recorde = self.records.get(self._fuel_key() or "")
        melhor = min((x for x in (melhor, recorde) if x), default=None)
        return melhor is not None and rec.time > melhor * VOLTA_CALMA

    def _learn_fuel(self, f: TelemetryFrame, rec: LapRecord) -> None:
        if (not rec.fuel_used or rec.fuel_used <= 0 or rec.pit or not rec.green or rec.first or rec.stopped
                or not self._fuel_key()):
            return
        if rec.wet:
            self._aprender_na_chuva(rec)
            return
        if self.volta_calma(rec):
            return
        self.consumo_em[self._fuel_key()] = time.time()
        vals = self.fuel_by_track_car.setdefault(self._fuel_key(), [])
        normal = sorted(vals)[len(vals) // 2] if vals else rec.fuel_used
        if len(vals) >= 2 and not CONSUMO_IGUAL[0] <= rec.fuel_used / normal <= CONSUMO_IGUAL[1]:
            self._consumo_outro.append(rec.fuel_used)
            if len(self._consumo_outro) < 2:
                return
            vals[:] = self._consumo_outro[:-1]
            self.fuel_dist_by_track_car.pop(self._fuel_key(), None)
        self._consumo_outro = []
        vals.append(rec.fuel_used)
        del vals[:-12]
        if len(vals) >= 3:
            nivel, antes = sorted(vals)[len(vals) // 2], self.consumo_normal.get(self._fuel_key())
            if antes is None or nivel <= antes * CONSUMO_IGUAL[1]:
                self.consumo_normal[self._fuel_key()] = nivel
        if len(vals) % 3 == 0:
            self.save_learned()

    def litros_no_1x(self) -> tuple[float, float | None] | None:
        f, p, key = self.frame, self.player, self._fuel_key()
        aqui = self.consumo_normal.get(key) if key else None
        if not aqui or f is None or p is None or not f.session.track_length:
            return None
        base, por_m = self._car_base(p.car_name or ""), []
        for k, v in self.consumo_normal.items():
            tid, _, carro = k.partition("|")
            if tid != f.session.track_id and self.track_lengths.get(tid) and self._car_base(carro) == base:
                por_m.append(v / self.track_lengths[tid])
        if not por_m or aqui / f.session.track_length > CONFERE_1X * min(por_m):
            return None
        voltas: float | None = f.session.laps_total
        recorde = self.records.get(key)
        duracao = f.session.time_total or f.session.time_remaining
        if not voltas and duracao and recorde:
            voltas = math.ceil(duracao / (recorde * 1.03)) + (f.session.extra_laps_after_time or 0)
        total = aqui * (voltas + 1) if voltas else None
        if total and f.car.fuel_capacity_l and total > f.car.fuel_capacity_l:
            total = None
        return aqui, total

    def medido_na_sala(self) -> bool:
        return time.time() - self.consumo_em.get(self._fuel_key(), 0.0) < MEDIDO_NA_SALA_S

    def sem_consumo(self) -> bool:
        metros, quando = self._sem_gastar.get(self._fuel_key(), (0.0, 0.0))
        return metros >= SEM_GASTAR_M and time.time() - quando < MEDIDO_NA_SALA_S

    def known_fuel_per_lap(self) -> float | None:
        self.fuel_estimated = False
        if self.sem_consumo():
            return None
        vals = sorted(sem_extremos(self.fuel_by_track_car.get(self._fuel_key(), [])[-8:]))
        m, litros = self._andou_aqui.get(self._fuel_key(), [0.0, 0.0])
        volta = self.frame.session.track_length if self.frame else None
        if vals and volta and m >= 0.8 * volta and litros > 0:
            aqui = litros / m * volta
            if not CONSUMO_IGUAL[0] <= aqui / vals[len(vals) // 2] <= CONSUMO_IGUAL[1]:
                return aqui * 1.03
        if len(vals) >= 2:
            return vals[min(len(vals) - 1, int(0.75 * len(vals)))]
        f = self.frame
        dist, litres = self.fuel_dist_by_track_car.get(self._fuel_key(), [0.0, 0.0])
        if f and f.session.track_length and dist >= 0.8 * f.session.track_length and litres > 0:
            return litres / dist * f.session.track_length * 1.03
        est = self.fuel_from_other_tracks()
        if est is not None:
            self.fuel_estimated = True
        return est

    @staticmethod
    def _car_base(name: str) -> str:
        return name.split(" - ")[0].strip().lower()

    def fuel_from_other_tracks(self) -> float | None:
        f, p = self.frame, self.player
        if not f or not p or not p.car_name or not f.session.track_length:
            return None
        base = self._car_base(p.car_name)
        per_m = []
        for key, vals in self.fuel_by_track_car.items():
            tid, _, car = key.partition("|")
            length = self.track_lengths.get(tid)
            if tid == f.session.track_id or not length or len(vals) < 2 or self._car_base(car) != base:
                continue
            v = sorted(vals[-8:])
            per_m.append(v[len(v) // 2] / length)
        if not per_m:
            return None
        per_m.sort()
        return per_m[len(per_m) // 2] * f.session.track_length * 1.10

    def _check_record(self, rec: LapRecord) -> float | None:
        key = self._fuel_key()
        if not key or not rec.time or not rec.valid or rec.pit or rec.time <= 0:
            return None
        old = self.records.get(key)
        if old is not None and rec.time >= old - 0.0005:
            return None
        self.records[key] = rec.time
        self.save_learned()
        return old

    def _learn_fuel_distance(self, f: TelemetryFrame) -> None:
        p = self.player
        key = self._fuel_key()
        ok = (p is not None and key and f.session.kind is not SessionKind.TIME_ATTACK
              and f.in_car and p.pit_mode is PitMode.NONE and f.car.fuel_l is not None
              and p.lap_distance is not None and f.session.phase is SessionPhase.GREEN and f.car.speed > 10
              and not f.flags.full_course_yellow and f.session.track_length)
        if not ok:
            self._fd_prev = None
            return
        cur = (p.lap_distance, f.car.fuel_l)
        prev, self._fd_prev = self._fd_prev, cur
        if prev is None:
            return
        dd = (cur[0] - prev[0]) % f.session.track_length
        df = prev[1] - cur[1]
        if 0 < dd < 200 and 0 <= df < 1.0:
            parado = self._sem_gastar.get(key, (0.0, 0.0))[0]
            sem = 0.0 if df > 0 else parado + dd
            self._sem_gastar[key] = (sem, time.time())
            if sem >= SEM_GASTAR_M:
                if parado < SEM_GASTAR_M:
                    for guarda in (self.fuel_dist_by_track_car, self._andou_aqui):
                        if key in guarda:
                            guarda[key][0] = max(guarda[key][0] - parado, 0.0)
                return
            acc = self.fuel_dist_by_track_car.setdefault(key, [0.0, 0.0])
            aqui = self._andou_aqui.setdefault(key, [0.0, 0.0])
            for x in (acc, aqui):
                if x[0] >= SEM_GASTAR_M and x[1] <= 0:
                    x[:] = [0.0, 0.0]
            acc[0] += dd
            acc[1] += df
            aqui[0] += dd
            aqui[1] += df
            if aqui[0] >= 0.8 * f.session.track_length:
                self.consumo_em[key] = time.time()

    def _update_reference(self, f: TelemetryFrame, rec: LapRecord) -> None:
        p = f.player
        if p and rec.time and not rec.pit and not rec.first:
            chave = (f.session.track_id, p.car_name)
            self.ritmo_by_track_car[chave] = min(self.ritmo_by_track_car.get(chave, 1e9), rec.time)
        if f.session.kind is SessionKind.RACE or not p or rec.pit or rec.damaged or not rec.valid:
            return
        ref = self.reference_by_track_car.setdefault((f.session.track_id, p.car_name), {})
        before = dict(ref)
        if rec.top_speed:
            ref["top_speed"] = max(ref.get("top_speed", 0.0), rec.top_speed)
        if rec.time:
            ref["best_lap"] = min(ref.get("best_lap", 1e9), rec.time)
        if ref != before:
            self.save_learned()


class RecentEvents:

    def __init__(self, maxlen: int = 200) -> None:
        self.items: deque[ev.Event] = deque(maxlen=maxlen)

    def extend(self, events: list[ev.Event]) -> None:
        self.items.extend(events)
