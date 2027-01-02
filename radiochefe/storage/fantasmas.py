from __future__ import annotations

from dataclasses import dataclass, field

from radiochefe.idioma import L
from radiochefe.storage.rastros import PASSO_M

COMECO_S = 0.6
BURACO_S = 1.5
FALTA_S = 5.0
LONGE_M = 40.0
ALISA_S = 1.0
JANELA = 14
OUTRA_DIVISAO_S = 1.0


@dataclass(slots=True)
class Fantasma:
    nome: str
    carro: str
    classe: str
    melhor: float
    setores: list[float] | None
    volta: list[tuple[float, float, float, float]] = field(default_factory=list)
    aberta: list[tuple[float, float, float, float]] = field(default_factory=list)


class Fantasmas:
    def __init__(self) -> None:
        self.todos: dict[tuple[str, str], Fantasma] = {}
        self._relogio: float | None = None
        self._inteira = False

    def observe(self, f) -> None:
        agora = {}
        for c in f.cars:
            if c.is_player or not c.name or not c.best_lap:
                continue
            g = self.todos.get((c.name, c.car_name))
            if g is None or c.best_lap < g.melhor - 0.0005:
                s = [float(x) for x in (c.best_sectors or ())[:3] if x]
                g = self.todos[(c.name, c.car_name)] = Fantasma(c.name, c.car_name, c.race_class, float(c.best_lap),
                                                                s if len(s) == 3 else None)
            if abs(c.best_lap - g.melhor) < 0.002:
                agora[(c.name, c.car_name)] = (g, c)
        t, antes = f.car.lap_time, self._relogio
        if t is None:
            self._fechar()
            self._relogio, self._inteira = None, False
            return
        if antes is not None and antes - 0.001 <= t <= antes + 0.001:
            return
        if antes is None or t < antes:
            self._fechar()
            self._inteira = t <= COMECO_S
        elif t - antes > BURACO_S:
            self._inteira = False
            for g in self.todos.values():
                g.aberta = []
        self._relogio = t
        if not self._inteira:
            return
        for g, c in agora.values():
            if g.volta or c.world_pos is None:
                continue
            if t <= g.melhor:
                g.aberta.append((t, c.world_pos[0], c.world_pos[2], c.speed or 0.0))
            elif g.aberta:
                g.volta, g.aberta = g.aberta, []

    def _fechar(self) -> None:
        for g in self.todos.values():
            if g.aberta and not g.volta and g.aberta[-1][0] >= g.melhor - FALTA_S:
                g.volta = g.aberta
            g.aberta = []

    def tabela(self, eu: dict) -> list[dict]:
        if not self.todos:
            return []
        linhas = [eu] + [{"nome": nome, "carro": g.carro, "classe": g.classe, "voce": False, "melhor": round(g.melhor, 3),
                          "setores": (s := _mesma_divisao(g.setores, eu.get("setores_melhor"))), "setores_melhor": s}
                         for g, nome in self._nomes(eu["nome"])]
        return em_ordem(linhas)

    def _nomes(self, meu: str) -> list[tuple[Fantasma, str]]:
        todos = list(self.todos.values())
        vezes: dict[str, int] = {}
        for g in todos:
            vezes[g.nome] = vezes.get(g.nome, 0) + 1
        return [(g, f"{g.nome} ({g.carro})" if vezes[g.nome] > 1 else
                 g.nome + L(" (fantasma)", " (ghost)") if g.nome == meu else g.nome) for g in todos]

    def rastros(self, meu: str, pista: float | None, tracado: dict | None,
                minha: tuple[int, float, dict] | None) -> dict | None:
        linha = _linha(tracado, pista)
        if not linha or not pista:
            return None
        pilotos = []
        if minha is not None and (t := _pelo_relogio(minha[2], minha[1], pista)):
            pilotos.append({"nome": meu, "voce": True, "tempo": round(minha[1], 3), "n": minha[0], "t": t})
        for g, nome in self._nomes(meu):
            if (r := _projetar(g, linha, pista)) is not None:
                pilotos.append({"nome": nome, "voce": False, "tempo": round(g.melhor, 3), "n": 1, "t": r[0], "v": r[1]})
        return {"passo": PASSO_M, "pilotos": pilotos} if len(pilotos) > 1 else None


def _mesma_divisao(dele: list[float] | None, meus: list | None) -> list[float] | None:
    if not dele:
        return None
    if meus and len(meus) == 3 and all(meus):
        dif = [a - b for a, b in zip(dele, meus, strict=True)]
        if max(dif) > OUTRA_DIVISAO_S and min(dif) < -OUTRA_DIVISAO_S / 2:
            return None
    return [round(x, 3) for x in dele]


def em_ordem(linhas: list[dict]) -> list[dict]:
    linhas = sorted(linhas, key=lambda x: (not x.get("melhor"), x.get("melhor") or 0.0))
    return [{**x, "pos": i} for i, x in enumerate(linhas, 1)]


def juntar_tabelas(a: list[dict], b: list[dict]) -> list[dict]:
    out: dict[tuple, dict] = {}
    for x in [*a, *b]:
        k = ("voce",) if x.get("voce") else (x.get("nome"), x.get("carro"))
        y = out.get(k)
        if y is None:
            out[k] = x
            continue
        bom, outro = (x, y) if x.get("melhor") and (not y.get("melhor") or x["melhor"] < y["melhor"]) else (y, x)
        s1, s2 = bom.get("setores") or [None] * 3, outro.get("setores") or [None] * 3
        s = [min((v for v in par if v), default=None) for par in zip(s1, s2, strict=True)]
        out[k] = {**bom, "setores": s if any(s) else None}
    return em_ordem(list(out.values()))


def juntar_rastros(a: dict | None, b: dict | None, n: int) -> dict | None:
    if not a and not b:
        return None
    out: dict[tuple, dict] = {}
    for d, soma in ((a, 0), (b, n)):
        for p in (d or {}).get("pilotos", []):
            q = {**p, "n": p["n"] + soma} if p.get("voce") else p
            k = ("voce",) if p.get("voce") else (p["nome"],)
            if k not in out or q["tempo"] < out[k]["tempo"]:
                out[k] = q
    return {"passo": PASSO_M, "pilotos": list(out.values())}


def _linha(tr: dict | None, pista: float | None) -> list[tuple[float, float, float]]:
    if not tr or not pista:
        return []
    passo = 20.0
    pts = [(d * passo, x, z) for d, x, z in zip(tr["d"], tr["x"], tr["z"], strict=False) if x is not None and z is not None]
    if len(pts) < 0.9 * pista / passo:
        return []
    return [*pts, (pista, pts[0][1], pts[0][2])] if pts[0][0] < passo else pts


def _projetar(g: Fantasma, linha: list[tuple[float, float, float]], pista: float) -> tuple[list[int], list[int]] | None:
    if len(g.volta) < 50:
        return None
    pts, k, antes = [(0.0, 0.0, g.volta[0][3])], 0, 0.0
    for t, x, z, v in g.volta:
        melhor = None
        for j in range(max(k - 1, 0), min(k + JANELA, len(linha) - 1)):
            (m1, x1, z1), (m2, x2, z2) = linha[j], linha[j + 1]
            dx, dz = x2 - x1, z2 - z1
            c = dx * dx + dz * dz
            u = max(0.0, min(1.0, ((x - x1) * dx + (z - z1) * dz) / c)) if c else 0.0
            d2 = (x - x1 - u * dx) ** 2 + (z - z1 - u * dz) ** 2
            if melhor is None or d2 < melhor[0]:
                melhor = (d2, j, m1 + u * (m2 - m1))
        if melhor is None or melhor[0] > LONGE_M ** 2:
            return None
        k = melhor[1]
        if melhor[2] > antes and melhor[2] < pista:
            antes = melhor[2]
            pts.append((t, antes, v))
    if pista - antes > FALTA_S * 90:
        return None
    pts.append((g.melhor, pista, pts[-1][2]))
    pts = _alisar(pts)
    ts, vs, i = [], [], 0
    for n in range(1, int(pista // PASSO_M) + 1):
        m = n * PASSO_M
        while pts[i + 1][1] < m:
            i += 1
        (t1, m1, v1), (t2, m2, v2) = pts[i], pts[i + 1]
        u = (m - m1) / (m2 - m1) if m2 > m1 else 0.0
        ts.append(round(1000 * (t1 + u * (t2 - t1))))
        vs.append(round(3.6 * (v1 + u * (v2 - v1))))
    return ts, vs


def _alisar(pts: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    conta = [0.0]
    for (_, m1, v1), (_, m2, v2) in zip(pts, pts[1:], strict=False):
        conta.append(conta[-1] + 2 * (m2 - m1) / max(v1 + v2, 2.0))
    soma = [0.0]
    for (t, _, _), c in zip(pts, conta, strict=True):
        soma.append(soma[-1] + t - c)
    out, a, b, n = [], 0, 0, len(pts)
    for i, (t, m, v) in enumerate(pts):
        while pts[a][0] < t - ALISA_S:
            a += 1
        while b + 1 < n and pts[b + 1][0] <= t + ALISA_S:
            b += 1
        k = min(i - a, b - i)
        novo = conta[i] + (soma[i + k + 1] - soma[i - k]) / (2 * k + 1)
        out.append((max(novo, out[-1][0]) if out else novo, m, v))
    return out


def _pelo_relogio(tr: dict, tempo: float, pista: float) -> list[int] | None:
    pts = [(0.0, 0.0, 0.0)]
    for m, t, v in zip(tr.get("fd") or [], tr.get("ft") or [], tr.get("fv") or [], strict=False):
        if t is not None and m > pts[-1][1] and pts[-1][0] < t < tempo and m < pista:
            pts.append((t, m, v / 3.6))
    if len(pts) < 100:
        return None
    pts = _alisar([(0.0, 0.0, pts[1][2]), *pts[1:], (tempo, pista, pts[-1][2])])
    out, i = [], 0
    for n in range(1, int(pista // PASSO_M) + 1):
        m = n * PASSO_M
        while pts[i + 1][1] < m:
            i += 1
        (t1, m1, _), (t2, m2, _) = pts[i], pts[i + 1]
        out.append(round(1000 * (t1 + (m - m1) / (m2 - m1) * (t2 - t1))))
    return out
