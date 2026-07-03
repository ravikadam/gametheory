"""Core behavior: validation, resolution rules, repeated play, purity."""
import ast
import pathlib
import sys
import time

import pytest

import gametheory
from gametheory import Game, InMemoryTransport, Session
from gametheory.types import GameError, InvalidAction, NotResolved

PD_PAYOFFS = {
    ("cooperate", "cooperate"): (3, 3),
    ("cooperate", "defect"): (0, 5),
    ("defect", "cooperate"): (5, 0),
    ("defect", "defect"): (1, 1),
}


def pd_game(rounds=1):
    game = Game(players=["a", "b"], actions=["cooperate", "defect"], rounds=rounds)

    @game.payoff
    def score(actions):
        pa, pb = PD_PAYOFFS[(actions["a"], actions["b"])]
        return {"a": pa, "b": pb}

    return game


def test_submit_and_resolve():
    session = Session(pd_game())
    session.submit("a", "cooperate")
    session.submit("b", "defect")
    outcome = session.resolve()
    assert outcome.actions == {"a": "cooperate", "b": "defect"}
    assert outcome.payoffs == {"a": 0, "b": 5}
    assert session.history == [outcome]
    assert session.utilities == {"a": 0, "b": 5}


def test_invalid_action_rejected():
    session = Session(pd_game())
    with pytest.raises(InvalidAction):
        session.submit("a", "betray")
    with pytest.raises(InvalidAction):
        session.submit("nobody", "defect")


def test_action_validator_callable():
    game = Game(players=["a", "b"], actions=lambda p, x: isinstance(x, int) and x > 0)
    game.payoff(lambda actions: {p: 0.0 for p in actions})
    session = Session(game)
    session.submit("a", 3)
    with pytest.raises(InvalidAction):
        session.submit("a", -1)


def test_resolve_before_condition_raises():
    session = Session(pd_game())
    session.submit("a", "defect")
    with pytest.raises(NotResolved):
        session.resolve()  # all_acted not satisfied


def test_any_acted():
    game = Game(players=["a", "b"], actions=["x"], resolves_when="any_acted")
    game.payoff(lambda actions: {p: 1.0 for p in actions})
    session = Session(game)
    session.submit("a", "x")
    assert session.resolve().payoffs == {"a": 1.0}


def test_timeout_uses_deadline():
    game = Game(players=["a", "b"], actions=["x"], resolves_when="timeout")
    game.payoff(lambda actions: {p: 1.0 for p in actions})
    session = Session(game)
    session.submit("a", "x")
    with pytest.raises(NotResolved):
        session.resolve(deadline=time.time() + 60)  # deadline not reached
    outcome = session.resolve(deadline=time.time() - 1)  # already past
    assert outcome.actions == {"a": "x"}
    with pytest.raises(GameError):
        Session(game).resolve()  # timeout requires a deadline


def test_payoff_required():
    game = Game(players=["a"], actions=["x"], resolves_when="any_acted")
    session = Session(game)
    session.submit("a", "x")
    with pytest.raises(GameError):
        session.resolve()


def test_repeated_play_with_strategies():
    game = pd_game(rounds=5)

    @game.strategy("a", scope="sealed")
    def tit_for_tat(obs):
        return obs["history"][-1].actions["b"] if obs["history"] else "cooperate"

    @game.strategy("b", scope="sealed")
    def always_defect(obs):
        return "defect"

    session = Session(game)
    outcomes = session.run()
    assert len(outcomes) == 5
    assert session.history == outcomes
    # round 0: C/D -> (0, 5); rounds 1-4: D/D -> (1, 1) each
    assert session.utilities == {"a": 4, "b": 9}


def test_custom_predicate_and_final_round_resolution():
    # resolves only on "deal"; rounds run out -> final round resolves anyway
    game = Game(
        players=["a", "b"],
        actions=["deal", "haggle"],
        resolves_when=lambda actions: "deal" in actions.values(),
        rounds=3,
    )
    game.payoff(lambda actions: {p: (1.0 if a == "deal" else 0.0) for p, a in actions.items()})
    game.strategy("a")(lambda obs: "haggle")
    game.strategy("b")(lambda obs: "haggle")
    session = Session(game)
    assert session.step() is None
    assert session.step() is None
    outcome = session.step()  # final round: forced resolution
    assert outcome is not None
    assert outcome.round == 2
    assert outcome.payoffs == {"a": 0.0, "b": 0.0}


def test_public_api_surface():
    exported = {name for name in dir(gametheory) if not name.startswith("_")}
    expected = {"Game", "Session", "InMemoryTransport", "Event", "Outcome", "replay"}
    # submodules show up as attributes after import; check __all__ instead
    assert set(gametheory.__all__) == expected
    assert expected <= exported


def test_core_imports_stdlib_only():
    package_dir = pathlib.Path(gametheory.__file__).parent
    for module in ["types.py", "core.py", "transport.py", "replay.py", "__init__.py"]:
        tree = ast.parse((package_dir / module).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relative import: internal to the package
                    continue
                roots = [node.module.split(".")[0]]
            else:
                continue
            for root in roots:
                assert root in sys.stdlib_module_names, f"{module} imports {root}"
