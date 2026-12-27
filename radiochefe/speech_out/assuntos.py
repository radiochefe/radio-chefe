from __future__ import annotations

from radiochefe.speech_out.message import Message, Priority

ASSUNTOS: dict[str, tuple[str, ...]] = {
    "fala_combustivel": ("combustivel.", "economia."),
    "fala_estrategia": ("estrategia.",),
    "fala_pneus": ("pneus.",),
    "fala_clima": ("clima.",),
    "fala_rivais": ("rivais.",),
    "fala_ritmo": ("ritmo.",),
    "fala_tempos": ("tempos.",),
    "fala_curvas": ("curvas.",),
    "fala_treino": ("treino.",),
    "fala_campeonato": ("campeonato.",),
}
SEMPRE = ("estrategia.dano", "treino.invalida")


def desligados(settings) -> tuple[str, ...]:
    return tuple(p for chave, comecos in ASSUNTOS.items() if not getattr(settings, chave, True) for p in comecos)


def calado(m: Message, fora: tuple[str, ...]) -> bool:
    return bool(fora) and m.level > 1 and m.priority is not Priority.EMERGENCIA \
        and m.key.startswith(fora) and not m.key.startswith(SEMPRE)
