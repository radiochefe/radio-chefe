from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from radiochefe.engineer import car_parts
from radiochefe.engineer.monitor_base import Monitor
from radiochefe.idioma import L
from radiochefe.speech_out import numeros as N
from radiochefe.speech_out.message import Message, Priority
from radiochefe.speech_out.phrases import Phrases
from radiochefe.state import events as ev
from radiochefe.state import field
from radiochefe.state.race_context import ASA_CAIU, RaceContext
from radiochefe.storage.danos import LEITURAS, PARECIDO, _cabe_na_cor, na_hud
from radiochefe.telemetry.model import SessionKind

CONTATO_ANTES_S = 3.0
HUD_CONFIA, HUD_LEVE, HUD_ESPERA_S = 0.6, 0.05, 6.0
REPORT_DELAY_S = 2.5
MIN_PART = 0.01
NOTABLE_TOTAL = 0.01
COST_TO_TALK = 0.25
TOP_DROP_TO_TALK = 4.0
PUSH_THROTTLE_RATIO = 0.85
LIGHT_MAX_COST_S = 1.5
PIT_LOSS_GUESS = (30, 45)
SEVERE_SUSP = 0.35
SEVERE_ENGINE = 0.25
PULL_STEER = 0.012
PULL_MIN_SAMPLES = 45
LIGHT_AERO = 0.10
LIGHT_SUSP = 0.05
LIGHT_ENGINE = 0.03
LIGHT_BRAKE = 0.05
SUSP_BOX = 0.10
LATE_NO_STOP_LAPS = 5.0
LATE_ENGINE_LAPS = 3.0
LATE_WHEEL_LAPS = 1.0


@dataclass(slots=True)
class Impact:
    cost_s: float | None
    top_drop_kmh: float | None
    worst_sector: int | None
    basis: str


def _pushing(lap, ref_throttle: float | None) -> bool:
    if not lap.green:
        return False
    if ref_throttle is None or lap.full_throttle is None:
        return True
    return lap.full_throttle >= PUSH_THROTTLE_RATIO * ref_throttle


def _good(lap) -> bool:
    return bool(lap.time and lap.valid and not lap.pit and lap.green and not lap.first and not lap.eco)


class DamageMonitor(Monitor):
    name = "dano"

    def __init__(self, phrases: Phrases, car_types: dict[str, list[str]] | None = None) -> None:
        super().__init__(phrases)
        self.car_types = car_types or {}
        self.reset()

    def reset(self) -> None:
        self.pending_report_t: float | None = None
        self.pending_hard = False
        self.hud_lida: list[tuple[float, bool]] = []
        self.hud_soma: tuple[int, int, list] = (-1, 0, [])
        self.hud_t = -1e9
        self.hud_zero: int | None = None
        self.batida_t: float | None = None
        self.evaluated_damage_lap: int | None = None
        self.last_impact: Impact | None = None
        self.severe_said = False
        self.pull_said = False
        self.susp_said = False
        self.leve_dito: str | None = None
        self.flat_said: set[int] = set()
        self.fim_dito: str | None = None
        self.segue_dito = False
        self._steer_before: list[float] = []
        self._steer_after: list[float] = []

    @staticmethod
    def _marca(ctx: RaceContext) -> int:
        d = ctx.frame.car.damage
        return round(1000 * ((d.aero or 0) + (d.engine or 0) + sum(x or 0 for x in d.suspension or ())
                             + sum(x or 0 for x in d.brakes or ())))

    def sem_dano_na_hud(self, ctx: RaceContext) -> bool:
        return self.hud_zero is not None and ctx.frame is not None and self._marca(ctx) == self.hud_zero

    def _somar_hud(self, ctx: RaceContext) -> None:
        lida, cor = ctx.asas_numeros, ctx.asas_hud
        if lida is None or cor is None or lida[0] == self.hud_t or ctx.frame.t - lida[0] > 1.0:
            return
        self.hud_t, marca = lida[0], self._marca(ctx)
        notas = []
        for k in (0, 1):
            nota, cabe = lida[1][k] * 0.0 - 1.0, _cabe_na_cor(cor[1][k])
            nota[cabe] = lida[1][k][cabe]
            notas.append(nota)
        if self.hud_soma[0] != marca:
            self.hud_soma = (marca, 1, notas)
        else:
            self.hud_soma = (marca, self.hud_soma[1] + 1, [a + b for a, b in zip(self.hud_soma[2], notas, strict=True)])

    def asas_na_hud(self, ctx: RaceContext) -> tuple[int, int] | None:
        marca, n, soma = self.hud_soma
        if n < LEITURAS or ctx.frame is None or marca != self._marca(ctx) or min(s.max() / n for s in soma) < PARECIDO:
            return None
        frente, tras = (int(s.argmax()) for s in soma)
        return (frente, tras) if frente or tras else None

    def _olhar_hud(self, ctx: RaceContext) -> None:
        self._somar_hud(ctx)
        lida = ctx.asas_numeros
        if self.batida_t is None or lida is None or lida[0] <= self.batida_t + 0.3 or (
                self.hud_lida and self.hud_lida[-1][0] == lida[0]):
            return
        frente, tras = lida[1]
        if min(frente.max(), tras.max()) >= HUD_CONFIA:
            self.hud_lida.append((lida[0], int(frente.argmax()) == 0 and int(tras.argmax()) == 0))

    def _hud_diz_zero(self, ctx: RaceContext) -> bool | None:
        d = ctx.frame.car.damage
        pecas = max([d.engine or 0, *(x or 0 for x in d.suspension or ()), *(x or 0 for x in d.brakes or ())])
        if not self.hud_lida or not all(zero for _, zero in self.hud_lida):
            return False
        if (d.aero or 0) < HUD_LEVE:
            return pecas < MIN_PART
        if len(self.hud_lida) >= 2:
            return True
        return None if ctx.frame.t - (self.batida_t or 0.0) < HUD_ESPERA_S else False

    def severe_reason(self, ctx: RaceContext) -> str | None:
        f = ctx.frame
        if f is None or f.car.damage.aero is None:
            return None
        d = f.car.damage
        for i, t in enumerate(f.car.tyres):
            if t.attached is False:
                return L(f"roda {car_parts.CORNERS[i]} solta", f"{car_parts.CORNERS[i]} wheel loose")
        if self.sem_dano_na_hud(ctx):
            return None
        worst = max(range(len(d.suspension or ())), key=lambda i: d.suspension[i], default=None)
        if worst is not None and d.suspension[worst] >= SEVERE_SUSP:
            return L(f"{car_parts.suspension_part(worst)} muito danificada", f"{car_parts.suspension_part(worst)} badly damaged")
        if ctx.asa_caiu and (d.aero or 0) >= ASA_CAIU - 0.001:
            return self.carroceria(ctx, d.aero)[0]
        if (d.aero or 0) >= car_parts.aero_destruida(self.kind(ctx), ctx.damage_direction, ctx.damage_zones):
            return car_parts.aero_state(self.kind(ctx), ctx.damage_direction, d.aero, ctx.damage_zones)
        if (d.engine or 0) >= SEVERE_ENGINE:
            return L("motor muito danificado", "engine badly damaged")
        return None

    @staticmethod
    def roda_solta(ctx: RaceContext) -> bool:
        return ctx.frame is not None and any(t.attached is False for t in ctx.frame.car.tyres)

    def _track_steering(self, ctx: RaceContext) -> None:
        f = ctx.frame
        car = f.car
        if not f.in_car or car.throttle < 0.95 or car.speed < 40 or abs(car.yaw_rate or 0) > 0.04:
            return
        target = self._steer_after if ctx.damaged_since_lap is not None else self._steer_before
        target.append(car.steering)
        del target[:-300]

    def steering_offset(self) -> float | None:
        if len(self._steer_after) < PULL_MIN_SAMPLES:
            return None
        base = median(self._steer_before) if len(self._steer_before) >= PULL_MIN_SAMPLES else 0.0
        return median(self._steer_after[-PULL_MIN_SAMPLES:]) - base

    def pulling(self) -> bool:
        off = self.steering_offset()
        return off is not None and abs(off) >= PULL_STEER

    def suspension_hit(self, ctx: RaceContext) -> str | None:
        f = ctx.frame
        if f is None or not f.car.damage.suspension or self.sem_dano_na_hud(ctx):
            return None
        d = f.car.damage.suspension
        worst = max(range(len(d)), key=lambda i: d[i] or 0)
        if (d[worst] or 0) < SUSP_BOX:
            return None
        return car_parts.suspension_part(worst)

    @staticmethod
    def treino(ctx: RaceContext) -> str | None:
        k = ctx.frame.session.kind if ctx.frame else None
        if k in (SessionKind.PRACTICE, SessionKind.WARMUP):
            return L("treino", "practice")
        if k is SessionKind.QUALIFY:
            return L("classificação", "qualifying")
        return None

    def _na_sessao(self, ctx: RaceContext) -> str:
        quali = self.treino(ctx) == L("classificação", "qualifying")
        return L("na classificação", "in qualifying") if quali else L("no treino", "in practice")

    def box_reason(self, ctx: RaceContext) -> str | None:
        severe = self.severe_reason(ctx)
        if severe:
            return severe
        if self.pulling():
            return L("o volante está torto na reta, a suspensão desalinhou",
                     "the steering is crooked on the straight, the suspension is out of line")
        part = self.suspension_hit(ctx)
        if part:
            return L(f"{part} danificada, o carro tende a andar torto", f"{part} damaged, the car tends to pull")
        sessao = self.treino(ctx)
        if sessao and self.parts(ctx) and not self.is_light(ctx):
            return L("com esse dano não dá para fazer volta rápida", "with this damage we can't do a fast lap")
        return None

    def late_no_stop(self, ctx: RaceContext) -> str | None:
        f = ctx.frame
        if f is None or self.treino(ctx):
            return None
        if f.session.kind is SessionKind.TIME_ATTACK:
            return L("Aqui não tem box: se estiver atrapalhando, recomeça a volta.",
                     "There's no pit here: if it's hurting you, restart the lap.")
        left = ctx.laps_remaining()
        limite = LATE_NO_STOP_LAPS
        if self.roda_solta(ctx):
            limite = LATE_WHEEL_LAPS
        elif (f.car.damage.engine or 0) >= SEVERE_ENGINE:
            limite = LATE_ENGINE_LAPS
        if left is None or left > limite + (1.0 if self.segue_dito and limite > LATE_WHEEL_LAPS else 0.0):
            return None
        p = ctx.player
        if ctx.session_rules.mandatory_pit and p is not None and p.index not in ctx.cars_stopped:
            return None
        if left <= 1.0:
            return L("É a última volta: não compensa parar, só leva o carro até a bandeirada.",
                     "It's the last lap: not worth stopping, just bring the car to the flag.")
        falta = N.faltam_voltas(max(1, round(left)))
        falta = falta[0].upper() + falta[1:]
        _, behind = ctx.gaps()
        folga = ""
        if behind is not None and behind > ctx.pit_loss() and ctx.class_position() == 1:
            folga = L(f", você lidera com {N.extenso(round(behind))} segundos",
                      f", you lead by {N.extenso(round(behind))} seconds")
        elif behind is not None and behind > ctx.pit_loss():
            folga = L(f", com {N.extenso(round(behind))} segundos para o de trás",
                      f", with {N.extenso(round(behind))} seconds to the car behind")
        return L(f"{falta}{folga}: não compensa parar. Leva com calma até a bandeirada.",
                 f"{falta}{folga}: not worth stopping. Bring it home calmly to the flag.")

    def kind(self, ctx: RaceContext) -> str:
        p = ctx.player
        return car_parts.car_type(p.car_class, p.car_name, self.car_types) if p else "carro"

    def carroceria(self, ctx: RaceContext, aero: float) -> list[str]:
        kind = self.kind(ctx)
        if not ctx.asa_caiu or aero < ASA_CAIU - 0.001:
            return [car_parts.aero_state(kind, ctx.damage_direction, aero, ctx.damage_zones)]
        out, resto = [car_parts.aero_state(kind, "traseira", ASA_CAIU)], aero - ASA_CAIU
        outros = [z for z in ctx.damage_zones if z != "traseira"]
        if resto >= MIN_PART and outros:
            out.append(car_parts.aero_state(kind, outros[-1], resto, outros))
        return out

    def parts(self, ctx: RaceContext) -> list[str]:
        f = ctx.frame
        if f is None or f.car.damage.aero is None or self.sem_dano_na_hud(ctx):
            return []
        d = f.car.damage
        out = []
        if (d.aero or 0) >= MIN_PART:
            if (asas := self.asas_na_hud(ctx)) is not None:
                kind = self.kind(ctx)
                out += [L(f"{car_parts.aero_noun(kind, lado)} com {N.extenso(x)} por cento",
                          f"{car_parts.aero_noun(kind, lado)} at {N.extenso(x)} percent")
                        for lado, x in zip(("frente", "traseira"), asas, strict=True) if x]
            else:
                out += self.carroceria(ctx, d.aero)
        if (d.engine or 0) >= MIN_PART:
            out.append(L(f"motor com {N.extenso(na_hud(d.engine))} por cento",
                         f"engine at {N.extenso(na_hud(d.engine))} percent"))
        for i, v in enumerate(d.suspension or ()):
            if (v or 0) >= MIN_PART:
                out.append(L(f"{car_parts.suspension_part(i)} com {N.extenso(na_hud(v))} por cento",
                             f"{car_parts.suspension_part(i)} at {N.extenso(na_hud(v))} percent"))
        for i, v in enumerate(d.brakes or ()):
            if (v or 0) >= MIN_PART:
                out.append(L(f"{car_parts.brake_part(i)} com {N.extenso(na_hud(v))} por cento",
                             f"{car_parts.brake_part(i)} at {N.extenso(na_hud(v))} percent"))
        return out

    def is_light(self, ctx: RaceContext) -> bool:
        d = ctx.frame.car.damage if ctx.frame else None
        if d is None or d.aero is None:
            return True
        return ((d.aero or 0) < LIGHT_AERO and max(d.suspension or (0,)) < LIGHT_SUSP
                and (d.engine or 0) < LIGHT_ENGINE and max(d.brakes or (0,)) < LIGHT_BRAKE)

    def total(self, ctx: RaceContext) -> float:
        d = ctx.frame.car.damage if ctx.frame else None
        if d is None or d.aero is None or self.sem_dano_na_hud(ctx):
            return 0.0
        return (d.aero or 0) + (d.engine or 0) + sum(d.suspension or ()) + sum(d.brakes or ())

    def impact(self, ctx: RaceContext) -> Impact | None:
        if ctx.damaged_since_lap is None:
            return None
        hit_lap = ctx.damaged_since_lap
        before = [lap for lap in ctx.laps if _good(lap) and lap.number < hit_lap and not lap.damaged]
        ft = [lap.full_throttle for lap in before[-3:] if lap.full_throttle is not None]
        ref_ft = median(ft) if ft else None
        after = [lap for lap in ctx.laps if lap.damaged and lap.number > hit_lap and lap.time and not lap.pit and not lap.eco
                 and _pushing(lap, ref_ft)]
        if not after:
            return None
        tops_after = [lap.top_speed for lap in after if lap.top_speed]
        top_after = median(tops_after) if tops_after else None
        if before:
            b = before[-3:]
            cost = median(lap.time for lap in after) - median(lap.time for lap in b)
            tops_b = [lap.top_speed for lap in b if lap.top_speed]
            drop = (median(tops_b) - top_after) * 3.6 if tops_b and top_after else None
            worst, worst_diff = None, 0.15
            for s in range(3):
                sb = [lap.sectors[s] for lap in b if len(lap.sectors) > s and lap.sectors[s]]
                sa = [lap.sectors[s] for lap in after if len(lap.sectors) > s and lap.sectors[s]]
                if sb and sa and median(sa) - median(sb) > worst_diff:
                    worst, worst_diff = s + 1, median(sa) - median(sb)
            if self.is_light(ctx) and cost > LIGHT_MAX_COST_S:
                return None
            return Impact(cost, drop, worst, "antes")
        if not top_after:
            return None
        early = [lap.top_speed for lap in ctx.laps if lap.number < hit_lap and not lap.damaged and lap.top_speed]
        if early:
            return Impact(None, (max(early) - top_after) * 3.6, None, "antes")
        ref = ctx.reference()
        if ref and ref.get("top_speed"):
            return Impact(None, (ref["top_speed"] - top_after) * 3.6, None, "referencia")
        rivals = ctx.class_rivals_top_speed()
        if rivals:
            return Impact(None, (rivals - top_after) * 3.6, None, "rivais")
        return None

    @staticmethod
    def _top_threshold(imp: Impact) -> float:
        return TOP_DROP_TO_TALK * (2 if imp.basis == "rivais" else 1)

    def impact_text(self, imp: Impact | None) -> str:
        if imp is None:
            return ""
        partes = []
        if imp.cost_s is not None and imp.cost_s >= COST_TO_TALK:
            partes.append(L(f"Está custando uns {N.segundos(imp.cost_s)} por volta",
                            f"It's costing about {N.segundos(imp.cost_s)} a lap"))
        if imp.top_drop_kmh is not None and imp.top_drop_kmh >= self._top_threshold(imp):
            base = {"antes": "", "referencia": L(" em relação ao treino", " compared with practice"),
                    "rivais": L(" em relação aos rivais da classe", " compared with your class rivals")}
            kmh = N.extenso(round(imp.top_drop_kmh))
            partes.append(L(f"velocidade final {kmh} quilômetros por hora mais baixa",
                              f"top speed {kmh} kilometres an hour lower")
                          + base[imp.basis])
        if imp.worst_sector:
            partes.append(L(f"perdendo mais no setor {N.extenso(imp.worst_sector)}",
                            f"losing most in sector {N.extenso(imp.worst_sector)}"))
        if not partes:
            if imp.cost_s is None:
                return L("Velocidade de reta igual a antes; tempo de volta ainda sem referência para comparar.",
                         "Straight-line speed same as before; no lap time reference to compare yet.")
            return L("Não está custando tempo.", "It's not costing time.")
        txt = ", ".join(partes)
        return txt[0].upper() + txt[1:] + "."

    def repair_advice(self, ctx: RaceContext, imp: Impact | None) -> str:
        if imp is None or imp.cost_s is None or imp.cost_s < COST_TO_TALK:
            return ""
        remaining = ctx.laps_remaining()
        if remaining is None:
            return ""
        loss = imp.cost_s * remaining
        low, high = PIT_LOSS_GUESS
        falta = N.faltam_voltas(remaining)
        falta = falta[0].upper() + falta[1:]
        if loss > high + 5:
            return L(f" {falta}: perderíamos uns {N.extenso(round(loss))} segundos."
                     " Vale considerar parar para reparar.",
                     f" {falta}: we'd lose about {N.extenso(round(loss))} seconds."
                     " Worth considering a stop for repairs.")
        if loss < low:
            return L(f" {falta}: não compensa parar para reparar.",
                     f" {falta}: not worth stopping for repairs.")
        return L(f" {falta}: perderíamos uns {N.extenso(round(loss))} segundos, quase o mesmo que"
                 " uma parada.",
                 f" {falta}: we'd lose about {N.extenso(round(loss))} seconds, about the same as a stop.")

    def on_tick(self, ctx: RaceContext, events: list[ev.Event]) -> list[Message | None]:
        out: list[Message | None] = []
        f = ctx.frame
        for e in events:
            if isinstance(e, ev.SessionReset):
                self.reset()
            elif isinstance(e, ev.DamageTaken):
                self.pending_report_t = e.t + REPORT_DELAY_S
                self.pending_hard = self.pending_hard or e.hard
                self.batida_t, self.hud_lida = e.t, []
            elif isinstance(e, ev.DamageRepaired):
                self.evaluated_damage_lap = None
                self.leve_dito = self.fim_dito = None
                self.last_impact = None
                self.severe_said = self.pull_said = self.susp_said = self.segue_dito = False
                self._steer_after.clear()
            elif isinstance(e, ev.LapCompleted) and ctx.damaged_since_lap is not None and not ctx.over:
                out.append(self._evaluate(ctx))
        if f is None or ctx.over:
            return out
        from radiochefe.telemetry.model import PitMode, SessionPhase

        if f.session.phase in (SessionPhase.CHEQUERED, SessionPhase.FINISHED, SessionPhase.MENU):
            return out

        on_track = ctx.player is not None and ctx.player.pit_mode is PitMode.NONE and f.in_car and not f.menu_open
        self._track_steering(ctx)
        self._olhar_hud(ctx)

        self._flat(ctx, on_track, out)
        self._pull(ctx, on_track, out)
        leve = self._relatorio_da_batida(ctx, on_track, out)
        self._quem_e_fila(ctx, out, leve)
        return out

    def _flat(self, ctx: RaceContext, on_track: bool, out: list[Message | None]) -> None:
        f = ctx.frame
        for i, t in enumerate(f.car.tyres):
            if t.inflated is False and t.attached is not False and i not in self.flat_said and on_track:
                self.flat_said.add(i)
                left = ctx.laps_remaining() if not self.treino(ctx) else None
                ultima = left is not None and left <= LATE_WHEEL_LAPS
                sem_box = f.session.kind is SessionKind.TIME_ATTACK
                out.append(self.msg(ctx, "furo", "pneu_furado_tempo" if sem_box
                                    else "pneu_furado_fim" if ultima else "pneu_furado",
                                    Priority.EMERGENCIA, level=1, ttl=15,
                                    pneu=car_parts.CORNERS_M[i]))
            elif t.inflated:
                self.flat_said.discard(i)


    def _pull(self, ctx: RaceContext, on_track: bool, out: list[Message | None]) -> None:
        if ctx.damaged_since_lap is not None and not self.pull_said and not self.severe_said and on_track \
                and self.pulling():
            self.pull_said = self.severe_said = True
            off = self.steering_offset() or 0.0
            lado = L("direita", "right") if off > 0 else L("esquerda", "left")
            fim = self.late_no_stop(ctx)
            if fim and self.segue_dito and self.suspension_hit(ctx):
                pass
            elif fim:
                self.segue_dito = True
                out.append(self.msg(ctx, "grave", "carro_torto_fim", Priority.ALTA, level=1, ttl=30, lado=lado,
                                    conselho=fim))
            else:
                out.append(self.msg(ctx, "grave", "carro_torto", Priority.ALTA, level=1, ttl=30, lado=lado))


    def _relatorio_da_batida(self, ctx: RaceContext, on_track: bool, out: list[Message | None]) -> Message | None:
        f = ctx.frame
        leve: Message | None = None
        if self.pending_report_t is None or f.t < self.pending_report_t:
            return None
        zero = self._hud_diz_zero(ctx)
        if zero is None:
            return None
        self.pending_report_t = None
        if zero:
            novo, self.hud_zero, self.pending_hard = self.hud_zero is None, self._marca(ctx), False
            if on_track and novo:
                leve = self.msg(ctx, "batida", "bateu_sem_dano", Priority.ALTA, level=2, ttl=20)
                out.append(leve)
            return leve
        hard, self.pending_hard = self.pending_hard, False
        partes = self.parts(ctx)
        severe = self.severe_reason(ctx)
        fim = self.late_no_stop(ctx) if partes or severe else None
        if fim and on_track and not self.is_light(ctx) and not self.suspension_hit(ctx) or fim and severe and on_track:
            relatorio = ", ".join(partes) or severe or ""
            if relatorio != self.fim_dito:
                self.fim_dito, self.segue_dito = relatorio, True
                grave = bool(severe or self.suspension_hit(ctx))
                out.append(self.msg(ctx, "batida", "dano_fim", Priority.ALTA if grave else Priority.NORMAL,
                                    level=1, ttl=25 if grave else 60, relatorio=relatorio, conselho=fim))
        elif severe and not self.severe_said and on_track:
            self.severe_said = True
            out.append(self.msg(ctx, "grave", "dano_grave", Priority.EMERGENCIA, level=1, ttl=30, motivo=severe))
        elif partes and self.suspension_hit(ctx) and not self.susp_said and on_track:
            self.susp_said = True
            if fim:
                self.segue_dito = True
                out.append(self.msg(ctx, "batida", "dano_suspensao_fim", Priority.ALTA, level=1, ttl=25,
                                    relatorio=", ".join(partes), conselho=fim))
            else:
                out.append(self.msg(ctx, "batida", "batida_suspensao" if hard else "dano_suspensao",
                                    Priority.ALTA, level=1, ttl=25, relatorio=", ".join(partes)))
        elif partes and self.treino(ctx) and not self.is_light(ctx) and not self.susp_said and on_track:
            self.susp_said = True
            out.append(self.msg(ctx, "batida", "dano_treino", Priority.ALTA, level=1, ttl=30,
                                relatorio=", ".join(partes), na_sessao=self._na_sessao(ctx)))
        elif partes and (hard or self.total(ctx) >= NOTABLE_TOTAL):
            relatorio = ", ".join(partes)
            if self.is_light(ctx) and not hard and relatorio == self.leve_dito:
                pass
            elif self.is_light(ctx) and not hard:
                self.leve_dito = relatorio
                leve = self.msg(ctx, "batida", "dano_leve", Priority.ALTA, level=2, ttl=90, relatorio=relatorio)
                out.append(leve)
            elif hard:
                out.append(self.msg(ctx, "batida", "batida_forte", Priority.ALTA, level=2, ttl=20,
                                    relatorio=relatorio))
            else:
                out.append(self.msg(ctx, "batida", "dano_tomado", Priority.NORMAL, level=3, ttl=30,
                                    relatorio=relatorio))
        return leve

    def _quem_e_fila(self, ctx: RaceContext, out: list[Message | None], leve: Message | None) -> None:
        if self.batida_t is not None:
            toque = self._toque_do_dano(ctx)
            nome = field.spoken_name(toque.nome) if toque is not None else ""
            for m in out:
                if m is not None and m.key.split(".")[-1] in ("batida", "grave") and nome:
                    m.text += L(f" Foi no toque com {nome}.", f" That was contact with {nome}.")
        for m in out:
            if (m is not None and m.key.split(".")[-1] in ("batida", "grave", "furo") and m.priority <= Priority.ALTA
                    and m is not leve):
                m.fura_fila = True

    def _evaluate(self, ctx: RaceContext) -> Message | None:
        if self.severe_said or self.susp_said or self.segue_dito:
            return None
        hit = ctx.damaged_since_lap
        after = [lap for lap in ctx.laps if lap.damaged and lap.number > hit and lap.time and not lap.pit]
        remaining = ctx.laps_remaining() or 99
        needed = 1 if remaining <= 3 else 2
        if self.evaluated_damage_lap == hit or len(after) < needed or self.total(ctx) < MIN_PART:
            return None
        imp = self.impact(ctx)
        if imp is None:
            return None
        self.evaluated_damage_lap = hit
        self.last_impact = imp
        costing = (imp.cost_s or 0) >= COST_TO_TALK or (imp.top_drop_kmh or 0) >= self._top_threshold(imp)
        texto = self.impact_text(imp) + self.repair_advice(ctx, imp)
        if costing:
            return self.msg(ctx, "impacto", "dano_impacto", Priority.NORMAL, level=2, ttl=60, analise=texto)
        return self.msg(ctx, "impacto", "dano_impacto", Priority.BAIXA, level=4, ttl=60, analise=texto)

    def _toque_do_dano(self, ctx: RaceContext):
        if self.batida_t is None:
            return None
        de, ate = self.batida_t - CONTATO_ANTES_S, self.batida_t + 1.0
        return next((c for c in reversed(ctx.contatos) if c.t_fim >= de and c.t <= ate), None)

    def report(self, ctx: RaceContext, quem: bool = False) -> str:
        texto = self._report(ctx)
        toque = self._toque_do_dano(ctx) if self.parts(ctx) else None
        if toque is not None and field.spoken_name(toque.nome):
            nome, volta = field.spoken_name(toque.nome), N.extenso(toque.volta, True)
            return texto + L(f" Foi no toque com {nome}, na volta {volta}.", f" That was contact with {nome}, on lap {volta}.")
        toque = ctx.ultimo_contato() if quem else None
        if toque is not None and field.spoken_name(toque.nome):
            nome, volta = field.spoken_name(toque.nome), N.extenso(toque.volta, True)
            texto += L(f" O último toque foi com {nome}, na volta {volta}.",
                       f" The last contact was with {nome}, on lap {volta}.")
        return texto

    def _report(self, ctx: RaceContext) -> str:
        partes = self.parts(ctx)
        if not partes:
            return L("Sem dano no carro.", "No damage on the car.")
        dano = L("Dano: ", "Damage: ") + ", ".join(partes)
        if self.severe_reason(ctx) and not self.late_no_stop(ctx):
            return dano + L(f". Dano grave, {self.severe_reason(ctx)}: vamos precisar parar para reparar.",
                            f". Serious damage, {self.severe_reason(ctx)}: we'll need to stop for repairs.")
        reason = self.box_reason(ctx)
        imp = self.impact(ctx) or self.last_impact
        fim = self.late_no_stop(ctx) if reason else None
        if fim:
            return dano + f". {reason[0].upper() + reason[1:]}. " + fim
        if reason:
            medido = f" {self.impact_text(imp)}" if imp is not None and imp.cost_s is not None else ""
            return (dano + f". {reason[0].upper() + reason[1:]}" + L(": recomendo box para reparar.",
                                                                    ": I recommend box for repairs.") + medido)
        costing = imp is not None and ((imp.cost_s or 0) >= COST_TO_TALK
                                       or (imp.top_drop_kmh or 0) >= self._top_threshold(imp))
        if self.is_light(ctx) and not costing:
            return dano + L(". Dano leve, não deve atrapalhar: não compensa parar para reparar.",
                            ". Light damage, shouldn't hurt: not worth stopping for repairs.")
        if imp is None:
            analise = (L(" Economizando combustível, não dá para medir quanto ele custa.",
                         " While we're saving fuel, I can't measure what it costs.") if ctx.laps and ctx.laps[-1].eco else
                       L(" Ainda estou medindo se está custando tempo.", " Still measuring whether it's costing time."))
        else:
            analise = " " + self.impact_text(imp) + self.repair_advice(ctx, imp)
        return dano + "." + analise
