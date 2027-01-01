"""Check a model before its first test: no memory of other calls, and an honest law.

A process plays several trials, and a trial goes back to the first draw after the last:
a model that remembered the draws it received would know the one it plays. And a model
that describes a wrong law would get exact results for tickets it never plays.
"""

import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import Form, Setting
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game
from dontstop.catalog.laws import TicketLaw
from dontstop.catalog.model import TYPED, Model
from dontstop.evaluation.calls import CallError, ask_law, ask_tickets, call_game
from dontstop.evaluation.model_data import DataView, Kept
from dontstop.evaluation.passes import Passage, derived_rng
from dontstop.evaluation.timeline import Timeline
from dontstop.storage import ids

COMPARED = 10
"""Draws at which a used model is compared with a new one."""
SAMPLED = 50
"""Draws at which the tickets are compared with their law."""
TICKETS = 20
"""Tickets asked for at each of these."""
SHORTEST = 1000
"""Draws of the fictional history, at least: a model may only remember after a while."""
SEED = 20270101

type Typed = Mapping[str, Sequence[Sequence[int]]]
type Laws = tuple[TicketLaw, ...]
type Answer = tuple[np.ndarray, Laws | None]

MEMORY_PROBLEM = (
    "donne des grilles ou une loi qui dépendent de ses appels précédents, du test, ou d'un "
    "hasard qui ne vient pas de la graine du passage"
)
LAW_PROBLEM = "déclare une loi que ses grilles contredisent"


def fictional_histories(game: Game, history: Draws) -> tuple[Timeline, Timeline]:
    """Make up two histories whose draws have the same UUIDs, as after a correction."""
    size = max(SHORTEST, len(history))
    made = [
        call_game(game, game.redraw, history, size, derived_rng(SEED, "check", number))
        for number in range(2)
    ]
    first, second = (Timeline.made_up(game.key, draws, SEED, None) for draws in made)
    return first, second


class CheckData:
    """Data of the model during the check, kept in memory."""

    def __init__(self, test: UUID, typed: Typed):
        self.rows = [
            Kept.typed([list(ticket) for ticket in tickets], "", test, f"{TYPED} {form}")
            for form, tickets in typed.items()
        ]

    def view(self, model: Model, timeline: Timeline, index: int) -> DataView:
        return DataView(model, timeline, index, self._find)

    def _find(self, model: Model, element: UUID, name: str) -> list[Kept]:
        return [row for row in self.rows if (row.element, row.name) == (element, name)]


@dataclass(frozen=True)
class Question:
    """One call to a model, with everything that it may depend on."""

    game: Game
    timeline: Timeline
    index: int
    form: Form
    parameters: Setting
    count: int
    passage: Passage
    typed: Typed
    test: UUID = field(default_factory=ids.new)

    def answer(self, model: Model, data: CheckData | None = None) -> Answer:
        """Ask for tickets, and for their law if the model describes one."""
        data = CheckData(self.test, self.typed) if data is None else data
        view = data.view(model, self.timeline, self.index)
        tickets = ask_tickets(
            model,
            self.game,
            self.form,
            self.parameters,
            self.count,
            self.passage,
            self.timeline,
            self.index,
            self.test,
            view,
        )
        data.rows += view.pending
        laws = None
        if model.declares_law:
            view = data.view(model, self.timeline, self.index)
            laws = ask_law(
                model,
                self.game,
                self.form,
                self.parameters,
                self.timeline,
                self.index,
                self.test,
                view,
            )
            data.rows += view.pending
        return tickets, laws


@dataclass
class ModelCheck:
    """Check of a model for one form of ticket and one set of parameters."""

    game: Game
    model: Model
    form: Form
    parameters: Setting
    other_forms: Sequence[Form]
    other_parameters: Sequence[Setting]
    histories: tuple[Timeline, Timeline]
    typed: Typed
    fresh: Callable[[Question], Answer]
    """Answer a question with a model that nobody has called yet."""
    skipped: set[str] = field(default_factory=set)
    """Steps left out because the model fails there: they say nothing about this form."""
    on_step: Callable[[str], None] = lambda step: None
    """Called before each step that may be skipped, with its name, and "" after it."""

    def _passage(self, number: int) -> Passage:
        return Passage(ids.made_up_draw("check", SEED, number, 0), number, SEED + number)

    def question(self, index: int, count: int) -> Question:
        return Question(
            self.game,
            self.histories[0],
            index,
            self.form,
            self.parameters,
            count,
            self._passage(1),
            self.typed,
        )

    def _count(self, wanted: int, form: Form) -> int:
        """Tickets to ask for: no more than what was typed, for a model that plays them."""
        if not self.model.typed_tickets:
            return wanted
        return min(wanted, len(self.typed.get(form.key, ())))

    def compare(self, place: int) -> bool:
        """Tell if a used model answers like a new one, at one of the compared draws."""
        size = len(self.histories[0])
        index = place * (size - 2) // (COMPARED - 1)
        question = self.question(index, self._count(3, self.form))
        data = CheckData(question.test, self.typed)
        for step, changed in self._changes(question):
            if step in self.skipped:
                continue
            self.on_step(step)
            try:
                changed.answer(self.model, data)
            except CallError as error:
                if not step or error.culprit != "model":
                    raise
                self.skipped.add(step)
            finally:
                self.on_step("")
        used = question.answer(self.model, data)
        new = self.fresh(replace(question, test=ids.new()))
        return bool(np.array_equal(used[0], new[0])) and used[1] == new[1]

    def _changes(self, question: Question) -> Iterable[tuple[str, Question]]:
        """List calls that differ by a single thing. Only some of them may be skipped."""
        last = len(self.histories[0]) - 1
        yield "", replace(question, index=last)
        if question.index > 0:
            yield "", replace(question, index=question.index - 1)
        yield "", replace(question, timeline=self.histories[1])
        for form in self.other_forms:
            if form != self.form and (count := self._count(3, form)):
                yield f"form {form.key}", replace(question, form=form, count=count)
                break
        for parameters in self.other_parameters:
            if parameters != self.parameters:
                yield (
                    f"parameters {sorted(parameters.items())}",
                    replace(question, parameters=parameters),
                )
                break
        if (count := self._count(5, self.form)) != question.count:
            yield "", replace(question, count=count)
        yield "", replace(question, passage=self._passage(2))

    def sample(self, place: int) -> Answer:
        """Ask for the tickets that will be compared with their law, all from one pass."""
        index = place * (len(self.histories[0]) - 1) // (SAMPLED - 1)
        question = self.question(index, self._count(TICKETS, self.form))
        return question.answer(self.model)

    def problem(self, compared: Iterable[int] = range(COMPARED)) -> str | None:
        """Run the whole check, and say what is wrong with the model, if anything."""
        if not all(self.compare(place) for place in compared):
            return MEMORY_PROBLEM
        return self.law_problem()

    def law_problem(self) -> str | None:
        """Compare the tickets with the law that the model describes, if it does."""
        if not self.model.declares_law:
            return None
        answers = [self.sample(place) for place in range(SAMPLED)]
        return law_problem(self.form, [each[0] for each in answers], [each[1] for each in answers])


# The law

SIMULATED = 200
LIMIT = 5.5
"""Standard deviations beyond which chance alone has less than one in a million."""
RARE = 1e-7


def law_problem(
    form: Form, tickets: Sequence[np.ndarray], laws: Sequence[TicketLaw | Laws]
) -> str | None:
    """Tell if tickets clearly contradict the laws that were declared for them.

    Each draw comes with its tickets and its law. Tickets that look too much alike are
    wrong, and so are tickets that avoid each other: both are linked.
    """
    laws = [law if isinstance(law, tuple) else (law,) for law in laws]
    for picked, law in zip(tickets, laws, strict=True):
        per_ticket = law if len(law) > 1 or law[0].possible(form) == 1 else law * len(picked)
        for ticket, each in zip(picked.tolist(), per_ticket, strict=False):
            for pool, allowed in enumerate(each.allowed):
                if not set(ticket[form.columns(pool)]) <= set(allowed):
                    return LAW_PROBLEM
    if any(len(law) > 1 or law[0].possible(form) == 1 for law in laws):
        return None  # typed tickets: each one has a single possible choice, and it is right
    size = len(tickets[0])
    expected = _null(form, tuple(law[0] for law in laws), size)
    return LAW_PROBLEM if expected.contradicts(np.stack(tickets)) else None


@dataclass(frozen=True)
class _Null:
    """What independent tickets of the declared laws look like."""

    form: Form
    numbers: np.ndarray
    """Expected count of each number, over all the tickets."""
    pairs: np.ndarray
    repeated: float
    """Expected count of couples of identical tickets."""
    spread: dict[str, tuple[float, float]]
    """Average and standard deviation of each statistic."""

    def statistics(self, tickets: np.ndarray) -> dict[str, float]:
        """Sum up tickets, shape (draws, tickets, numbers), in a few statistics."""
        present = _indicators(self.form, tickets)
        draws, count, size = present.shape
        flat = present.reshape(draws * count, size)
        per_draw = present.sum(axis=1)
        together = flat.T @ flat
        above = np.triu_indices(size, 1)
        found = {"overlap": float((per_draw * (per_draw - 1)).sum())}
        found["numbers"] = _distance(per_draw.sum(axis=0), self.numbers)
        found["pairs"] = _distance(together[above], self.pairs[above])
        return found

    def contradicts(self, tickets: np.ndarray) -> bool:
        flat = tickets.reshape(-1, tickets.shape[2])
        _, same = np.unique(flat, axis=0, return_counts=True)
        if _poisson_tail(int((same * (same - 1) // 2).sum()), self.repeated) < RARE:
            return True
        found = self.statistics(tickets)
        for name, (mean, deviation) in self.spread.items():
            if deviation <= 1e-9 * max(mean, 1):
                continue
            if name == "overlap":
                gap = (found[name] - mean) / deviation
            else:
                # A sum of squares leans to the right: its cube root does not.
                shape = 2 * (mean / deviation) ** 2
                centre, width = 1 - 2 / (9 * shape), math.sqrt(2 / (9 * shape))
                gap = ((found[name] / mean) ** (1 / 3) - centre) / width
            if abs(gap) > LIMIT:
                return True
        return False


def _indicators(form: Form, tickets: np.ndarray) -> np.ndarray:
    """Turn tickets into rows with a 1 for each number that is picked."""
    draws, count, _ = tickets.shape
    size = sum(pool.size for pool in form.pools)
    present = np.zeros((draws * count, size), dtype=np.float32)
    rows = np.arange(draws * count)[:, None]
    flat, start = tickets.reshape(draws * count, -1).astype(np.int64), 0
    for place, pool in enumerate(form.pools):
        present[rows, flat[:, form.columns(place)] - pool.low + start] = 1
        start += pool.size
    return present.reshape(draws, count, size)


def _distance(found: np.ndarray, expected: np.ndarray) -> float:
    possible = expected > 0
    gap = found[possible] - expected[possible]
    return float((gap * gap / expected[possible]).sum())


@lru_cache(maxsize=32)
def _null(form: Form, laws: Laws, count: int) -> _Null:
    """Work out, then simulate, tickets that follow the laws."""
    size = sum(pool.size for pool in form.pools)
    numbers, pairs = np.zeros(size), np.zeros((size, size))
    for law in laws:
        one, two, start = np.zeros(size), np.zeros((size, size)), 0
        for pool, allowed, wanted in zip(form.pools, law.allowed, form.counts, strict=True):
            places = np.array(allowed) - pool.low + start
            one[places] = wanted / len(allowed)
            if len(allowed) > 1:
                share = wanted * (wanted - 1) / (len(allowed) * (len(allowed) - 1))
                two[np.ix_(places, places)] = share
            start += pool.size
        start = 0
        for pool in form.pools:
            inside = slice(start, start + pool.size)
            outside = np.ones(size, dtype=bool)
            outside[inside] = False
            two[inside, outside] = np.outer(one[inside], one[outside])
            start += pool.size
        numbers += count * one
        pairs += count * two
    total = count * len(laws)
    likeliest = max(1 / law.possible(form) for law in laws)
    null = _Null(form, numbers, pairs, total * (total - 1) / 2 * likeliest, {})
    rng = np.random.default_rng(SEED)
    found = [null.statistics(_follow(form, laws, count, rng)) for _ in range(SIMULATED)]
    spread = {
        name: (
            float(np.mean([each[name] for each in found])),
            float(np.std([each[name] for each in found], ddof=1)),
        )
        for name in found[0]
    }
    return replace(null, spread=spread)


def _follow(form: Form, laws: Laws, count: int, rng: np.random.Generator) -> np.ndarray:
    """Pick independent tickets that follow the law of each draw."""
    groups: dict[TicketLaw, list[int]] = {}
    for draw, law in enumerate(laws):
        groups.setdefault(law, []).append(draw)
    tickets = np.empty((len(laws), count, form.width), dtype=np.int64)
    for law, draws in groups.items():
        size = len(draws) * count
        parts = []
        for allowed, wanted in zip(law.allowed, form.counts, strict=True):
            keys = rng.random((size, len(allowed)), dtype=np.float32)
            order = keys.argpartition(wanted - 1, axis=1)[:, :wanted]
            parts.append(np.array(allowed)[order])
        tickets[draws] = np.hstack(parts).reshape(len(draws), count, form.width)
    return tickets


def _poisson_tail(seen: int, mean: float) -> float:
    """Chance to see at least this many rare events."""
    if seen <= mean:
        return 1.0
    if mean > 50:
        return math.erfc((seen - mean) / math.sqrt(2 * mean)) / 2
    below, term = 0.0, math.exp(-mean)
    for number in range(seen):
        below += term
        term *= mean / (number + 1)
    # Close to 1, the sum loses its precision: the first term bounds what is left.
    return max(1 - below, 0.0) if 1 - below > 1e-12 else term
