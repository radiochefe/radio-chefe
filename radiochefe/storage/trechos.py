from __future__ import annotations

from dataclasses import dataclass

from radiochefe.telemetry.model import PitMode, SessionKind

MIN_M = 300.0
JUNTO_S = 3.0


@dataclass
class Trecho:
    k: int
    t: float
    depois: int
    volta: int | None = None
    da_garagem: bool = False
    por: str = ""
    fim: str = ""
    saida: bool = False
    metros: float = 0.0
    na_pista: bool = False


class Trechos:
    def __init__(self) -> None:
        self.todos: list[Trecho] = []
        self._k = 0
        self._antes: tuple[float, float | None, PitMode, int] | None = None

    @staticmethod
    def vale(kind: SessionKind) -> bool:
        return kind is not SessionKind.RACE

    def _novo(self, t: float, feitas: int, por: str) -> Trecho:
        self._k += 1
        if self.todos and por in ("box", "garagem"):
            self.todos[-1].fim = por
        self.todos.append(Trecho(self._k, t, feitas, da_garagem=por == "garagem", por=por))
        return self.todos[-1]

    def observe(self, f, p, feitas: int) -> int:
        antes, self._antes = self._antes, (f.t, p.lap_distance, p.pit_mode, feitas)
        if antes is not None and feitas < antes[3]:
            self.todos.clear()
        if antes is None or not self.todos:
            return self._novo(f.t, feitas, "garagem" if p.pit_mode is PitMode.GARAGE else "").k
        t, metro, box, fechadas = antes
        atual = self.todos[-1]
        if f.in_car and 0 < f.t - t < 1.0 and p.pit_mode is not PitMode.GARAGE:
            atual.metros += f.car.speed * (f.t - t)
        if feitas > fechadas:
            if atual.por == "linha" and f.t - atual.t <= JUNTO_S and len(self.todos) > 1:
                fechou, atual.por, atual.depois = self.todos[-2], "volta", feitas
                fechou.saida = False
            else:
                fechou = atual
                atual = self._novo(f.t, feitas, "volta")
            fechou.volta = feitas
        elif p.pit_mode is PitMode.GARAGE and (box is not PitMode.GARAGE or not atual.da_garagem):
            atual = self._novo(f.t, feitas, "garagem")
        elif (p.pit_mode is PitMode.NONE and box not in (PitMode.NONE, PitMode.GARAGE) and atual.metros >= MIN_M
              and (atual.na_pista or atual.por != "garagem")):
            atual = self._novo(f.t, feitas, "box")
        elif (p.pit_mode is PitMode.NONE and box is PitMode.NONE and metro is not None and p.lap_distance is not None
              and self._passou_da_linha(metro, p.lap_distance, f.session.track_length)
              and not (atual.por == "volta" and f.t - atual.t <= JUNTO_S)):
            if atual.metros >= MIN_M:
                atual.saida = atual.por in ("garagem", "box")
                atual = self._novo(f.t, feitas, "linha")
        atual.na_pista = atual.na_pista or p.pit_mode is PitMode.NONE
        return atual.k

    @staticmethod
    def _passou_da_linha(antes: float, agora: float, pista: float | None) -> bool:
        return bool(pista) and antes > 0.8 * pista and agora < 0.2 * pista

    def da_volta(self, n: int) -> Trecho | None:
        return next((x for x in reversed(self.todos) if x.volta == n), None)

    def sem_volta(self) -> list[Trecho]:
        return [x for x in self.todos if x.volta is None]
