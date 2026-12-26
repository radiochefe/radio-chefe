from __future__ import annotations

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import PitMode, SessionKind

MIN_LAP = 3
MIN_PB_GAIN = 0.05
MIN_SECTOR_GAIN = 0.10
MIN_SECTOR_QUALI = 0.03
GANHO_MAX = 0.10
DONOS_VOLTA, DONOS_CADA = 5, 8
DONOS_FIM = 2.0
LENTO_S, LENTO = 0.5, 0.005
MIN_PERDA_SETOR = 0.15
CHUVA_MIN = 0.05
MIN_ROXO_DE_NOVO = 0.03
MIN_SECTOR_S = 5.0
SECTOR_HOLD_S = 2.5


def _quem(c) -> str:
    return field.spoken_name(c.name) or L(f"o pê {N.extenso(c.position)}", f"P {N.extenso(c.position)}")


def _de(c) -> str:
    if c.is_player:
        return L("seu", "yours")
    nome = field.spoken_name(c.name)
    return L(f"de {nome}" if nome else f"do pê {N.extenso(c.position)}", f"{nome or 'P ' + N.extenso(c.position)}'s")


class LapTimesMonitor(Monitor):
    name = "tempos"

    def __init__(self, phrases) -> None:
        super().__init__(phrases)
        self.reset()

    def reset(self) -> None:
        self.best_own: float | None = None
        self.meus: list[float | None] = [None] * 3
        self.setor_antes: tuple[int, bool, bool] | None = None
        self.s1: float | None = None
        self.setor_limpo = False
        self.last_timing_t = -1e9
        self.donos_volta: int | None = None
        self.pending_sector: tuple[float, Message] | None = None

    def _min_lap(self, ctx: RaceContext) -> int:
        f = ctx.frame
        return MIN_LAP if f and f.session.kind is SessionKind.RACE else 1

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        f, p = ctx.frame, ctx.player
        rec = next((e for e in events if isinstance(e, ev.PersonalRecord)), None)
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
            elif isinstance(e, ev.LapCompleted) and f is not None and not ctx.over \
                    and f.session.kind is SessionKind.RACE:
                m = self._lap(ctx, e)
                if m is not None and rec is not None:
                    m.text += " " + self.phrases.montar("recorde_junto", ganho=N.segundos(rec.old - rec.time))
                    rec = None
                out.append(m if m is not None else self._donos(ctx, e))
        if rec is not None and f is not None:
            out.append(self.msg(ctx, "recorde", "recorde_pessoal", Priority.NORMAL, level=3, ttl=40,
                                tempo=N.tempo_volta(rec.time), ganho=N.segundos(rec.old - rec.time)))
        if f is None or p is None or ctx.over:
            return out

        m = self._setor(ctx)
        if m is not None and m[0] == 3:
            self.pending_sector = (f.t, m[1])
        elif m is not None:
            out.append(m[1])
        if self.pending_sector and f.t - self.pending_sector[0] >= SECTOR_HOLD_S:
            t0, msg = self.pending_sector
            self.pending_sector = None
            if not self._volta_ja_falada(ctx, t0, msg.level == 2):
                msg.created = f.t
                out.append(msg)
        return out

    def _volta_ja_falada(self, ctx: RaceContext, t0: float, roxo: bool) -> bool:
        kind = ctx.frame.session.kind
        if kind is SessionKind.RACE:
            return self.last_timing_t >= t0 - 1.0
        tempos = [lap.time for lap in ctx.laps if lap.time and lap.valid and not lap.pit]
        if not tempos or not ctx.laps[-1].time or ctx.laps[-1].time <= min(tempos):
            return True
        return not roxo and (kind is SessionKind.QUALIFY or not self._rivais(ctx))

    @staticmethod
    def _rivais(ctx: RaceContext) -> list:
        p = ctx.player
        return [c for c in field.competitors(ctx.frame) if not c.is_player and c.race_class == p.race_class]

    @staticmethod
    def _melhor(ctx: RaceContext, c, k: int) -> float | None:
        vals = [s[k] for s in (ctx.best_sector_any.get(c.index), c.best_sectors)
                if s and len(s) > k and s[k] and s[k] >= MIN_SECTOR_S]
        return min(vals, default=None)

    def _donos(self, ctx: RaceContext, e: ev.LapCompleted) -> Message | None:
        f, p = ctx.frame, ctx.player
        if p is None or e.number < DONOS_VOLTA or not e.valid or e.pit or not e.green or not e.time:
            return None
        if self.donos_volta is not None and e.number - self.donos_volta < DONOS_CADA:
            return None
        faltam = ctx.laps_remaining()
        if (faltam is not None and faltam <= DONOS_FIM) or ctx.damaged_since_lap is not None \
                or any(r.eco for r in ctx.laps[-3:]) \
                or max(f.weather.rain or 0.0, f.weather.track_wetness or 0.0) > CHUVA_MIN:
            return None
        carros = [p, *(c for c in self._rivais(ctx) if field.running(c))]
        donos, perdas = [], []
        for k in range(3):
            tempos = [(t, c) for c in carros if (t := self._melhor(ctx, c, k))]
            meu = self._melhor(ctx, p, k)
            if not tempos or not meu:
                return None
            t, dono = min(tempos, key=lambda x: x[0])
            donos.append(dono)
            perdas.append(meu - t)
        pior = max(range(3), key=lambda k: perdas[k])
        meu_ritmo = ctx.my_pace()
        ritmos = [(r, c) for c in donos if not c.is_player and (r := ctx.car_pace(c))]
        if not meu_ritmo or not ritmos or perdas[pior] < MIN_PERDA_SETOR:
            return None
        ritmo, rapido = min(ritmos, key=lambda x: x[0])
        if meu_ritmo - ritmo < max(LENTO_S, LENTO * ritmo):
            return None
        self.donos_volta = e.number
        dif = N.segundos(meu_ritmo - ritmo)
        quem, quantos = _quem(rapido), len({c.index for c in donos})
        if quantos == 1:
            texto = L(f"Os três melhores setores são {_de(rapido)}.", f"The three best sectors are all {_de(rapido)}.")
            final = L(f"No ritmo, você está {dif} por volta mais lento.", f"On pace, you're {dif} a lap slower.")
        else:
            a, b, c = (_de(x) for x in donos)
            if quantos == 2:
                so = next(k for k in range(3) if sum(x.index == donos[k].index for x in donos) == 1)
                i, j = (k for k in range(3) if k != so)
                n1, n2, n3 = N.extenso(i + 1), N.extenso(j + 1), N.extenso(so + 1)
                par = L("seus", "yours") if donos[i].is_player else _de(donos[i])
                texto = L(f"Os melhores setores {n1} e {n2} são {par}, e o {n3} é {_de(donos[so])}.",
                          f"The best sectors {n1} and {n2} are {par}, and sector {n3} is {_de(donos[so])}.")
            else:
                texto = L(f"O melhor setor um é {a}, o dois é {b} e o três é {c}.",
                          f"The best sector one is {a}, sector two is {b} and sector three is {c}.")
            final = L(f"No ritmo, {quem} está {dif} por volta mais rápido.", f"On pace, {quem} is {dif} a lap quicker.")
        return self.msg(ctx, "donos", "donos_dos_setores", Priority.NORMAL, level=3, ttl=40, donos=texto,
                        setor=N.extenso(pior + 1), perda=N.segundos(perdas[pior]), ritmo=final)

    def _setor(self, ctx: RaceContext) -> tuple[int, Message] | None:
        f, p = ctx.frame, ctx.player
        antes, meus = self.setor_antes, self.meus
        na_pista = p.pit_mode is PitMode.NONE and not f.flags.full_course_yellow
        self.setor_antes = (p.sector, bool(p.lap_invalid), na_pista) if p.sector else None
        self.meus = list(ctx.best_sector_any.get(p.index, (None, None, None)))
        if antes is None or not p.sector or antes[0] == p.sector:
            self.setor_limpo = self.setor_limpo and na_pista
            return None
        limpo, self.setor_limpo = self.setor_limpo and antes[2] and na_pista, na_pista
        if p.sector != antes[0] % 3 + 1:
            return None
        k = antes[0] - 1
        v = p.current_sectors[k] if len(p.current_sectors) > k else None
        invalida = antes[1] or (k < 2 and p.lap_invalid)
        corrida = f.session.kind is SessionKind.RACE
        vale = bool(limpo and not invalida and v and v >= MIN_SECTOR_S and f.in_car)
        if k == 0:
            self.s1 = v if vale else None
        if not vale or not meus[k]:
            return None
        if corrida and p.laps_completed - (k == 2) < MIN_LAP - 1:
            return None
        ganho = meus[k] - v
        rivais = self._rivais(ctx) if f.session.kind is not SessionKind.TIME_ATTACK else []
        outros = [s for c in rivais if (s := self._melhor(ctx, c, k))]
        n = N.extenso(k + 1)
        prio, ttl = (Priority.NORMAL, 20) if corrida else (Priority.ALTA, 12)
        if outros and v < min(outros) and ganho >= (MIN_ROXO_DE_NOVO if meus[k] < min(outros) else 0.001):
            da_classe = len({c.race_class for c in field.competitors(f)}) > 1
            de = (L("da classe", "in class") if da_classe else L("da corrida", "of the race") if corrida
                  else L("da sessão", "of the session"))
            m = self.msg(ctx, "setor", "setor_roxo", prio, level=2, ttl=ttl, setor=n, de=de, ganho=N.segundos(ganho))
        elif (MIN_SECTOR_GAIN if corrida else MIN_SECTOR_QUALI) <= ganho <= GANHO_MAX * meus[k]:
            m = self.msg(ctx, "setor", "setor_melhorou", prio, level=3, ttl=ttl, setor=n, ganho=N.segundos(ganho))
        else:
            return None
        if m is not None and k == 1 and not corrida:
            m.text += self._na_volta(ctx, v)
        return (k + 1, m) if m is not None else None

    def _na_volta(self, ctx: RaceContext, s2: float) -> str:
        ref = ctx.best_lap_sectors.get(ctx.player.index)
        if not ref or not self.s1:
            return ""
        ganho = ref[0] + ref[1] - self.s1 - s2
        if not MIN_SECTOR_QUALI <= ganho <= GANHO_MAX * (ref[0] + ref[1]):
            return ""
        return L(f" Na volta, {N.segundos(ganho)} abaixo da sua melhor.",
                 f" On the lap, {N.segundos(ganho)} quicker than your best.")

    def _lap(self, ctx: RaceContext, e: ev.LapCompleted) -> Message | None:
        if not e.valid or e.pit or not e.time:
            return None
        prev_best = self.best_own
        if prev_best is None or e.time < prev_best:
            self.best_own = e.time
        if e.number < self._min_lap(ctx) or prev_best is None:
            return None
        others = [c.best_lap for c in ctx.frame.cars if not c.is_player and c.best_lap]
        tempo = N.tempo_volta(e.time)
        if e.time < prev_best and (not others or e.time < min(others)):
            self.last_timing_t = ctx.frame.t
            return self.msg(ctx, "volta", "melhor_volta_corrida", Priority.NORMAL, level=2, ttl=25, tempo=tempo)
        if e.time < prev_best - MIN_PB_GAIN:
            self.last_timing_t = ctx.frame.t
            return self.msg(ctx, "volta", "melhor_volta_pessoal", Priority.NORMAL, level=3, ttl=25, tempo=tempo,
                            ganho=N.segundos(prev_best - e.time))
        return None
