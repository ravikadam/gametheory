"""gametheory — a light game-theory layer for multi-agent systems.

Agents publish action events; the library reduces them into outcome events
using a user-supplied payoff function. It sits on top of LangGraph/CrewAI/etc.
without importing them, and never owns the event loop — you drive it.
"""
from .core import Game, Session
from .replay import replay
from .transport import InMemoryTransport
from .types import Event, Outcome

__all__ = ["Game", "Session", "InMemoryTransport", "Event", "Outcome", "replay"]
