from __future__ import annotations

import re
from dataclasses import dataclass, field

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode
from radiochefe.tracks.alinhar import carregar_pista
from radiochefe.tracks.model import TrackMap
from radiochefe.tracks.names import com_artigo, do, falado, no

BIN_M = 10.0
CHARS_PER_S = 14.0
TTS_DELAY_S = 0.4
PROFILE_NEAR_BEST = 1.04
MIN_LAP_S = 15.0
ESPERA_S = 5.0
GUARDA = ("tempos.", "pneus.", "combustivel.", "curvas.consistencia")
GUARDA_S = 20.0
LEAD_EXTRA_S = 0.7
CHAIN_S = 2.0
NUMERO = re.compile(r"curva (\d+)$", re.I)
EMENDA_S = 0.6
DUPLA_MAX_M = 350.0
CHICANE_MAX_M = 220.0
LONG_STRAIGHT_M = 450.0
HEAVY_BRAKE = 0.35
SLOW_RATIO, MEDIUM_RATIO = 0.42, 0.65
FAST_FLOW_RATIO = 0.55
FAST_FLOW_LOSS = 0.10
FLAT_LOSS = 0.06


@dataclass
class Group:
    nome: str
    inicio: float
    fim: float
    sentido: str | None = None
    dupla: bool = False
    apex: float = 0.0
    full: str = ""
    short: str = ""
    texts: list[str] = field(default_factory=list)


def curva(nome: str) -> str:
    return com_artigo(nome)


LADOS_EN = {"esquerda": "left", "direita": "right"}
TIPOS_EN = {"baixa": "low", "média": "medium", "alta": "high"}


def dur_s(text: str) -> float:
    return TTS_DELAY_S + len(text) / CHARS_PER_S


class GuidedLapMonitor(Monitor):
    name = "guia"

    def __init__(self, phrases, game: str = "ams2") -> None:
        super().__init__(phrases)
        self.game = game
        self._tracks: dict[str, TrackMap | None] = {}
        self.profiles: dict[str, list[float | None]] = {}
        self._lap_bins: list[float | None] = []
        self._lap_clean = False
        self._lap_t0: float | None = None
        self._best_dur: dict[str, float] = {}
        self.reset()

    def reset(self) -> None:
        self.armed = False
        self.active = False
        self.radio_ocupado = False
        self.queue: list[Group] = []
        self.prev: Group | None = None
        self.last_laps: int | None = None
        self.last_dist: float | None = None
        self.cross_t: float | None = None
        self._lap_bins = []
        self._lap_clean = False
        self._lap_t0 = None

    def track(self, ctx: RaceContext) -> TrackMap | None:
        f = ctx.frame
        if f is None or not f.session.track_id:
            return None
        tid = f.session.track_id
        if tid not in self._tracks:
            from radiochefe.engineer.monitors.track_mapper import RASCUNHOS

            self._tracks[tid] = carregar_pista(tid, RASCUNHOS, self.game)
        return self._tracks[tid]

    def forget_track(self, track_id: str) -> None:
        self._tracks.pop(track_id, None)

    @staticmethod
    def groups(track: TrackMap) -> list[Group]:
        out: list[Group] = []
        for c in sorted(track.corners, key=lambda c: c.inicio_m):
            if out and out[-1].nome.strip().lower() == c.nome_idioma().strip().lower():
                out[-1].fim = max(out[-1].fim, c.fim_m)
                continue
            out.append(Group(c.nome_idioma(), c.inicio_m, c.fim_m, c.sentido))
        return out

    @staticmethod
    def juntar_emendadas(groups: list[Group], profile: list[float | None] | None) -> list[Group]:
        out: list[Group] = []
        for g in groups:
            ant = out[-1] if out else None
            a, b = (NUMERO.match(ant.nome) if ant else None), NUMERO.match(g.nome)
            if ant is None or a is None or b is None:
                out.append(g)
                continue
            v = profile[int(ant.fim // BIN_M) % len(profile)] if profile else None
            if g.inicio - ant.fim > EMENDA_S * (v or 40.0) or g.fim - ant.inicio > DUPLA_MAX_M:
                out.append(g)
                continue
            lados = {ant.sentido, g.sentido}
            chicane = lados == {"esquerda", "direita"} and g.fim - ant.inicio <= CHICANE_MAX_M
            nome = f"{'chicane das ' if chicane else ''}curvas {a[1]} e {b[1]}"
            out[-1] = Group(nome, ant.inicio, max(ant.fim, g.fim), None, dupla=True)
        return out

    def _features(self, groups: list[Group], profile: list[float | None] | None, length: float):
        n = len(groups)
        feats = []
        for i, g in enumerate(groups):
            g.apex = (g.inicio + ((g.fim - g.inicio) % length) / 2) % length
            prev_end = groups[i - 1].fim if n > 1 else g.fim
            straight = (g.inicio - prev_end) % length if n > 1 else 0.0
            if straight > length / 2:
                straight = 0.0
            feats.append({"tipo": None, "freada": False, "reta": straight >= LONG_STRAIGHT_M, "vmin": None,
                          "quase_pe": False})
        if not profile or not any(profile):
            return feats, None, None
        top = max(v for v in profile if v)
        nb = len(profile)

        def bins(a: float, b: float) -> list[int]:
            k0, k1 = int(a // BIN_M), int(b // BIN_M)
            ks = range(k0, k1 + 1) if k1 >= k0 else list(range(k0, nb)) + list(range(0, k1 + 1))
            return [k % nb for k in ks if profile[k % nb]]

        for g in groups:
            inside = bins(g.inicio, g.fim)
            if not inside:
                continue
            k_apex = min(inside, key=lambda k: profile[k])
            g.apex = k_apex * BIN_M + BIN_M / 2
        for i, (g, ft) in enumerate(zip(groups, feats, strict=True)):
            inside = bins(g.inicio, g.fim)
            if not inside:
                continue
            start = groups[i - 1].apex if n > 1 else g.inicio - 600
            if (g.inicio - start) % length > 600:
                start = (g.inicio - 600) % length
            before = bins(start, g.apex)
            vmin = min(profile[k] for k in inside)
            entry = max(profile[k] for k in before) if before else vmin
            r = vmin / top
            loss = 1 - vmin / entry if entry else 0.0
            ft["vmin"] = vmin
            flowing = r >= FAST_FLOW_RATIO and loss <= FAST_FLOW_LOSS
            ft["tipo"] = "baixa" if r < SLOW_RATIO else "alta" if r >= MEDIUM_RATIO or flowing else "média"
            ft["freada"] = entry - vmin >= HEAVY_BRAKE * entry and entry >= 0.7 * top
            ft["quase_pe"] = ft["tipo"] == "alta" and loss <= FLAT_LOSS
        known = [(ft["vmin"], i) for i, ft in enumerate(feats) if ft["vmin"]]
        if len(known) < 4:
            return feats, None, None
        slowest = min(known)[1]
        fastest = max(known)[1]
        if feats[fastest]["tipo"] != "alta":
            fastest = None
        return feats, slowest, fastest

    def script(self, ctx: RaceContext, track: TrackMap) -> list[Group]:
        f = ctx.frame
        length = f.session.track_length or max(c.fim_m for c in track.corners)
        perfil = self.profiles.get(f.session.track_id)
        groups = self.juntar_emendadas(self.groups(track), perfil)
        feats, slowest, fastest = self._features(groups, perfil, length)
        for i, (g, ft) in enumerate(zip(groups, feats, strict=True)):
            nxt = groups[(i + 1) % len(groups)] if len(groups) > 1 else None
            lado = L(f" à {g.sentido}", f" {LADOS_EN.get(g.sentido, g.sentido)}") if g.sentido else ""
            tipo = ft["tipo"] or ""
            vals = {"curva": curva(g.nome), "curva_nome": falado(g.nome), "lado_": lado,
                    "tipo": L(tipo, TIPOS_EN.get(tipo, tipo)),
                    "de_curva": L(do(g.nome), f"for {com_artigo(g.nome)}"),
                    "nas_curvas": L(no(g.nome), com_artigo(g.nome))}
            if g.dupla:
                key = "guia_dupla_freada" if ft["freada"] else "guia_dupla"
            elif i == slowest:
                key = "guia_mais_lenta"
            elif i == fastest:
                key = "guia_mais_rapida"
            elif ft["freada"] and ft["reta"]:
                key = "guia_freada_reta"
            elif ft["freada"]:
                key = "guia_freada"
            elif ft["quase_pe"]:
                key = "guia_quase_pe"
            elif ft["tipo"]:
                key = "guia_tipo"
            else:
                key = "guia_sem_perfil"
            text = base = self.phrases.montar(key, **vals) or falado(g.nome)
            if nxt is not None and ft["vmin"] and (nxt.inicio - g.fim) % length < CHAIN_S * ft["vmin"] * 1.5:
                emenda = self.phrases.montar("guia_emenda", proxima=curva(nxt.nome),
                                             na_proxima=L(no(nxt.nome), com_artigo(nxt.nome)))
                if emenda:
                    text = f"{text} {emenda}"
            g.full = text
            g.short = self.phrases.montar("guia_curto", curva=curva(g.nome), curva_nome=falado(g.nome)) or falado(g.nome)
            g.texts = list(dict.fromkeys([g.full, base, g.short]))
        return groups

    def arm(self, ctx: RaceContext | None = None) -> list[str]:
        self.armed, self.active = True, False
        if ctx is None:
            return []
        track = self.track(ctx)
        if track is None or not track.corners:
            return []
        self.queue = self.script(ctx, track)
        return [t for g in self.queue for t in g.texts]

    def _record(self, ctx: RaceContext, crossed: bool) -> None:
        f, p = ctx.frame, ctx.player
        length = f.session.track_length
        n = int(length // BIN_M) + 1
        if crossed:
            tid = f.session.track_id
            dur = f.t - self._lap_t0 if self._lap_t0 is not None else None
            best = self._best_dur.get(tid)
            near_best = dur is not None and (best is None or dur <= best * PROFILE_NEAR_BEST)
            if self._lap_clean and near_best and self._lap_bins and sum(1 for v in self._lap_bins if v) > 0.8 * n:
                self.profiles[tid] = self._lap_bins
                self._best_dur[tid] = min(dur, best or dur)
            self._lap_bins, self._lap_clean, self._lap_t0 = [None] * n, True, f.t
            return
        if not self._lap_bins:
            return
        if p.pit_mode is not PitMode.NONE or not f.in_car or f.flags.full_course_yellow or p.lap_invalid:
            self._lap_clean = False
        k = int(p.lap_distance // BIN_M)
        if 0 <= k < len(self._lap_bins):
            v = f.car.speed
            old = self._lap_bins[k]
            self._lap_bins[k] = v if old is None else min(old, v)

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or p.lap_distance is None or not f.session.track_length:
            return []
        out: list[Message | None] = []
        length = f.session.track_length
        counted = self.last_laps is not None and p.laps_completed > self.last_laps
        wrapped = self.last_dist is not None and self.last_dist > 0.75 * length and p.lap_distance < 0.25 * length
        crossed = (counted or wrapped) and (self.cross_t is None or f.t - self.cross_t >= MIN_LAP_S)
        if crossed:
            self.cross_t = f.t
        self.last_laps, self.last_dist = p.laps_completed, p.lap_distance
        self._record(ctx, crossed)
        track = self.track(ctx)

        if crossed and self.active:
            self.active = False
            self.queue, self.prev = [], None
            out.append(self.msg(ctx, "fim", "volta_guiada_fim", Priority.ALTA, level=1, ttl=15,
                                circuito=track.circuito if track else L("nessa pista", "this track")))
        elif crossed and self.armed and track is not None:
            self.armed, self.active = False, True
            if not self.queue:
                self.queue = self.script(ctx, track)
            self.prev = None

        if self.active and self.queue and not self.radio_ocupado:
            msg = self._next(ctx)
            if msg is not None:
                out.append(msg)
        return out

    def cabe(self, ctx: RaceContext, m: Message, now: float) -> bool:
        if not self.active or m.priority is Priority.EMERGENCIA or m.key.startswith("resposta."):
            return True
        alta = m.priority is Priority.ALTA
        if alta and (now - m.created >= ESPERA_S or m.expires_at - now < ESPERA_S):
            return True
        f, p = ctx.frame, ctx.player
        if not self.queue or f is None or p is None or p.lap_distance is None or not f.session.track_length:
            return True
        g = self.queue[0]
        ate = ((g.inicio - p.lap_distance) % f.session.track_length) / max(f.car.speed, 10.0)
        return dur_s(m.text) + dur_s(g.short) + LEAD_EXTRA_S <= ate

    def guardar(self, fila: list[Message], now: float) -> None:
        for m in fila if self.active else ():
            if m.key.startswith(GUARDA) and m.is_valid(now):
                m.ttl = max(m.ttl, now - m.created + GUARDA_S)

    def _next(self, ctx: RaceContext) -> Message | None:
        f, p = ctx.frame, ctx.player
        length, d = f.session.track_length, p.lap_distance
        speed = max(f.car.speed, 10.0)
        while self.queue:
            g = self.queue[0]
            width = (g.fim - g.inicio) % length
            into = (d - g.inicio) % length
            if into <= width:
                self.queue.pop(0)
                if into < 0.5 * width:
                    return self._say(ctx, g, g.short, into, speed)
                continue
            ahead = (g.inicio - d) % length
            if ahead > 0.9 * length:
                self.queue.pop(0)
                continue
            if self.prev is not None and (self.prev.apex - d) % length < 0.5 * length:
                return None
            t_to = ahead / speed
            if t_to > dur_s(g.full) + LEAD_EXTRA_S:
                return None
            self.queue.pop(0)
            text = next((x for x in g.texts if dur_s(x) * 0.85 <= t_to), g.short)
            return self._say(ctx, g, text, ahead, speed)
        return None

    def _say(self, ctx: RaceContext, g: Group, text: str, _dist: float, speed: float) -> Message:
        self.prev = g
        return Message(key="guia.curva", text=text, priority=Priority.EMERGENCIA, level=1,
                       created=ctx.frame.t, ttl=max(dur_s(text), 2.0), radio_fx=False)
