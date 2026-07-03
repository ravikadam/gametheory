"""replay(events) -> list[Outcome]: rebuild outcomes by folding an event log.

A pure fold — no transport, no strategies, no clock. For deterministic
strategies, replay(transport.events) equals the live session's history.
"""
from __future__ import annotations

from typing import Iterable

from .types import Event, Outcome


def replay(events: Iterable[Event]) -> list[Outcome]:
    outcomes: list[Outcome] = []
    standing: dict = {}   # latest action per player since the last resolution
    for event in events:
        if event.kind == "action":
            standing[event.player] = event.payload
        elif event.kind == "outcome":
            outcomes.append(
                Outcome(event.round, dict(standing), dict(event.payload["payoffs"]))
            )
            standing.clear()
    return outcomes
