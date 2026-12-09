from __future__ import annotations

from dataclasses import dataclass

from radiochefe.idioma import L

CAMBAGEM_FRENTE = (5.0, 8.0)
CAMBAGEM_TRAS = (3.0, 5.0)
FOLGA_CAMBAGEM = 2.0
PRESSAO_LIMITE = 2.0
LADO_QUENTE = 5.0
VOLTAS_MIN = 2

RODAS_PT = ("dianteiro esquerdo", "dianteiro direito", "traseiro esquerdo", "traseiro direito")
RODAS_EN = ("front left", "front right", "rear left", "rear right")


@dataclass
class Conselho:
    tipo: str
    sentido: str
    rodas: tuple[int, ...]
    excesso: float


def media_das_voltas(voltas: list[list[tuple[float, float, float]]]) -> list[tuple[float, float, float]]:
    n = len(voltas)
    return [tuple(sum(v[r][k] for v in voltas) / n for k in range(3)) for r in range(4)]   # type: ignore[misc]


def analisar(voltas: list[list[tuple[float, float, float]]]) -> list[Conselho]:
    if len(voltas) < VOLTAS_MIN:
        return []
    m = media_das_voltas(voltas)
    achados: list[tuple[str, str, int, float]] = []
    for r, (dentro, meio, fora) in enumerate(m):
        lo, hi = CAMBAGEM_FRENTE if r < 2 else CAMBAGEM_TRAS
        d = dentro - fora
        if d > hi + FOLGA_CAMBAGEM:
            achados.append(("cambagem", "menos", r, d - hi - FOLGA_CAMBAGEM))
        elif d < lo - FOLGA_CAMBAGEM:
            achados.append(("cambagem", "mais", r, lo - FOLGA_CAMBAGEM - d))
        p = meio - (dentro + fora) / 2
        if p > PRESSAO_LIMITE:
            achados.append(("pressao", "tirar", r, (p - PRESSAO_LIMITE) / 2))
        elif p < -PRESSAO_LIMITE:
            achados.append(("pressao", "por", r, (-PRESSAO_LIMITE - p) / 2))
    out: list[Conselho] = []
    for tipo, sentido, r, exc in achados:
        par = next((c for c in out if c.tipo == tipo and c.sentido == sentido and len(c.rodas) == 1
                    and c.rodas[0] // 2 == r // 2), None)
        if par:
            par.rodas, par.excesso = (*par.rodas, r), max(par.excesso, exc)
        else:
            out.append(Conselho(tipo, sentido, (r,), exc))
    return sorted(out, key=lambda c: -c.excesso)


def lado_mais_quente(voltas: list[list[tuple[float, float, float]]]) -> str | None:
    if len(voltas) < VOLTAS_MIN:
        return None
    m = [sum(t) / 3 for t in media_das_voltas(voltas)]
    dif = (m[1] + m[3]) / 2 - (m[0] + m[2]) / 2
    if dif >= LADO_QUENTE:
        return "direita"
    if dif <= -LADO_QUENTE:
        return "esquerda"
    return None


def _onde(rodas: tuple[int, ...]) -> str:
    if len(rodas) == 2:
        return L("Nos dianteiros", "On the fronts") if rodas[0] < 2 else L("Nos traseiros", "On the rears")
    return L(f"No {RODAS_PT[rodas[0]]}", f"On the {RODAS_EN[rodas[0]]}")


def texto(c: Conselho) -> str:
    onde = _onde(c.rodas)
    if c.tipo == "cambagem" and c.sentido == "menos":
        return L(f"{onde}, o pneu trabalha demais pelo lado de dentro: tira um pouco de cambagem negativa.",
                 f"{onde}, the tyre is working too much on the inside: take off a little negative camber.")
    if c.tipo == "cambagem":
        return L(f"{onde}, o pneu trabalha pouco pelo lado de dentro: põe um pouco mais de cambagem negativa.",
                 f"{onde}, the tyre is barely using the inside: add a little more negative camber.")
    if c.sentido == "tirar":
        return L(f"{onde}, o meio do pneu esquenta mais que as bordas: tira um pouco de pressão.",
                 f"{onde}, the middle of the tyre runs hotter than the edges: take out a little pressure.")
    return L(f"{onde}, as bordas esquentam mais que o meio: põe um pouco de pressão.",
             f"{onde}, the edges run hotter than the middle: add a little pressure.")


def explicacao_lado(lado: str | None, conselhos: list[Conselho]) -> str:
    if lado is None or not conselhos:
        return ""
    outro = "esquerda" if lado == "direita" else "direita"
    return L(f" Normal os pneus da {lado} trabalharem mais aqui, a pista vira mais para a {outro}. "
             "Por isso o acerto fica diferente de um lado e do outro.",
             f" It's normal for the {'right' if lado == 'direita' else 'left'}-side tyres to work harder here, the "
             f"track turns mostly {'left' if lado == 'direita' else 'right'}. That's why each side gets its own setting.")
