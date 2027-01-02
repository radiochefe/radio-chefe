from __future__ import annotations

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import GAP_MINIMO_S, RaceContext
from radiochefe.telemetry.model import CarState, CarStatus, PitMode, SessionKind, SessionPhase

UNDERCUT_BEHIND_S = 5.5
WAS_BEHIND_S = 20.0
BOX_BEHIND_S = 30.0
WAS_AHEAD_S = 6.0
UNDERCUT_PACE = 1.005
BATTLE_NEAR_S = 2.0
BATTLE_MIN_S = 60.0
BATTLE_NOW_S = 3.5
BATTLE_PACE = 0.02
LEAD_COOLDOWN_S = 60.0
LEAD_SETTLE_S = 5.0
LEAD_BRIGA_S, LEAD_BRIGA_TROCAS = 90.0, 3
LEAD_BRIGA_SETTLE_S = 12.0
LEAD_BRIGA_DE_NOVO_S = 240.0
LEAD_ANY_COOLDOWN_S = 30.0
LEAD_PERTO_S = 15.0
RETARD_M, RETARD_S = 300.0, 3.5
RETARD_VISTO_S, RETARD_CHEGA_MS = 1.5, 1.0
RETARD_DE_NOVO_S = 180.0
VOLTA_TIPICA_S = 95.0
BOX_JUNTO_S = 3.0
BOX_GRUPO_MIN = 3
BOX_GRUPO_JUNTO_S = 30.0
LEAD_LONGE_SETTLE_S = 90.0
LEAD_LONGE_COOLDOWN_S = 300.0
FASTEST_COOLDOWN_S = 90.0
FASTEST_FAR_COOLDOWN_S = 240.0
FASTEST_NEAR_S = 10.0
FASTEST_MIN_LAPS = 2
POSITION_SETTLE_S = 5.0
POSITION_COOLDOWN_S = 30.0
VOLTOU_DO_BOX_S = 9.0
RACING_SPEED = 10.0
START_QUIET_S = 45.0
INCIDENT_SPEED = 8.0
INCIDENT_RECENT_S = 45.0


def quem(car: CarState, ctx: RaceContext) -> str:
    nome = field.spoken_name(car.name)
    pos = ctx.class_position(car)
    if pos and ctx.multiclass():
        onde = L(f"o pê {N.extenso(pos)} da classe", f"P {N.extenso(pos)} in class")
    else:
        onde = L(f"o pê {N.extenso(pos)}", f"P {N.extenso(pos)}") if pos else ""
    if nome and onde:
        return f"{nome}, {onde}"
    return nome or onde or L("um rival", "a rival")


class RivalsMonitor(Monitor):
    name = "rivais"

    def __init__(self, phrases, strategy=None) -> None:
        super().__init__(phrases)
        self.strategy = strategy
        self.reset()

    def reset(self) -> None:
        self.prev_status: dict[int, CarStatus] = {}
        self.prev_pit: dict[int, PitMode] = {}
        self.seen_racing: set[int] = set()
        self.announced_out: set[int] = set()
        self.pit_said_t: dict[int, float] = {}
        self.battle_s: dict[int, float] = {}
        self.battle_t: float | None = None
        self.prev_front: int | None = None
        self.prev_back: int | None = None
        self.front_t: dict[int, float] = {}
        self.back_t: dict[int, float] = {}
        self.leader_idx: int | None = None
        self.lead_candidate: tuple[int, float] | None = None
        self.lead_visto: int | None = None
        self.lead_trocas: list[float] = []
        self.lead_briga_t = -1e9
        self.lead_msg_t = -1e9
        self.class_best: float | None = None
        self.fastest_msg_t = -1e9
        self.class_pos: int | None = None
        self.pos_changed_t: float | None = None
        self.pos_said: int | None = None
        self._pos_before: int | None = None
        self.pos_msg_t = -1e9
        self.saiu_do_box_t = -1e9
        self.incident_t: dict[int, float] = {}
        self.passed_idx: int | None = None
        self.retard_visto: tuple[int, float, float] | None = None
        self.retard_t: dict[int, float] = {}
        self.box_espera: list[tuple[float, CarState, str, int | None]] = []
        self.box_grupo: list[tuple[float, int]] = []

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
        f, p = ctx.frame, ctx.player
        if f is None or p is None or f.session.kind is not SessionKind.RACE or ctx.over or ctx.retired:
            return []
        out: list[Message | None] = []
        green = f.session.phase is SessionPhase.GREEN
        t = f.t
        if any(isinstance(e, ev.PitExited) for e in events):
            self.saiu_do_box_t = t
        started = ctx.race_start_t is not None and t - ctx.race_start_t >= START_QUIET_S
        mine = p.race_class
        leader_all = ctx.leader()
        dt = 0.0 if self.battle_t is None else min(max(t - self.battle_t, 0.0), 1.0)
        self.battle_t = t
        for c in field.competitors(f):
            if c.is_player:
                continue
            if c.status is CarStatus.RACING and c.pit_mode is PitMode.NONE and (c.speed or 0) > RACING_SPEED:
                self.seen_racing.add(c.index)
            out.append(self._out_of_race(ctx, c, mine, leader_all))
            if (green and started and c.race_class == mine and self.prev_pit.get(c.index) is PitMode.NONE
                    and c.pit_mode not in (PitMode.NONE, PitMode.EXITING, PitMode.GARAGE)):
                pos = field.class_position(f, c)
                if pos:
                    self.box_grupo.append((t, pos))
            if green and started and c.race_class != mine and c.pit_mode is PitMode.NONE \
                    and p.pit_mode is PitMode.NONE:
                near = self._track_gap(ctx, c)
                if near is not None and near <= BATTLE_NEAR_S:
                    self.battle_s[c.index] = self.battle_s.get(c.index, 0.0) + dt
            if green and started:
                out.append(self._pitting(ctx, c, t))
            if (green and started and c.race_class == mine and c.pit_mode is PitMode.NONE
                    and c.status is CarStatus.RACING and (c.speed or 0) < INCIDENT_SPEED):
                self.incident_t[c.index] = t
            self.prev_status[c.index] = c.status
            self.prev_pit[c.index] = c.pit_mode
        front_before = self.prev_front
        fr, bk = ctx.class_neighbor(-1), ctx.class_neighbor(+1)
        self.prev_front, self.prev_back = (fr.index if fr else None), (bk.index if bk else None)
        if fr is not None:
            self.front_t[fr.index] = t
        atras = ctx.gaps()[1]
        if bk is not None and bk.pit_mode is PitMode.NONE and atras is not None and atras <= UNDERCUT_BEHIND_S:
            self.back_t[bk.index] = t
        out.append(self._fala_do_box(ctx, t))
        out.append(self._retardatario(ctx, t))
        out.append(self._box_em_grupo(ctx, t))
        if green and not f.flags.full_course_yellow:
            out.append(self._lead(ctx, t, started))
            out.append(self._fastest(ctx, t))
            out.append(self._position(ctx, t, started, front_before))
        return out

    def _out_of_race(self, ctx: RaceContext, c: CarState, mine: str, leader_all: CarState | None):
        if c.status not in (CarStatus.DNF, CarStatus.DQ) or c.index in self.announced_out:
            return None
        prev = self.prev_status.get(c.index)
        if prev is None or prev in (CarStatus.DNF, CarStatus.DQ):
            self.announced_out.add(c.index)
            return None
        self.announced_out.add(c.index)
        if c.index not in self.seen_racing:
            return None
        was_leader = leader_all is not None and leader_all.index == c.index
        if c.race_class != mine and not was_leader:
            return None
        p = ctx.player
        ganho = ""
        if c.race_class == mine and c.position and p.position and c.position < p.position:
            ganho = L(" Ganhamos uma posição.", " We gain a position.")
        frase = "rival_desclassificado" if c.status is CarStatus.DQ else "rival_abandonou"
        if c.race_class != mine:
            frase = "lider_geral_desclassificado" if c.status is CarStatus.DQ else "lider_geral_abandonou"
        t = ctx.frame.t
        perto = c.race_class == mine and (c.index in (self.prev_front, self.prev_back)
                                          or t - max(self.front_t.get(c.index, -1e9), self.back_t.get(c.index, -1e9)) <= 60)
        return self.msg(ctx, f"fora.{c.index}", frase, Priority.ALTA if perto else Priority.NORMAL, level=2 if perto else 3,
                        ttl=40, quem=quem(c, ctx), ganho=ganho)

    def _track_gap(self, ctx: RaceContext, c: CarState) -> float | None:
        f, p = ctx.frame, ctx.player
        length = f.session.track_length
        if not length or c.lap_distance is None or p.lap_distance is None:
            return None
        d = (c.lap_distance - p.lap_distance) % length
        return min(d, length - d) / max(f.car.speed, 20.0)

    @staticmethod
    def _pace(laps: list[float]) -> float | None:
        laps = sorted(laps[-3:])
        return laps[len(laps) // 2] if laps else None

    def _same_pace(self, ctx: RaceContext, c: CarState) -> bool:
        his = self._pace([tm for _n, tm, pit in ctx.rival_laps.get(c.index, []) if tm and not pit])
        mine = self._pace([lap.time for lap in ctx.laps if lap.time and not lap.pit and lap.valid])
        return his is None or mine is None or his <= mine * UNDERCUT_PACE

    def _pitting(self, ctx: RaceContext, c: CarState, t: float):
        if not (c.pit_mode not in (PitMode.NONE, PitMode.EXITING, PitMode.GARAGE)
                and self.prev_pit.get(c.index) is PitMode.NONE):
            return None
        if ctx.player.pit_mode is not PitMode.NONE or t - self.pit_said_t.get(c.index, -1e9) < 120:
            return None
        nome = field.spoken_name(c.name) or L("ele", "he")
        if c.race_class != ctx.player.race_class:
            gap = self._track_gap(ctx, c)
            if self.battle_s.get(c.index, 0.0) < BATTLE_MIN_S or gap is None or gap > BATTLE_NOW_S:
                return None
            his = self._pace([tm for _n, tm, pit in ctx.rival_laps.get(c.index, []) if tm and not pit])
            mine = self._pace([lap.time for lap in ctx.laps if lap.time and not lap.pit and lap.valid])
            if his is None or mine is None or abs(his - mine) > BATTLE_PACE * mine:
                return None
            self.pit_said_t[c.index] = t
            frase = "briga_box_ia" if ctx.da_ia(c) else "briga_box"
            return self.msg(ctx, f"box.{c.index}", frase, Priority.ALTA, level=2, ttl=20, piloto=nome, classe=c.race_class)
        lead = field.class_leader(ctx.frame, c.car_class)
        _ahead, behind = ctx.gaps()
        front, back = ctx.class_neighbor(-1), ctx.class_neighbor(+1)
        era_frente = t - self.front_t.get(c.index, -1e9) <= WAS_AHEAD_S
        era_tras = t - self.back_t.get(c.index, -1e9) <= WAS_BEHIND_S
        longe = not era_frente and not era_tras
        if lead is not None and (lead.index == c.index or (self.leader_idx == c.index and era_frente)):
            frase = "lider_box"
        elif (front is not None and front.index == c.index) or self.prev_front == c.index or era_frente:
            frase = "frente_box"
        elif (((back is not None and back.index == c.index) or self.prev_back == c.index or era_tras)
              and (behind if back is not None and back.index == c.index else self._track_gap(ctx, c) or 99)
              <= UNDERCUT_BEHIND_S and self._same_pace(ctx, c)):
            frase = "tras_box_undercut"
        else:
            de_tras = (back is not None and back.index == c.index) or self.prev_back == c.index or era_tras
            dist = behind if back is not None and back.index == c.index else self._track_gap(ctx, c)
            if not de_tras or dist is None or dist > BOX_BEHIND_S:
                return None
            frase = "tras_box"
        if frase == "lider_box" and longe and self.strategy is not None and self.strategy.parada_nesta_volta(ctx):
            return None
        self.pit_said_t[c.index] = t
        self.box_espera.append((t, c, frase, ctx.class_position(c)))
        return None

    def _retardatario(self, ctx: RaceContext, t: float):
        f, vel = ctx.frame, max(ctx.frame.car.speed or 0.0, 1.0)
        if ctx.player.pit_mode is not PitMode.NONE or f.flags.full_course_yellow or vel < RACING_SPEED:
            self.retard_visto = None
            return None
        achado = ctx.retardatario(1, RETARD_M)
        if achado is None or not field.running(achado[1]):
            self.retard_visto = None
            return None
        d, c = achado
        if self.retard_visto is None or self.retard_visto[0] != c.index:
            self.retard_visto = (c.index, d, t)
            return None
        _i, d0, t0 = self.retard_visto
        if d / vel > RETARD_S or t - t0 < RETARD_VISTO_S or t - self.retard_t.get(c.index, -1e9) < RETARD_DE_NOVO_S:
            return None
        if d0 - d < RETARD_CHEGA_MS * (t - t0):
            return None
        self.retard_t[c.index] = t
        pos = ctx.class_position(c)
        m = self.msg(ctx, "retardatario", "retardatario_frente", Priority.ALTA, level=2, ttl=6, gap=N.segundos(d / vel),
                     quem=self._quem_parou(ctx, c, pos))
        if m is not None:
            m.still_valid = lambda: (x := ctx.retardatario(1, RETARD_M)) is not None and x[1].index == c.index
        return m

    def _outro_chegando(self, ctx: RaceContext, c: CarState) -> bool:
        dele = ctx.progress(c)
        volta = ctx.my_pace() or ctx.fastest_lap_time() or VOLTA_TIPICA_S
        if dele is None:
            return False
        ditos = {x[1].index for x in self.box_espera}
        return any(0 < dele - (ctx.progress(o) or -9.0) <= BOX_JUNTO_S / volta for o in field.class_cars(ctx.frame, c.car_class)
                   if not o.is_player and o.index not in ditos and o.pit_mode is PitMode.NONE and field.running(o))

    def _quem_parou(self, ctx: RaceContext, c: CarState, pos: int | None) -> str:
        nome = ctx.nome_de(c)
        return nome or (L(f"o pê {N.extenso(pos)}", f"P {N.extenso(pos)}") if pos else L("um rival", "a rival"))

    def _fala_do_box(self, ctx: RaceContext, t: float):
        if not self.box_espera:
            return None
        if ctx.player.pit_mode is not PitMode.NONE:
            self.box_espera = []
            return None
        if t - self.box_espera[0][0] < BOX_JUNTO_S and self._outro_chegando(ctx, self.box_espera[-1][1]):
            return None
        fila, self.box_espera = self.box_espera, []
        _t, c, frase, pos = next((x for x in fila if x[2] != "tras_box"), fila[0])
        ia, so_tras = ctx.da_ia(c), all(x[2] == "tras_box" for x in fila)
        nome = self._quem_parou(ctx, c, pos)
        prio, nivel, ttl = (Priority.NORMAL, 3, 25) if so_tras else (Priority.ALTA, 2, 20)
        if len(fila) > 1:
            nomes = [self._quem_parou(ctx, x[1], x[3]) for x in sorted(fila, key=lambda x: x[3] or 99)]
            juntos = ", ".join(nomes[:-1]) + L(" e ", " and ") + nomes[-1]
            m = self.msg(ctx, f"box.{c.index}", "box_juntos", prio, level=nivel, ttl=ttl, quem=juntos)
            if m is not None and any(x[2] == "tras_box_undercut" for x in fila):
                m.text += L(" Risco de undercut.", " Undercut risk.")
        else:
            m = self.msg(ctx, f"box.{c.index}", frase + ("_ia" if ia else ""), prio, level=nivel, ttl=ttl, piloto=nome)
        if so_tras:
            return m
        opcoes = self.strategy.opcoes_rival_parou(ctx, c) if self.strategy is not None else ""
        if m is not None and opcoes:
            m.text, m.ttl = f"{m.text} {opcoes}", 45.0
            m.still_valid = lambda: ctx.player is not None and ctx.player.pit_mode is PitMode.NONE
        return m

    def _box_em_grupo(self, ctx: RaceContext, t: float):
        if not self.box_grupo or t - self.box_grupo[-1][0] < BOX_GRUPO_JUNTO_S:
            return None
        grupo, self.box_grupo = self.box_grupo, []
        if len(grupo) < BOX_GRUPO_MIN or ctx.player.pit_mode is not PitMode.NONE:
            return None
        pos = sorted({x for _t, x in grupo})
        frase = "box_grupo_todos" if pos[-1] - pos[0] + 1 == len(pos) else "box_grupo"
        return self.msg(ctx, "box_grupo", frase, Priority.NORMAL, level=3, ttl=30, n=N.extenso(len(grupo)),
                        de=N.extenso(pos[0]), ate=N.extenso(pos[-1]))

    @staticmethod
    def _longe_da_ponta(ctx: RaceContext, lead: CarState) -> bool:
        f, p = ctx.frame, ctx.player
        length = f.session.track_length if f is not None else None
        voltas = sorted(lap.time for lap in ctx.laps[-5:] if lap.time and not lap.pit and lap.green)
        if not length or p is None or not voltas or p.lap_distance is None or lead.lap_distance is None:
            return False
        metros = (lead.laps_completed - p.laps_completed) * length + lead.lap_distance - p.lap_distance
        return metros / length * voltas[len(voltas) // 2] > LEAD_PERTO_S

    def _lead(self, ctx: RaceContext, t: float, started: bool):
        f, p = ctx.frame, ctx.player
        lead = field.class_leader(f, p.car_class)
        if lead is None:
            return None
        if self.leader_idx is None or not started:
            self.leader_idx, self.lead_candidate = lead.index, None
            return None
        if self.lead_visto is not None and self.lead_visto != lead.index:
            self.lead_trocas.append(t)
        anterior, self.lead_visto = self.lead_visto, lead.index
        self.lead_trocas = [x for x in self.lead_trocas if t - x <= LEAD_BRIGA_S]
        briga = len(self.lead_trocas) >= LEAD_BRIGA_TROCAS
        if (briga and anterior not in (None, lead.index, p.index) and not lead.is_player
                and t - self.lead_msg_t >= LEAD_ANY_COOLDOWN_S and t - self.lead_briga_t >= LEAD_BRIGA_DE_NOVO_S):
            a, b = (field.spoken_name(next((c.name for c in f.cars if c.index == i), "")) for i in (anterior, lead.index))
            if a and b:
                self.lead_briga_t = self.lead_msg_t = t
                return self.msg(ctx, "briga_lideranca", "briga_lideranca", Priority.NORMAL, level=3, ttl=20, a=a, b=b)
        if lead.is_player and p.pit_mode is not PitMode.NONE and self.leader_idx != p.index:
            self.lead_candidate = None
            return None
        if lead.index == self.leader_idx:
            self.lead_candidate = None
            return None
        if self.lead_candidate is None or self.lead_candidate[0] != lead.index:
            self.lead_candidate = (lead.index, t)
            return None
        nossa = lead.is_player or self.leader_idx == p.index
        longe = not nossa and self._longe_da_ponta(ctx, lead)
        settle = LEAD_LONGE_SETTLE_S if longe else LEAD_BRIGA_SETTLE_S if briga and not nossa else LEAD_SETTLE_S
        if t - self.lead_candidate[1] < settle:
            return None
        if t - self.lead_msg_t < (LEAD_ANY_COOLDOWN_S if nossa or (briga and not longe) else
                                  LEAD_LONGE_COOLDOWN_S if longe else LEAD_COOLDOWN_S):
            return None
        prev, self.leader_idx, self.lead_candidate = self.leader_idx, lead.index, None
        self.lead_msg_t = t
        if lead.is_player:
            return self.msg(ctx, "lideranca", "assumimos_lideranca_classe" if ctx.multiclass() else
                            "assumimos_lideranca", Priority.ALTA, level=2, ttl=15)
        nome = field.spoken_name(lead.name) or L("o carro da frente", "the car ahead")
        if prev == p.index:
            return self.msg(ctx, "lideranca", "perdemos_lideranca", Priority.ALTA, level=2, ttl=15, piloto=nome)
        idx = lead.index
        m = self.msg(ctx, "lideranca", "nova_lideranca_classe" if ctx.multiclass() else "nova_lideranca",
                     Priority.NORMAL, level=3, ttl=20, piloto=nome)
        if m is not None:
            m.still_valid = lambda: (cl := field.class_leader(ctx.frame, p.car_class)) is not None and cl.index == idx
        return m

    def _fastest(self, ctx: RaceContext, t: float):
        f, p = ctx.frame, ctx.player
        cars = [c for c in field.competitors(f) if c.race_class == p.race_class and c.best_lap]
        if not cars:
            return None
        best_car = min(cars, key=lambda c: c.best_lap)
        prev, self.class_best = self.class_best, best_car.best_lap
        if prev is None or best_car.best_lap >= prev - 0.001 or best_car.is_player:
            return None
        if ctx.laps_completed < FASTEST_MIN_LAPS:
            return None
        a, b = ctx.progress(best_car), ctx.progress(p)
        lap = ctx.my_pace() or ctx.fastest_lap_time()
        near = a is not None and b is not None and lap and abs(a - b) * lap <= FASTEST_NEAR_S
        if t - self.fastest_msg_t < (FASTEST_COOLDOWN_S if near else FASTEST_FAR_COOLDOWN_S):
            return None
        self.fastest_msg_t = t
        mine = p.best_lap
        compara = L(f" Sua melhor é {N.segundos(mine - best_car.best_lap)} mais lenta.",
                    f" Your best is {N.segundos(mine - best_car.best_lap)} slower.") if mine else ""
        return self.msg(ctx, "volta_rapida", "rival_volta_mais_rapida", Priority.NORMAL, level=3, ttl=25,
                        piloto=field.spoken_name(best_car.name) or quem(best_car, ctx),
                        tempo=N.tempo_volta(best_car.best_lap), compara=compara,
                        da=L(" da classe", " in class") if ctx.multiclass() else L(" da corrida", " of the race"))

    def _position(self, ctx: RaceContext, t: float, started: bool, front_before: int | None = None):
        p = ctx.player
        pos = ctx.class_position()
        if pos is None or p.pit_mode is not PitMode.NONE:
            return None
        if t - self.saiu_do_box_t < VOLTOU_DO_BOX_S:
            self.class_pos, self.pos_said, self.pos_changed_t = pos, pos, None
            return None
        if pos != self.class_pos:
            if self.class_pos is not None and pos < self.class_pos:
                self.passed_idx = front_before
            self.class_pos, self.pos_changed_t = pos, t
            if self.pos_said is None:
                self.pos_said = pos
            return None
        if self.pos_changed_t is None or t - self.pos_changed_t < POSITION_SETTLE_S or pos == self.pos_said:
            return None
        if not started or t - self.pos_msg_t < POSITION_COOLDOWN_S:
            return None
        ganhou = pos < self.pos_said
        self._pos_before = self.pos_said
        self.pos_said, self.pos_msg_t, self.pos_changed_t = pos, t, None
        classe = L(" na classe", " in class") if ctx.multiclass() else ""
        front = ctx.class_neighbor(-1)
        ahead, _ = ctx.gaps()
        proximo = ""
        if front is not None and ahead is not None and GAP_MINIMO_S <= ahead < 60:
            nome = field.spoken_name(front.name)
            proximo = (L(f" O próximo é {nome}, a {N.segundos(ahead)}.", f" Next up is {nome}, {N.segundos(ahead)} ahead.")
                       if nome else L(f" O próximo está a {N.segundos(ahead)}.", f" The next car is {N.segundos(ahead)} ahead."))
        frase = "ganhou_posicao" if ganhou else "perdeu_posicao"
        if pos == 1:
            return None
        entrou_no_podio = ganhou and pos <= 3 < (self._pos_before or 0)
        podio = L(" Zona de pódio!", " That's a podium place!") if entrou_no_podio else ""
        passou = self._passed_after_incident(ctx, t) if ganhou else None
        if passou is not None:
            nome, parado = passou
            frase = "rival_parou_ganhamos" if parado else "rival_rodou_ganhamos"
            return self.msg(ctx, "posicao", frase, Priority.NORMAL, level=3, ttl=15, pos=N.extenso(pos),
                            classe=classe, proximo=proximo, rival=nome, podio=podio)
        return self.msg(ctx, "posicao", frase, Priority.NORMAL, level=3, ttl=12, pos=N.extenso(pos), classe=classe,
                        proximo=proximo, podio=podio)

    def _passed_after_incident(self, ctx: RaceContext, t: float) -> tuple[str, bool] | None:
        idx, self.passed_idx = self.passed_idx, None
        quando = self.incident_t.get(idx) if idx is not None else None
        if quando is None or t - quando > INCIDENT_RECENT_S:
            return None
        c = next((c for c in field.competitors(ctx.frame) if c.index == idx), None)
        if c is None or c.pit_mode is not PitMode.NONE:
            return None
        nome = field.spoken_name(c.name) or L("o carro da frente", "the car ahead")
        return nome, (c.speed or 0) < INCIDENT_SPEED
