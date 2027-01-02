"""A process apart for the predictions, so that they never wait behind a test.

It asks for the tickets first, then works out the short chances. A new demand interrupts
a chance, which goes on afterwards from what is saved.
"""

import logging
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from dontstop.evaluation.passes import Passes
from dontstop.jobs.demand import Demand, DemandFlow
from dontstop.jobs.lane import Lane, why_not_saved
from dontstop.jobs.speeds import Speeds
from dontstop.jobs.store import SavedTest, TestStore
from dontstop.jobs.units import Scene
from dontstop.storage.database import Database

log = logging.getLogger(__name__)

CLOSED = "L'appli a été fermée avant la fin de ce calcul."


class Reserve:
    def __init__(
        self,
        database: Database,
        fingerprint: str | None,
        clock: Callable[[], datetime],
        start: Callable[[Lane, SavedTest], bool],
        scene: Callable[[Demand], Scene],
        record: Callable[..., None],
    ):
        """`start` gives a saved test to a lane, or says that it cannot be done any more.
        `scene` sets up the workers for a demand. `record` changes the state of a test, even
        if the disk cannot take it yet."""
        self.store = TestStore(database)
        self.database = database
        self.clock = clock
        self.lane = Lane(database, 1, fingerprint)
        self.demand: Demand | None = None
        """The latest demand of tickets."""
        self.brief: UUID | None = None
        """The chance that is being worked out."""
        self._start = start
        self._scene = scene
        self._record = record
        self._after = "waiting"
        """State of the current chance once it is interrupted."""
        self._look = True

    # Actions, all called while the supervisor is locked

    def begin(self) -> None:
        """Look at what the last session has left. Nothing goes on by itself."""
        for test in self.store.brief():
            if test.state != "stopped":
                self._record(test.id, state="stopped", cause=CLOSED)

    def ask(self, demand: Demand) -> None:
        """Ask for tickets. A demand that was still running is given up, even if all the
        tickets of the new one are there already."""
        self.cancel()
        self.demand = demand
        if not demand.over:
            self._halt("waiting")

    def cancel(self) -> None:
        """Give up the current demand. What is already saved stays."""
        if self.demand is not None and not self.demand.over:
            self.demand.state = "stopped"
            if self.brief is None:
                self._halt("waiting")

    def wake(self) -> None:
        """Look for a chance that waits."""
        self._look = True

    def stop(self, test: UUID) -> None:
        if test == self.brief:
            self._halt("stopped")
        else:
            self._record(test, state="stopped")

    def close(self) -> None:
        self.cancel()
        self._halt("stopped")

    def _halt(self, after: str) -> None:
        self._after = after
        if self.lane.flow is not None:
            self.lane.halt()

    # The thread of the supervisor

    def move_on(self, closing: bool) -> None:
        """End what is over, then start what comes next."""
        if self.lane.flow is not None:
            if not self.lane.over:
                return
            self._end()
        if closing:
            return
        if self.demand is not None and self.demand.state == "waiting":
            try:
                self._begin_demand(self.demand)
            except (sqlite3.Error, OSError) as error:
                log.exception("a demand could not start")
                self.demand.state, self.demand.cause = "failed", why_not_saved(error)
        elif self._look:
            self._look = False
            self._begin_chance()

    def _begin_chance(self) -> None:
        for test in self.store.brief():
            if test.state != "waiting":
                continue
            try:
                if self._start(self.lane, test):
                    self.brief, self._after = test.id, "waiting"
                    return
            except (sqlite3.Error, OSError) as error:
                log.exception("a chance could not start")
                self.lane.flow = None
                self._record(test.id, state="stopped", cause=why_not_saved(error))
                return

    def _begin_demand(self, demand: Demand) -> None:
        demand.state = "running"
        speeds = Speeds(self.database, demand.wish.model, demand.history.count)
        passage = Passes(self.database).first(1)[0]
        flow = DemandFlow(self.database, demand, passage, speeds, self.clock)
        self.lane.start(flow, self._scene(demand), demand.wish.game.name, demand.wish.model.name)

    def _end(self) -> None:
        lane, flow = self.lane, self.lane.flow
        finished = flow.over
        lane.finish()
        self._look = True
        problem = lane.problem
        if isinstance(flow, DemandFlow):
            demand = flow.demand
            if problem is not None and demand.state == "running":
                demand.state, demand.cause = "failed", problem
            elif demand.state == "running":
                demand.state = "done" if finished else "stopped"
            return
        test, self.brief = self.brief, None
        if problem is not None:
            self._record(test, state="stopped", cause=problem)
        elif finished:
            ended = datetime.now(UTC).isoformat()
            self._record(test, state="finished", cause=None, ended=ended)
        else:
            cause = CLOSED if self._after == "stopped" else None
            self._record(test, state=self._after, cause=cause)

    def interrupt(self, cause: str) -> None:
        """Give everything up after an unexpected error."""
        self.lane.dismiss()
        self.lane.flow = None
        if self.demand is not None and not self.demand.over:
            self.demand.state, self.demand.cause = "failed", cause
        if self.brief is not None:
            self._record(self.brief, state="stopped", cause=cause)
            self.brief = None
