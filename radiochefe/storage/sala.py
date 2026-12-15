from __future__ import annotations

from functools import lru_cache
from pathlib import Path

PILOTOS_IA = Path(__file__).resolve().parents[2] / "rules" / "games" / "ams2_pilotos_ia.txt"
MAIORIA = 0.5
FORA = ("safety car",)


@lru_cache(maxsize=1)
def pilotos_ia() -> frozenset[str]:
    try:
        linhas = PILOTOS_IA.read_text(encoding="utf-8").splitlines()
    except OSError:
        return frozenset()
    return frozenset(x.strip().lower() for x in linhas if x.strip() and not x.startswith("#"))


def _rivais(classificacao: list[dict]) -> list[str]:
    return [str(x.get("nome") or "").strip().lower() for x in classificacao
            if not x.get("voce") and x.get("nome") and not str(x["nome"]).lower().startswith(FORA)]


def seu_nome(classificacao: list[dict]) -> str:
    return next((str(x.get("nome") or "").strip().lower() for x in classificacao if x.get("voce")), "")


def pela_ia(classificacao: list[dict]) -> bool | None:
    rivais = _rivais(classificacao)
    if not rivais:
        return None
    ia = pilotos_ia()
    return sum(1 for n in rivais if n in ia) / len(rivais) >= MAIORIA


def modos(classificacoes: dict[str, list[dict]]) -> dict[str, str]:
    pela = {sid: pela_ia(cl) for sid, cl in classificacoes.items()}
    nomes_offline = {seu_nome(classificacoes[sid]) for sid, ia in pela.items() if ia} - {""}
    nomes_online = {seu_nome(cl) for cl in classificacoes.values() if _rivais_humanos(cl)}
    so_offline = nomes_offline - nomes_online
    out = {}
    for sid, ia in pela.items():
        cl = classificacoes[sid]
        if ia or (seu_nome(cl) in so_offline and not _rivais_humanos(cl)):
            out[sid] = "offline"
        elif ia is False:
            out[sid] = "online"
    return out


def _rivais_humanos(classificacao: list[dict]) -> bool:
    return any(any(ch.isdigit() or ch in "_[]|" for ch in n) for n in _rivais(classificacao))
