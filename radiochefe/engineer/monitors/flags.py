from __future__ import annotations

import math

from radiochefe.engineer import punicao
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.speech_out.phrases import Phrases
from radiochefe.state import events as ev
from radiochefe.state.fila_sc import FilaDoSafetyCar
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import Flag, PitMode, SessionKind, SessionPhase

YELLOW_REPEAT_S = 15.0
DT_PELO_LIMITE_S = 10.0
SC_AVISO_S = 10.0
_YELLOWS = (Flag.YELLOW, Flag.DOUBLE_YELLOW)
_ACCIDENT_REASONS = {"batida_individual", "batida_entre_carros", "carro_obstruindo"}


class FlagsMonitor(Monitor):
    name = "bandeiras"

    def __init__(self, phrases: Phrases, drive_through_laps: int | None = None) -> None:
        super().__init__(phrases)
        self.drive_through_laps = drive_through_laps
        self.wait_limit_s = 0.0
        self.hazards = None
        self.reset()

    def reset(self) -> None:
        self.last_yellow_t = -1e9
        self.yellow_announced = False
        self.dt_last_lap_warned = False
        self.dt_warn_pending = False
        self.sc_active = False
        self.sc_resume_said = False
        self.sc_ultima_dita = False
        self.sc_end_t = -1e9
        self.fila = FilaDoSafetyCar()
        self.fila_t: float | None = None
        self.tl_pending: tuple[int, float] | None = None
        self.tl_t = self.dt_t = -1e9
        self.pena_lida: float | None = None

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        f = ctx.frame
        if f is None:
            return out
        quali_lap = f.session.kind is SessionKind.QUALIFY
        if self.tl_pending and (ctx.track_limit_max or f.t - self.tl_pending[1] >= self.wait_limit_s):
            count, self.tl_pending = self.tl_pending[0], None
            out.append(self._aviso_de_limite(ctx, count))
        if self.pena_lida is not None:
            segundos, self.pena_lida = self.pena_lida, None
            out.append(self.msg(ctx, "punicao", "punicao_lida", Priority.ALTA, level=1, ttl=25,
                                pen=N.extenso(round(segundos)), total=punicao.somar(ctx, segundos)))
        if (fila := self._sc_quanto_falta(ctx)) is not None:
            out.append(fila)
        running = f.session.phase in (SessionPhase.GREEN, SessionPhase.FORMATION, SessionPhase.COUNTDOWN)

        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
            elif not running or ctx.over:
                continue
            elif isinstance(e, ev.FlagChanged):
                out.extend(self._flag(ctx, e, quali_lap))
            elif isinstance(e, ev.TrackLimitWarning):
                if self.wait_limit_s > 0 and ctx.track_limit_max is None:
                    self.tl_pending = (e.count, f.t)
                else:
                    out.append(self._aviso_de_limite(ctx, e.count))
            elif isinstance(e, ev.SafetyCarChanged):
                out.append(self._safety_car(ctx, e))
            elif isinstance(e, ev.DriveThroughReceived):
                self.dt_last_lap_warned = False
                self.dt_t = f.t
                pelo_limite = self.tl_pending is not None or f.t - self.tl_t <= DT_PELO_LIMITE_S or any(
                    isinstance(x, ev.TrackLimitWarning) for x in events)
                self.tl_pending = None
                n_antes = len(out)
                acaba = self.corrida_acaba_em(ctx)
                if acaba is not None:
                    self.dt_last_lap_warned = acaba <= 1
                    frase = ("drive_through_sem_tempo", "drive_through_fim_agora")[acaba] if acaba < 2 else "drive_through_no_fim"
                    out.append(self.msg(ctx, "dt", frase, Priority.ALTA, level=1, ttl=20, voltas=N.voltas(acaba)))
                elif self.drive_through_laps:
                    out.append(self.msg(ctx, "dt", "drive_through", Priority.ALTA, level=1, ttl=20,
                                        voltas=N.quantidade(self.drive_through_laps, L("volta", "lap"), L("voltas",
                                                                                                          "laps"), True)))
                else:
                    out.append(self.msg(ctx, "dt", "drive_through_sem_prazo", Priority.ALTA, level=1, ttl=20))
                for m in out[n_antes:]:
                    if m is not None and pelo_limite:
                        m.text += L(" Foi pelo limite de pista.", " It's for track limits.")
            elif isinstance(e, ev.DriveThroughServed):
                out.append(self.msg(ctx, "dt", "drive_through_cumprido", Priority.NORMAL, level=3, ttl=30))
            elif isinstance(e, ev.StopGoReceived):
                out.append(self.msg(ctx, "sg", "stop_go", Priority.ALTA, level=1, ttl=20))
            elif isinstance(e, ev.LapCompleted) and ctx.dt_received_lap is not None and self.drive_through_laps:
                deadline = ctx.dt_received_lap + self.drive_through_laps
                acaba = self.corrida_acaba_em(ctx)
                if not self.dt_last_lap_warned and (e.number >= deadline - 1 or (acaba is not None and acaba <= 1)):
                    self.dt_last_lap_warned = True
                    self.dt_warn_pending = True
        if self.dt_warn_pending and ctx.player and not ctx.pagando_drive_through():
            self.dt_warn_pending = False
            if ctx.dt_received_lap is not None:
                frase = "drive_through_fim_agora" if self.corrida_acaba_em(ctx) == 1 else "drive_through_ultima"
                if self.corrida_acaba_em(ctx) != 0:
                    out.append(self.msg(ctx, "dt", frase, Priority.EMERGENCIA, level=1, ttl=30))
        return out

    def corrida_acaba_em(self, ctx: RaceContext) -> int | None:
        faltam = ctx.laps_remaining()
        if faltam is None or not self.drive_through_laps:
            return None
        n = max(math.ceil(faltam - 0.2), 1) - 1
        usadas = ctx.laps_completed - ctx.dt_received_lap if ctx.dt_received_lap is not None else 0
        return n if n < self.drive_through_laps - usadas else None

    def _flag(self, ctx: RaceContext, e: ev.FlagChanged, quali_lap: bool) -> list[Message | None]:
        t = e.t
        if self.hazards is not None:
            self.hazards.amarela_atras = False
        if e.new in _YELLOWS:
            if e.player_caused or t - self.last_yellow_t < YELLOW_REPEAT_S:
                self.last_yellow_t = t
                return []
            onde = self.hazards.onde_foi(ctx) if self.hazards is not None and e.reason in _ACCIDENT_REASONS else None
            if onde == "atras":
                self.hazards.amarela_atras = True
                self.yellow_announced = False
                return []
            self.last_yellow_t = t
            self.yellow_announced = True
            if e.reason in _ACCIDENT_REASONS and self.hazards is not None and self.hazards.ja_avisado(ctx):
                self.yellow_announced = False
                return []
            if e.reason in _ACCIDENT_REASONS and (onde == "frente" or self.hazards is None):
                m = self.msg(ctx, "amarela", "amarela_acidente", Priority.EMERGENCIA, level=1, ttl=8)
                if m is not None and self.hazards is not None:
                    m.still_valid = lambda: not self.hazards.ja_avisado(ctx) and self.hazards.onde_foi(ctx) != "atras"
                return [m]
            if quali_lap:
                return []
            return [self.msg(ctx, "amarela", "amarela", Priority.ALTA, level=2, ttl=8)]
        if e.new is Flag.GREEN and e.old in _YELLOWS and self.yellow_announced:
            self.yellow_announced = False
            if self.sc_active or t - self.sc_end_t < 10.0:
                return []
            return [self.msg(ctx, "amarela", "verde", Priority.ALTA, level=2, ttl=6)]
        if e.new is Flag.BLACK:
            return [self.msg(ctx, "preta", "preta", Priority.EMERGENCIA, level=1, ttl=15)]
        return []

    def _aviso_de_limite(self, ctx: RaceContext, count: int) -> Message | None:
        t = self.tl_t = ctx.frame.t
        if t - self.dt_t <= DT_PELO_LIMITE_S:
            return None
        m = self._track_limits(ctx, count)
        if m is not None:
            m.still_valid = lambda: self.dt_t < t
        return m

    @staticmethod
    def _cedo(ctx: RaceContext) -> bool:
        falta = ctx.laps_remaining()
        return (ctx.frame.session.kind is SessionKind.RACE and falta is not None
                and ctx.laps_completed + ctx.lap_fraction() < falta)

    def _track_limits(self, ctx: RaceContext, count: int) -> Message | None:
        limit = ctx.track_limit_max
        ordinal = N.ordinal(count)
        if limit:
            limit = int(limit)
            de = N.extenso(limit)
            if count > limit:
                return self.msg(ctx, "tl", "track_limits_passou", Priority.EMERGENCIA, level=1, ttl=15,
                                ordinal=ordinal, limite=de)
            if count > 1 and limit - count <= 1 and self._cedo(ctx):
                return self.msg(ctx, "tl", "track_limits_cedo_ultimo" if count == limit else "track_limits_cedo", Priority.ALTA,
                                level=1, ttl=15, ordinal=ordinal, limite=de)
            if count == limit:
                return self.msg(ctx, "tl", "track_limits_ultimo", Priority.ALTA, level=1, ttl=15, ordinal=ordinal,
                                limite=de)
            if count == limit - 1:
                return self.msg(ctx, "tl", "track_limits_penultimo", Priority.ALTA, level=2, ttl=15,
                                ordinal=ordinal, limite=de)
            if count == 1:
                return self.msg(ctx, "tl", "track_limits_restam", Priority.ALTA, level=2, ttl=15, ordinal=ordinal,
                                limite=de)
            return self.msg(ctx, "tl", "track_limits_de", Priority.NORMAL, level=3, ttl=15, ordinal=ordinal,
                            limite=de)
        if count == 1:
            return self.msg(ctx, "tl", "track_limits_primeiro", Priority.ALTA, level=2, ttl=15)
        return self.msg(ctx, "tl", "track_limits", Priority.ALTA, level=2, ttl=15, ordinal=ordinal)

    def _sc_quanto_falta(self, ctx: RaceContext) -> Message | None:
        f, p, lider = ctx.frame, ctx.player, ctx.leader()
        passo = self.fila.observe(f)
        if not f.flags.full_course_yellow:
            self.fila_t = None
            return None
        if passo is not None and passo[0] == "fila":
            self.fila_t = f.t
        if (self.fila_t is None or f.t - self.fila_t < SC_AVISO_S or f.flags.safety_car_phase != "pits_open" or p is None
                or p.pit_mode is not PitMode.NONE or f.session.kind is not SessionKind.RACE):
            return None
        verde = ctx.volta_da_relargada()
        dele, meu = ctx.progress(lider) if lider is not None else None, ctx.progress(p)
        if verde is None or dele is None or meu is None:
            return None
        self.fila_t = None
        faltam = verde - round(dele - meu) - p.laps_completed
        if faltam < 1:
            return None
        return self.msg(ctx, "sc_fila", "safety_car_sai_nesta" if faltam < 2 else "safety_car_fica", Priority.ALTA, level=2,
                        ttl=25, mais=N.quantidade(math.ceil(faltam) - 1, L("volta", "lap"), L("voltas", "laps"), True))

    def _safety_car(self, ctx: RaceContext, e: ev.SafetyCarChanged) -> Message | None:
        if e.active and e.phase == "resume" and not self.sc_resume_said:
            self.sc_active = self.sc_resume_said = True
            return self.msg(ctx, "sc", "safety_car_relargada", Priority.ALTA, level=1, ttl=20)
        if e.active and e.phase == "last_lap" and self.sc_active and not self.sc_ultima_dita:
            self.sc_ultima_dita = True
            return self.msg(ctx, "sc", "safety_car_ultima_volta", Priority.ALTA, level=1, ttl=20)
        if e.active and not self.sc_active:
            self.sc_active = True
            return self.msg(ctx, "sc", "safety_car", Priority.ALTA, level=1, ttl=20)
        if not e.active and self.sc_active:
            self.sc_active = self.sc_resume_said = self.sc_ultima_dita = False
            self.sc_end_t = e.t
            return self.msg(ctx, "sc", "safety_car_fim", Priority.ALTA, level=1, ttl=10)
        return None
