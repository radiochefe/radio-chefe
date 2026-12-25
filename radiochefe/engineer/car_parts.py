from __future__ import annotations

from radiochefe import idioma
from radiochefe.idioma import L


class _PorIdioma:

    def __init__(self, pt: tuple[str, ...], en: tuple[str, ...]) -> None:
        self.pt, self.en = pt, en

    def __getitem__(self, i):
        return (self.en if idioma.ingles() else self.pt)[i]

    def __len__(self) -> int:
        return len(self.pt)


_EN = ("front left", "front right", "rear left", "rear right")
CORNERS = _PorIdioma(("dianteira esquerda", "dianteira direita", "traseira esquerda", "traseira direita"), _EN)
CORNERS_M = _PorIdioma(("dianteiro esquerdo", "dianteiro direito", "traseiro esquerdo", "traseiro direito"), _EN)


PNEU_DEPOIS_DA_GASOLINA = ("StockCarV8",)


def pneu_depois_da_gasolina(classe: str | None) -> bool:
    return (classe or "").startswith(PNEU_DEPOIS_DA_GASOLINA)


def car_type(car_class: str, car_name: str, types: dict[str, list[str]]) -> str:
    text = f"{car_class} {car_name}".lower()
    for kind in ("formula", "prototipo", "caminhao", "gt"):
        if any(p.lower() in text for p in types.get(kind, [])):
            return kind
    return "carro"


def aero_part(kind: str, direction: str | None) -> str:
    if idioma.ingles():
        return "on the " + aero_noun(kind, direction)
    if kind == "formula":
        return {"frente": "na asa dianteira", "traseira": "na asa traseira",
                "lateral": "na lateral do carro"}.get(direction, "na aerodinâmica")
    if kind == "caminhao":
        return {"frente": "na frente do caminhão", "traseira": "na traseira",
                "lateral": "na lateral"}.get(direction, "na carroceria")
    return {"frente": "na frente do carro", "traseira": "na traseira do carro",
            "lateral": "na lateral do carro"}.get(direction, "na carroceria")


def aero_noun(kind: str, direction: str | None) -> str:
    if idioma.ingles():
        if kind == "formula":
            return {"frente": "front wing", "traseira": "rear wing", "lateral": "side of the car"}.get(direction, "aero")
        if kind == "caminhao":
            return {"frente": "front of the truck", "traseira": "rear", "lateral": "side"}.get(direction, "bodywork")
        return {"frente": "front of the car", "traseira": "rear of the car",
                "lateral": "side of the car"}.get(direction, "bodywork")
    if kind == "formula":
        return {"frente": "asa dianteira", "traseira": "asa traseira",
                "lateral": "lateral do carro"}.get(direction, "aerodinâmica")
    if kind == "caminhao":
        return {"frente": "frente do caminhão", "traseira": "traseira",
                "lateral": "lateral"}.get(direction, "carroceria")
    return {"frente": "frente do carro", "traseira": "traseira do carro",
            "lateral": "lateral do carro"}.get(direction, "carroceria")


AERO_LEVELS = ((0.30, "destruída"), (0.18, "muito danificada"), (0.10, "danificada"), (0.0, "levemente danificada"))
FRENTE_DESTRUIDA = 0.40


def aero_destruida(kind: str, direction: str | None, zones: list[str] | None = None) -> float:
    so_frente = direction == "frente" and not [z for z in zones or [] if z != "frente"]
    return FRENTE_DESTRUIDA if so_frente and kind != "formula" else AERO_LEVELS[0][0]


AERO_EN = {"destruída": "destroyed", "muito danificada": "badly damaged", "danificada": "damaged",
           "levemente danificada": "lightly damaged"}


def aero_state(kind: str, direction: str | None, value: float, zones: list[str] | None = None) -> str:
    nivel = next(txt for lim, txt in AERO_LEVELS if value >= lim)
    if nivel == "destruída" and value < aero_destruida(kind, direction, zones):
        nivel = "muito danificada"
    lados = [z for z in (zones or []) if z in ("frente", "traseira", "lateral")]
    if idioma.ingles():
        en = AERO_EN[nivel]
        nomes = [aero_noun(kind, z) for z in lados] if len(lados) >= 2 else [aero_noun(kind, direction)]
        texto = (", ".join(nomes[:-1]) + " and " + nomes[-1] if len(nomes) > 1 else nomes[0]) + " " + en
        lado_tras = "traseira" in lados if len(lados) >= 2 else direction == "traseira"
        if nivel == "destruída" and lado_tras and kind not in ("caminhao", "formula") and "wing" not in texto:
            texto += ", the wing has probably gone"
        return texto
    if len(lados) >= 2:
        nomes = [aero_noun(kind, z) for z in lados]
        plural = nivel.replace("danificada", "danificadas").replace("destruída", "destruídas")
        texto = f"{', '.join(nomes[:-1])} e {nomes[-1]} {plural}"
        if plural == "destruídas" and "traseira" in lados and kind not in ("caminhao", "formula"):
            texto += ", a asa deve ter ido embora"
        return texto
    texto = f"{aero_noun(kind, direction)} {nivel}"
    if nivel == "destruída" and direction == "traseira" and kind != "caminhao" and "asa" not in texto:
        texto += ", a asa deve ter ido embora"
    return texto


def suspension_part(i: int) -> str:
    return L(f"suspensão {CORNERS[i]}", f"{CORNERS[i]} suspension")


def brake_part(i: int) -> str:
    return L(f"freio {CORNERS_M[i]}", f"{CORNERS_M[i]} brake")
