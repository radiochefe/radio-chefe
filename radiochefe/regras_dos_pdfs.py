from __future__ import annotations

from collections import defaultdict
from typing import Any

from radiochefe.campeonato import _num

MODELOS = ([25, 18, 15, 12, 10, 8, 6, 4, 2, 1], [25, 20, 16, 13, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1],
           [50, 40, 35, 32, 30, 28, 26, 24, 22, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5])


def _comum(vs: list[float]) -> float:
    bons = [v for v in vs if v > 0]
    if not bons or 2 * len(bons) < len(vs):
        return 0.0
    return min(set(bons), key=lambda v: (-bons.count(v), v))


def _linhas(corridas: list, por_classe: bool) -> list[dict]:
    ordem: dict[Any, int] = defaultdict(int)
    out = []
    for i, c in enumerate(corridas):
        res = [r for r in (c.get("resultado") if isinstance(c, dict) else None) or [] if isinstance(r, dict)]
        rodada = c.get("rodada") or f"solta{i}" if isinstance(c, dict) else i
        ordem[rodada] += 1
        pos: dict[str, int] = defaultdict(int)
        for r in res:
            classe = str(r.get("classe") or "") if por_classe else ""
            pos[classe] += 1 + int(max(0, _num(r.get("vagas"), 60)))
            out.append({**r, "corrida": i, "k": min(ordem[rodada], 2), "pos": pos[classe]})
    return out


def _tabela(linhas: list[dict], extra: dict[str, float]) -> list[float]:
    limpas: dict[int, list[float]] = defaultdict(list)
    outras: dict[int, list[float]] = defaultdict(list)
    for r in linhas:
        tira = sum(v for k, v in extra.items() if r.get(k))
        (outras if any(r.get(k) for k in ("volta", "pole")) and tira else limpas)[r["pos"]].append(r["pontos"] - tira)
    por_pos = {p: _comum(limpas.get(p) or outras[p]) for p in {*limpas, *outras}}
    sabe = [p for p, v in sorted(por_pos.items()) if v > 0]
    if len(sabe) < 3 or sabe[0] != 1:
        return []
    out: list[float] = []
    for p in range(1, sabe[-1] + 1):
        if por_pos.get(p, 0) > 0:
            out.append(por_pos[p])
        else:
            out.append(float(round((out[-1] + por_pos[next(q for q in sabe if q > p)]) / 2)))
    if any(b > a for a, b in zip(out, out[1:], strict=False)):
        return []
    return next(([float(x) for x in m] for m in MODELOS if m[:len(out)] == out), out)


def regras_dos_pdfs(corridas: object, por_classe: bool = False) -> dict[str, Any]:
    todas = _linhas(corridas, por_classe) if isinstance(corridas, list) else []
    com = [{**r, "pontos": _num(r["pontos"])} for r in todas if r.get("pontos") is not None]
    cheias = {r["corrida"] for r in com if r["pontos"] > 0}
    com = [r for r in com if r["corrida"] in cheias]
    boas = [r for r in com if not r.get("fora") and not r.get("dsq") and not _num(r.get("ajuste"))]
    out: dict[str, Any] = {}
    for campo, regra in (("quali", "pole"), ("mais_rapida", "melhor_volta"), ("treino", "treino")):
        por: dict[int, float] = defaultdict(float)
        for r in todas:
            por[r["corrida"]] = max(por[r["corrida"]], _num(r.get(campo)))
        if v := _comum([x for x in por.values() if x > 0]):
            out[regra] = v
    extra: dict[str, float] = {}
    for campo, regra in (("volta", "melhor_volta"), ("pole", "pole")):
        if regra in out:
            continue
        sem = defaultdict(list)
        for r in boas:
            if not r.get("volta") and not r.get("pole"):
                sem[(r["k"], r["pos"])].append(r["pontos"])
        outro = "pole" if campo == "volta" else "volta"
        dif = [r["pontos"] - extra.get(outro, 0.0) * bool(r.get(outro)) - _comum(sem[(r["k"], r["pos"])]) for r in boas
               if r.get(campo) and (not r.get(outro) or outro in extra) and sem[(r["k"], r["pos"])]]
        v = min(set(dif), key=lambda x: (-dif.count(x), x)) if dif else 0.0
        if 0 < v <= 10 and 2 * dif.count(v) > len(dif):
            out[regra] = extra[campo] = v
    uma, outra = ([r for r in boas if r["k"] == k] for k in (1, 2))
    t1, t2 = _tabela(uma, extra), _tabela(outra, extra)
    if t1 and t2 and 2 * sum(a != b for a, b in zip(t1, t2, strict=False)) > min(len(t1), len(t2)):
        out["pontos"], out["pontos_2"] = t1, t2
    elif t := _tabela(boas, extra) or t1 or t2:
        out["pontos"] = t
    fora = [r["pontos"] for r in com if r.get("fora") and not r.get("dsq") and not _num(r.get("ajuste"))]
    if fora and 2 * sum(p > 0 for p in fora) > len(fora):
        out["abandono_pontua"] = True
    return out
