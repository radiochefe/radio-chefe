from __future__ import annotations

from radiochefe import idioma
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase

SECTOR_OK_S = 0.10
IGUAL_S = 0.05
FANTASMA_SETOR_MAX_S = 1.0
PRACTICE_EVERY_LAPS = 3
ESPERA_TEMPO_S = 4.0
END_WAIT_S = 150.0
INVALID_HOLD_S = 0.8
PERTO_DO_BOX_M = 600.0
PASSOU_DO_BOX_M = 50.0
BOX_HOLD_MAX_S = 40.0
LATE_LAP_FRACTION = 0.8
NEXT_LAP_WINDOW_S = 15.0
SESSIONS = (SessionKind.PRACTICE, SessionKind.QUALIFY, SessionKind.WARMUP, SessionKind.TIME_ATTACK)


def _rivals(ctx: RaceContext):
    p = ctx.player
    return [c for c in field.competitors(ctx.frame) if not c.is_player and (p is None or c.race_class == p.race_class)]


def gap_txt(x: float) -> str:
    txt = N.segundos(x)
    return txt + (L(" de segundo", "") if x < 1.0 and "segundo" not in txt else "")


def pos_txt(n: int | None) -> str:
    return L(f"pê {N.extenso(n)}", f"P {N.extenso(n)}") if n else L("sem posição", "no position")


class PracticeQualiMonitor(Monitor):
    name = "treino"

    def __init__(self, phrases) -> None:
        super().__init__(phrases)
        self.tt_melhor: dict[tuple[str, str], float] = {}
        self.reset()

    def reset(self) -> None:
        self.start_said = False
        self.chequered_t: float | None = None
        self.end_said = False
        self.linha_antes: float | None = None
        self.linha_t = -1e9
        self.laps_since_talk = 0
        self.invalid_prev = False
        self.dist_antes: float | None = None
        self.invalid_pending: float | None = None
        self.invalid_late = False
        self.invalid_lap, self.invalid_box = 0, False
        self.invalid_laps: set[int] = set()
        self.box_lap: int | None = None
        self.late_lap: int | None = None
        self.cross_t: float | None = None
        self.last_laps: int | None = None

    @staticmethod
    def _best_valid(ctx: RaceContext) -> float | None:
        times = [lap.time for lap in ctx.laps if lap.time and lap.valid and not lap.pit]
        game = ctx.player.best_lap if ctx.player else None
        cands = times + ([game] if game else [])
        return min(cands) if cands else None

    @staticmethod
    def position(ctx: RaceContext, best: float | None) -> int | None:
        if best is None:
            return None
        return 1 + sum(1 for c in _rivals(ctx) if c.best_lap and c.best_lap < best)

    @staticmethod
    def _rivals_best(ctx: RaceContext):
        others = [(c.best_lap, c) for c in _rivals(ctx) if c.best_lap]
        return min(others, key=lambda x: x[0]) if others else (None, None)

    def sector_text(self, ctx: RaceContext) -> str:
        p = ctx.player
        mine = list(p.best_sectors or ())
        if len(mine) < 3 or any(x is None for x in mine[:3]):
            return ""
        if not any(any(c.best_sectors or ()) for c in _rivals(ctx)):
            return ""
        best = []
        for i in range(3):
            vals = [c.best_sectors[i] for c in [p, *_rivals(ctx)] if len(c.best_sectors) > i and c.best_sectors[i]]
            best.append(min(vals) if vals else None)
        if any(b is None for b in best):
            return ""
        losses = [m - b for m, b in zip(mine[:3], best, strict=False)]
        worst = max(range(3), key=lambda i: losses[i])
        if losses[worst] < SECTOR_OK_S:
            return L(" Seus três setores estão no ritmo dos mais rápidos.",
                     " All three of your sectors are on the pace of the fastest.")
        good = [i for i in range(3) if losses[i] < SECTOR_OK_S]
        perda = N.segundos(losses[worst])
        setor = N.extenso(worst + 1)
        if not good:
            return L(f" Perdendo nos três setores, mais no setor {setor}: {perda} para o melhor setor {setor} da sessão.",
                     f" Losing in all three sectors, most in sector {setor}: {perda} to the best sector {setor} of the session.")
        bons = L(" e ", " and ").join(N.extenso(i + 1) for i in good)
        if idioma.ingles():
            plural = len(good) > 1
            return (f" Sector{'s' if plural else ''} {bons} {'are' if plural else 'is'} good. In sector {setor} you lose "
                    f"{perda} to the best of the session.")
        verbo = "estão bons" if len(good) > 1 else "está bom"
        return (f" {'Setores' if len(good) > 1 else 'Setor'} {bons} {verbo}. "
                f"No setor {setor} você perde {perda} para o melhor da sessão.")

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        f, p = ctx.frame, ctx.player
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        if f is None or p is None or f.session.kind not in SESSIONS:
            return out
        quali = f.session.kind is SessionKind.QUALIFY
        for e in events:
            if isinstance(e, ev.SessionFinished) and self.chequered_t is None:
                self.chequered_t = f.t
            elif isinstance(e, ev.LapCompleted):
                if self.chequered_t is not None:
                    out.append(self._end(ctx))
                else:
                    out.append(self._lap(ctx, e, quali))

        self._cruzou_ou_saiu(f, p)
        out.append(self._invalid(ctx))
        if quali and not self.start_said and f.session.phase in (SessionPhase.GREEN, SessionPhase.COUNTDOWN) \
                and f.in_car and p.pit_mode is PitMode.NONE and self.chequered_t is None:
            self.start_said = True
            out.append(self.msg(ctx, "inicio", "classificacao_comecou", Priority.NORMAL, level=3, ttl=30))

        if self.chequered_t is not None and not self.end_said and \
                (p.pit_mode is not PitMode.NONE or f.t - self.chequered_t > END_WAIT_S
                 or self.linha_t >= self.chequered_t - 0.5 and f.t - self.linha_t > ESPERA_TEMPO_S):
            out.append(self._end(ctx))
        return out

    def _cruzou_ou_saiu(self, f, p) -> None:
        d, antes = p.lap_distance, self.linha_antes
        self.linha_antes = d
        volta = f.session.track_length
        if d is not None and antes is not None and volta and antes - d > volta / 2:
            self.linha_t = f.t

    def _invalid(self, ctx: RaceContext) -> Message | None:
        f, p = ctx.frame, ctx.player
        t = f.t
        if self.last_laps is not None and p.laps_completed > self.last_laps:
            self.cross_t = t
        self.last_laps = p.laps_completed
        lap = p.laps_completed + 1
        invalid = bool(p.lap_invalid)
        if p.pit_mode is not PitMode.NONE:
            self.box_lap = p.laps_completed
        elif self._cruzou_a_linha(p.lap_distance, f.session.track_length):
            self.box_lap = None
        self.dist_antes = p.lap_distance
        saida_do_box = self.box_lap == p.laps_completed
        if invalid and not self.invalid_prev and lap not in self.invalid_laps and p.pit_mode is PitMode.NONE \
                and f.in_car and self.chequered_t is None and not saida_do_box:
            length = f.session.track_length
            self.invalid_pending, self.invalid_lap = t, lap
            self.invalid_box = self._ate_o_box(ctx)
            self.invalid_late = bool(length and p.lap_distance is not None
                                     and p.lap_distance >= LATE_LAP_FRACTION * length)
        self.invalid_prev = invalid
        if self.invalid_pending is None:
            return None
        virou = self.invalid_box and lap > self.invalid_lap
        if p.pit_mode is not PitMode.NONE or not invalid and not virou:
            self.invalid_pending = None
            return None
        if t - self.invalid_pending < INVALID_HOLD_S:
            return None
        if self.invalid_box and not virou and t - self.invalid_pending < BOX_HOLD_MAX_S and self._ate_o_box(ctx, PASSOU_DO_BOX_M):
            return None
        self.invalid_pending, lap = None, self.invalid_lap
        self.invalid_laps.add(lap)
        carried = self.late_lap == lap - 1 and self.cross_t is not None and t - self.cross_t <= NEXT_LAP_WINDOW_S
        self.late_lap = lap if self.invalid_late else None
        if carried:
            return self.msg(ctx, "invalida", "volta_invalidada_proxima", Priority.ALTA, level=2, ttl=30)
        return self.msg(ctx, "invalida", "volta_invalidada_agora", Priority.ALTA, level=2, ttl=30)

    @staticmethod
    def _ate_o_box(ctx: RaceContext, passou: float = 0.0) -> bool:
        entrada, conhecida = ctx.pit_entry_distance()
        d, volta = ctx.player.lap_distance, ctx.frame.session.track_length
        if entrada is None or d is None or not volta or not (conhecida or ctx.frame.car.pit_requested):
            return False
        return (entrada + passou - d) % volta <= (PERTO_DO_BOX_M if conhecida else 2 * PERTO_DO_BOX_M) + passou

    def _cruzou_a_linha(self, d: float | None, length: float | None) -> bool:
        return bool(length and d is not None and self.dist_antes is not None
                    and self.dist_antes > 0.9 * length and d < 0.1 * length)

    def _lap(self, ctx: RaceContext, e: ev.LapCompleted, quali: bool) -> Message | None:
        if not e.time:
            return None
        p = ctx.player
        game_pb = p.best_lap is not None and abs(e.time - p.best_lap) < 0.002
        said = e.number in self.invalid_laps
        if (e.pit or not e.valid) and not game_pb:
            if quali and not e.pit and not said:
                return self.msg(ctx, "invalida", "volta_invalidada", Priority.ALTA, level=2, ttl=15)
            return None
        best = self._best_valid(ctx)
        rival, quem = self._rivals_best(ctx)
        pb = game_pb or (best is not None and e.time <= best + 1e-6)
        pos = pos_txt(self.position(ctx, best if not pb else e.time))
        tempo = N.tempo_volta(e.time)
        self.laps_since_talk += 1
        if quali:
            if not pb:
                return self.msg(ctx, "volta", "quali_nao_melhorou", Priority.ALTA, level=3, ttl=20, tempo=tempo,
                                pos=pos)
            if rival is None or e.time < rival:
                frase, gap = "quali_pole", gap_txt(rival - e.time) if rival else ""
                if rival is None:
                    frase = "quali_pole_sozinho"
            else:
                frase, gap = "quali_volta", gap_txt(e.time - rival)
            self.laps_since_talk = 0
            return self.msg(ctx, "volta", frase, Priority.ALTA, level=2, ttl=20, tempo=tempo, gap=gap,
                            pos=pos, setores=self.sector_text(ctx))
        if rival is None and (ctx.frame.session.kind is SessionKind.TIME_ATTACK or not _rivals(ctx)):
            return self._contra_mim(ctx, e, tempo)
        if ctx.frame.session.kind is SessionKind.TIME_ATTACK:
            chave = (ctx.frame.session.track_id or "", p.car_name or p.car_class or "")
            dia = self.tt_melhor.get(chave)
            if pb and dia is not None and e.time >= dia - 1e-6:
                pb = False
            if pb and e.valid and not e.pit:
                self.tt_melhor[chave] = e.time
            return self._time_trial(ctx, e.time, pb, rival, tempo)
        if pb:
            self.laps_since_talk = 0
            if rival is None or e.time < rival:
                return self.msg(ctx, "volta", "treino_mais_rapido", Priority.ALTA, level=3, ttl=25, tempo=tempo,
                                setores=self.sector_text(ctx))
            return self.msg(ctx, "volta", "treino_melhorou", Priority.ALTA, level=3, ttl=25, tempo=tempo,
                            pos=pos, gap=N.segundos(e.time - rival), setores=self.sector_text(ctx))
        if self.laps_since_talk >= PRACTICE_EVERY_LAPS:
            setores = self.sector_text(ctx)
            if setores:
                self.laps_since_talk = 0
                return self.msg(ctx, "volta", "treino_setores", Priority.ALTA, level=3, ttl=25,
                                setores=setores.strip())
        return None

    def _contra_mim(self, ctx: RaceContext, e: ev.LapCompleted, tempo: str) -> Message | None:
        esta = next((lap for lap in reversed(ctx.laps) if lap.number == e.number), None)
        antes = [lap for lap in ctx.laps if lap.time and lap.valid and not lap.pit and lap is not esta]
        if ctx.tt_anterior is not None:
            antes.append(ctx.tt_anterior)
        self.laps_since_talk = 0
        if not antes:
            return self.msg(ctx, "volta", "sozinho_primeira", Priority.ALTA, level=3, ttl=25, tempo=tempo)
        ref = min(antes, key=lambda lap: lap.time)
        ganho = ref.time - e.time
        setores = self._setores_contra(esta.sectors if esta else (), ref.sectors, ganho > 0)
        if abs(ganho) < IGUAL_S:
            return self.msg(ctx, "volta", "sozinho_igual", Priority.ALTA, level=3, ttl=25, tempo=tempo, setores=setores)
        return self.msg(ctx, "volta", "sozinho_melhorou" if ganho > 0 else "sozinho_piorou", Priority.ALTA, level=3, ttl=25,
                        tempo=tempo, gap=N.segundos(abs(ganho)), setores=setores)

    @staticmethod
    def _setores_contra(esta: tuple, ref: tuple, melhorou: bool) -> str:
        if len(esta) < 3 or len(ref) < 3 or not all(esta[:3]) or not all(ref[:3]):
            return ""
        ganhos = [r - x for x, r in zip(esta[:3], ref[:3], strict=True)]
        mais, menos = max(range(3), key=lambda i: ganhos[i]), min(range(3), key=lambda i: ganhos[i])
        ganhou = perdeu = ""
        if ganhos[mais] >= SECTOR_OK_S:
            s, g = N.extenso(mais + 1), N.segundos(ganhos[mais])
            ganhou = (L(f" Ganhou mais no setor {s}, {g}.", f" You gained most in sector {s}, {g}.") if melhorou
                      else L(f" No setor {s}, ganhou {g}.", f" In sector {s} you gained {g}."))
        if ganhos[menos] <= -SECTOR_OK_S:
            s, g = N.extenso(menos + 1), N.segundos(-ganhos[menos])
            perdeu = (L(f" No setor {s}, perdeu {g}.", f" In sector {s} you lost {g}.") if melhorou
                      else L(f" Perdeu mais no setor {s}, {g}.", f" You lost most in sector {s}, {g}."))
        return ganhou + perdeu if melhorou else perdeu + ganhou

    def _setores_fantasma(self, ctx: RaceContext) -> str:
        mine = list(ctx.player.best_sectors or ())
        for c in _rivals(ctx):
            g = list(c.best_sectors or ())
            if len(mine) >= 3 and len(g) >= 3 and all(mine[:3]) and all(g[:3]) and \
                    max(gi - mi for gi, mi in zip(g[:3], mine[:3], strict=False)) > FANTASMA_SETOR_MAX_S:
                return ""
        txt = self.sector_text(ctx)
        for a, b in ((" para o melhor setor ", " para o fantasma no setor "), (" para o melhor da sessão", " para o fantasma"),
                     ("no ritmo dos mais rápidos", "no ritmo do fantasma"),
                     (" to the best sector ", " to the ghost in sector "), (" to the best of the session", " to the ghost"),
                     ("on the pace of the fastest", "on the ghost's pace")):
            txt = txt.replace(a, b)
        return txt.replace(" da sessão.", ".").replace(" of the session.", ".")

    def _time_trial(self, ctx: RaceContext, t: float, pb: bool, fantasma: float, tempo: str) -> Message | None:
        setores = self._setores_fantasma(ctx)
        if pb:
            self.laps_since_talk = 0
            if t < fantasma:
                return self.msg(ctx, "volta", "tt_melhor", Priority.ALTA, level=3,
                                ttl=25, tempo=tempo, setores=setores)
            return self.msg(ctx, "volta", "tt_melhorou", Priority.ALTA, level=3, ttl=25, tempo=tempo,
                            gap=N.segundos(t - fantasma), setores=setores)
        if self.laps_since_talk >= PRACTICE_EVERY_LAPS and setores:
            self.laps_since_talk = 0
            return self.msg(ctx, "volta", "treino_setores", Priority.ALTA, level=3, ttl=25, setores=setores.strip())
        return None

    def _end(self, ctx: RaceContext) -> Message | None:
        if self.end_said:
            return None
        self.end_said = True
        f = ctx.frame
        if f.session.kind is SessionKind.TIME_ATTACK or f.session.test_day:
            return None
        quali = f.session.kind is SessionKind.QUALIFY
        best = self._best_valid(ctx)
        pos, total = self.position(ctx, best) or ctx.class_position(), len(_rivals(ctx)) + 1
        if best is None or pos is None:
            m = self.msg(ctx, "fim", "quali_fim_sem_volta" if quali else "treino_fim_sem_volta", Priority.ALTA,
                         level=2, ttl=40)
        else:
            rival, _ = self._rivals_best(ctx)
            gap = gap_txt(best - rival) if rival and best > rival else ""
            values = {"pos": pos_txt(pos), "total": N.extenso(total), "tempo": N.tempo_volta(best), "gap": gap}
            if quali:
                frase = ("quali_fim_pole" if pos == 1 else "quali_fim_primeira_fila" if pos == 2 else
                         "quali_fim_segunda_fila" if pos <= 4 else "quali_fim_meio" if pos <= total / 2 else
                         "quali_fim_atras")
            else:
                frase = ("treino_fim_primeiro" if pos == 1 else "treino_fim_bom" if pos <= 3 else
                         "treino_fim_meio" if pos <= total / 2 else "treino_fim_atras")
            m = self.msg(ctx, "fim", frase, Priority.ALTA, level=2, ttl=40, **values)
        if m is not None:
            m.post_race_ok = True
            m.level = 1
        return m
