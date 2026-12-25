from __future__ import annotations

import re

VOCE = "::voce::"
MAX_POSICOES = 60
MODELOS: dict[str, dict] = {
    "f1": {"pontos": [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]},
    "sprint": {"pontos": [8, 7, 6, 5, 4, 3, 2, 1]},
    "quinze": {"pontos": [25, 20, 16, 13, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1]},
    "vinte": {"pontos": list(range(20, 0, -1))},
}
REGRAS = {"pontos": MODELOS["f1"]["pontos"], "pole": 0.0, "melhor_volta": 0.0, "descartes": 0, "abandono_pontua": False,
          "etapas_previstas": 0}


def _num(x, maximo: float = 1000.0) -> float:
    try:
        v = round(float(str(x).replace(",", ".")), 2)
    except (TypeError, ValueError):
        return 0.0
    return min(max(v, -maximo), maximo) if v == v else 0.0


def limpar_regras(r: dict | None) -> dict:
    r = r or {}
    pontos = [max(0.0, _num(x)) for x in (r.get("pontos") or [])][:MAX_POSICOES]
    while pontos and pontos[-1] == 0:
        pontos.pop()
    return {"pontos": pontos, "pole": max(0.0, _num(r.get("pole"))), "melhor_volta": max(0.0, _num(r.get("melhor_volta"))),
            "descartes": int(max(0, _num(r.get("descartes"), 50))), "abandono_pontua": bool(r.get("abandono_pontua")),
            "etapas_previstas": int(max(0, _num(r.get("etapas_previstas"), 100)))}


def ler_pontos(texto: str) -> list[float]:
    texto = (texto or "").replace("\u2013", "-").replace("\u2014", "-")
    n = r"(\d{1,3}(?:[.,]\d)?)"
    por: dict[int, float] = {}
    for m in re.finditer(r"(?:\bP\s?(\d{1,2})|\b(\d{1,2})\s?(?:º|°|ª|o\b|st\b|nd\b|rd\b|th\b))"
                         r"(?:\s*(?:lugar|colocado|posi[cç][aã]o|place|position))?[\s:=\-.|>]*"
                         + n + r"\b(?!\s?(?:º|°|ª|st\b|nd\b|rd\b|th\b))", texto, re.I):
        pos = int(m.group(1) or m.group(2))
        por.setdefault(pos, _num(m.group(3)))
    if len(por) >= 2 and 1 in por:
        lista = []
        while len(lista) + 1 in por:
            lista.append(por[len(lista) + 1])
        return lista if _desce(lista) and len(lista) == len(por) else []
    for m in re.finditer(r"\d{1,3}(?:\s*[-,;/ ]\s*\d{1,3}){2,}", texto):
        lista = [float(x) for x in re.findall(r"\d{1,3}", m.group(0))]
        if _desce(lista) and lista[0] > lista[-1]:
            return lista
    linhas = [re.fullmatch(r"\s*(\d{1,2})[\s:=\-.|>]+" + n + r"\D*", x) for x in texto.splitlines() if x.strip()]
    pares = [(int(m.group(1)), _num(m.group(2))) for m in linhas if m]
    if len(pares) >= 2 and [p for p, _ in pares] == list(range(1, len(pares) + 1)) and _desce([v for _, v in pares]):
        return [v for _, v in pares]
    return []


def _desce(lista: list[float]) -> bool:
    return len(lista) >= 2 and all(a >= b for a, b in zip(lista, lista[1:], strict=False))


def resultado_da_corrida(classificacao: list[dict]) -> list[dict]:
    out: list[dict] = []
    for r in classificacao or []:
        nome = VOCE if r.get("voce") else str(r.get("nome") or "").strip()
        if not nome:
            continue
        vistos = sum(1 for x in out if x["nome"] == nome or x["nome"].startswith(nome + " ("))
        out.append({"nome": f"{nome} ({vistos + 1})" if vistos else nome, "classe": r.get("classe") or "", "pos": len(out) + 1,
                    "largada": r.get("largada"), "melhor": r.get("melhor"), "fora": bool(r.get("fora")),
                    "dsq": bool(r.get("desclassificado"))})
    return out


def _da_classe(etapa: dict, classe: str | None, iguais: dict[str, str]) -> list[dict]:
    linhas = [r for r in etapa.get("resultado") or [] if classe is None or r["classe"] == classe]
    linhas = sorted(linhas, key=lambda r: (r.get("dsq", False), r["pos"]))
    return [{**r, "nome": iguais.get(r["nome"], r["nome"]), "original": r["nome"], "pos": i} for i, r in enumerate(linhas, 1)]


def pontos_da_etapa(etapa: dict, regras: dict, classe: str | None, iguais: dict[str, str]) -> dict[str, dict]:
    linhas = _da_classe(etapa, classe, iguais)
    peso = _num(etapa.get("peso", 1) or 1, 10)
    grid = [r for r in linhas if r.get("largada")]
    pole = min(grid, key=lambda r: r["largada"])["nome"] if grid else None
    tempos = [r for r in linhas if r.get("melhor") and not r.get("dsq")]
    volta = min(tempos, key=lambda r: r["melhor"])["nome"] if tempos else None
    out: dict[str, dict] = {}
    for r in linhas:
        if r["nome"] in out:
            continue
        vale = not r.get("dsq") and (regras["abandono_pontua"] or not r.get("fora"))
        p = regras["pontos"][r["pos"] - 1] if vale and r["pos"] <= len(regras["pontos"]) else 0.0
        p += (regras["pole"] if r["nome"] == pole else 0) + (regras["melhor_volta"] if r["nome"] == volta and vale else 0)
        ajuste = _num((etapa.get("ajustes") or {}).get(r["original"], 0))
        out[r["nome"]] = {"pos": r["pos"], "pontos": round(p * peso + ajuste, 2), "largada": r.get("largada"),
                          "pole": r["nome"] == pole, "volta": r["nome"] == volta, "fora": bool(r.get("fora")),
                          "dsq": bool(r.get("dsq")), "ajuste": ajuste}
    return out


def tabela(camp: dict, classe: str | None = None) -> dict:
    regras = limpar_regras(camp.get("regras"))
    iguais = {k: v for k, v in (camp.get("iguais") or {}).items() if k != v}
    etapas = [pontos_da_etapa(e, regras, classe, iguais) for e in camp.get("etapas") or []]
    nomes = dict.fromkeys(n for e in etapas for n in e)
    descarta = min(regras["descartes"], max(0, len(etapas) - 1))
    linhas = []
    for nome in nomes:
        notas = [e[nome]["pontos"] if nome in e else 0.0 for e in etapas]
        pode = [i for i, e in enumerate(etapas) if not (nome in e and e[nome]["dsq"])]
        fora = sorted(pode, key=lambda i: (notas[i], i))[:descarta]
        posicoes = sorted(e[nome]["pos"] for e in etapas if nome in e and not e[nome]["dsq"] and not e[nome]["fora"])
        linhas.append({"nome": nome, "voce": nome == VOCE,
                       "pontos": round(sum(n for i, n in enumerate(notas) if i not in fora), 2),
                       "bruto": round(sum(notas), 2), "etapas": [e.get(nome) for e in etapas], "descartadas": sorted(fora),
                       "vitorias": posicoes.count(1), "podios": sum(1 for p in posicoes if p <= 3), "_pos": posicoes})
    linhas.sort(key=lambda x: (-x["pontos"], [-x["_pos"].count(p) for p in range(1, 31)], x["nome"]))
    for i, x in enumerate(linhas, 1):
        x["pos"] = i
        x["atras"] = round(linhas[0]["pontos"] - x["pontos"], 2)
        del x["_pos"]
    faltam = max(0, regras["etapas_previstas"] - len(etapas))
    maximo = (regras["pontos"][0] if regras["pontos"] else 0) + regras["pole"] + regras["melhor_volta"]
    return {"linhas": linhas, "faltam": faltam, "em_jogo": round(faltam * maximo, 2)}


def classes(camp: dict) -> list[str]:
    minha = [r["classe"] for e in camp.get("etapas") or [] for r in e.get("resultado") or [] if r["nome"] == VOCE]
    todas = [r["classe"] for e in camp.get("etapas") or [] for r in e.get("resultado") or []]
    return [c for c in dict.fromkeys([*minha, *todas]) if c]


def evolucao(linhas: list[dict]) -> dict[str, list[float]]:
    out = {}
    for x in linhas:
        soma, lista = 0.0, []
        for e in x["etapas"]:
            soma += e["pontos"] if e else 0.0
            lista.append(round(soma, 2))
        out[x["nome"]] = lista
    return out
