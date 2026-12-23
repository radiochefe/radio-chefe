from __future__ import annotations

from radiochefe.speech_out.message import Message, Priority
from radiochefe.speech_out.phrases import Phrases
from radiochefe.state.events import Event
from radiochefe.state.race_context import RaceContext


class Monitor:
    name = "monitor"

    def __init__(self, phrases: Phrases) -> None:
        self.phrases = phrases

    def reset(self) -> None:
        ...

    def on_tick(self, ctx: RaceContext, events: list[Event]) -> list[Message]:
        return []

    def msg(self, ctx: RaceContext, key: str, phrase: str, priority: Priority = Priority.NORMAL,
            level: int = 3, ttl: float = 30.0, **values) -> Message | None:
        text = self.phrases.montar(phrase, **values)
        if not text:
            return None
        return Message(key=f"{self.name}.{key}", text=text, priority=priority, level=level,
                       created=ctx.frame.t if ctx.frame else 0.0, ttl=ttl)

    @staticmethod
    def so_nesta_volta(ctx: RaceContext, m: Message | None) -> Message | None:
        if m is not None:
            volta = ctx.laps_completed
            m.still_valid = lambda: ctx.laps_completed == volta
        return m
