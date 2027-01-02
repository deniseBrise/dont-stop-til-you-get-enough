"""What is left to compute, given out unit by unit, and put together when it comes back.

Everything that is done is saved as it goes. A flow can therefore be thrown away at any
time: another one, made from the database, goes on with the missing grains only.
"""

from collections import deque
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import Setting
from dontstop.catalog.model import Model
from dontstop.evaluation.answers import Answers, Chain, parameters_key
from dontstop.evaluation.calls import CallError
from dontstop.evaluation.margins import HISTORIES, margin_passes
from dontstop.evaluation.passes import Passage
from dontstop.evaluation.planning import Play
from dontstop.evaluation.tally import Tally
from dontstop.evaluation.timeline import Timeline
from dontstop.jobs.speeds import Speeds
from dontstop.jobs.units import (
    Answered,
    ChainUnit,
    CheckUnit,
    Facts,
    MarginUnit,
    PlayUnit,
    law_chain,
    ticket_chain,
)

UNIT_SECONDS = 2.0
"""Work to put in a unit. It never changes the results, only how often a worker reports."""
LOOK_AHEAD = 300
"""Settings that can wait for answers of the model while others are looked for."""
MOST_STEPS = 500
"""Settings looked at in a row before the app gets a chance to do something else."""

type Write = Callable[[object], None]
"""Something to save, given the connection of a transaction."""


@dataclass
class Partial:
    """What is done of a result, and what came back since the last save."""

    grains: set[int] = field(default_factory=set)
    tally: Tally = field(default_factory=Tally)
    facts: Facts | None = None
    samples: dict[int, np.ndarray] = field(default_factory=dict)

    def add(self, grains: Iterable[int], content) -> None:
        """Add what a worker sent: a tally with the facts, or results on one history."""
        self.grains.update(grains)
        if isinstance(content, tuple):
            tally, self.facts = content
            self.tally = Tally.total([self.tally, tally])
        else:
            (number,) = grains
            self.samples[number] = content


class Ledger(Protocol):
    """Where the results of a flow go: those of a test, or the chances of a prediction.

    The methods that save return what has to be written, for the next transaction.
    """

    def plays(self) -> Iterator[Play]:
        """What is not played yet."""

    def plays_without_margin(self) -> Iterator[tuple[Play, Tally]]:
        """What is played, but still needs its margins."""

    def partial(self, play: Play, margins: bool) -> Partial: ...

    def save_partial(self, play: Play, margins: bool, part: Partial) -> Write: ...

    def save_result(self, play: Play, whole: Partial) -> Write: ...

    def save_margins(self, play: Play, samples: np.ndarray) -> Write: ...

    def save_failure(self, play: Play, margins: bool, cause: str) -> Write: ...

    def save_check(self, unit: CheckUnit, grain: int, problem: str | None) -> Write: ...

    def begin(self) -> None:
        """Called at the start of each transaction."""

    def committed(self) -> None:
        """Called once a transaction has succeeded."""


@dataclass(eq=False)
class _ChainWork:
    """Answers of the model that are still missing for a history."""

    chain: Chain
    parameters: Setting
    passage: Passage | None
    made_up: int | None
    todo: deque[int]
    running: bool = False
    received: list[Answered] = field(default_factory=list)
    """Answers that are not saved yet."""
    waiting: list[tuple["_PlayWork", int]] = field(default_factory=list)
    """Grains that need the whole chain."""

    @property
    def player(self) -> tuple:
        """Only one process at a time plays a pass, in the order of the draws."""
        return self.passage.id if self.passage else self.chain.key, self.made_up

    @property
    def done(self) -> bool:
        return not (self.todo or self.running or self.received)


@dataclass(eq=False)
class _PlayWork:
    play: Play
    margins: bool
    whole: Partial
    median: float
    left: set[int]
    """Grains that have not come back yet."""
    ready: deque[int] = field(default_factory=deque)
    """Grains that can be given out."""
    needs: dict[int, int] = field(default_factory=dict)
    """How many chains each of the other grains is waiting for."""
    fresh: Partial = field(default_factory=Partial)
    """What came back since the last save."""
    over: bool = False


@dataclass(eq=False)
class Task:
    """A unit given to a worker."""

    unit: ChainUnit | PlayUnit | MarginUnit | CheckUnit
    work: "_ChainWork | _PlayWork | tuple[str, str]"
    left: set[int]
    """Grains that have not come back yet."""


class Flow:
    """The computation of a test, from the check of its model to its margins."""

    def __init__(
        self,
        ledger: Ledger,
        model: Model,
        timeline: Callable[[int | None], Timeline],
        passes: Sequence[Passage],
        answers: Answers,
        speeds: Speeds,
        test: UUID,
        played: int,
    ):
        """`timeline` gives the real history, or a made-up one by its number.

        The first `played` passes are those of the test. The margins may need others.
        """
        self.ledger = ledger
        self.model = model
        self.timeline = timeline
        self.passes = {passage.number: passage for passage in passes}
        self.answers = answers
        self.speeds = speeds
        self.test = test
        self.played = played
        self.phase = "check"
        self.urgent = False
        """Whether some work is only waiting for the next save."""
        self.skipped: set[str] = set()
        """Steps of the checks left out, as the model gets stuck there."""
        self._refused: dict[tuple[str, str], str] = {}
        """Forms of ticket and parameters that cannot be played, with the cause."""
        self._failed: dict[tuple[str, str, int], str] = {}
        """Questions that the model could not answer, whatever the pass and the draw."""
        self._abandoned: str | None = None
        self._checks: dict[tuple[str, str], tuple[CheckUnit, deque[int]]] = {}
        self._writes: list[Write] = []
        self._chains: dict[tuple[str, int | None], _ChainWork] = {}
        self._players: set[tuple] = set()
        self._works: dict[int, _PlayWork] = {}
        self._ready: deque[_PlayWork] = deque()
        self._running: set[Task] = set()
        self._stream: Iterator[tuple[Play, Tally | None]] = iter(())

    def add_checks(self, checks: Iterable[tuple[CheckUnit, str | None]]) -> None:
        """Check the model before anything else. Some checks may already have failed."""
        for unit, problem in checks:
            place = unit.form.key, parameters_key(unit.parameters)
            self._checks[place] = unit, deque(unit.grains)
            if problem:
                self.refuse(place, str(CallError("model", self.model.name, problem)))

    # Giving out work

    @property
    def over(self) -> bool:
        return self.phase == "over" and not self._writes

    def next_task(self) -> Task | None:
        """Return some work, or None if there is nothing to give out for now."""
        while self.phase != "over":
            if task := self._find():
                self._running.add(task)
                return task
            if self._running or self._works or self.urgent:
                return None
            if self._writes:
                # The next phase reads in the database what this one has done.
                self.urgent = True
                return None
            self._start_next_phase()
        return None

    def _start_next_phase(self) -> None:
        self._chains.clear()
        if self.phase == "check":
            self.phase = "play"
            self._stream = ((play, None) for play in self.ledger.plays())
        elif self.phase == "play":
            self.phase = "margins"
            self._stream = iter(self.ledger.plays_without_margin())
        else:
            self.phase = "over"

    def _find(self) -> Task | None:
        if self.phase == "check":
            return self._find_check()
        for _ in range(MOST_STEPS):
            if task := self._find_play() or self._find_chain():
                return task
            if len(self._works) >= LOOK_AHEAD:
                return None
            item = next(self._stream, None)
            if item is None:
                return None
            self._look_at(*item)
        self.urgent = True  # many settings in a row had nothing to compute: save them first
        return None

    def _find_check(self) -> Task | None:
        for key, (unit, todo) in self._checks.items():
            if todo and key not in self._refused:
                grain = todo.popleft()
                unit = replace(unit, grains=(grain,), skipped=frozenset(self.skipped))
                return Task(unit, key, {grain})
        return None

    def _find_play(self) -> Task | None:
        while self._ready:
            work = self._ready[0]
            if work.over or not work.ready:
                self._ready.popleft()
                continue
            grains = _take(work.ready, self.speeds.play(work.play, work.margins))
            if work.margins:
                unit = MarginUnit(work.play, grains, work.median)
            else:
                unit = PlayUnit(work.play, grains)
            return Task(unit, work, set(grains))
        return None

    def _find_chain(self) -> Task | None:
        for work in self._chains.values():
            if work.todo and work.player not in self._players:
                grains = _take(work.todo, self.speeds.answer(work.chain))
                work.running = True
                self._players.add(work.player)
                unit = ChainUnit(work.chain, work.parameters, work.passage, work.made_up, grains)
                return Task(unit, work, set(grains))
        return None

    def _look_at(self, play: Play, tally: Tally | None) -> None:
        """Take a setting in hand, and find out what it is waiting for."""
        margins = tally is not None
        if cause := self._known_problem(play):
            self._writes.append(self.ledger.save_failure(play, margins, cause))
            return
        whole = self.ledger.partial(play, margins)
        grains = range(HISTORIES) if margins else range(1, self.played + 1)
        left = [grain for grain in grains if grain not in whole.grains]
        work = _PlayWork(play, margins, whole, tally.median if margins else 0.0, set(left))
        for grain in left:
            missing = self._missing_chains(play, grain, margins)
            for chain in missing:
                chain.waiting.append((work, grain))
            if missing:
                work.needs[grain] = len(missing)
            else:
                work.ready.append(grain)
        if left:
            self._works[id(work)] = work
            self._ready.append(work)
        else:
            self._complete(work)

    def _known_problem(self, play: Play) -> str | None:
        """Say why a setting cannot be computed, if it is already known."""
        place = play.form.key, parameters_key(play.parameters)
        counts = [0] if self.model.declares_law else [play.count, play.count + 1]
        problems = [self._abandoned, self._refused.get(place)]
        problems += [self._failed.get((*place, count)) for count in counts[: 1 + bool(play.extra)]]
        return next((problem for problem in problems if problem), None)

    def _missing_chains(self, play: Play, grain: int, margins: bool) -> list[_ChainWork]:
        """Chains that a grain needs, and whose answers are not all saved."""
        made_up = grain if margins else None
        if self.model.declares_law:
            chain = law_chain(self.model, play, self.test)
            # A law that ignores the history is the same on the made-up ones.
            wanted = [(chain, None, None if chain.timeless else made_up)]
        else:
            numbers = range(1, margin_passes(False) + 1) if margins else [grain]
            counts = [play.count, play.count + 1] if play.extra else [play.count]
            wanted = [
                (
                    ticket_chain(self.model, play, count, self.passes[number], self.test),
                    self.passes[number],
                    made_up,
                )
                for number in numbers
                for count in counts
            ]
        works = [self._chain(play, *each) for each in wanted]
        return [work for work in works if not work.done]

    def _chain(
        self, play: Play, chain: Chain, passage: Passage | None, made_up: int | None
    ) -> _ChainWork:
        key = chain.key, made_up
        if key not in self._chains:
            timeline = self.timeline(made_up)
            known = self.answers.load(chain)
            todo = deque(
                index
                for index in range(chain.length(timeline))
                if chain.moment(timeline, index) not in known
            )
            self._chains[key] = _ChainWork(chain, play.parameters, passage, made_up, todo)
        return self._chains[key]

    # Taking results back

    def receive(self, task: Task, grains: tuple, content) -> None:
        """Take in what a worker has just done."""
        task.left.difference_update(grains)
        work = task.work
        if isinstance(work, _ChainWork):
            work.received.append(content)
            self.urgent |= not work.todo and not task.left
        elif isinstance(work, _PlayWork):
            if work.over:
                return
            work.left.difference_update(grains)
            work.whole.add(grains, content)
            work.fresh.add(grains, content)
            if not work.left:
                self._complete(work)
        else:
            (grain,) = grains
            self._writes.append(self.ledger.save_check(task.unit, grain, content))
            if content is not None:
                self.refuse(work, str(CallError("model", self.model.name, content)))

    def _complete(self, work: _PlayWork) -> None:
        work.over = True
        self._works.pop(id(work), None)
        if work.margins:
            samples = np.stack([work.whole.samples[number] for number in range(HISTORIES)])
            self._writes.append(self.ledger.save_margins(work.play, samples))
        else:
            self._writes.append(self.ledger.save_result(work.play, work.whole))

    def release(self, task: Task) -> None:
        """Forget a task whose worker has ended. What it has not done is to be given again."""
        self._running.discard(task)
        work = task.work
        left = [] if self.is_hopeless(task) else sorted(task.left, reverse=True)
        if isinstance(work, _ChainWork):
            work.todo.extendleft(left)
            work.running = False
            # Another process can only go on with this pass once everything is saved.
            self.urgent = True
        elif isinstance(work, _PlayWork):
            work.ready.extendleft(left)
            if left and not work.over:
                self._ready.append(work)
        else:
            self._checks[work][1].extendleft(left)

    def refuse(self, place: tuple[str, str], cause: str) -> None:
        """Leave out a form of ticket and its parameters, as the model failed its check."""
        self._refused[place] = cause

    def fail(self, task: Task, error: CallError) -> None:
        """Mark what depends on a failed answer, and nothing else."""
        work, cause = task.work, str(error)
        task.left.clear()
        if isinstance(work, _ChainWork):
            self._failed[work.chain.question] = cause
            for chain in self._chains.values():
                if chain.chain.question == work.chain.question:
                    chain.todo.clear()
            self._drop_hopeless()
        elif isinstance(work, _PlayWork):
            self._drop(work, cause)
        else:
            self.refuse(work, cause)

    def is_hopeless(self, task: Task) -> bool:
        """Tell if a task is useless, as what it is part of has failed meanwhile."""
        if isinstance(task.work, _ChainWork):
            return self._abandoned is not None or task.work.chain.question in self._failed
        if isinstance(task.work, _PlayWork):
            return task.work.over
        return task.work in self._refused

    def abandon(self, cause: str) -> None:
        """Give up everything that is left, without trying."""
        self._abandoned = cause
        for chain in self._chains.values():
            chain.todo.clear()
        for _, todo in self._checks.values():
            todo.clear()
        self._drop_hopeless()

    def _drop_hopeless(self) -> None:
        for work in list(self._works.values()):
            if cause := self._known_problem(work.play):
                self._drop(work, cause)

    def _drop(self, work: _PlayWork, cause: str) -> None:
        if not work.over:
            work.over = True
            self._works.pop(id(work), None)
            self._writes.append(self.ledger.save_failure(work.play, work.margins, cause))

    # Saving

    def save(self, connection) -> None:
        """Save everything that came back, in the transaction of the caller."""
        self.ledger.begin()
        for write in self._writes:
            write(connection)
        for work in self._works.values():
            if work.fresh.grains:
                self.ledger.save_partial(work.play, work.margins, work.fresh)(connection)
        for chain in self._chains.values():
            if chain.received:
                answers = [each.answer for each in chain.received]
                moments = [each.moment for each in chain.received]
                made_up = chain.made_up is not None
                self.answers.save(connection, chain.chain, made_up, moments, answers)
                kept = [row for each in chain.received for row in each.kept]
                self.answers.table.save(kept, connection)
        self.speeds.save(connection)

    def saved(self) -> None:
        """Go on with what was waiting for the transaction, once it has succeeded."""
        self.ledger.committed()
        self._writes.clear()
        self.urgent = False
        for work in self._works.values():
            if work.fresh.grains:
                work.fresh = Partial()
        self._players = {
            task.work.player for task in self._running if isinstance(task.work, _ChainWork)
        }
        for chain in self._chains.values():
            chain.received.clear()
            if chain.waiting and chain.done and chain.chain.question not in self._failed:
                for work, grain in chain.waiting:
                    work.needs[grain] -= 1
                    if not work.needs[grain]:
                        work.ready.append(grain)
                        self._ready.append(work)
                chain.waiting.clear()

    @property
    def fraction(self) -> float:
        """Add up what is done of the results in hand, as shares of a result."""
        works = list(self._works.values())
        total = 0.0
        for work in works:
            done = len(work.whole.grains)
            total += done / max(1, done + len(work.left))
        return total

    @property
    def anything_to_save(self) -> bool:
        return bool(
            self._writes
            or any(work.fresh.grains for work in self._works.values())
            or any(chain.received for chain in self._chains.values())
        )


def _take(todo: deque[int], seconds: float) -> tuple[int, ...]:
    """Take as many grains as a unit can hold. At least one, whatever its length."""
    count = max(1, min(len(todo), int(UNIT_SECONDS / max(seconds, 1e-9))))
    return tuple(todo.popleft() for _ in range(count))
