"""Game, Session, Referee — the synchronous core. Stdlib only.

Design: scoring is pure (Referee: data in, data out), driving is the caller's
job. A Session never starts loops or threads; it only reduces submitted
actions into outcomes and appends events to the transport it was given.
"""
from __future__ import annotations

import time
from typing import Callable

from .transport import InMemoryTransport, Transport
from .types import (
    Action,
    Event,
    GameError,
    InvalidAction,
    NotResolved,
    Outcome,
    Player,
    Scope,
)


class Game:
    """Pure game spec: players, action space, resolution rule, payoff.

    Holds no play state — many Sessions may share one Game concurrently.
    """

    def __init__(
        self,
        players: list[Player],
        actions,  # list of allowed actions, or Callable[[Player, Action], bool]
        resolves_when="all_acted",  # "all_acted" | "any_acted" | "timeout" | predicate
        rounds: int = 1,
    ) -> None:
        self.players = list(players)
        self.actions = actions
        self.resolves_when = resolves_when
        self.rounds = rounds
        self._payoff: Callable | None = None
        self._strategies: dict[Player, Callable] = {}
        self._strategy_scopes: dict[Player, Scope] = {}

    def payoff(self, fn: Callable) -> Callable:
        """Set the payoff function (dict[Player, Action] -> dict[Player, float]).

        Usable as a decorator or a direct call; required before resolution.
        """
        self._payoff = fn
        return fn

    def strategy(self, player: Player, scope: Scope = "public") -> Callable:
        """Decorator registering an autonomous strategy for `player`.

        `scope` is the scope the strategy's actions are submitted under.
        """
        def register(fn: Callable) -> Callable:
            self._strategies[player] = fn
            self._strategy_scopes[player] = scope
            return fn
        return register

    def validate(self, player: Player, action: Action) -> bool:
        if callable(self.actions):
            return bool(self.actions(player, action))
        return action in self.actions


class Referee:
    """Pure resolution logic: decides when a round resolves and scores it."""

    def __init__(self, game: Game) -> None:
        self.game = game

    def should_resolve(self, actions: dict, deadline: float | None = None) -> bool:
        rule = self.game.resolves_when
        if callable(rule):
            return bool(rule(dict(actions)))
        if rule == "all_acted":
            return all(p in actions for p in self.game.players)
        if rule == "any_acted":
            return bool(actions)
        if rule == "timeout":
            if deadline is None:
                raise GameError("resolves_when='timeout' requires resolve(deadline=...)")
            return time.time() >= deadline
        raise GameError(f"unknown resolves_when: {rule!r}")

    def score(self, actions: dict) -> dict:
        if self.game._payoff is None:
            raise GameError("no payoff set; call game.payoff(fn) first")
        return dict(self.game._payoff(dict(actions)))


class Session:
    """Drives one play-through of a game. All state lives on the instance.

    A session is a fold over its event log: submit/resolve append events to
    the transport, and replay(transport.events) rebuilds `history` exactly.

    Round semantics: actions stand (latest per player) until a round resolves.
    If a round passes without resolving, the round counter still advances and
    standing public actions stay visible — that is how a standing offer works
    in sequential games. The final round always resolves (rounds ran out).
    """

    def __init__(self, game: Game, transport: Transport | None = None) -> None:
        self.game = game
        self.transport = transport if transport is not None else InMemoryTransport()
        self.referee = Referee(game)
        self.round = 0
        self.history: list[Outcome] = []
        self.utilities: dict[Player, float] = {p: 0.0 for p in game.players}
        self._actions: dict[Player, Action] = {}   # standing actions since last resolve
        self._scopes: dict[Player, Scope] = {}
        self._acted_this_round: set[Player] = set()
        self._obs_history: list[Outcome] = []      # history with private actions redacted

    def submit(self, player: Player, action: Action, scope: Scope = "public") -> Event:
        """Validate an action and emit an ACTION event."""
        if player not in self.game.players:
            raise InvalidAction(f"unknown player: {player!r}")
        if not self.game.validate(player, action):
            raise InvalidAction(f"invalid action for {player!r}: {action!r}")
        self._actions[player] = action
        self._scopes[player] = scope
        self._acted_this_round.add(player)
        event = Event("action", self.round, player, action, scope)
        self.transport.publish(event)
        return event

    def resolve(self, deadline: float | None = None) -> Outcome:
        """Resolve standing actions into an Outcome and emit an OUTCOME event.

        Raises NotResolved if resolves_when is not yet satisfied.
        """
        if not self.referee.should_resolve(self._actions, deadline):
            raise NotResolved(f"round {self.round} is not resolvable yet")
        return self._resolve()

    def step(self, deadline: float | None = None) -> Outcome | None:
        """Ask each pending player's Strategy for an action, then try to resolve.

        Returns the round's Outcome, or None if the round did not resolve
        (the round counter advances either way).
        """
        for player in self.game.players:
            strategy = self.game._strategies.get(player)
            if strategy is None or player in self._acted_this_round:
                continue
            action = strategy(self._observe(player))
            self.submit(player, action, scope=self.game._strategy_scopes[player])
        last_round = self.round >= self.game.rounds - 1
        if last_round or self.referee.should_resolve(self._actions, deadline):
            return self._resolve()
        self.round += 1
        self._acted_this_round.clear()
        return None

    def run(self) -> list[Outcome]:
        """Loop step() until game.rounds rounds have been played."""
        outcomes = []
        while self.round < self.game.rounds:
            outcome = self.step()
            if outcome is not None:
                outcomes.append(outcome)
        return outcomes

    def _resolve(self) -> Outcome:
        actions = dict(self._actions)
        payoffs = self.referee.score(actions)
        outcome = Outcome(self.round, actions, payoffs)
        self.transport.publish(
            Event("outcome", self.round, None, {"actions": actions, "payoffs": payoffs})
        )
        self.history.append(outcome)
        self._obs_history.append(Outcome(
            self.round,
            {p: a for p, a in actions.items() if self._scopes.get(p, "public") != "private"},
            payoffs,
        ))
        for player, value in payoffs.items():
            self.utilities[player] = self.utilities.get(player, 0.0) + value
        self._actions.clear()
        self._scopes.clear()
        self._acted_this_round.clear()
        self.round += 1
        return outcome

    def _observe(self, player: Player) -> dict:
        """Build `player`'s Observation, enforcing scope.

        public: visible to everyone. sealed: hidden from other players until
        resolution (then revealed in the outcome). private: referee-only —
        redacted even from the history other players see.
        """
        visible = {
            p: a for p, a in self._actions.items()
            if p == player or self._scopes.get(p, "public") == "public"
        }
        return {
            "round": self.round,
            "history": list(self._obs_history),
            "visible_actions": visible,
            "self": player,
        }
