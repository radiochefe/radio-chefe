from __future__ import annotations

from functools import lru_cache
from pathlib import Path

PILOTOS_IA = Path(__file__).resolve().parents[2] / "rules" / "games" / "ams2_pilotos_ia.txt"
MAIORIA = 0.5
PAUSA = "pausa"
CARRO_IA = "ia"
COM_PAIS = "pais"
SEM_PAIS = "sem_pais"
MARCA_IA = " (ai)"
PARTE_ONLINE = 0.25
FORA = ("safety car",)


@lru_cache(maxsize=1)
def pilotos_ia() -> frozenset[str]:
    try:
        linhas = PILOTOS_IA.read_text(encoding="utf-8").splitlines()
    except OSError:
        return frozenset()
    return frozenset(x.strip().lower() for x in linhas if x.strip() and not x.startswith("#"))


def _rivais(classificacao: list[dict]) -> list[str]:
    return [str(x.get("nome") or "").strip().lower().removesuffix(MARCA_IA) for x in classificacao
            if not x.get("voce") and x.get("nome") and not str(x["nome"]).lower().startswith(FORA)]


def seu_nome(classificacao: list[dict]) -> str:
    return next((str(x.get("nome") or "").strip().lower() for x in classificacao if x.get("voce")), "")


def pela_ia(classificacao: list[dict]) -> bool | None:
    rivais = _rivais(classificacao)
    if not rivais:
        return None
    ia = pilotos_ia()
    return sum(1 for n in rivais if n in ia) / len(rivais) >= MAIORIA


def modos(classificacoes: dict[str, list[dict]], provas: dict[str, str | None] | None = None,
          nick: str | None = None) -> dict[str, str]:
    provas = provas or {}
    nick = (nick or "").strip().lower()
    vistas = {sid: set((provas.get(sid) or "").split()) | ({CARRO_IA} if _tem_marca(cl) else set())
              for sid, cl in classificacoes.items()}
    votos: dict[str, list[int]] = {}
    for sid, cl in classificacoes.items():
        nome, gente = seu_nome(cl), _rivais_humanos(cl) or CARRO_IA in vistas[sid]
        if not nome:
            continue
        if COM_PAIS in vistas[sid]:
            votos.setdefault(nome, [0, 0])[1] += 1
        elif PAUSA in vistas[sid] or SEM_PAIS in vistas[sid]:
            votos.setdefault(nome, [0, 0])[0] += 1
        elif gente or pela_ia(cl):
            votos.setdefault(nome, [0, 0])[1 if gente else 0] += 1
    de_online = {n for n, (ia, on) in votos.items() if on >= PARTE_ONLINE * (ia + on)} | ({nick} if nick else set())
    de_ia = set(votos) - de_online
    dois_nomes = bool(de_ia and de_online)
    out = {}
    for sid, cl in classificacoes.items():
        modo = _modo(cl, vistas[sid], provas.get(sid) is not None, de_ia if dois_nomes else set(),
                     de_online if dois_nomes else set(), nick)
        if modo:
            out[sid] = modo
    return out


def _modo(cl: list[dict], vistas: set[str], olhou: bool, de_ia: set[str], de_online: set[str], nick: str) -> str | None:
    nome, gente = seu_nome(cl), _rivais_humanos(cl)
    if COM_PAIS in vistas:
        return "online"
    if SEM_PAIS in vistas:
        return "offline"
    if nome in de_online:
        return "online"
    if PAUSA in vistas:
        return "offline"
    if CARRO_IA in vistas:
        return "online"
    if nome in de_ia:
        return None if gente else "offline"
    if gente:
        return "online"
    ia = pela_ia(cl)
    if ia is None:
        return None
    if ia:
        return "offline" if nick and nome != nick else None
    return "online" if olhou and nome == nick else None


def _tem_marca(classificacao: list[dict]) -> bool:
    return any(str(x.get("nome") or "").lower().endswith(MARCA_IA) for x in classificacao)


def _rivais_humanos(classificacao: list[dict]) -> bool:
    return any(any(ch.isdigit() or ch in "_[]|" for ch in n) for n in _rivais(classificacao))
