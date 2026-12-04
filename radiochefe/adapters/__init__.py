from collections.abc import Callable

from radiochefe.telemetry.model import TelemetryFrame

Converter = Callable[[bytes, float], TelemetryFrame | None]


def get_converter(game: str) -> Converter:
    if game == "ams2":
        from radiochefe.adapters.ams2.adapter import convert_raw
        return convert_raw
    raise ValueError(f"jogo sem adaptador ainda: {game!r}")
