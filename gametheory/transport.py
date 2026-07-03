"""Transport protocol + the in-process reference implementation.

The transport is the only impure seam: publish/subscribe do delivery, nothing
else in the core does I/O. Subscribers are referee-side observers (loggers,
UIs, bridges to a real bus) and receive every event regardless of scope;
player-facing visibility is enforced when Observations are built, not here.
"""
from __future__ import annotations

from typing import Callable, Protocol

from .types import Event


class Transport(Protocol):
    def publish(self, event: Event) -> None: ...
    def subscribe(self, handler: Callable[[Event], None]) -> None: ...


class InMemoryTransport:
    """Synchronous, in-process transport that also keeps the full event log.

    Delivery happens inline on publish — no threads, no queues, no loop.
    """

    def __init__(self) -> None:
        self.events: list[Event] = []
        self._handlers: list[Callable[[Event], None]] = []

    def publish(self, event: Event) -> None:
        self.events.append(event)
        for handler in list(self._handlers):
            handler(event)

    def subscribe(self, handler: Callable[[Event], None]) -> None:
        self._handlers.append(handler)
