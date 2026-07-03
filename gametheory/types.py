"""Core datatypes and extension-point signatures. Pure data, stdlib only."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

Player = str
Action = Any          # user-defined; validated against the game's action spec
Observation = dict    # what a strategy sees: {"round", "history", "visible_actions", "self"}

Payoff = Callable[[dict], dict]      # dict[Player, Action] -> dict[Player, float]
Strategy = Callable[[dict], Any]     # Observation -> Action

Scope = Literal["public", "private", "sealed"]


class GameError(Exception):
    """Base error for gametheory."""


class InvalidAction(GameError):
    """Raised by Session.submit when an action fails the game's action spec."""


class NotResolved(GameError):
    """Raised by Session.resolve when resolves_when is not yet satisfied."""


@dataclass(frozen=True)
class Event:
    """One entry in a session's log. A session is a fold over these."""
    kind: Literal["action", "outcome"]
    round: int
    player: Player | None
    payload: Any
    scope: Scope = "public"
    ts: float = field(default_factory=time.time)


@dataclass(frozen=True)
class Outcome:
    """The resolution of one round: who did what, and who got what."""
    round: int
    actions: dict
    payoffs: dict
