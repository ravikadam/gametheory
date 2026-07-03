"""Scope rules: public is visible, sealed is hidden until resolution,
private is referee-only forever. Observations are tested through the public
surface (what a registered Strategy actually receives)."""
from gametheory import Game, Session


def make_game(rounds=1, resolves_when="all_acted"):
    game = Game(players=["a", "b"], actions=lambda p, x: True,
                resolves_when=resolves_when, rounds=rounds)
    game.payoff(lambda actions: {p: 0.0 for p in actions})
    return game


def observe_as(game, player, seen):
    """Register a capturing strategy for `player`."""
    @game.strategy(player)
    def capture(obs):
        seen.append(obs)
        return "noop"
    return capture


def test_public_action_visible_to_other_player():
    game = make_game()
    seen = []
    observe_as(game, "b", seen)
    session = Session(game)
    session.submit("a", "hello", scope="public")
    session.step()
    assert seen[0]["visible_actions"] == {"a": "hello"}
    assert seen[0]["self"] == "b"
    assert seen[0]["round"] == 0


def test_sealed_action_hidden_until_resolution_then_revealed():
    game = make_game()
    seen = []
    observe_as(game, "b", seen)
    session = Session(game)
    session.submit("a", "secret-bid", scope="sealed")
    outcome = session.step()
    # hidden from b's Observation before resolution...
    assert "a" not in seen[0]["visible_actions"]
    # ...but revealed in the outcome
    assert outcome.actions["a"] == "secret-bid"


def test_own_sealed_action_visible_to_self():
    game = make_game()
    session = Session(game)
    session.submit("a", "mine", scope="sealed")
    obs = session._observe("a")
    assert obs["visible_actions"] == {"a": "mine"}


def test_private_action_never_revealed_to_players():
    game = make_game(rounds=2)
    seen = []
    observe_as(game, "b", seen)
    session = Session(game)

    session.submit("a", "referee-only", scope="private")
    session.step()  # round 0 resolves (b's strategy acts, all_acted)

    session.submit("a", "round-two", scope="public")
    session.step()  # round 1: b observes again, with history

    round1_obs = seen[1]
    # a's private action is redacted from the history b sees...
    assert "a" not in round1_obs["history"][0].actions
    # ...but the referee-side history keeps it (payoff needed it)
    assert session.history[0].actions["a"] == "referee-only"
