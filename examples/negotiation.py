"""EXAMPLE 1 — Bilateral negotiation (alternating offers).

buyer and seller split a surplus of 100 over up to 6 rounds. Offers are
public, so the responder sees the standing offer in its Observation and the
whole offer trajectory is visible on the transport. The buyer proposes on
even rounds, the seller on odd rounds. The game resolves when someone
accepts; if the rounds run out, the final round resolves with no acceptance
and both sides get 0 (breakdown cost).
"""
from gametheory import Game, InMemoryTransport, Session

SURPLUS = 100
ROUNDS = 6


def valid_action(player, action):
    if action in ("accept", "reject"):
        return True
    return (
        isinstance(action, tuple) and len(action) == 2
        and all(isinstance(x, (int, float)) and x >= 0 for x in action)
        and action[0] + action[1] == SURPLUS
    )


def split_surplus(actions):
    if "accept" not in actions.values():
        return {"buyer": 0.0, "seller": 0.0}  # breakdown: no deal, both get 0
    # the standing offer is the one proposal on the table when someone accepted
    offer = next(a for a in actions.values() if isinstance(a, tuple))
    return {"buyer": float(offer[0]), "seller": float(offer[1])}


def concession_strategy(me, other, start, step, floor):
    """Start greedy, concede a fixed step per round, accept if the standing
    offer beats what we would demand next round."""
    def demand(r):
        return max(start - step * r, floor)

    def strategy(obs):
        # swap for an LLM strategy here: the Observation carries the round,
        # the standing offer, and the full deal history — everything a model
        # needs to negotiate.
        r = obs["round"]
        offer = obs["visible_actions"].get(other)
        if isinstance(offer, tuple):
            my_share = offer[0] if me == "buyer" else offer[1]
            if my_share >= demand(r + 1):
                return "accept"
        my_turn_to_propose = (r % 2 == 0) == (me == "buyer")
        if my_turn_to_propose:
            d = demand(r)
            return (d, SURPLUS - d) if me == "buyer" else (SURPLUS - d, d)
        return "reject"
    return strategy


def negotiate(label, start, step, floor):
    game = Game(
        players=["buyer", "seller"],
        actions=valid_action,
        resolves_when=lambda actions: "accept" in actions.values(),
        rounds=ROUNDS,
    )
    game.payoff(split_surplus)
    game.strategy("buyer", scope="public")(
        concession_strategy("buyer", "seller", start, step, floor))
    game.strategy("seller", scope="public")(
        concession_strategy("seller", "buyer", start, step, floor))

    transport = InMemoryTransport()
    transport.subscribe(lambda ev: print(f"  r{ev.round} {ev.player}: {ev.payload}")
                        if ev.kind == "action" else None)

    print(f"\n=== {label} ===")
    session = Session(game, transport=transport)
    outcome = None
    while outcome is None and session.round < game.rounds:
        outcome = session.step()

    if "accept" in outcome.actions.values():
        print(f"deal in round {outcome.round}: payoffs {outcome.payoffs}")
    else:
        print(f"no deal after {ROUNDS} rounds: payoffs {outcome.payoffs}")
    print(f"utilities: {session.utilities}")


if __name__ == "__main__":
    # patient negotiators concede 10 per round and meet in the middle
    negotiate("patient negotiators", start=90, step=10, floor=50)
    # stubborn negotiators barely concede; the surplus is lost to breakdown
    negotiate("stubborn negotiators", start=95, step=2, floor=80)
