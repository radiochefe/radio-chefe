from __future__ import annotations

import re
import statistics
from collections import deque
from dataclasses import dataclass, field
from typing import NamedTuple

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.engineer.monitors.guided_lap import dur_s
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind, SessionPhase
from radiochefe.tracks.names import com_artigo, do, no

CORNER_SAMPLES = 5
MIN_COMPARE = 2
CORNER_DELTA_S = 0.08
BATTLE_GAP_S = 1.2
BATTLE_LAPS = 2
BATTLE_REPEAT_LAPS = 4
LOCK_SLIP = 0.25
SPIN_SLIP = -0.25
SLIP_HOLD_S = 0.2
SPIN_YAW = 0.8
DEFAULT_RADIUS = 0.34
BRAKE_ZONE_M = 180.0
EXIT_ZONE_M = 120.0
SLIP_REPEAT_S = 20.0
HABIT_LAPS = 3
CONSIST_LAPS = 6
CONSIST_GOOD_PCT = 0.5
CONSIST_BAD_PCT = 1.5
CONSIST_LAPS_LONG = 10
CONSIST_LONG_LAPS, CONSIST_LONG_S = 25, 2400.0
CONSIST_ALWAYS_GOOD_S = 0.5
CONSIST_OUTLIER = 1.015
CONSIST_OUTLIER_LONG = 1.01
CONSIST_REPEAT_LAPS = 8


class Consistencia(NamedTuple):
    media: float
    faixa: float
    voltas: int
    erros: int
    ritmo: float


NUMERADA = re.compile(r"(curva|turn) \d+$", re.I)
FREADA_ANTES_M = 90.0
FOLGA_DA_DICA_S = 2.5
ANTES_DA_FAMOSA_S = 14.0
DICA_DEPOIS_DE_TRAVAR_S = 20.0
DISPUTA_S = 1.0
PERDIDAS_ATE = 2

@dataclass
class Dica:
    chave: str
    trecho: int
    famosa: bool
    longe: str
    perto: str
    curta: str
    perdidas: set[int] = field(default_factory=set)

    @property
    def perdeu(self) -> bool:
        return len(self.perdidas) >= PERDIDAS_ATE


class CornersMonitor(Monitor):
    name = "curvas"

    def __init__(self, phrases, track_provider=None) -> None:
        super().__init__(phrases)
        self.track_provider = track_provider
        self.radius: list[deque[float]] = [deque(maxlen=300) for _ in range(4)]
        self.economia = None
        self.reset()

    def reset(self) -> None:
        self.prev_d: dict[int, tuple[float, float]] = {}
        self.entry_t: dict[tuple[int, int], float] = {}
        self.times: dict[tuple[int, int], deque[float]] = {}
        self.battle_with: tuple[int, str] | None = None
        self.battle_since_lap: int | None = None
        self.battle_said_lap = -99
        self.slip_since: dict[str, float] = {}
        self.slip_said_t = self.slip_t = -1e9
        self.lap_slips: list[tuple[str, str]] = []
        self.slip_history: deque[set[str]] = deque(maxlen=HABIT_LAPS)
        self.habit_said: set[str] = set()
        self.onde: dict[str, int] = {}
        self.dica: Dica | None = None
        self.consist_said_lap = -99

    def segments(self, ctx: RaceContext) -> list[tuple[str, float, float]]:
        track = self.track_provider(ctx) if self.track_provider else None
        if track is None or not track.corners:
            return []
        out: list[tuple] = []
        numeradas = {c.nome.lower() for c in track.corners if c.nome.lower().startswith("curva ") and c.nome[6:].isdigit()}
        for c in sorted(track.corners, key=lambda c: c.inicio_m):
            if out and out[-1][3] == c.nome.lower():
                out[-1] = (out[-1][0], out[-1][1], max(out[-1][2], c.fim_m), out[-1][3])
            else:
                falada = c.falada()
                if falada.lower() in numeradas and falada.lower() != c.nome.lower():
                    falada = c.nome
                out.append((falada, c.inicio_m, c.fim_m, c.nome.lower()))
        return [x[:3] for x in out]

    def _nome_do_trecho(self, ctx: RaceContext, i: int) -> str:
        track = self.track_provider(ctx) if self.track_provider else None
        nomes: list[str] = []
        for c in sorted(track.corners, key=lambda c: c.inicio_m) if track else ():
            if not nomes or nomes[-1] != c.nome.lower():
                nomes.append(c.nome.lower())
        return nomes[i] if i < len(nomes) else ""

    @staticmethod
    def _crossed(prev: float, cur: float, mark: float, length: float) -> float | None:
        if cur >= prev:
            return (mark - prev) / (cur - prev) if prev < mark <= cur and cur > prev else None
        if cur + length - prev > length / 2:
            return None
        span = cur + length - prev
        m = mark if mark > prev else mark + length
        return (m - prev) / span if prev < m <= prev + span else None

    def corner_median(self, idx: int, seg: int) -> float | None:
        q = self.times.get((idx, seg))
        return statistics.median(q) if q and len(q) >= MIN_COMPARE else None

    def compare(self, ctx: RaceContext, other_idx: int) -> list[tuple[str, float]]:
        p = ctx.player
        out = []
        for i, (name, _a, _b) in enumerate(self.segments(ctx)):
            mine, his = self.corner_median(p.index, i), self.corner_median(other_idx, i)
            if mine is not None and his is not None:
                out.append((name, mine - his))
        return out

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or not f.session.track_length:
            return out
        length, t = f.session.track_length, f.t
        segs = self.segments(ctx)
        green = f.session.phase is SessionPhase.GREEN and not f.flags.full_course_yellow
        if segs:
            self._corner_times(f, segs, length, green)
        if f.in_car and p.pit_mode is PitMode.NONE and green:
            out.append(self._slips(ctx, segs, length, t))
            out.append(self._falar_dica(ctx, segs, length))
        for e in events:
            if isinstance(e, ev.LapCompleted):
                out.extend(self._lap(ctx, e))
        return out

    def _corner_times(self, f, segs, length: float, green: bool) -> None:
        for c in f.cars:
            if c.lap_distance is None:
                continue
            prev = self.prev_d.get(c.index)
            self.prev_d[c.index] = (f.t, c.lap_distance)
            if prev is None or c.pit_mode is not PitMode.NONE or not green:
                if c.pit_mode is not PitMode.NONE or not green:
                    for i in range(len(segs)):
                        self.entry_t.pop((c.index, i), None)
                continue
            t0, d0 = prev
            for i, (_name, a, b) in enumerate(segs):
                fr = self._crossed(d0, c.lap_distance, a, length)
                if fr is not None:
                    self.entry_t[(c.index, i)] = t0 + fr * (f.t - t0)
                fr = self._crossed(d0, c.lap_distance, b, length)
                if fr is not None and (c.index, i) in self.entry_t:
                    dur = t0 + fr * (f.t - t0) - self.entry_t.pop((c.index, i))
                    if 0.3 < dur < 30.0:
                        self.times.setdefault((c.index, i), deque(maxlen=CORNER_SAMPLES)).append(dur)

    @staticmethod
    def _zona(name: str, braking: bool) -> str:
        if braking:
            return L(f"na freada {do(name)}", f"braking into {com_artigo(name)}")
        return L(f"na saída {do(name)}", f"on the exit of {com_artigo(name)}")

    def _where(self, segs, d: float, length: float, braking: bool) -> str | None:
        i = self._trecho(segs, d, length, braking)
        if i is None:
            return None
        onde = self._zona(segs[i][0], braking)
        self.onde[onde] = i
        return onde

    @staticmethod
    def _trecho(segs, d: float, length: float, braking: bool) -> int | None:
        for i, (_name, a, b) in enumerate(segs):
            if a <= d <= b:
                return i
        for i, (_name, a, b) in enumerate(segs):
            if braking and 0 < (a - d) % length < BRAKE_ZONE_M:
                return i
            if not braking and 0 < (d - b) % length < EXIT_ZONE_M:
                return i
        return None

    def _slips(self, ctx: RaceContext, segs, length: float, t: float) -> Message | None:
        f, p = ctx.frame, ctx.player
        car, v = f.car, f.car.speed
        rps = [ty.rps for ty in car.tyres] if car.tyres else []
        if len(rps) < 4 or any(r is None for r in rps) or v < 15:
            return None
        if car.brake < 0.05 and car.throttle < 0.6 and all(abs(r) > 1 for r in rps):
            for q, r in zip(self.radius, rps, strict=False):
                q.append(v / abs(r))
        radius = [statistics.median(q) if len(q) > 20 else DEFAULT_RADIUS for q in self.radius]
        slip = [1 - abs(r) * rr / v for r, rr in zip(rps, radius, strict=False)]
        spinning_car = car.yaw_rate is not None and abs(car.yaw_rate) > SPIN_YAW
        kinds = {"travou": car.brake > 0.3 and max(slip) > LOCK_SLIP and not spinning_car,
                 "patinou": car.throttle > 0.5 and min(slip[2:]) < SPIN_SLIP and not spinning_car}
        out = None
        for kind, on in kinds.items():
            if not on:
                self.slip_since.pop(kind, None)
                continue
            since = self.slip_since.setdefault(kind, t)
            if t - since >= SLIP_HOLD_S and since != -1.0:
                self.slip_since[kind] = -1.0
                ctx.anotar(kind)
                where = self._where(segs, p.lap_distance or 0.0, length, kind == "travou")
                if where is None:
                    continue
                self.lap_slips.append((kind, where))
                self.slip_t = t
                if t - self.slip_said_t > SLIP_REPEAT_S:
                    self.slip_said_t = t
                    frase = "travou_roda" if kind == "travou" else "patinou_roda"
                    out = self.msg(ctx, "slip", frase, Priority.NORMAL, level=3, ttl=8, onde=where)
        return out

    def _lap(self, ctx: RaceContext, e: ev.LapCompleted) -> list[Message | None]:
        out: list[Message | None] = []
        self.slip_history.append({f"{k}|{w}" for k, w in self.lap_slips})
        self.lap_slips = []
        counts: dict[str, int] = {}
        for lap in self.slip_history:
            for key in lap:
                counts[key] = counts.get(key, 0) + 1
        if self.dica is not None and counts.get(self.dica.chave, 0) < 2:
            self.dica = None
        if self.dica is None:
            nova = next((k for k, n in counts.items() if n >= 2 and k not in self.habit_said), None)
            if nova is not None:
                self.dica = self._nova_dica(ctx, nova)
        out.append(self._battle(ctx, e))
        out.append(self._consistency(ctx, e))
        return out

    def _nova_dica(self, ctx: RaceContext, chave: str) -> Dica | None:
        kind, onde = chave.split("|", 1)
        i, segs = self.onde.get(onde), self.segments(ctx)
        if i is None or i >= len(segs):
            return None
        nome = self._nome_do_trecho(ctx, i)
        if "chicane" in nome or nome.startswith("variante"):
            tipo, masc = "chicane", False
        elif "hairpin" in nome or "grampo" in nome:
            tipo, masc = "hairpin", True
        else:
            tipo, masc = L("curva", "corner"), False
        na = L(f"{'no próximo' if masc else 'na próxima'} {tipo}", f"the next {tipo}")
        da = L(f"{'do próximo' if masc else 'da próxima'} {tipo}", f"the next {tipo}")
        base = "travando" if kind == "travou" else "patinando"
        return Dica(chave, i, famosa=not NUMERADA.match(segs[i][0]),
                    longe=self.phrases.montar(f"{base}_sempre", onde=onde) or "",
                    perto=self.phrases.montar(f"{base}_chegando", na_proxima=na, da_proxima=da) or "",
                    curta=self.phrases.montar(f"{base}_chegando_curto", na_proxima=na, da_proxima=da) or "")

    def _falar_dica(self, ctx: RaceContext, segs, length: float) -> Message | None:
        f, p, dica = ctx.frame, ctx.player, self.dica
        if dica is None or p.lap_distance is None or dica.trecho >= len(segs):
            return None
        if f.car.brake > 0.05 or f.car.speed < 15 or self._disputando(ctx):
            return None
        if f.t - self.slip_t < DICA_DEPOIS_DE_TRAVAR_S:
            return None
        d, a = p.lap_distance, segs[dica.trecho][1]
        falta = (a - d) % length
        if falta > length / 2 and len(segs) > 1 and not (dica.famosa or dica.perdeu):
            return None
        tempo = (falta - (FREADA_ANTES_M if dica.chave.startswith("travou") else 0.0)) / f.car.speed
        if dica.famosa or dica.perdeu:
            if not dur_s(dica.longe) + 1.0 <= tempo <= ANTES_DA_FAMOSA_S:
                return None
            return self._soltar_dica(ctx, "habito", dica.longe, tempo)
        if len(segs) > 1:
            _n, a0, b0 = segs[dica.trecho - 1]
            meio = (a0 + ((b0 - a0) % length) / 2) % length
            if (d - meio) % length > (a - meio) % length:
                return None
        if tempo > dur_s(dica.perto) + FOLGA_DA_DICA_S:
            return None
        for texto in (dica.perto, dica.curta):
            if texto and dur_s(texto) <= tempo:
                return self._soltar_dica(ctx, "chegando", texto, tempo)
        dica.perdidas.add(p.laps_completed)
        return None

    def _soltar_dica(self, ctx: RaceContext, chave: str, texto: str, tempo: float) -> Message:
        self.habit_said.add(self.dica.chave)
        self.dica = None
        return Message(key=f"{self.name}.{chave}", text=texto, priority=Priority.NORMAL, level=3, created=ctx.frame.t,
                       ttl=max(tempo - dur_s(texto) + 0.5, 1.0))

    @staticmethod
    def _disputando(ctx: RaceContext) -> bool:
        if ctx.frame.session.kind is not SessionKind.RACE:
            return False
        return any(g is not None and g < DISPUTA_S for g in ctx.gaps())

    def _battle(self, ctx: RaceContext, e: ev.LapCompleted) -> Message | None:
        f, p = ctx.frame, ctx.player
        if f.session.kind is not SessionKind.RACE or not p.position:
            return None
        ahead, behind = ctx.gaps()
        target, other = None, None
        if ahead is not None and ahead < BATTLE_GAP_S:
            target, other = ("frente", -1), ctx.class_neighbor(-1)
        elif behind is not None and behind < BATTLE_GAP_S:
            target, other = ("tras", +1), ctx.class_neighbor(+1)
        if other is None:
            self.battle_with, self.battle_since_lap = None, None
            return None
        key = (other.index, target[0])
        if key != self.battle_with:
            self.battle_with, self.battle_since_lap = key, e.number
            return None
        if e.number - self.battle_since_lap < BATTLE_LAPS or e.number - self.battle_said_lap < BATTLE_REPEAT_LAPS:
            return None
        eco = self.economia
        if target[0] == "tras" and eco is not None and eco.ja(ctx) and eco.mais_rapido(ctx, other) is not None:
            return None
        text = self.attack_text(ctx, other.index) if target[0] == "frente" else self.defend_text(ctx, other.index)
        if not text:
            return None
        self.battle_said_lap = e.number
        return self.msg(ctx, "disputa", "disputa_curvas", Priority.NORMAL, level=3, ttl=25, texto=text)

    def attack_text(self, ctx: RaceContext, other_idx: int) -> str:
        cmp = sorted(self.compare(ctx, other_idx), key=lambda x: x[1])
        gains = [(n, -d) for n, d in cmp if d < -CORNER_DELTA_S][:2]
        losses = [(n, d) for n, d in reversed(cmp) if d > CORNER_DELTA_S][:1]
        if not gains and not losses:
            return ""
        parts = []
        if gains:
            onde = L(" e ", " and ").join(no(n) for n, _ in gains)
            parts.append(L(f"Você é mais rápido que o da frente {onde}: dá para atacar ali.",
                           f"You're faster than the car ahead {onde}: you can attack there."))
        if losses:
            parts.append(L(f"Ele ganha {N.segundos(losses[0][1])} {no(losses[0][0])}.",
                           f"He gains {N.segundos(losses[0][1])} {no(losses[0][0])}."))
        return " ".join(parts)

    def defend_text(self, ctx: RaceContext, other_idx: int) -> str:
        cmp = sorted(self.compare(ctx, other_idx), key=lambda x: x[1], reverse=True)
        threats = [(n, d) for n, d in cmp if d > CORNER_DELTA_S][:2]
        if not threats:
            return ""
        onde = L(" e ", " and ").join(no(n) for n, _ in threats)
        return L(f"O de trás é mais rápido {onde}: protege a linha de dentro ali.",
                 f"The car behind is faster {onde}: protect the inside line there.")

    SECTOR_DELTA_S = 0.1
    VARIA_S = 0.3
    INCIDENTE_S = 2.0

    @staticmethod
    def _fastest_in_class(ctx: RaceContext):
        f, p = ctx.frame, ctx.player
        rivais = [c for c in f.cars if not c.is_player and c.race_class == p.race_class and c.best_lap]
        return min(rivais, key=lambda c: c.best_lap) if rivais else None

    @staticmethod
    def sector_compare(mine: tuple, his: tuple) -> list[tuple[int, float]]:
        out = []
        for i, (a, b) in enumerate(zip(mine[:3], his[:3], strict=False)):
            if a and b:
                out.append((i + 1, a - b))
        return out

    def improve_text(self, ctx: RaceContext) -> str:
        f, p = ctx.frame, ctx.player
        if f is None or p is None:
            return ""
        partes: list[str] = []
        ref = self._fastest_in_class(ctx)
        nome = None
        if ref is not None:
            from radiochefe.state import field

            nome = field.spoken_name(ref.name) or L("o mais rápido da classe", "the fastest in class")
        perdas = []
        if ref is not None:
            perdas = sorted((x for x in self.compare(ctx, ref.index) if x[1] > CORNER_DELTA_S), key=lambda x: -x[1])[:2]
        if perdas:
            onde = L(" e ", " and ").join(f"{no(n)} ({N.segundos(d)})" for n, d in perdas)
            partes.append(L(f"Comparando com {nome}, você mais perde {onde}.",
                            f"Compared with {nome}, you lose the most {onde}."))
        elif ref is not None and p.best_sectors and ref.best_sectors:
            setores = sorted((x for x in self.sector_compare(p.best_sectors, ref.best_sectors)
                              if x[1] > self.SECTOR_DELTA_S), key=lambda x: -x[1])
            if setores:
                s, d = setores[0]
                partes.append(L(f"Comparando com {nome}, onde você mais perde é o setor {N.extenso(s)}: {N.segundos(d)}.",
                                f"Compared with {nome}, where you lose the most is sector {N.extenso(s)}: {N.segundos(d)}."))
        variacao = []
        for i, (name, _a, _b) in enumerate(self.segments(ctx)):
            q = self.times.get((p.index, i))
            if not q or len(q) < 3:
                continue
            normais = [x for x in q if x - statistics.median(q) < self.INCIDENTE_S]
            if len(normais) >= 3:
                variacao.append((name, max(normais) - min(normais)))
        if variacao:
            name, v = max(variacao, key=lambda x: x[1])
            if v >= self.VARIA_S:
                partes.append(L(f"Onde você mais erra é {no(name)}: suas passagens variam {N.segundos(v)} de uma volta "
                                "para outra.", f"Where you make the most mistakes is {no(name)}: your times there vary by "
                                f"{N.segundos(v)} from lap to lap."))
        cont: dict[str, int] = {}
        for lap in self.slip_history:
            for key in lap:
                cont[key] = cont.get(key, 0) + 1
        if cont:
            key, n = max(cont.items(), key=lambda x: x[1])
            if n >= 2:
                kind, where = key.split("|", 1)
                if kind == "travou":
                    partes.append(L(f"E você trava a roda {where} quase toda volta.",
                                    f"And you lock up {where} almost every lap."))
                else:
                    partes.append(L(f"E você patina {where} quase toda volta.",
                                    f"And you get wheelspin {where} almost every lap."))
        return " ".join(partes)

    def rival_compare_text(self, ctx: RaceContext, other) -> str:
        p = ctx.player
        cmp = self.compare(ctx, other.index)
        ganha = sorted((x for x in cmp if x[1] < -CORNER_DELTA_S), key=lambda x: x[1])[:2]
        perde = sorted((x for x in cmp if x[1] > CORNER_DELTA_S), key=lambda x: -x[1])[:2]
        if ganha or perde:
            partes = []
            if ganha:
                partes.append(L("Você é mais rápido ", "You're faster ") + L(" e ", " and ").join(no(n) for n, _ in ganha))
            if perde:
                partes.append(L("ele ganha " if ganha else "Ele ganha ", "he gains " if ganha else "He gains ")
                              + L(" e ", " and ").join(f"{no(n)} ({N.segundos(d)})" for n, d in perde))
            return "; ".join(partes) + "."
        if not (p.best_sectors and other.best_sectors):
            return ""
        setores = self.sector_compare(p.best_sectors, other.best_sectors)
        meus = [s for s, d in setores if d < -self.SECTOR_DELTA_S]
        dele = [(s, d) for s, d in setores if d > self.SECTOR_DELTA_S]
        if not setores:
            return ""
        if not meus and not dele:
            return L("Nos setores vocês estão bem parecidos.", "In the sectors you're very close.")
        partes = []
        if meus:
            nums = L(" e ", " and ").join(N.extenso(s) for s in meus)
            partes.append(L(f"Seus setores {nums} são mais rápidos que os dele", f"Your sectors {nums} are faster than his")
                          if len(meus) > 1 else
                          L(f"Seu setor {nums} é mais rápido que o dele", f"Your sector {nums} is faster than his"))
        if dele:
            s, d = max(dele, key=lambda x: x[1])
            partes.append(L("mas o" if meus else "O", "but his" if meus else "His")
                          + L(f" setor {N.extenso(s)} dele é {N.segundos(d)} melhor",
                              f" sector {N.extenso(s)} is {N.segundos(d)} better"))
        return ", ".join(partes) + "."

    def consistency(self, ctx: RaceContext) -> Consistencia | None:
        longa = self._long_race(ctx)
        window = CONSIST_LAPS_LONG if longa else CONSIST_LAPS
        laps = [lap.time for lap in ctx.laps
                if lap.time and lap.valid and not lap.pit and lap.green and not lap.first][-window:]
        if len(laps) < 3:
            return None
        mid = statistics.median(laps)
        lentas = [x for x in laps if x > mid * (CONSIST_OUTLIER_LONG if longa else CONSIST_OUTLIER)]
        boas = list(laps)
        for x in sorted(lentas, reverse=True)[:max(1, len(laps) // 3)]:
            boas.remove(x)
        if len(boas) < 3:
            return None
        media = statistics.fmean(abs(b - a) for a, b in zip(boas, boas[1:], strict=False))
        return Consistencia(media, max(boas) - min(boas), len(boas), len(laps) - len(boas), mid)

    @staticmethod
    def _long_race(ctx: RaceContext) -> bool:
        s = ctx.frame.session if ctx.frame else None
        if s is None or s.kind is not SessionKind.RACE:
            return False
        return (s.laps_total or 0) >= CONSIST_LONG_LAPS or (s.time_total or 0) >= CONSIST_LONG_S

    def consistency_grade(self, ctx: RaceContext) -> tuple[Consistencia, str] | None:
        c = self.consistency(ctx)
        if c is None:
            return None
        pct = 100 * c.media / c.ritmo
        if c.media > CONSIST_ALWAYS_GOOD_S and pct > CONSIST_GOOD_PCT:
            return c, "media" if pct <= CONSIST_BAD_PCT else "ruim"
        return c, "boa" if c.erros < 2 else "media"

    def _consistency(self, ctx: RaceContext, e: ev.LapCompleted) -> Message | None:
        if ctx.frame.session.kind is not SessionKind.RACE or e.number - self.consist_said_lap < CONSIST_REPEAT_LAPS:
            return None
        if ctx.choveu:
            return None
        g = self.consistency_grade(ctx)
        if g is None or g[1] == "media":
            return None
        self.consist_said_lap = e.number
        frase = "irregular" if g[1] == "ruim" else "consistente"
        return self.msg(ctx, "consistencia", f"ritmo_{frase}", Priority.NORMAL, level=3, ttl=30,
                        variacao=N.segundos(g[0].media))

    @staticmethod
    def voltas_do_ideal(ctx: RaceContext) -> list:
        return [lap for lap in ctx.laps if lap.valid and not lap.pit and len(lap.sectors) >= 3 and all(lap.sectors[:3])]

    def ideal_lap(self, ctx: RaceContext) -> float | None:
        laps = self.voltas_do_ideal(ctx)
        if laps:
            return sum(min(lap.sectors[i] for lap in laps) for i in range(3))
        p = ctx.player
        best = p.best_sectors if p else ()
        if len(best) >= 3 and all(best[:3]) and p.best_lap and sum(best[:3]) <= p.best_lap + 0.01:
            return sum(best[:3])
        return None
