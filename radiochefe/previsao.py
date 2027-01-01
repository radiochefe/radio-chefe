from __future__ import annotations

from typing import Any

from radiochefe import campeonato as K

ULTIMAS = 6
RIVAIS = 5


class _Contas:
    def __init__(self, camp: dict, classe: str | None) -> None:
        self.regras = K.regras_da_classe(camp, K.limpar_regras(camp.get("regras")), classe)
        outras = [x["pontos"] for x in self.regras["tabelas"]]
        self.ultima = max(map(len, (self.regras["pontos"], self.regras["pontos_2"], *outras)))
        self.etapas, self.quais = K._corridas(camp, self.regras, classe)
        self.faltam = K.que_faltam(self.regras, self.quais)
        self.todas = [*(r[0] for r in self.quais), *(n for n, _ in self.faltam)]
        self.grupos, self.descarta = K.grupos_de_descarte(self.regras, self.todas)
        if self.regras["participacao"]:
            self.ultima = max(self.ultima, *(len(e) for e in self.etapas), 1)
        self.piloto = {n: [e.get(n) for e in self.etapas] for n in dict.fromkeys(n for e in self.etapas for n in e)}
        self.descarte = {n: K.do_descarte(camp, self.regras, n, xs) for n, xs in self.piloto.items()}
        self.vitorias = {n: sum(1 for x in xs if x and x["pos"] == 1 and not x["dsq"]) for n, xs in self.piloto.items()}

    def da_para(self, eu: str, rival: str) -> bool:
        a, b = self.final(eu, self.em(1, extra=True)), self.final(rival, self.em(0))
        outra = self.regras["desempate"][0] not in ("posicoes", "vitorias") and bool(self.faltam)
        return a > b or (a == b and (outra or self.vitorias[eu] + len(self.faltam) >= self.vitorias[rival]))

    def base(self, pos: int, corrida: int = 1, etapa: int = 0) -> float:
        return K.da_posicao(self.regras, K.pontos_da(self.regras, corrida, etapa), pos) if pos > 0 else 0.0

    def final(self, nome: str, futuras: list[float], faltou: float | None = None) -> float:
        notas, dsq = [], set()
        for i, x in enumerate(self.piloto[nome]):
            if x is None:
                notas.append(faltou * self.peso(self.quais[i][0]) if faltou is not None else 0.0)
            else:
                notas.append(x["pontos"])
                if x["dsq"]:
                    dsq.add(i)
        faltas, bonus = self.descarte[nome]
        return K.somar(notas + futuras, dsq, self.regras, self.grupos, self.descarta, faltas,
                       bonus and bonus + [0.0] * len(futuras))[0]

    def peso(self, rodada: int) -> float:
        return K._na_agenda(self.regras, rodada)["pontos"]

    def em(self, pos: int, extra: bool = False) -> list[float]:
        return [self.base(pos, k, n) * self.peso(n) + (K.bonus_da(self.regras, n, k) if extra else 0.0) for n, k in self.faltam]

    def ritmo(self, nome: str) -> tuple[float, int]:
        ult = [(x, r[1]) for x, r in zip(self.piloto[nome], self.quais, strict=True) if x][-ULTIMAS:]
        vale = [self.chegada(x, k) for x, k in ult]
        return sum(vale) / len(vale), round(sum(x["pos"] for x, _ in ult) / len(ult))

    def chegada(self, x: dict, corrida: int) -> float:
        if x["dsq"]:
            return 0.0
        vale = self.regras["abandono_pontua"] or not x["fora"]
        return self.base(x["pos"], corrida) if vale else K.da_posicao(self.regras, [], x["pos"], completou=False)

    def no_ritmo(self, nome: str) -> list[float]:
        media, pos = self.ritmo(nome)
        return [(self.base(pos, k, n) if K.tabela_da(self.regras, n) else media) * self.peso(n) for n, k in self.faltam]

    def precisa(self, nome: str, alvo: float) -> int | None:
        if self.final(nome, self.em(0)) > alvo:
            return 0
        return next((p for p in range(self.ultima, 0, -1) if self.final(nome, self.em(p)) > alvo), None)


def _rival(c: _Contas, eu: str, r: dict, meu: float) -> dict[str, Any]:
    nome = r["nome"]
    pts, pos = c.ritmo(nome)
    zero = c.em(0)
    vice = [a + b for a, b in zip(c.em(2), [K.bonus_da(c.regras, n, k) for n, k in c.faltam], strict=True)]
    alvos = sorted({max(1, pos - 2), pos, pos + 3})
    return {"nome": nome, "pos": r["pos"], "pontos": r["pontos"], "atras": round(r["pontos"] - meu, 2), "ritmo_pos": pos,
            "ritmo_pontos": round(pts, 1), "possivel": c.da_para(eu, nome),
            "depende": c.final(eu, c.em(1)) > c.final(nome, vice), "precisa": c.precisa(eu, c.final(nome, c.no_ritmo(nome))),
            "ele_precisa": c.precisa(nome, c.final(eu, c.no_ritmo(eu))),
            "se": [[p, c.precisa(eu, c.final(nome, c.em(p)))] for p in alvos] + [[0, c.precisa(eu, c.final(nome, zero))]]}


def _lugar(finais: dict[str, float], nome: str, forca: dict[str, tuple[int, int]] | None = None) -> int:
    return 1 + sum(1 for n, v in finais.items() if n != nome and (
        v > finais[nome] or (forca is not None and v == finais[nome] and forca[n] > forca[nome])))


def _forca(c: _Contas, nome: str, lugar: dict[str, int], pos: int) -> tuple[int, int]:
    vence = c.vitorias[nome] + (len(c.faltam) if pos == 1 else 0)
    return (vence if c.regras["desempate"][0] in ("posicoes", "vitorias") else 0), -lugar[nome]


def _escada(c: _Contas, nome: str, ritmo: dict[str, float], lugares: dict[str, int],
            forca: dict[str, tuple[int, int]]) -> list[list[int]]:
    out: list[list[int]] = []
    for p in range(1, c.ultima + 1):
        lugar = _lugar({**ritmo, nome: c.final(nome, c.em(p))}, nome,
                       {**forca, nome: _forca(c, nome, lugares, p)})
        if out and out[-1][1] == lugar:
            out[-1][0] = p
        else:
            out.append([p, lugar])
    return out


def _caminho(camp: dict, classe: str | None, quais: list[list[int]], nomes: list[str]) -> dict[str, list]:
    ditas = [{**e, "rodada": r[0]} for e, r in zip(camp["etapas"], quais, strict=True)]
    fins = [i for i, r in enumerate(quais) if i + 1 == len(quais) or quais[i + 1][0] != r[0]]
    out: dict[str, list] = {"etapas": [quais[i][0] for i in fins], **{n: [] for n in nomes}}
    for i in fins:
        lugar = {x["nome"]: x["pos"] for x in K.tabela({**camp, "etapas": ditas[:i + 1]}, classe)["linhas"]}
        for n in nomes:
            out[n].append(lugar.get(n))
    return out


def prever(camp: dict, classe: str | None = None, piloto: str | None = None) -> dict | None:
    linhas = K.tabela(camp, classe)["linhas"]
    if not linhas:
        return None
    eu = next((x for x in linhas if x["nome"] == piloto), None) or next((x for x in linhas if x["voce"]), linhas[0])
    c = _Contas(camp, classe)
    nome, i = eu["nome"], eu["pos"] - 1
    frente, atras = linhas[max(0, i - RIVAIS):i][::-1], linhas[i + 1:i + 3]
    corridas = [c.chegada(x, r[1]) for x, r in zip(c.piloto[nome], c.quais, strict=True) if x]
    out: dict[str, Any] = {
        "piloto": nome, "pos": eu["pos"], "pontos": eu["pontos"], "pilotos": len(linhas),
        "previstas": c.regras["etapas_previstas"],
        "faltam": len(c.faltam), "faltam_etapas": len({n for n, _ in c.faltam}),
        "em_jogo": round(sum(c.em(1, extra=True)), 2), "ritmo_pos": c.ritmo(nome)[1], "ritmo_pontos": round(c.ritmo(nome)[0], 1),
        "acabou": bool(c.regras["etapas_previstas"]) and not c.faltam,
        "caminho": _caminho(camp, classe, c.quais, [nome, *(r["nome"] for r in [*frente, *atras])])}
    if c.faltam:
        ritmo = {n: c.final(n, c.no_ritmo(n)) for n in c.piloto}
        lugares = {x["nome"]: x["pos"] for x in linhas}
        forca = {n: _forca(c, n, lugares, c.ritmo(n)[1]) for n in ritmo}
        out |= {"melhor": 1 + sum(1 for n in c.piloto if n != nome and not c.da_para(nome, n)),
                "projecao": _lugar(ritmo, nome, forca), "projecao_pontos": round(ritmo[nome]),
                "escada": _escada(c, nome, ritmo, lugares, forca),
                "frente": [_rival(c, nome, r, eu["pontos"]) for r in frente],
                "atras": [_rival(c, nome, r, eu["pontos"]) for r in atras]}
        return out
    out |= {"frente": [{"nome": r["nome"], "pos": r["pos"], "atras": round(r["pontos"] - eu["pontos"], 2)} for r in frente],
            "atras": [{"nome": r["nome"], "pos": r["pos"], "atras": round(r["pontos"] - eu["pontos"], 2)} for r in atras]}
    ate = [{**e, "rodada": r[0]} for e, r in zip(camp["etapas"], c.quais, strict=True) if r[0] != c.quais[-1][0]]
    if out["acabou"] and ate and (a := prever({**camp, "etapas": ate}, classe, nome)) and a["piloto"] == nome \
            and a.get("melhor", a["pos"]) < a["pos"]:
        out["antes"] = {"pos": a["pos"], "melhor": a["melhor"]}
    fora = sorted({r[0] for r in c.quais} - {r[0] for r, x in zip(c.quais, c.piloto[nome], strict=True) if x})
    if fora and corridas:
        media = sum(corridas) / len(corridas)
        finais = {x["nome"]: x["pontos"] for x in linhas}
        finais[nome] = c.final(nome, [], faltou=media)
        out["faltou"] = {"etapas": fora, "media": round(media, 1), "pontos": round(finais[nome]), "pos": _lugar(finais, nome)}
    return out
