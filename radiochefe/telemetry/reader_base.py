from __future__ import annotations

from typing import Protocol


class RawSource(Protocol):
    game: str

    def open(self) -> bool:
        ...

    def read_raw(self) -> bytes | None:
        ...

    def close(self) -> None:
        ...
