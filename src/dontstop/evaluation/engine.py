"""Play a setting over a history. Two ways to compute, one result.

When the law of the tickets is known, the engine draws the outcome of each ticket
directly, and works out the average return and the big wins exactly. Otherwise it plays
the real tickets that the model gives to each pass.
"""

from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from dontstop.catalog.choices import canonical
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game
from dontstop.catalog.laws import OutcomeLaw, SideLaw, TicketLaw
from dontstop.evaluation.calls import call_game, checked_law, checked_sides
from dontstop.evaluation.circle import sliding_sum
from dontstop.evaluation.planning import Play, draw_costs
from dontstop.evaluation.tally import (
    CHANCE_UNIT,
    OWN_UNIT,
    REGISTERS,
    Tally,
    count_brackets,
    register_couples,
)

BIG_WIN = 100_000
"""A big win, in cents, with a single ticket, code or side game."""
JACKPOT = 100_000_000
TICKETS = "tickets"
SIDE = "side"
RARE = 0.3
"""Below this chance of winning, jumping from one win to the next is faster."""
CELLS = 256
"""Ranges of a table that finds the outcome of an item at once, most of the time."""
CERTAIN = -800.0
"""Stands for the logarithm of 0, to keep the sums finite."""


type Laws = tuple[TicketLaw, ...]


@dataclass(frozen=True)
class Component:
    """Independent items of the same kind that a setting plays at each draw."""

    kind: str
    law: OutcomeLaw
    base: int
    """Items at every draw."""
    more: int = 0
    """Items added at the draws that get one more ticket."""

    def expected(self, values: np.ndarray) -> np.ndarray:
        """Average of a value given for each outcome, by draw."""
        return (self.law.probabilities * values).sum(axis=1)

    def at_least(self, amount: int) -> np.ndarray:
        """Chance of an outcome that pays at least this amount, by draw."""
        return self.expected(self.law.amounts >= amount)


@dataclass(frozen=True)
class Exact:
    """What is worked out instead of being simulated. It does not depend on any pass."""

    gains: dict[str, float]
    """Average cents won during a pass, apart for the tickets and each side game."""
    stakes: dict[str, int]
    values: dict[str, float]

    def value(self, indicator: str) -> float:
        if indicator == "return":
            return sum(self.gains.values()) / sum(self.stakes.values())
        return self.values[indicator]


def _rows_by_law(laws: list[TicketLaw]) -> dict[TicketLaw, np.ndarray]:
    """Gather the draws that follow the same law."""
    rows: dict[TicketLaw, list[int]] = {}
    for draw, law in enumerate(laws):
        rows.setdefault(law, []).append(draw)
    return {law: np.array(draws) for law, draws in rows.items()}


def _log_none(chance: np.ndarray) -> np.ndarray:
    """Logarithm of the chance that an event does not happen."""
    with np.errstate(divide="ignore"):
        return np.maximum(np.log1p(-np.minimum(chance, 1.0)), CERTAIN)


class _Setup:
    """What both ways to compute share: prices, and the winnings of the side games."""

    def __init__(self, game: Game, play: Play, history: Draws, without: Collection[str] = ()):
        self.game = game
        self.play = play
        self.history = history
        self.size = len(history)
        costs = draw_costs(game, play, history)
        self.costs = costs.trial(play)
        """What the trial that starts at each draw costs."""
        side = int(costs.side.sum()) * play.draws
        self.stakes = {TICKETS: int(self.costs.sum()) - side, SIDE: side}
        self.sides = [
            component for component in self._side_components() if component.kind not in without
        ]

    def _side_components(self) -> list[Component]:
        play = self.play
        bought = [count * play.combinations for count in (play.count, play.count + 1)]
        base, more = (self._side_laws(combinations) for combinations in bought)
        return [
            Component(side.key, side.law, side.count, other.count - side.count)
            for side, other in zip(base, more, strict=True)
        ]

    def _side_laws(self, combinations: int) -> tuple[SideLaw, ...]:
        game = self.game
        sides = call_game(game, game.side_law, self.play.setting, combinations, self.history)
        return checked_sides(game, sides, self.history)

    def items_per_draw(self, component: Component) -> int:
        """Count the items played at a draw during a pass, by all the trials."""
        return component.base * self.play.draws + component.more * self.play.extra

    def over_trials(self, base: np.ndarray, more: np.ndarray) -> np.ndarray:
        """Add up, for each trial, what its draws give with and without one more ticket."""
        play = self.play
        base = np.broadcast_to(base, (self.size,))
        more = np.broadcast_to(more, (self.size,))
        return sliding_sum(base, play.draws) + sliding_sum(more, play.extra)

    def own_counts(self, amounts: np.ndarray) -> list[np.ndarray]:
        """What the indicators of the game count for tickets that pay these amounts."""
        game = self.game
        return [
            np.asarray(call_game(game, indicator.count, amounts), dtype=float)
            for indicator in game.indicators
        ]


class KnownLaw(_Setup):
    """Plays a setting whose model describes the law of its tickets."""

    def __init__(
        self,
        game: Game,
        play: Play,
        laws: Laws | list[Laws],
        history: Draws,
        without: Collection[str] = (),
        known: dict | None = None,
    ):
        """`laws` holds one law for all the tickets, or one per typed ticket.

        It is a list of them, one per draw, when they depend on the history. `known` keeps
        the outcome laws of this history, to use them again at other stakes.
        """
        super().__init__(game, play, history, without)
        by_draw = laws if isinstance(laws, list) else [laws]
        slots = play.count if play.typed is not None else 1
        self.laws = [_rows_by_law([each[slot] for each in by_draw]) for slot in range(slots)]
        """For each ticket, or for all of them, its laws and the draws that follow each."""
        known = {} if known is None else known
        outcomes = [self._outcome_law(rows, known) for rows in self.laws]
        if play.typed is not None:
            self.tickets = [Component(TICKETS, law, 1) for law in outcomes]
        else:
            self.tickets = [Component(TICKETS, outcomes[0], play.count, 1 if play.extra else 0)]
        self.components = [*self.tickets, *self.sides]

    def _outcome_law(self, rows: dict[TicketLaw, np.ndarray], known: dict) -> OutcomeLaw:
        """Ask the game what tickets pay at each draw, from their law at this draw."""
        game, play = self.game, self.play
        options = canonical(dict(play.options))

        def ask(law: TicketLaw, draws: Draws) -> OutcomeLaw:
            answer = call_game(game, game.outcome_law, play.setting, law, draws)
            return checked_law(game, answer, draws)

        if len(rows) == 1:
            law = next(iter(rows))
            key = options, play.form, law
            if key not in known:
                known[key] = ask(law, self.history)
            return known[key]
        parts = [(places, ask(law, self.history.take(places))) for law, places in rows.items()]
        width = max(part.amounts.shape[1] for _, part in parts)
        whole = OutcomeLaw(
            np.zeros((self.size, width)),
            np.zeros((self.size, width), dtype=np.int64),
            np.zeros((self.size, width), dtype=np.int64),
        )
        for places, part in parts:
            filled = np.ix_(places, np.arange(part.amounts.shape[1]))
            whole.probabilities[filled] = part.probabilities
            whole.amounts[filled] = part.amounts
            whole.first_rank[filled] = part.first_rank
        return whole

    @cached_property
    def exact(self) -> Exact:
        gains: Counter = Counter()
        for component in self.components:
            average = component.expected(component.law.amounts)
            total = np.broadcast_to(average, (self.size,)).sum()
            gains[component.kind] += float(total) * self.items_per_draw(component)
        values = {"big_win": self._big_win(), "jackpot": self._jackpot()}
        for place, indicator in enumerate(self.game.indicators):
            values[f"own:{indicator.key}"] = self._own(place)
        return Exact(dict(gains), self.stakes, values)

    def _big_win(self) -> float:
        base = np.zeros(self.size)
        more = np.zeros(self.size)
        for component in self.components:
            none = _log_none(component.at_least(BIG_WIN))
            base = base + component.base * none
            more = more + component.more * none
        return float((-np.expm1(self.over_trials(base, more))).mean())

    def _jackpot(self) -> float:
        game, play = self.game, self.play

        def ask(tickets, draws: Draws) -> np.ndarray:
            return call_game(game, game.jackpot_probability, play.setting, tickets, draws)

        def chance(count: int) -> np.ndarray:
            if play.typed is not None:
                tickets = np.array(play.typed)[None]
                same = np.broadcast_to(tickets, (self.size, *tickets.shape[1:]))
                return ask(same, self.history)
            rows = self.laws[0]
            if len(rows) == 1:
                return ask((next(iter(rows)), count), self.history)
            found = np.empty(self.size)
            for law, places in rows.items():
                found[places] = ask((law, count), self.history.take(places))
            return found

        base = _log_none(chance(play.count))
        more = _log_none(chance(play.count + 1)) - base if play.extra else np.zeros(self.size)
        for side in self.sides:
            none = _log_none(side.at_least(JACKPOT))
            base = base + side.base * none
            more = more + side.more * none
        return float((-np.expm1(self.over_trials(base, more))).mean())

    def _own(self, place: int) -> float:
        """Average of what an indicator of the game counts, over the tickets played."""
        total = items = 0.0
        for component in self.tickets:
            counted = self.own_counts(component.law.amounts)[place]
            nothing = float(self.own_counts(np.zeros(1, dtype=np.int64))[place][0])
            average = component.expected(counted - nothing) + nothing
            played = self.items_per_draw(component)
            total += float(np.broadcast_to(average, (self.size,)).sum()) * played
            items += played * self.size
        return total / items

    @cached_property
    def _samplers(self) -> list[tuple[str, "_Sampler"]]:
        return [
            (component.kind, _Sampler(component, self.play, self.size))
            for component in self.components
            if self.items_per_draw(component)
        ]

    def gains(self, rng: np.random.Generator) -> np.ndarray:
        """Draw what each trial of a pass wins, in cents."""
        return sum(self._gains_by_kind(rng)[1:], start=np.zeros(self.size, dtype=np.int64))

    def _gains_by_kind(self, rng: np.random.Generator) -> list:
        totals: Counter = Counter()
        parts = []
        for kind, sampler in self._samplers:
            won = sampler.gains(rng)
            totals[kind] += int(won.sum())
            parts.append(won)
        return [totals, *parts]

    def run(self, rng: np.random.Generator) -> Tally:
        """Play one pass: a trial from each draw, with new tickets for each trial."""
        totals, *parts = self._gains_by_kind(rng)
        gains = sum(parts, start=np.zeros(self.size, dtype=np.int64))
        return Tally(
            trials=self.size,
            wins=int((gains > self.costs).sum()),
            brackets=count_brackets(gains, self.costs),
            gains=totals,
            stakes=Counter(self.stakes),
        )


class RealTickets(_Setup):
    """Plays a setting whose model does not describe its tickets."""

    def run(
        self, tickets: np.ndarray, with_more: np.ndarray | None, rng: np.random.Generator
    ) -> Tally:
        """Play one pass with the tickets of each draw, shape (draws, tickets, numbers).

        `with_more` holds the tickets of the draws that get one more.
        """
        base = self._pay(tickets)
        more = base if with_more is None else self._pay(with_more)
        trial = {
            name: self.over_trials(base[name], more[name] - base[name])
            for name in ("gains", "big", "none")
        }
        gains, big = trial["gains"], trial["big"]
        totals = Counter({TICKETS: int(gains.sum())})
        for side in self.sides:
            if self.items_per_draw(side):
                won, large = _Sampler(side, self.play, self.size).gains_and_big(rng)
                totals[side.kind] += int(won.sum())
                gains = gains + won
                big = big + large
        registers = np.zeros(REGISTERS, dtype=np.uint8)
        for played in (tickets, with_more):
            if played is not None:
                register_couples(played, registers)
        repeated = self.play.draws - self.play.extra, self.play.extra
        own = None
        if self.game.indicators:
            own = sum(
                np.round(each["own"] * OWN_UNIT).astype(np.int64) * times
                for each, times in zip((base, more), repeated, strict=True)
            )
        return Tally(
            trials=self.size,
            wins=int((gains > self.costs).sum()),
            brackets=count_brackets(gains, self.costs),
            gains=totals,
            stakes=Counter(self.stakes),
            big_trials=int((big > 0).sum()),
            big_wins=int(big.sum()),
            jackpot=int(np.round(-np.expm1(trial["none"]) * CHANCE_UNIT).astype(np.int64).sum()),
            tickets_played=self.play.tickets_per_trial * self.size,
            couples=self.size * self.play.count_at(0),
            registers=registers,
            own=own,
        )

    def _pay(self, tickets: np.ndarray) -> dict[str, np.ndarray]:
        """Pay the tickets, and add up what matters for each draw."""
        game, setting = self.game, self.play.setting
        paid, _ = call_game(game, game.payout, setting, tickets, self.history)
        chance = call_game(game, game.jackpot_probability, setting, tickets, self.history)
        combinations = tickets.shape[1] * self.play.combinations
        none = _log_none(chance)
        for side in self._side_laws(combinations):
            law = side.law
            large = np.where(law.amounts >= JACKPOT, law.probabilities, 0).sum(axis=1)
            none = none + side.count * _log_none(large)
        return {
            "gains": paid.sum(axis=1),
            "big": (paid >= BIG_WIN).sum(axis=1),
            "none": none,
            "own": np.array([counted.sum() for counted in self.own_counts(paid)]),
        }


def _different_rows(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return the different rows of an array, and which one each row is."""
    weights = np.random.default_rng(0).random(values.shape[1])
    _, first, which = np.unique(values @ weights, return_index=True, return_inverse=True)
    rows = values[first]
    if (rows[which] == values).all():
        return rows, which
    return values, np.arange(len(values))


class _Sampler:
    """Draws the winnings of the items of a component for all the trials of a pass."""

    def __init__(self, component: Component, play: Play, size: int):
        law = component.law
        self.size = size
        self.play = play
        self.component = component
        self.slots = component.base * play.draws + component.more * play.extra
        """Items played during a trial."""
        self.rows, self.kinds = law.amounts.shape
        self.sure: np.ndarray | None = None
        if ((law.probabilities == 0) | (law.probabilities == 1)).all():
            # Nothing is random, as with a typed ticket: no need to draw anything.
            won = np.where(law.probabilities == 1, law.amounts, 0).sum(axis=1)
            self.sure = np.broadcast_to(won, (size,))
            return
        self.amounts = law.amounts.ravel()
        # Many draws share the same chances, and only differ by what they pay.
        chances, self.law_of = _different_rows(law.probabilities)
        below = np.cumsum(chances, axis=1)
        self.chance = min(float(below[:, -1].max()), 1.0)
        # All the laws in one sorted table: the outcomes of law number n lie in [2n, 2n + 1].
        self.below = (np.minimum(below, 1.0) + 2 * np.arange(len(below))[:, None]).ravel()
        # Outcome of each small range of levels, or -1 where two outcomes share a range.
        edges = np.arange(CELLS + 1) / CELLS * self.chance
        reached = (below[:, :, None] <= edges).sum(axis=1)
        alone = reached[:, :-1] == reached[:, 1:]
        self.cells = np.where(alone, reached[:, :-1], -1).astype(np.int32).ravel()

    def gains(self, rng: np.random.Generator) -> np.ndarray:
        return self._add(rng, False)[0]

    def gains_and_big(self, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
        """Return the cents won by each trial, and its count of big wins."""
        return self._add(rng, True)

    def _add(self, rng: np.random.Generator, big: bool):
        component, play = self.component, self.play
        if self.sure is not None:
            sums = [
                component.base * sliding_sum(values, play.draws)
                + component.more * sliding_sum(values, play.extra)
                for values in (self.sure, (self.sure >= BIG_WIN).astype(np.int64))
            ]
            return sums[0], sums[1]
        slots = self._winners(rng)
        # The slots are in order: those of each trial lie between two bounds.
        bounds = np.searchsorted(slots, np.arange(self.size + 1) * self.slots)
        trials = np.repeat(np.arange(self.size), np.diff(bounds))
        row: np.ndarray | int = 0
        if self.rows > 1:
            row = trials + self._offsets(slots - trials * self.slots)
            row -= self.size * (row >= self.size)
        outcome = self._outcomes(self.law_of[row], rng.random(len(slots)) * self.chance)
        kept = outcome < self.kinds
        place = row * self.kinds + outcome
        if not kept.all():
            trials, place = trials[kept], place[kept]
        won = self.amounts[place]
        totals = np.bincount(trials, weights=won, minlength=self.size).astype(np.int64)
        if not big:
            return totals, totals
        large = np.bincount(trials[won >= BIG_WIN], minlength=self.size)
        return totals, large

    def _outcomes(self, law: np.ndarray, level: np.ndarray) -> np.ndarray:
        """Find the outcome of each item. Past the last one of its law, it wins nothing."""
        cell = np.minimum((level * (CELLS / self.chance)).astype(np.int64), CELLS - 1)
        found = self.cells[law * CELLS + cell].astype(np.int64)
        unsure = np.flatnonzero(found < 0)
        if len(unsure):
            laws = np.broadcast_to(law, level.shape)[unsure]
            places = np.searchsorted(self.below, level[unsure] + 2 * laws, "right")
            found[unsure] = places - laws * self.kinds
        return found

    def _winners(self, rng: np.random.Generator) -> np.ndarray:
        """Pick the items that may win something, each with the highest chance of a draw."""
        total = self.size * self.slots
        if self.chance >= RARE:
            return np.flatnonzero(rng.random(total) < self.chance)
        # The items before the next win follow a geometric law: an exponential one, rounded.
        scale = -1 / np.log1p(-self.chance)
        average = total * self.chance
        block = int(average + 6 * np.sqrt(average) + 10)
        last = -1
        found = []
        while last < total:
            skipped = (rng.standard_exponential(block) * scale).astype(np.int64)
            places = last + np.cumsum(skipped + 1)
            found.append(places)
            last = int(places[-1])
        places = np.concatenate(found) if len(found) > 1 else found[0]
        return places[: np.searchsorted(places, total)]

    def _offsets(self, places: np.ndarray) -> np.ndarray:
        """Rank in its trial of the draw that each item is played at."""
        base, extra = self.component.base, self.play.extra
        full = base + self.component.more
        if extra == 0 or full == base:
            return places // base if base > 1 else places
        longer = extra * full
        if base == 0:
            return places // full
        return np.where(places < longer, places // full, extra + (places - longer) // base)
