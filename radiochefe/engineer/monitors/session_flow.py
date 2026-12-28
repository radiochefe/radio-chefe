from __future__ import annotations

from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.state import events as ev
from radiochefe.state import field as grid
from radiochefe.state.race_context import RaceContext
from radiochefe.telemetry.model import Flag, PitMode, SessionKind, SessionPhase

RECOVERY_GAIN = 5
BAD_LOSS = 5
WORST_AFTER_START_S = 45.0
BACK_OF_FIELD = 0.66


def pos_txt(n: int | None) -> str:
    return L(f"pê {N.extenso(n)}", f"P {N.extenso(n)}") if n else L("sem posição", "no position")


class SessionFlowMonitor(Monitor):
    name = "sessao"
    worst_pos: int | None

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        for e in events:
            if isinstance(e, ev.GridReady):
                frase = "largada_lancada" if e.rolling and not ctx.jogo_guia else "vai_comecar"
                if frase == "largada_lancada" and ctx.player is not None and ctx.player.position == 1:
                    frase = "largada_lancada_pole"
                out.append(self._antes_do_verde(ctx, self.msg(ctx, "largada", frase, Priority.ALTA, level=2, ttl=20)))
            elif isinstance(e, ev.PlayerRetired):
                out.append(self._retired(ctx, e))
            elif isinstance(e, ev.SessionFinished) and not ctx.retired and ctx.race_start_t is not None:
                out.append(self._finish(ctx, e.position))
            elif isinstance(e, ev.LapCompleted) and not self.last_lap_said and ctx.race_start_t is not None:
                out.append(self._last_lap(ctx))
        self._track_worst(ctx)
        out.append(self._leader_last_lap(ctx))
        out.append(self._briefings(ctx, events))
        return out

    def _track_worst(self, ctx: RaceContext) -> None:
        f, p = ctx.frame, ctx.player
        if (f is None or p is None or ctx.over or f.session.kind is not SessionKind.RACE
                or f.session.phase is not SessionPhase.GREEN or ctx.race_start_t is None
                or f.t - ctx.race_start_t < WORST_AFTER_START_S or p.pit_mode is not PitMode.NONE):
            return
        multi = grid.is_multiclass(f)
        pos = ctx.class_position() if multi else p.position
        if not pos:
            return
        if p.index in ctx.cars_stopped:
            rivais = grid.class_cars(f, p.car_class) if multi else grid.competitors(f)
            if any(c.position and c.position < p.position and c.index not in ctx.cars_stopped for c in rivais):
                return
        self.worst_pos = max(self.worst_pos or 0, pos)

    def _briefings(self, ctx: RaceContext, events: list[ev.Event]) -> Message | None:
        f, p = ctx.frame, ctx.player
        if f is None or p is None:
            return None
        saiu_do_box = self._pit_antes is not None and self._pit_antes is not PitMode.NONE and p.pit_mode is PitMode.NONE
        self._pit_antes = p.pit_mode
        if (f.session.kind is SessionKind.RACE and f.session.phase in (SessionPhase.FORMATION, SessionPhase.COUNTDOWN)
                and f.in_car and f.car.speed < 1.0):
            self._parado_no_grid = True
        if not f.in_car:
            return None
        if (f.session.kind is SessionKind.PRACTICE and not self.practice_briefed
                and (saiu_do_box or any(isinstance(e, ev.PitExited) for e in events))):
            self.practice_briefed = True
            frase = "briefing_teste" if f.session.test_day else "briefing_treino"
            return self.msg(ctx, "briefing", frase, Priority.ALTA, level=2, ttl=60)
        if (f.session.kind is SessionKind.RACE and not self.formation_briefed and self._parado_no_grid
                and f.session.phase in (SessionPhase.FORMATION, SessionPhase.COUNTDOWN)
                and f.car.speed > 8.0 and p.laps_completed == 0 and p.pit_mode is PitMode.NONE):
            self.formation_briefed = True
            total = f.session.time_total or 0.0
            extra = f.session.extra_laps_after_time or 0
            mais = ("" if not extra else L(" mais uma volta", " plus one lap") if extra == 1
                    else L(f" mais {N.voltas(extra)}", f" plus {N.voltas(extra)}"))
            horas = round(total / 3600)
            duracao = (N.extenso(horas, feminino=True) + (L(" hora", " hour") if horas == 1 else L(" horas", " hours"))
                       if total >= 3300 else N.extenso(round(total / 60)) + L(" minutos", " minutes"))
            longa = (L("A corrida tem ", "The race is ") + duracao + mais
                     + L(": ela não acaba na primeira curva. ", ": it isn't won in the first corner. ")) if total >= 1800 else ""
            atras = ""
            de_tras = next((c for c in f.cars if c.position and p.position and c.position == p.position + 1), None)
            if de_tras is not None and de_tras.race_class != p.race_class:
                bests = ctx.class_best_by_track.get(f.session.track_id, {})
                his, mine = bests.get(de_tras.race_class), bests.get(p.race_class)
                if his and mine and his < mine * 0.99:
                    atras = L(f" Atrás de você larga um {de_tras.race_class}, de uma classe mais rápida: ele vai"
                              " tentar passar logo, cuidado redobrado na primeira curva.",
                              f" Behind you starts a {de_tras.race_class}, from a faster class: he'll try to get"
                              " past early, be extra careful into the first corner.")
                else:
                    atras = L(" Atrás de você larga um carro de outra classe: cuidado na primeira curva.",
                              " A car from another class starts behind you: careful into the first corner.")
            frase = ("briefing_largada_movimento" if ctx.sem_apresentacao()
                     else "briefing_apresentacao")
            return self._antes_do_verde(ctx, self.msg(ctx, "briefing", frase, Priority.ALTA, level=2, ttl=40,
                                                      longa=longa, atras=atras))
        return None

    @staticmethod
    def _antes_do_verde(ctx: RaceContext, m: Message | None) -> Message | None:
        if m is not None:
            m.still_valid = lambda: ctx.race_start_t is None
        return m

    def _leader_last_lap(self, ctx: RaceContext) -> Message | None:
        f, p = ctx.frame, ctx.player
        if (self.leader_said or f is None or p is None or ctx.race_start_t is None or ctx.over
                or f.session.kind is not SessionKind.RACE):
            return None
        lead = ctx.leader()
        if lead is None or lead.is_player:
            return None
        if f.session.laps_total:
            if lead.laps_completed != f.session.laps_total - 1:
                return None
        elif ctx.leader_target_laps is None or lead.laps_completed != ctx.leader_target_laps - 1:
            return None
        self.leader_said = True
        if self.last_lap_said:
            return None
        left = ctx.laps_remaining()
        voce = L(f" Você ainda tem {N.voltas_aprox(left)}.",
                 f" You still have {N.voltas_aprox(left)}.") if left is not None and left > 0.3 else ""
        frase = "lider_ultima_tempo" if not f.session.laps_total else "lider_ultima"
        return self.msg(ctx, "lider_ultima", frase, Priority.ALTA, level=2, ttl=15, voce=voce)

    def reset(self) -> None:
        self.practice_briefed = False
        self._pit_antes = None
        self._parado_no_grid = False
        self.formation_briefed = False
        self.last_lap_said = False
        self.leader_said = False
        self.worst_pos = None

    def __init__(self, phrases) -> None:
        super().__init__(phrases)
        self.campeonato = None
        self.reset()

    def _last_lap(self, ctx: RaceContext) -> Message | None:
        f = ctx.frame
        if f is None or f.session.kind is not SessionKind.RACE or ctx.over:
            return None
        left = ctx.laps_remaining()
        if left is None or not 0.3 < left <= 1.2:
            return None
        self.last_lap_said = True
        return self.msg(ctx, "ultima", "ultima_volta", Priority.ALTA, level=2, ttl=20)

    def _post_race(self, m: Message | None) -> Message | None:
        if m is not None:
            m.post_race_ok = True
            m.level = 1
        return m

    def _retired(self, ctx: RaceContext, e: ev.PlayerRetired) -> Message | None:
        if e.disqualified:
            if ctx.frame and ctx.frame.flags.player is Flag.BLACK:
                return None
            return self._post_race(self.msg(ctx, "fim", "desclassificado", Priority.ALTA, level=2, ttl=30))
        return self._post_race(self.msg(ctx, "fim", "abandono", Priority.ALTA, level=2, ttl=30))

    def _finish(self, ctx: RaceContext, pos: int | None) -> Message | None:
        start = ctx.start_position
        field = len(grid.competitors(ctx.frame))
        suffix = ""
        if grid.is_multiclass(ctx.frame) and ctx.player is not None:
            pos, start = ctx.class_position() or pos, ctx.start_class_position or start
            field, suffix = len(grid.class_cars(ctx.frame, ctx.player.car_class)), L(" na classe", " in class")
        values = {"pos": pos_txt(pos) + suffix if pos else pos_txt(pos), "largada": pos_txt(start)}
        pior = self.worst_pos
        virada = bool(pos and pior and pior - pos >= RECOVERY_GAIN and pior > (start or 0))
        if virada:
            values["pior"] = L("último", "last") if pior >= field else pos_txt(pior)
            nome = self.phrases.nome
            values["nome_virgula"] = f", {nome}" if nome else ""
        if virada:
            frase = "fim_vitoria_virada" if pos == 1 else "fim_podio_virada" if pos <= 3 else "fim_virada"
        elif pos == 1:
            frase = "fim_vitoria_vindo_de_tras" if start and start > 1 else "fim_vitoria"
        elif pos and pos <= 3:
            frase = "fim_podio_recuperacao" if start and start - pos >= RECOVERY_GAIN else "fim_podio"
        elif pos and start and start - pos >= RECOVERY_GAIN:
            frase = "fim_recuperacao"
        elif pos and start and pos - start >= BAD_LOSS:
            frase = "fim_dificil"
        elif pos and field >= 6 and pos > BACK_OF_FIELD * field:
            frase = "fim_esforco"
        else:
            frase = "fim_normal"
        m = self.msg(ctx, "fim", frase, Priority.ALTA, level=2, ttl=30, **values)
        if m is not None:
            m.text += self._finish_extra(ctx, pos) + (self.campeonato(ctx) if self.campeonato else "")
        return self._post_race(m)

    @staticmethod
    def _finish_extra(ctx: RaceContext, pos: int | None) -> str:
        f, p = ctx.frame, ctx.player
        if f is None or p is None:
            return ""
        extra = ""
        multi = grid.is_multiclass(f)
        if multi and p.position:
            extra += L(f" No geral, pê {N.extenso(p.position)}.", f" Overall, P {N.extenso(p.position)}.")
        pen = ctx.punicao_no_fim()
        if pen > 0 and pos:
            lap = ctx.my_pace() or ctx.fastest_lap_time()
            mine = ctx.progress(p)
            cars = grid.class_cars(f, p.car_class) if multi else grid.competitors(f)
            caught = 0
            if lap and mine is not None:
                for c in cars:
                    prog = ctx.progress(c)
                    if c.is_player or prog is None or prog >= mine:
                        continue
                    if (mine - prog) * lap < pen:
                        caught += 1
            seg = N.extenso(round(pen))
            quais, which = f"os {seg} segundos de punição", f"the {seg} second penalty"
            if ctx.drive_through_pending():
                quais = f"o drive-through sem pagar, uns {seg} segundos"
                which = f"the unserved drive-through, about {seg} seconds"
            if caught:
                classe = L(" na classe", " in class") if multi else ""
                extra += L(f" Mas com {quais}, devemos cair para pê {N.extenso(pos + caught)}{classe}.",
                           f" But with {which}, we should drop to P {N.extenso(pos + caught)}{classe}.")
            else:
                extra += L(f" A punição de {seg} segundos não muda a posição: ninguém chegou tão perto.",
                           f" The {seg} second penalty doesn't change the position: nobody finished that close.")
        return extra
