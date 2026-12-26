from __future__ import annotations

import statistics

from radiochefe.storage.freadas import PASSO_M

JUNTA_M = 75.0
SOLTOU_E_PISOU_M = 40.0
MIN_VOLTAS = 3
PARTE_DAS_VOLTAS = 0.3
VIRA_IGUAL_M = 15.0
FORTE = 0.5


def _curva(curvas: list[dict], metro: float, pista: float) -> dict | None:
    if not curvas:
        return None
    metro = metro % pista if pista else metro
    ordem = sorted(curvas, key=lambda c: c["inicio"])
    depois = [c for c in ordem if c["fim"] > metro] or ordem[:1]
    return depois[1] if len(depois) > 1 and depois[1]["inicio"] <= metro + 15 else depois[0]


def _juntar(freadas: list[list]) -> list[list[list]]:
    grupos: list[dict[int, list]] = []
    for ordem, z in sorted(enumerate(freadas), key=lambda x: x[1][1]):
        g = grupos[-1] if grupos else None
        if g is None or z[1] - statistics.median(x[1][1] for x in g.values()) >= JUNTA_M:
            grupos.append({z[0]: [ordem, z]})
            continue
        tem = g.get(z[0])
        if tem is None:
            g[z[0]] = [ordem, z]
        elif z[1] < tem[1][2]:
            if ordem > tem[0]:
                g[z[0]] = [ordem, z]
        elif z[1] - tem[1][2] < SOLTOU_E_PISOU_M:
            a = tem[1]
            tem[1] = [*a[:2], z[2], a[3], *(z[4:6] if a[4] is None or z[1] < a[4] else a[4:6]), max(a[6], z[6]), a[7] + z[7],
                      *_emendar(a, z)]
        else:
            grupos.append({z[0]: [ordem, z]})
    return [[z for _, z in g.values()] for g in grupos]


def _emendar(a: list, z: list) -> list:
    if len(a) < 9 or len(z) < 9:
        return []
    k = round((z[1] - a[1]) / PASSO_M)
    vao = max(0, k - len(a[8][1]))
    dono = a if a[4] is not None else z
    out = [dono[8][0], [*a[8][1][:k], *[0] * vao, *z[8][1]], [*a[8][2][:k], *[a[8][2][-1]] * vao, *z[8][2]]]
    if len(a[8]) > 3 and len(z[8]) > 3:
        out.append([*a[8][3][:k], *[a[8][3][-1]] * vao, *z[8][3]])
    return [out]


def _grupo(g: list[list], molhadas: set[int]) -> dict:
    viradas = [z[4] for z in g if z[4] is not None]
    zero = statistics.median(viradas) if viradas else None
    certos = [v for v in viradas if zero is not None and abs(v - zero) <= VIRA_IGUAL_M]
    ini = statistics.median(z[1] for z in g)
    em_metros = zero is not None and len(certos) >= max(MIN_VOLTAS, 0.6 * len(g)) and zero - ini >= 15
    voltas = []
    for n, de, ate, _, vira, freio, volante, rodas, *resto in sorted(g):
        trava = min(rodas, key=lambda r: r[3]) if rodas else None
        v = {"n": n, "molhado": n in molhadas, "freio": None if freio is None else round(freio * 100),
             "volante": round(volante * 100), "lado": resto[0][0] if resto else 0,
             "travou": bool(trava), "leve": bool(trava and trava[3] >= FORTE),
             "rodas": sorted({r[0] for r in rodas}), "roda": trava[0] if trava else None}
        if em_metros:
            v |= {"de": round(zero - de), "ate": round(zero - ate), "vira": None if vira is None else round(zero - vira),
                  "trava": [round(zero - trava[1]), round(zero - trava[2])] if trava else None}
            if resto:
                v["perfil"] = {"passo": PASSO_M, "freio": resto[0][1], "volante": resto[0][2],
                               "acel": resto[0][3] if len(resto[0]) > 3 else None}
        voltas.append(v)
    return {"metro": ini, "vel": round(statistics.median(z[3] for z in g)), "metros": em_metros, "zero": zero, "voltas": voltas,
            "alvo": zero if zero is not None else ini + 30}


def freadas_por_curva(dados: dict, curvas: list[dict], pista: float) -> list[dict]:
    todas = dados.get("f") or []
    molhadas = set(dados.get("molhadas") or [])
    minimo = max(MIN_VOLTAS, PARTE_DAS_VOLTAS * len({z[0] for z in todas}))
    out: list[dict] = []
    usadas: dict[str, int] = {}
    for g in _juntar(todas):
        if len(g) < minimo:
            continue
        x = _grupo(g, molhadas)
        c = _curva(curvas, x.pop("alvo"), pista)
        k = c["nome"] if c else ""
        usadas[k] = usadas.get(k, 0) + 1
        out.append({**x, "curva": c, "vez": usadas[k]})
    return out
