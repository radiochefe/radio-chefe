from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum


class Priority(IntEnum):
    EMERGENCIA = 0
    ALTA = 1
    NORMAL = 2
    BAIXA = 3


_UNS_UM = re.compile(r"\b([Uu])(?:ns (um)|mas (uma))\b")


def singular(texto: str) -> str:
    return _UNS_UM.sub(lambda m: m[1] + (m[2] or m[3])[1:], texto)


@dataclass(slots=True)
class Message:
    key: str
    text: str
    priority: Priority = Priority.NORMAL
    level: int = 3
    created: float = 0.0
    ttl: float = 30.0
    short_text: str | None = None
    still_valid: Callable[[], bool] | None = None
    post_race_ok: bool = False
    retries: int = 0
    radio_fx: bool = True
    fura_fila: bool = False
    na_disputa: bool = False

    ao_falar: Callable[[], None] | None = None

    def __post_init__(self) -> None:
        self.text = singular(self.text)

    @property
    def retried(self) -> bool:
        return self.retries > 0

    @property
    def expires_at(self) -> float:
        return self.created + self.ttl

    def is_valid(self, now: float) -> bool:
        if now > self.expires_at:
            return False
        if self.still_valid is not None:
            try:
                return bool(self.still_valid())
            except Exception:  # noqa: BLE001 - uma checagem com defeito não pode derrubar a fala
                return False
        return True
