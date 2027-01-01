"""The tickets of the next draws, asked to the model one draw after the other."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from dontstop.catalog.game import NextDraw
from dontstop.evaluation.answers import Chain, parameters_key
from dontstop.evaluation.calls import CallError
from dontstop.evaluation.model_data import ModelDataTable
from dontstop.evaluation.passes import Passage
from dontstop.history.store import HistoryVersion
from dontstop.jobs.flow import Task
from dontstop.jobs.speeds import Speeds
from dontstop.jobs.units import Answered, ChainUnit
from dontstop.predictions.store import PredictionStore
from dontstop.predictions.wish import Wish
from dontstop.storage.database import Database

LATE = "L'heure limite pour jouer est passée avant que les grilles soient prêtes."


@dataclass(eq=False)
class Demand:
    """What the user has asked for. It lasts until the app is closed; predictions stay."""

    wish: Wish
    draws: tuple[NextDraw, ...]
    """Draws without these tickets yet."""
    history: HistoryVersion
    count: int = 1
    """Draws that the user has asked for, those already predicted included."""
    chance_settled: bool = False
    """Whether the chance of winning that comes with this demand was started, or left aside."""
    state: Literal["waiting", "running", "done", "stopped", "failed"] = "waiting"
    cause: str | None = None

    @property
    def over(self) -> bool:
        return self.state in ("done", "stopped", "failed")


@dataclass(eq=False)
class DemandFlow:
    """Goes through a demand, and answers a lane as the flow of a test does."""

    database: Database
    demand: Demand
    passage: Passage
    speeds: Speeds
    clock: Callable[[], datetime]
    skipped: set[str] = field(default_factory=set)
    _next: int = 0
    _running: bool = False
    _received: list[tuple[int, Answered]] = field(default_factory=list)

    def next_task(self) -> Task | None:
        """Ask for the draws in order: if the model fails, the first ones are kept."""
        if self._running or self._received or self.over:
            return None
        wish = self.demand.wish
        chain = Chain(
            wish.game.key,
            wish.model.key,
            wish.model.fingerprint,
            wish.form,
            parameters_key(wish.parameters),
            wish.count,
            self.passage.id,
        )
        place = self.demand.history.count + self._next
        unit = ChainUnit(chain, wish.parameters, self.passage, None, (place,))
        self._running = True
        return Task(unit, "demand", {place})

    def receive(self, task: Task, grains: tuple, content: Answered) -> None:
        task.left.difference_update(grains)
        self._received.append((self._next, content))

    def release(self, task: Task) -> None:
        self._running = False
        if not task.left and not self.demand.over:
            self._next += 1

    def fail(self, task: Task, error: CallError) -> None:
        """Nothing is saved for this draw, nor asked for the next ones."""
        task.left.clear()
        self.demand.state, self.demand.cause = "failed", str(error)

    def abandon(self, cause: str) -> None:
        self.demand.state, self.demand.cause = "failed", cause

    def is_hopeless(self, task: Task) -> bool:
        return self.demand.over

    @property
    def over(self) -> bool:
        if self._received:
            return False
        return self.demand.over or self._next >= len(self.demand.draws)

    @property
    def urgent(self) -> bool:
        return bool(self._received)

    anything_to_save = urgent

    def save(self, connection) -> None:
        """Save the tickets that came back, if it is still time to play them."""
        demand = self.demand
        for place, answered in self._received:
            draw, now = demand.draws[place], self.clock()
            if now >= draw.deadline:
                demand.state, demand.cause = "failed", LATE
                break
            PredictionStore.save(
                connection, demand.wish, draw, answered.answer, demand.history, self.passage, now
            )
            ModelDataTable(self.database).save(answered.kept, connection)
        self.speeds.save(connection)

    def saved(self) -> None:
        self._received.clear()
