"""replay(events) is a pure fold over the log: for deterministic strategies
it must reproduce the live session's outcomes exactly."""
from gametheory import Game, InMemoryTransport, Session, replay


def test_replay_reproduces_repeated_game():
    game = Game(players=["a", "b"], actions=["c", "d"], rounds=4)
    game.payoff(lambda actions: {"a": 1.0 if actions["a"] == "c" else 2.0, "b": 0.5})
    game.strategy("a", scope="sealed")(lambda obs: "c" if obs["round"] % 2 == 0 else "d")
    game.strategy("b", scope="sealed")(lambda obs: "d")

    transport = InMemoryTransport()
    session = Session(game, transport=transport)
    session.run()

    assert replay(transport.events) == session.history


def test_replay_reproduces_multi_round_single_resolution():
    # negotiation-shaped: several rounds of standing actions, one outcome
    game = Game(
        players=["a", "b"],
        actions=lambda p, x: True,
        resolves_when=lambda actions: actions.get("b") == "accept",
        rounds=5,
    )
    game.payoff(lambda actions: {"a": 1.0, "b": 2.0})
    game.strategy("a")(lambda obs: f"offer-{obs['round']}")
    game.strategy("b")(lambda obs: "accept" if obs["round"] >= 2 else "counter")

    transport = InMemoryTransport()
    session = Session(game, transport=transport)
    outcome = None
    while outcome is None and session.round < game.rounds:
        outcome = session.step()

    replayed = replay(transport.events)
    assert replayed == session.history
    assert replayed[0].actions == {"a": "offer-2", "b": "accept"}


def test_replay_needs_no_transport_or_strategies():
    game = Game(players=["a", "b"], actions=["x"])
    game.payoff(lambda actions: {p: 1.0 for p in actions})
    transport = InMemoryTransport()
    session = Session(game, transport=transport)
    session.submit("a", "x")
    session.submit("b", "x")
    session.resolve()

    events = list(transport.events)  # a plain list of frozen dataclasses
    assert replay(events) == session.history
