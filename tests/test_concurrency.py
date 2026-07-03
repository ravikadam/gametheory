"""Sessions are fully scoped: no module globals, no shared state. Many games
can run in one process — interleaved or on separate threads."""
import threading

from gametheory import Game, InMemoryTransport, Session


def pd(rounds=1):
    game = Game(players=["a", "b"], actions=["c", "d"], rounds=rounds)
    game.payoff(lambda actions: {
        "a": 3.0 if actions["a"] == "c" else 5.0,
        "b": 3.0 if actions["b"] == "c" else 5.0,
    })
    return game


def test_interleaved_sessions_do_not_share_state():
    game = pd()  # one shared spec, two independent sessions
    s1 = Session(game, transport=InMemoryTransport())
    s2 = Session(game, transport=InMemoryTransport())

    s1.submit("a", "c")
    s2.submit("a", "d")
    s1.submit("b", "c")
    s2.submit("b", "d")
    o1 = s1.resolve()
    o2 = s2.resolve()

    assert o1.actions == {"a": "c", "b": "c"}
    assert o2.actions == {"a": "d", "b": "d"}
    assert s1.utilities == {"a": 3.0, "b": 3.0}
    assert s2.utilities == {"a": 5.0, "b": 5.0}
    assert len(s1.transport.events) == 3  # 2 actions + 1 outcome each
    assert len(s2.transport.events) == 3


def test_threaded_sessions_stay_isolated():
    rounds = 50
    results = {}

    def play(name, action):
        game = pd(rounds=rounds)
        game.strategy("a")(lambda obs: action)
        game.strategy("b")(lambda obs: action)
        session = Session(game, transport=InMemoryTransport())
        session.run()
        results[name] = session

    threads = [
        threading.Thread(target=play, args=("coop", "c")),
        threading.Thread(target=play, args=("defect", "d")),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results["coop"].utilities == {"a": 150.0, "b": 150.0}
    assert results["defect"].utilities == {"a": 250.0, "b": 250.0}
    assert len(results["coop"].history) == rounds
    assert len(results["defect"].history) == rounds
