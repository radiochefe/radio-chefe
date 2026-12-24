from __future__ import annotations

FOLGA_S = 1.0
DANO_MIN = 0.005


def consertados(antes: dict[str, float], depois: dict[str, float]) -> list[str]:
    return [k for k, v in antes.items() if v >= DANO_MIN and v - depois.get(k, v) >= v * 0.5]


def servicos(total: float, tanque: tuple[float, float] | None, pneus: int, troca_s: float,
             partes: list[str]) -> dict[str, list]:
    out: dict[str, list] = {}
    fim_tanque = 0.0
    if tanque:
        fim_tanque = min(tanque[1], total)
        out["combustivel"] = [round(tanque[0], 1), round(fim_tanque, 1), False]
    resto = total - fim_tanque
    if pneus:
        troca = min(troca_s, total)
        if not partes:
            depois = tanque is not None and resto >= 0.7 * troca_s and total > 1.4 * troca_s
            if depois:
                out["pneus"] = [round(fim_tanque, 1), round(total, 1), False]
            elif resto > FOLGA_S:
                out["pneus"] = [0.0, round(total, 1), False]
            else:
                out["pneus"] = [0.0, round(troca, 1), True]
        else:
            out["pneus"] = [0.0, round(troca, 1), True]
    if partes:
        ini = max(fim_tanque, out["pneus"][1] if "pneus" in out else 0.0)
        out["conserto"] = [round(min(ini, total), 1), round(total, 1), "pneus" in out]
    return out
