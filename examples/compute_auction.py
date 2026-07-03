"""EXAMPLE 2 — Compute-task auction (reverse Vickrey / second-price, sealed bid).

Workers bid the price at which they will run a batch job on shared
infrastructure; a scheduler awards the job to the lowest bidder and pays it
the SECOND-lowest bid. Bids are submitted with scope="sealed", so no worker
sees a rival's bid before resolution.

Payoffs demonstrate transfers with no special API: the winner is paid
(positive), the scheduler pays (negative), everyone else gets 0.

Why truthful bidding is optimal: your bid only decides WHETHER you win, never
the price you are paid — so bidding your true cost is a dominant strategy.

Each worker here is a plain dict of bids, but it could just as well be a
CrewAI/LangGraph agent emitting its bid as an event: the agent computes a
number, the framework calls session.submit(worker, bid, scope="sealed").
"""
from gametheory import Game, InMemoryTransport, Session

WORKERS = ["worker-a", "worker-b", "worker-c"]
TRUE_COST = {"worker-a": 30.0, "worker-b": 40.0, "worker-c": 55.0}


def make_game():
    game = Game(
        players=WORKERS + ["scheduler"],
        actions=lambda player, bid: isinstance(bid, (int, float)) and bid >= 0,
        resolves_when=lambda actions: all(w in actions for w in WORKERS),
    )

    @game.payoff
    def second_price(bids):
        winner = min(WORKERS, key=lambda w: (bids[w], w))
        second = sorted(bids[w] for w in WORKERS)[1]  # clearing price
        payoffs = {w: 0.0 for w in WORKERS}
        payoffs[winner] = second - TRUE_COST[winner]  # paid the runner-up's bid
        payoffs["scheduler"] = -second                # the transfer's other side
        return payoffs

    return game


def run_auction(label, bids):
    session = Session(make_game(), transport=InMemoryTransport())
    for worker, bid in bids.items():
        session.submit(worker, bid, scope="sealed")  # sealed-bid: no peeking
    outcome = session.resolve()

    winner = min(WORKERS, key=lambda w: (outcome.actions[w], w))
    price = -outcome.payoffs["scheduler"]
    print(f"\n=== {label} ===")
    print(f"bids:           {bids}")
    print(f"winner:         {winner} (true cost {TRUE_COST[winner]})")
    print(f"clearing price: {price}")
    print(f"utilities:      {session.utilities}")


if __name__ == "__main__":
    # everyone bids their true cost: cheapest worker wins, earns an honest margin
    run_auction("truthful bids", dict(TRUE_COST))
    # worker-a pads its bid hoping for a better price: it just loses the job
    run_auction("worker-a overbids (45)", {"worker-a": 45.0, "worker-b": 40.0, "worker-c": 55.0})
    # worker-c lowballs below cost to grab the job: it wins and loses money
    run_auction("worker-c lowballs (25)", {"worker-a": 30.0, "worker-b": 40.0, "worker-c": 25.0})
