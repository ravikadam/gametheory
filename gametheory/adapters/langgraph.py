"""Thin LangGraph adapter. Install with: pip install 'gametheory[langgraph]'.

The mapping is deliberately small: a game player becomes a graph node that
submits its action as an event, and the referee becomes a node that resolves.
LangGraph invokes the nodes and owns the loop; the session only reduces.

The node factories below are plain callables and work without langgraph
installed — only build_graph() imports it (guarded).
"""
from __future__ import annotations

from ..core import Session
from ..types import Player, Scope


def player_node(session: Session, player: Player, scope: Scope = "public"):
    """Node fn: reads state["actions"][player] and submits it as an event.

    Swap the state lookup for an LLM/agent call to make the player autonomous.
    """
    def node(state: dict) -> dict:
        session.submit(player, state["actions"][player], scope=scope)
        return state
    return node


def outcome_node(session: Session):
    """Node fn: resolves the round and writes the Outcome into state."""
    def node(state: dict) -> dict:
        return {**state, "outcome": session.resolve()}
    return node


def build_graph(session: Session, scope: Scope = "sealed"):
    """Compile a StateGraph: one node per player in sequence, then resolution."""
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError as exc:  # guarded: core must not require langgraph
        raise ImportError(
            "the langgraph adapter requires langgraph; "
            "install with: pip install 'gametheory[langgraph]'"
        ) from exc

    graph = StateGraph(dict)
    previous = START
    for player in session.game.players:
        graph.add_node(player, player_node(session, player, scope))
        graph.add_edge(previous, player)
        previous = player
    graph.add_node("outcome", outcome_node(session))
    graph.add_edge(previous, "outcome")
    graph.add_edge("outcome", END)
    return graph.compile()
