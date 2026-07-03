"""Smoke test of the core: iterated prisoner's dilemma.

Moves are submitted with scope="sealed", so neither player's Observation
shows the other's move before the round resolves — that is what makes the
game genuinely simultaneous.
"""
from gametheory import Game, InMemoryTransport, Session

pd = Game(players=["alice", "bob"], actions=["cooperate", "defect"], rounds=5)

PAYOFFS = {
    ("cooperate", "cooperate"): (3, 3),
    ("cooperate", "defect"): (0, 5),
    ("defect", "cooperate"): (5, 0),
    ("defect", "defect"): (1, 1),
}


@pd.payoff
def score(actions):
    a, b = PAYOFFS[(actions["alice"], actions["bob"])]
    return {"alice": a, "bob": b}


@pd.strategy("alice", scope="sealed")
def tit_for_tat(obs):
    if not obs["history"]:
        return "cooperate"
    return obs["history"][-1].actions["bob"]


@pd.strategy("bob", scope="sealed")
def always_defect(obs):
    return "defect"


if __name__ == "__main__":
    session = Session(pd, transport=InMemoryTransport())
    for outcome in session.run():
        print(f"round {outcome.round}: {outcome.actions} -> {outcome.payoffs}")
    print(f"totals after {pd.rounds} rounds: {session.utilities}")
