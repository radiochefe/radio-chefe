from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from radiochefe.pista_pelo_nome import e_pista, mesma_pista
from radiochefe.telemetry.model import class_family

VOCE = "::voce::"
MAX_POSICOES = 60
MAX_TEXTO = 60_000
MAX_TABELAS = 12
PONTOS_F1 = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
CORES = ("vermelho", "azul", "verde", "laranja", "roxo", "grafite")
REGRAS = {"pontos": PONTOS_F1, "pole": 0.0, "melhor_volta": 0.0, "treino": 0.0, "descartes": 0, "abandono_pontua": False,
          "percentual": 0,
          "etapas_previstas": 0, "corridas_por_etapa": 1,
          "descarte_corrida": False,
          "dsq_descarta": False,
          "pole_primeira": True,
          "presenca": 0,
          "equipe_carros": 0,
          "falta_descarta": True,
          "descarte_bonus": True,
          "equipes": True,
          "pontos_2": [],
          "sprint": 0,
          "tabelas": [],
          "contam": 0,
          "quali_mais": [],
          "volta_top": 0,
          "participacao": 0.0,
          "participacao_quem": "todos",
          "convidado_passa": False,
          "desempate": ["posicoes"],
          "descartes_classe": {},
          "texto": "",
          "calendario": []}
DESEMPATES = ("posicoes", "vitorias", "podios", "ultima", "poles", "voltas", "etapas")
QUEM_PARTICIPA = ("todos", "completou", "resto")


def _num(x, maximo: float = 1000.0) -> float:
    try:
        v = round(float(str(x).replace(",", ".")), 2)
    except (TypeError, ValueError):
        return 0.0
    return min(max(v, -maximo), maximo) if v == v else 0.0


def limpar_regras(r: dict | None) -> dict:
    r = r or {}
    pontos, outra = (_limpar_pontos(r.get(k)) for k in ("pontos", "pontos_2"))
    ordem = r["desempate"] if isinstance(r.get("desempate"), list) else []
    return {"pontos": pontos, "pontos_2": [] if outra == pontos else outra, "pole": max(0.0, _num(r.get("pole"))),
            "melhor_volta": max(0.0, _num(r.get("melhor_volta"))),
            "treino": max(0.0, _num(r.get("treino"))),
            "descartes": int(max(0, _num(r.get("descartes"), 50))), "abandono_pontua": bool(r.get("abandono_pontua")),
            "percentual": int(max(0, _num(r.get("percentual"), 100))),
            "etapas_previstas": int(max(0, _num(r.get("etapas_previstas"), 100))),
            "corridas_por_etapa": int(max(1, _num(r.get("corridas_por_etapa", 1), 5))),
            "descarte_corrida": bool(r.get("descarte_corrida")), "dsq_descarta": bool(r.get("dsq_descarta")),
            **{k: bool(r.get(k, True)) for k in ("falta_descarta", "descarte_bonus", "equipes")},
            "pole_primeira": bool(r.get("pole_primeira", True)), "presenca": int(max(0, _num(r.get("presenca"), 100))),
            "equipe_carros": int(max(0, _num(r.get("equipe_carros"), 20))),
            "contam": int(max(0, _num(r.get("contam"), 100))), "quali_mais": _limpar_pontos(r.get("quali_mais"))[:20],
            "volta_top": int(max(0, _num(r.get("volta_top"), MAX_POSICOES))),
            "participacao": max(0.0, _num(r.get("participacao"))), "convidado_passa": bool(r.get("convidado_passa")),
            "participacao_quem": q if (q := r.get("participacao_quem")) in QUEM_PARTICIPA else "todos",
            "desempate": [k for k in dict.fromkeys(map(str, ordem)) if k in DESEMPATES] or ["posicoes"],
            "sprint": (2 if r.get("sprint") == 2 else 1) if r.get("sprint") in (1, 2) and outra and outra != pontos else 0,
            "tabelas": [{"nome": " ".join(str(x.get("nome") or "").split())[:40], "pontos": _limpar_pontos(x.get("pontos"))}
                        for x in (r.get("tabelas") if isinstance(r.get("tabelas"), list) else [])[:MAX_TABELAS]
                        if isinstance(x, dict)],
            "descartes_classe": {c: int(max(0, _num(n, 50))) for k, n in list(
                (r.get("descartes_classe") if isinstance(r.get("descartes_classe"), dict) else {}).items())[:20]
                if (c := classe_certa(str(k))[:30])},
            "texto": str(r.get("texto") or "")[:MAX_TEXTO],
            "calendario": [_da_agenda(x) for x in (r.get("calendario") if isinstance(r.get("calendario"), list) else [])[:100]]}


def _limpar_pontos(x: object) -> list[float]:
    pontos = [max(0.0, _num(v)) for v in (x if isinstance(x, list | tuple) else [])][:MAX_POSICOES]
    while pontos and pontos[-1] == 0:
        pontos.pop()
    return pontos


def tabela_da(regras: dict, etapa: int) -> int:
    n = _na_agenda(regras, etapa).get("tabela", 0)
    return n if 0 < n <= len(regras["tabelas"]) and regras["tabelas"][n - 1]["pontos"] else 0


def pontos_da(regras: dict, corrida: int, etapa: int = 0) -> list[float]:
    if n := tabela_da(regras, etapa):
        return regras["tabelas"][n - 1]["pontos"]
    return regras["pontos_2"] if corrida > 1 and regras["pontos_2"] else regras["pontos"]


def da_posicao(regras: dict, tabela_p: list[float], pos: int, completou: bool = True) -> float:
    p = tabela_p[pos - 1] if 0 < pos <= len(tabela_p) else 0.0
    quem = regras["participacao_quem"]
    return p + (regras["participacao"] if quem == "todos" or completou and (quem == "completou" or not p) else 0.0)


def _da_agenda(x: object) -> dict:
    x = x if isinstance(x, dict) else {}
    vezes = {k: _num(x.get(k, 1), 10) for k in ("pontos", "bonus")}
    auto = x.get("auto") if isinstance(x.get("auto"), list) else []
    x = {k: v for k, v in x.items() if k not in auto}
    return {"nome": " ".join(str(x.get("nome") or "").split())[:60], "data": str(x.get("data") or "")[:12],
            "corridas": int(max(0, _num(x.get("corridas"), 5))), **{k: v if v > 0 else 1.0 for k, v in vezes.items()},
            "descarta": bool(x.get("descarta", True)),
            **({"tabela": n} if (n := int(max(0, _num(x.get("tabela"), MAX_TABELAS)))) else {})}


def _na_agenda(regras: dict, etapa: int) -> dict:
    agenda = regras["calendario"]
    return agenda[etapa - 1] if 0 < etapa <= len(agenda) else _da_agenda({})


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
        if _desce(lista) and len(lista) == len(por):
            return lista
        if len(texto) < 300:
            return []
    if len(texto) >= 300 and (lista := _no_meio(texto)):
        for m in re.finditer(r"(?:pontua[cç][aã]o|pontos|points|scoring)\s*[:=]\s*(\d{1,3}(?:\s*[-,;/]\s*\d{1,3}){3,})",
                             texto, re.I):
            escrita = [float(x) for x in re.findall(r"\d+", m[1])]
            if len(escrita) > len(lista) and _desce(escrita) and escrita[0] > escrita[-1]:
                return escrita
        return lista
    sem_datas = re.sub(r"\b20\d\d-\d\d-\d\d\b|\b\d{1,2}[/.-]\d{1,2}[/.-]20\d\d\b"
                       r"|(?<![\d/])(?<!/ )\d{1,2}/\d{1,2}(?!\s*/|\d)", "|", texto)
    for m in re.finditer(r"\d{1,3}(?:[^\S\n]*[-,;/ ][^\S\n]*\d{1,3}){2,}", sem_datas):
        lista = [float(x) for x in re.findall(r"\d{1,3}", m.group(0))]
        if _desce(lista) and lista[0] > lista[-1]:
            return lista
    linhas = [re.fullmatch(r"\s*(\d{1,2})[\s:=\-.|>]+" + n + r"\D*", x) for x in texto.splitlines() if x.strip()]
    pares = [(int(m.group(1)), _num(m.group(2))) for m in linhas if m]
    if len(pares) >= 2 and [p for p, _ in pares] == list(range(1, len(pares) + 1)) and _desce([v for _, v in pares]):
        return [v for _, v in pares]
    return _no_meio(texto)


def _no_meio(texto: str) -> list[float]:
    achadas: list[list[float]] = []
    pares = [(int(m.group(1)), _num(m.group(2))) for m in re.finditer(
        r"(?:^|(?<=[\s,;(|]))P?(\d{1,2})(?!\d)(?:\s?(?:º|°|ª|o\b|st\b|nd\b|rd\b|th\b))?(?:\s*(?:lugar|colocad[oa]|posi[cç][aã]o|place|position))?"
        r"[^\S\n]*[:=\-.|>]*[^\S\n]*\n?[^\S\n]*(\d{1,3}(?:[.,]\d)?)(?=$|[\s,;|).]|p)", texto, re.I)]
    atual: list[float] = []
    for pos, v in pares:
        if atual and pos == len(atual) + 1 and v <= atual[-1]:
            atual.append(v)
        else:
            achadas.append(atual)
            atual = [v] if pos == 1 else []
    achadas.append(atual)
    linhas = [[_num(n) for n in re.findall(r"\d{1,3}(?:[.,]\d)?", x)] for x in texto.splitlines()]
    for a, b in zip(linhas, linhas[1:], strict=False):
        if len(a) >= 3 and a == list(range(1, len(a) + 1)) and len(b) == len(a) and _desce(b):
            achadas.append(b)
    boas = [x for x in achadas if len(x) >= 3 and x[0] > x[-1]]
    return max(boas, key=len, default=[])


def _desce(lista: list[float]) -> bool:
    return len(lista) >= 2 and all(a >= b for a, b in zip(lista, lista[1:], strict=False))


def resultado_da_corrida(classificacao: list[dict]) -> list[dict]:
    out: list[dict] = []
    for r in classificacao or []:
        nome = VOCE if r.get("voce") else str(r.get("nome") or "").strip()
        if not nome:
            continue
        vistos = sum(1 for x in out if x["nome"] == nome or x["nome"].startswith(nome + " ("))
        out.append({"nome": f"{nome} ({vistos + 1})" if vistos else nome, "classe": classe_certa(r.get("classe")),
                    "pos": len(out) + 1, "voltas": r.get("voltas"),
                    "largada": r.get("largada"), "melhor": r.get("melhor"), "fora": bool(r.get("fora")),
                    "dsq": bool(r.get("desclassificado"))})
    return out


def resultado_a_mao(linhas: object, conhecidos: dict[str, str], meus: str | list[str]) -> list[dict]:
    eu = {n.casefold() for n in ([meus] if isinstance(meus, str) else meus) if n}
    out: list[dict] = []
    marcados: set[tuple[str, str]] = set()
    livre = max((_num(r.get("treino")) for r in linhas if isinstance(r, dict)), default=0.0) if isinstance(linhas, list) else 0.0
    for r in linhas if isinstance(linhas, list) else []:
        nome = " ".join(str(r.get("nome") or "").split())[:60] if isinstance(r, dict) else ""
        nome = VOCE if nome.casefold() in eu else conhecidos.get(nome.casefold(), nome)
        if not nome or any(x["nome"] == nome for x in out) or len(out) >= MAX_POSICOES:
            continue
        linha = {"nome": nome, "classe": classe_certa(str(r.get("classe") or "")[:60]), "pos": len(out) + 1,
                 "largada": None, "melhor": None,
                 "fora": bool(r.get("fora")), "dsq": bool(r.get("dsq"))}
        if r.get("equipe"):
            linha["equipe"] = " ".join(str(r["equipe"]).split())[:40]
        if vagas := int(max(0, _num(r.get("vagas"), MAX_POSICOES))):
            linha["vagas"] = vagas
        if quali := int(max(0, _num(r.get("quali_pos"), MAX_POSICOES))):
            linha["quali_pos"] = quali
        for campo in ("pole", "volta", "treino"):
            ganhou = bool(r.get(campo)) and (campo != "treino" or _num(r["treino"]) == livre)
            linha[campo] = ganhou and (campo, linha["classe"]) not in marcados
            if linha[campo]:
                marcados.add((campo, linha["classe"]))
        out.append(linha)
    return out


def pelos_pontos(resultado: list[dict], oficiais: dict[str, float], regras: dict) -> dict[str, float]:
    tabela_p = regras["pontos"]
    ajustes: dict[str, float] = {}
    if regras["pontos_2"] or regras["tabelas"]:
        return ajustes

    def da(pos: int) -> float:
        return tabela_p[pos - 1] if 0 < pos <= len(tabela_p) else 0.0

    quem, pos = [], 0
    for r in resultado:
        pos += 1 + r.get("vagas", 0)
        if r["nome"] in oficiais and not r["dsq"] and (not r["fora"] or regras["abandono_pontua"] and not regras["percentual"]):
            quem.append((r, pos, oficiais[r["nome"]]))
    pula = 0
    for i, (r, pos, p) in enumerate(quem):
        if not 0 <= p < da(pos + pula):
            continue
        vaga = next((v for v in (1, 2, 3) if da(pos + pula + v) == p > 0), 0)
        if vaga and all(q >= da(outra + pula + vaga) and q < da(outra + pula) for _, outra, q in quem[i + 1:i + 3]):
            r["vagas"] = r.get("vagas", 0) + vaga
            pula += vaga
        else:
            ajustes[r["nome"]] = round(p - da(pos + pula), 2)
    return ajustes


def pelo_documento(camp: dict, etapas: list[dict], mudou_regra: bool = False) -> None:
    regras = limpar_regras(camp.get("regras"))
    if not regras["pontos"]:
        return
    minhas = {id(e) for e in etapas if e.get("doc")}
    por = classes(camp) if camp.get("por_classe") else [None]

    def contas():
        for classe in por:
            corridas, quais = _corridas(camp, regras, classe)
            for e, x, r in zip(camp["etapas"], corridas, quais, strict=True):
                if id(e) in minhas:
                    b = _na_agenda(regras, r[0])["bonus"] * _num(e.get("peso", 1) or 1, 10)
                    yield (e, {v["original"]: v for v in x.values()}, (min(r[1], 2), r[0] if tabela_da(regras, r[0]) else 0),
                           *(regras[k] * b for k in ("pole", "melhor_volta", "treino")))

    def base(x: dict, nome: str) -> float:
        return round(x[nome]["pontos"] - x[nome]["bonus"] - x[nome]["ajuste"], 2)

    def com_pontos(e: dict, x: dict) -> list[str]:
        return [n for n in e["doc"] if n in x and e["doc"][n]["pontos"] is not None]

    def tem_quali(e: dict) -> bool:
        return any(d["quali"] for d in e["doc"].values())

    def tem_volta(e: dict) -> bool:
        return any(d.get("mais_rapida") for d in e["doc"].values())

    def vale(v: dict) -> bool:
        return v["conta_volta"]

    for e, x, _, vp, vv, _ in list(contas()):
        if vv and not any(x[n]["volta"] for n in x):
            quem = [n for n in com_pontos(e, x) if e["doc"][n]["pontos"] - base(x, n) == vv
                    and (tem_quali(e) or not (x[n]["pole"] and vp == vv))]
            if len(quem) == 1:
                next(r for r in e["resultado"] if r["nome"] == quem[0])["volta"] = True
    linhas = list(contas())
    dadas: dict[tuple[tuple[int, int], int], list[float]] = {}
    for e, x, k, *_ in linhas:
        for n in com_pontos(e, x):
            if not (x[n]["volta"] or x[n]["pole"] or x[n]["quali"] or x[n]["fora"] or x[n]["dsq"]):
                dadas.setdefault((k, x[n]["pos"]), []).append(e["doc"][n]["pontos"])
    comum = {q: max(sorted(set(v)), key=v.count) for q, v in dadas.items()}
    outra = {k: 2 * sum(v != (pontos_da(regras, *k)[q[1] - 1:q[1]] or [0.0])[0] for q, v in comum.items() if q[0] == k)
             > sum(1 for q in comum if q[0] == k) for k in {linha[2] for linha in linhas}}

    def sobra(e: dict, x: dict, k: tuple[int, int], nome: str) -> float | None:
        da = comum.get((k, x[nome]["pos"])) if outra[k] else base(x, nome)
        return None if da is None else round(e["doc"][nome]["pontos"] - da, 2)

    visto = [s > 0 for e, x, k, _, vv, _ in linhas for n in com_pontos(e, x)
             if vv and x[n]["volta"] and not tem_volta(e) and vale(x[n]) and (s := sobra(e, x, k, n)) is not None and s >= 0]
    volta_junta = not visto or 2 * sum(visto) > len(visto)
    visto = [s - (vv if x[n]["volta"] and vale(x[n]) and volta_junta else 0) == vp for e, x, k, vp, vv, _ in linhas
             for n in com_pontos(e, x) if vp and x[n]["pole"] and not tem_quali(e) and (s := sobra(e, x, k, n)) is not None]
    pole_junta = 2 * sum(visto) > len(visto)
    for e, x, _, vp, vv, vt in linhas:
        quali, livre = tem_quali(e), any(d["treino"] for d in e["doc"].values())
        dados = [n for n in com_pontos(e, x) if e["doc"][n]["pontos"]]
        dela = mudou_regra and 2 * sum(e["doc"][n]["pontos"] - base(x, n) not in (0, vp, vv, vp + vv) for n in dados) > len(dados)
        for n, d in e["doc"].items():
            if n not in x:
                continue
            linha = x[n]
            sem_ajuste = linha["pontos"] - linha["ajuste"]
            treino = d["treino"] if livre else vt if linha["treino"] else 0.0
            if d["pontos"] is None or dela:
                total = sem_ajuste - (vt if linha["treino"] else 0.0) + treino
            else:
                total = d["pontos"] + treino + d["quali"] + d.get("mais_rapida", 0.0)
                total += linha["quali"] if not quali and not pole_junta else 0.0
                total += vv if linha["volta"] and vale(linha) and not volta_junta and not tem_volta(e) else 0.0
            e["ajustes"].pop(n, None)
            if dif := round(total - sem_ajuste, 2):
                e["ajustes"][n] = dif


def regra_do_treino(camp: dict, etapas: list[dict]) -> None:
    regras = camp["regras"]
    dados = {id(e): {k: max((d[k] for d in e["doc"].values()), default=0.0) for k in ("treino", "quali")}
             for e in etapas if e.get("doc")}
    vistos = [d["treino"] for d in dados.values() if d["treino"]]
    if vistos and not regras.get("treino"):
        regras["treino"] = min(set(vistos), key=lambda v: (-vistos.count(v), v))
    for campo, regra in (("quali", "pole"), ("mais_rapida", "melhor_volta")):
        deu = [v for e in etapas if e.get("doc") and (v := max((d.get(campo) or 0.0 for d in e["doc"].values()), default=0.0))]
        if deu and not regras.get(regra):
            regras[regra] = min(set(deu), key=lambda v: (-deu.count(v), v))
    agenda = regras.get("calendario") or []
    valores = {"treino": regras.get("treino") or 0, "quali": regras.get("pole") or 0}
    normais = [1 for d in dados.values() if all(d[k] == v > 0 for k, v in valores.items())]
    for e, r in zip(camp["etapas"], rodadas(camp), strict=True):
        d = dados.get(id(e))
        if d and normais and r[1] == 1 and r[0] <= len(agenda) and agenda[r[0] - 1]["bonus"] == 1 \
                and all(d[k] == 2 * v for k, v in valores.items()):
            agenda[r[0] - 1]["bonus"] = 2.0


_CLASSES = {"lmdh": "LMDh", "lmh": "LMDh", "hypercar": "LMDh", "hypercars": "LMDh", "gtp": "LMDh", "gt3gen2": "GT3_Gen2",
            "gt3g2": "GT3_Gen2", "gt3gen1": "GT3", "gt3g1": "GT3", "gt3": "GT3", "lmp2": "LMP2", "gte": "GTE", "gt1": "GT1"}


def classe_certa(classe: str | None) -> str:
    familia = class_family(classe)
    return _CLASSES.get(re.sub(r"[^a-z0-9]", "", familia.lower()), familia)


def _com_classe(etapas: list[dict]) -> list[dict]:
    do_jogo = {classe_certa(r["classe"]) for e in etapas if not e.get("manual") for r in e.get("resultado") or []}
    so_gen2 = "GT3_Gen2" in do_jogo and "GT3" not in do_jogo

    def certa(classe: str) -> str:
        c = classe_certa(classe)
        return "GT3_Gen2" if so_gen2 and c == "GT3" else c

    de = {r["nome"]: certa(r["classe"]) for e in etapas for r in e.get("resultado") or [] if r["classe"]}
    return [{**e, "resultado": [{**r, "classe": certa(r["classe"]) or de.get(r["nome"], "")} for r in e.get("resultado") or []]}
            for e in etapas]


def meu_resultado(camp: dict, etapa: dict) -> dict | None:
    iguais, por_classe = camp.get("iguais") or {}, len(classes(camp)) > 1
    minha = next((r for r in etapa.get("resultado") or [] if iguais.get(r["nome"], r["nome"]) == VOCE), None)
    if minha is None or minha["nome"] in (etapa.get("nao_largou") or []) or VOCE in (etapa.get("nao_largou") or []):
        return None
    return next(r for r in _da_classe(etapa, minha["classe"] if por_classe and minha["classe"] else None, iguais)
                if r["nome"] == VOCE)


def _da_classe(etapa: dict, classe: str | None, iguais: dict[str, str]) -> list[dict]:
    linhas = [r for r in etapa.get("resultado") or [] if classe is None or r["classe"] == classe]
    linhas = sorted(linhas, key=lambda r: (r.get("dsq", False), r["pos"]))
    out, pos = [], 0
    for r in linhas:
        pos += 1 + (r.get("vagas", 0) if classe is None else 0)
        out.append({**r, "nome": iguais.get(r["nome"], r["nome"]), "original": r["nome"], "pos": pos})
    return out


def corridas_da(regras: dict, etapa: int) -> int:
    return _na_agenda(regras, etapa)["corridas"] or regras["corridas_por_etapa"]


def _pelo_calendario(etapa: dict, agenda: list[dict]) -> int:
    from datetime import datetime, timedelta

    quando = str(etapa.get("data") or "")
    madrugada = not etapa.get("manual") and "00" <= quando[11:13] < "06"
    try:
        dia = (datetime.fromisoformat(quando) - timedelta(hours=6 if madrugada else 0)).date().isoformat()
    except ValueError:
        dia = ""
    nome = etapa.get("nome") or ""
    mesma = [i for i, e in enumerate(agenda, 1) if _mesmo_nome(nome, e.get("nome") or "")]
    if dia and (hoje := [i for i, e in enumerate(agenda, 1) if e.get("data") == dia]):
        if na_pista := [i for i in hoje if i in mesma]:
            return na_pista[0]
        return mesma[0] if len(mesma) == 1 and e_pista(agenda[hoje[0] - 1].get("nome") or "") else hoje[0]
    return mesma[0] if len(mesma) == 1 else 0


@lru_cache(maxsize=8192)
def _mesmo_nome(a: str, b: str) -> bool:
    x, y = _limpo_nome(a), _limpo_nome(b)
    return bool(x and y) and (x == y or x.startswith(y + " ") or y.startswith(x + " ") or bool(mesma_pista(b, [("esta", a)])))


@lru_cache(maxsize=8192)
def _limpo_nome(t: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()
    t = t.replace("ø", "o").replace("æ", "ae").replace("ß", "ss")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def rodadas(camp: dict) -> list[list[int]]:
    regras = limpar_regras(camp.get("regras"))
    out: list[list[int]] = []
    ditas = {e.get("rodada") for e in camp.get("etapas") or []}
    pista = None
    for e in camp.get("etapas") or []:
        outra = bool(pista and e.get("pista_id") and e["pista_id"] != pista)
        pista = e.get("pista_id") or pista
        junto, dita = e.get("junto"), e.get("rodada")
        if not dita and junto is None:
            dita = _pelo_calendario(e, regras["calendario"])
        if dita:
            out.append([dita, sum(1 for x in out if x[0] == dita) + 1, 0])
        elif junto and out:
            out.append([out[-1][0], out[-1][1] + 1, 0])
        else:
            n = max((r[0] for r in out), default=0)
            ja = sum(1 for r in out if r[0] == n)
            if not n or junto is False or outra or ja >= corridas_da(regras, n):
                n, ja = n + 1, 0
                while n in ditas:
                    n += 1
            out.append([n, ja + 1, 0])
    for r in out:
        r[2] = sum(1 for x in out if x[0] == r[0])
    return out


def _do_vencedor(linhas: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in linhas:
        if not r.get("dsq") and r.get("voltas"):
            out.setdefault(r["classe"], r["voltas"])
    return out


def _abandono_vale(regras: dict, r: dict, voltas: dict[str, int]) -> bool:
    if not regras["abandono_pontua"] or not regras["percentual"]:
        return regras["abandono_pontua"]
    total = voltas.get(r["classe"])
    return bool(total) and 100 * (r.get("voltas") or 0) >= regras["percentual"] * (total or 0)


def _da_quali(linhas: list[dict], pole: str | None) -> dict[str, int]:
    lugar = {r["nome"]: r.get("quali_pos") or r.get("largada") for r in linhas}
    fila = sorted((n for n, p in lugar.items() if p and n != pole), key=lambda n: lugar[n])
    return {n: i for i, n in enumerate([*([pole] if pole else []), *fila], 1)}


def pontos_da_etapa(etapa: dict, regras: dict, classe: str | None, iguais: dict[str, str],
                    rodada: tuple[int, int] = (1, 1), convidados: frozenset[str] = frozenset()) -> dict[str, dict]:
    dia = _na_agenda(regras, rodada[0])
    linhas = _da_classe(etapa, classe, iguais)
    voltas = _do_vencedor(linhas)
    if convidados and regras["convidado_passa"]:
        antes, sobram = 0, []
        for r in linhas:
            if r["nome"] in convidados:
                antes += 1
            else:
                sobram.append({**r, "pos": r["pos"] - antes})
        linhas = sobram
    peso = _num(etapa.get("peso", 1) or 1, 10)
    grid = [r for r in linhas if r.get("largada")]
    pole = min(grid, key=lambda r: r["largada"])["nome"] if grid else None
    pole = next((r["nome"] for r in linhas if r.get("pole")), pole)
    if rodada[1] > 1 and regras["pole_primeira"]:
        pole = None
        quali = {}
    else:
        quali = _da_quali(linhas, pole) if regras["quali_mais"] else {}
    tempos = [r for r in linhas if r.get("melhor") and not r.get("dsq")]
    volta = min(tempos, key=lambda r: r["melhor"])["nome"] if tempos else None
    volta = next((r["nome"] for r in linhas if r.get("volta")), volta)
    out: dict[str, dict] = {}
    tabela_p = pontos_da(regras, rodada[1], rodada[0])
    for r in linhas:
        if r["nome"] in out or r["nome"] in convidados:
            continue
        vale = not r.get("dsq") and (not r.get("fora") or _abandono_vale(regras, r, voltas))
        fora = bool(r.get("fora"))
        p = 0.0 if r.get("dsq") else da_posicao(regras, tabela_p if vale else [], r["pos"], completou=not fora)
        p *= dia["pontos"]
        lugar = quali.get(r["nome"], 0)
        da_quali = regras["pole"] if r["nome"] == pole else (
            regras["quali_mais"][lugar - 2] if 1 < lugar <= len(regras["quali_mais"]) + 1 else 0)
        conta_volta = vale and (not regras["volta_top"] or r["pos"] <= regras["volta_top"])
        bonus = dia["bonus"] * (da_quali
                             + (regras["melhor_volta"] if r["nome"] == volta and conta_volta else 0)
                             + (regras["treino"] if r.get("treino") else 0))
        ajuste = _num((etapa.get("ajustes") or {}).get(r["original"], 0))
        out[r["nome"]] = {"pos": r["pos"], "pontos": round((p + bonus) * peso + ajuste, 2),
                          "bonus": round(bonus * peso, 2), "largada": r.get("largada"),
                          "pole": r["nome"] == pole, "volta": r["nome"] == volta, "treino": bool(r.get("treino")),
                          "quali": round(da_quali * dia["bonus"] * peso, 2), "conta_volta": conta_volta,
                          "fora": fora, "abandono_vale": fora and vale,
                          "dsq": bool(r.get("dsq")), "ajuste": ajuste, "equipe": r.get("equipe") or "", "original": r["original"]}
    return out


def _corridas(camp: dict, regras: dict, classe: str | None) -> tuple[list[dict[str, dict]], list[list[int]]]:
    iguais = {k: v for k, v in (camp.get("iguais") or {}).items() if k != v}
    quais = rodadas(camp)
    convidados = frozenset(iguais.get(n, n) for n in camp.get("convidados") or []) - {VOCE}
    return [pontos_da_etapa(e, regras, classe, iguais, (r[0], r[1]), convidados)
            for e, r in zip(_com_classe(camp.get("etapas") or []), quais, strict=True)], quais


def regras_da_classe(camp: dict, regras: dict, classe: str | None) -> dict:
    por = regras["descartes_classe"]
    if por and classe is None and len(todas := classes(camp)) == 1:
        classe = todas[0]
    n = por.get(classe, por.get("GT3") if classe == "GT3_Gen2" else None) if classe else None
    return regras if n is None else {**regras, "descartes": n}


def grupos_de_descarte(regras: dict, etapas: list[int]) -> tuple[dict[int, list[int]], int]:
    grupos: dict[int, list[int]] = {}
    for i, n in enumerate(etapas):
        if _na_agenda(regras, n)["descarta"]:
            grupos.setdefault(i if regras["descarte_corrida"] else n, []).append(i)
    if regras["contam"]:
        todos = len(etapas) if regras["descarte_corrida"] else len(set(etapas))
        return grupos, min(len(grupos), max(0, todos - regras["contam"]))
    return grupos, min(regras["descartes"], max(0, len(grupos) - 1) if len(grupos) == len(set(etapas))
                       or regras["descarte_corrida"] else len(grupos))


def somar(notas: list[float], dsq: set[int], regras: dict, grupos: dict[int, list[int]],
          descarta: int, faltas: set[int] | None = None, bonus: list[float] | None = None) -> tuple[float, list[int]]:
    ficam = bonus or [0.0] * len(notas)
    pode = [g for g in grupos.values() if (regras["dsq_descarta"] or not any(i in dsq for i in g))
            and not (faltas and faltas.issuperset(g))]
    fora = sorted(i for g in sorted(pode, key=lambda g: (sum(notas[i] - ficam[i] for i in g), g))[:descarta] for i in g)
    return round(sum(ficam[i] if i in fora else n for i, n in enumerate(notas)), 2), fora


def do_descarte(camp: dict, regras: dict, nome: str, corridas: list[dict | None]) -> tuple[set[int], list[float] | None]:
    faltas: set[int] = set()
    if not regras["falta_descarta"]:
        iguais = camp.get("iguais") or {}
        for i, (x, e) in enumerate(zip(corridas, camp.get("etapas") or [], strict=True)):
            if x is None and nome not in {iguais.get(n, n) for n in e.get("nao_largou") or []}:
                faltas.add(i)
    return faltas, None if regras["descarte_bonus"] else [x["bonus"] if x else 0.0 for x in corridas]


def que_faltam(regras: dict, quais: list[list[int]]) -> list[tuple[int, int]]:
    return [(n, k) for n in range(max([1, *(r[0] for r in quais)]), regras["etapas_previstas"] + 1)
            for k in range(sum(1 for r in quais if r[0] == n) + 1, corridas_da(regras, n) + 1)]


def bonus_da(regras: dict, etapa: int, corrida: int) -> float:
    pole = regras["pole"] if corrida == 1 or not regras["pole_primeira"] else 0
    return _na_agenda(regras, etapa)["bonus"] * (regras["melhor_volta"] + pole + (regras["treino"] if corrida == 1 else 0))


def nomes_parecidos(camp: dict) -> list[list[str]]:
    iguais = camp.get("iguais") or {}
    negados = {frozenset(p) for p in camp.get("diferentes") or []}
    onde: dict[str, set[int]] = {}
    vezes: dict[str, int] = {}
    for i, e in enumerate(camp.get("etapas") or []):
        for r in e.get("resultado") or []:
            n = iguais.get(r["nome"], r["nome"])
            onde.setdefault(n, set()).add(i)
            vezes[n] = vezes.get(n, 0) + (100 if e.get("manual") or e.get("oficial") else 1)
    nomes = sorted((n for n in onde if n != VOCE), key=lambda n: -vezes[n])
    junto = {n: "".join(_limpo_nome(n).split()) for n in nomes}

    def parece(a: str, b: str) -> bool:
        x, y = _limpo_nome(a).split(), _limpo_nome(b).split()
        if len(x) > 1 and len(y) > 1 and x[0] == y[0] and x[1:] != y[1:]:
            return len(x[0]) >= 4 and " " not in a.strip() and " " not in b.strip()
        return any(len(p) >= 4 and p in junto[o] for p, o in ((max(x, key=len, default=""), b), (max(y, key=len, default=""), a)))

    out: list[list[str]] = []
    usados: set[str] = set()
    for i, dono in enumerate(nomes):
        if dono in usados:
            continue
        corridas = set(onde[dono])
        for outro in nomes[i + 1:]:
            if outro not in usados and not corridas & onde[outro] and parece(outro, dono) \
                    and frozenset((outro, dono)) not in negados:
                out.append([outro, dono])
                usados.add(outro)
                corridas |= onde[outro]
    return out


def _no_fim(x: dict | None) -> int:
    return -x["pos"] if x and not x["dsq"] and not x["fora"] else -999


def tabela(camp: dict, classe: str | None = None) -> dict:
    regras = regras_da_classe(camp, limpar_regras(camp.get("regras")), classe)
    etapas, quais = _corridas(camp, regras, classe)
    nomes = dict.fromkeys(n for e in etapas for n in e)
    grupos, descarta = grupos_de_descarte(regras, [r[0] for r in quais])
    feitas = len({r[0] for r in quais})
    linhas = []
    for nome in nomes:
        notas = [e[nome]["pontos"] if nome in e else 0.0 for e in etapas]
        dsq = {i for i, e in enumerate(etapas) if nome in e and e[nome]["dsq"]}
        total, fora = somar(notas, dsq, regras, grupos, descarta, *do_descarte(camp, regras, nome, [e.get(nome) for e in etapas]))
        posicoes = sorted(e[nome]["pos"] for e in etapas if nome in e and not e[nome]["dsq"] and not e[nome]["fora"])
        veio = len({r[0] for e, r in zip(etapas, quais, strict=True) if nome in e})
        linhas.append({"nome": nome, "voce": nome == VOCE,
                       "pontos": total,
                       "bruto": round(sum(notas), 2),
                       "etapas": [{k: v for k, v in e[nome].items() if k != "original"} if nome in e else None for e in etapas],
                       "descartadas": fora, "correu": veio, "presenca": round(100 * veio / feitas) if feitas else 0,
                       "faltou": bool(regras["presenca"]) and 100 * veio < regras["presenca"] * feitas,
                       "vitorias": posicoes.count(1), "podios": sum(1 for p in posicoes if p <= 3), "_pos": posicoes,
                       "_ultima": _no_fim(etapas[-1].get(nome)),
                       **{f"_{k}": sum(1 for e in etapas if nome in e and e[nome][k]) for k in ("pole", "volta")}})
    vem = que_faltam(regras, quais)
    faltam = len(vem)
    em_jogo = sum(da_posicao(regras, pontos_da(regras, k, n), 1) * _na_agenda(regras, n)["pontos"] + bonus_da(regras, n, k)
                  for n, k in vem)
    acabou = bool(regras["etapas_previstas"]) and not faltam
    for x in linhas:
        x["fora_final"] = acabou and x["faltou"]
    _ordenar(linhas, regras["desempate"])
    return {"linhas": linhas, "faltam": faltam, "em_jogo": round(em_jogo, 2),
            "descartes": 0 if regras["contam"] else regras["descartes"], "contam": regras["contam"],
            "equipes": equipes(regras, etapas) if regras["equipes"] else []}


def _criterios(x: dict, ordem: list[str]) -> list[int]:
    um = {"vitorias": x["vitorias"], "podios": x["podios"], "ultima": x.get("_ultima", 0), "poles": x.get("_pole", 0),
          "voltas": x.get("_volta", 0), "etapas": x.get("correu", 0)}
    posicoes = [x["_pos"].count(p) for p in range(1, MAX_POSICOES + 1)]
    return [v for k in dict.fromkeys([*ordem, "posicoes"]) for v in (posicoes if k == "posicoes" else [um[k]])]


def _ordenar(linhas: list[dict], ordem: list[str] | None = None) -> None:
    for x in linhas:
        x["criterios"] = _criterios(x, ordem or ["posicoes"])
    linhas.sort(key=lambda x: (-x["pontos"], [-v for v in x["criterios"]], x["nome"]))
    for i, x in enumerate(linhas, 1):
        x["pos"] = i
        x["atras"] = round(linhas[0]["pontos"] - x["pontos"], 2)
        x["criterios"] = ",".join(map(str, x["criterios"])).rstrip("0,")
        for k in ("_pos", "_ultima", "_pole", "_volta"):
            x.pop(k, None)


def equipes(regras: dict, etapas: list[dict[str, dict]]) -> list[dict]:
    grafia: dict[str, str] = {}
    soma: dict[str, dict] = {}
    for i, e in enumerate(etapas):
        por: dict[str, list[tuple[float, str, dict]]] = {}
        for nome, x in e.items():
            if eq := x["equipe"]:
                por.setdefault(grafia.setdefault(eq.casefold(), eq), []).append((x["pontos"], nome, x))
        for eq, carros in por.items():
            s = soma.setdefault(eq, {"nome": eq, "etapas": [0.0] * len(etapas), "pilotos": {}, "_pos": []})
            carros.sort(key=lambda c: -c[0])
            for p, nome, _x in carros[:regras["equipe_carros"] or None]:
                s["etapas"][i] += p
                s["pilotos"][nome] = round(s["pilotos"].get(nome, 0.0) + p, 2)
            for _, nome, x in carros:
                s["pilotos"].setdefault(nome, 0.0)
                if not x["dsq"] and not x["fora"]:
                    s["_pos"].append(x["pos"])
    linhas: list[dict] = [{**s, "etapas": [round(p, 2) for p in s["etapas"]], "pontos": round(sum(s["etapas"]), 2),
               "voce": VOCE in s["pilotos"],
               "pilotos": sorted(({"nome": n, "pontos": p} for n, p in s["pilotos"].items()),
                                 key=lambda x: (-x["pontos"], x["nome"])),
               "vitorias": s["_pos"].count(1), "podios": sum(1 for p in s["_pos"] if p <= 3)} for s in soma.values()]
    _ordenar(linhas)
    return linhas


def classes(camp: dict) -> list[str]:
    linhas = [r for e in _com_classe(camp.get("etapas") or []) for r in e["resultado"]]
    return [c for c in dict.fromkeys([*(r["classe"] for r in linhas if r["nome"] == VOCE), *(r["classe"] for r in linhas)]) if c]


def evolucao(linhas: list[dict]) -> dict[str, list[float]]:
    out = {}
    for x in linhas:
        soma, lista = 0.0, []
        for e in x["etapas"]:
            soma += e["pontos"] if e else 0.0
            lista.append(round(soma, 2))
        out[x["nome"]] = lista
    return out
