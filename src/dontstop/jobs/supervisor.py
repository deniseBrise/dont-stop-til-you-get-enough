"""The queue of the tests, run in the background by a single thread of the app."""

import atexit
import contextlib
import logging
import sqlite3
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from functools import cache
from multiprocessing.connection import wait
from uuid import UUID

from dontstop.catalog.catalog import Catalog
from dontstop.catalog.game import Game, NextDraw
from dontstop.catalog.model import Model
from dontstop.evaluation.answers import Answers
from dontstop.evaluation.calls import CallError, call_game
from dontstop.evaluation.margins import margin_passes
from dontstop.evaluation.modelcheck import COMPARED
from dontstop.evaluation.passes import Passes
from dontstop.evaluation.planning import GameTable, Planner
from dontstop.evaluation.timeline import Timeline
from dontstop.evaluation.trusted import is_trusted
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.history.store import Histories, HistoryVersion
from dontstop.jobs.definition import Definition
from dontstop.jobs.demand import Demand
from dontstop.jobs.estimate import Estimate, estimate
from dontstop.jobs.flow import Flow
from dontstop.jobs.lane import Lane, why_not_saved
from dontstop.jobs.ledger import TestLedger, check_key, check_name, checked_grains
from dontstop.jobs.process import CONTEXT
from dontstop.jobs.reserve import Reserve
from dontstop.jobs.speeds import Speeds
from dontstop.jobs.store import SavedTest, TestStore
from dontstop.jobs.units import (
    LAW,
    CheckUnit,
    GameFile,
    ModelFile,
    Scene,
    made_up_history,
)
from dontstop.predictions.store import PredictionStore
from dontstop.predictions.wish import Wish
from dontstop.storage.database import Database

log = logging.getLogger(__name__)

GONE = (
    "Le fichier du jeu ou du modèle n'est plus proposé : ce test ne peut plus être repris. Ses "
    "résultats restent consultables."
)
CHANGED = (
    "Le moteur de calcul, le jeu ou le modèle a changé depuis le début de ce test : il ne peut "
    "plus être repris, pour ne pas mélanger deux calculs. Ses résultats restent consultables."
)
ABANDONED = (
    "Le moteur de calcul, le jeu ou le modèle a changé, ou n'est plus proposé : ce calcul est "
    "abandonné."
)
SHOWN = ("state", "cause", "place", "lost")
"""What a state that is not saved yet can change in a test."""
BRIEF = 10.0
"""Seconds under which the chance of a prediction is worked out without asking."""
CHANCE_PASSES = 100
SAVE_AGAIN = 1.0
"""Seconds between two attempts to save what the disk has refused."""


def game_file(game: Game) -> GameFile:
    package, _, name = type(game).__module__.rpartition(".")
    return GameFile(package, name)


def model_file(model: Model) -> ModelFile:
    package, _, name = type(model).__module__.rpartition(".")
    return ModelFile(package, name, model.file, model.source)


def timelines(game: Game, version: HistoryVersion) -> Callable[[int | None], Timeline]:
    @cache
    def timeline(number: int | None) -> Timeline:
        if number is None:
            return Timeline(game.key, version.draws, version.draw_ids)
        return made_up_history(game, version, number)

    return timeline


class Supervisor:
    def __init__(
        self,
        database: Database,
        catalog: Catalog,
        cores: int = 1,
        fingerprint: str | None = None,
        trusted: Callable[[str, str], bool] = is_trusted,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        """`trusted` tells which versions of the models need no check, by key and print."""
        self.database = database
        self.catalog = catalog
        self.trusted = trusted
        self.cores = cores
        self.store = TestStore(database)
        self.histories = Histories(database)
        self.held = False
        """Whether the queue waits for the user, after the app was closed or crashed."""
        self._held: set[UUID] = set()
        self.clock = clock
        self._lane = Lane(database, cores, fingerprint)
        self._reserve = Reserve(
            database, fingerprint, clock, self._start, self._scene_of, self._record
        )
        self._current: UUID | None = None
        self._unsaved: dict[UUID, dict] = {}
        """States that the disk could not take yet. No test starts before they are saved."""
        self._tried = 0.0
        self._after: str | None = None
        """State that the current test takes once its workers have stopped."""
        self._lock = threading.RLock()
        self._wake, self._woken = CONTEXT.Pipe()
        self._quitting = False
        self._look = True
        self._thread: threading.Thread | None = None

    # Life

    def start(self) -> None:
        """Look at the tests left by the last session, without resuming any of them."""
        with self._lock:
            for test in self.store.queue():
                if test.state == "running":
                    self._record(test.id, state="paused")
            self._reserve.begin()
            self._give_up_lost_tests()
            self._held = {test.id for test in self.store.queue()}
            self.held = bool(self._held)
        self._thread = threading.Thread(target=self._run, daemon=True, name="supervisor")
        self._thread.start()
        atexit.register(self.quit)

    def quit(self) -> None:
        """Pause the current test and end every process."""
        atexit.unregister(self.quit)
        if self._thread is None:
            return
        with self._lock:
            self._quitting = True
            if self._current is not None:
                self._halt("paused")
            self._reserve.close()
        self._poke()
        self._thread.join(10)
        self._lane.dismiss()
        self._reserve.lane.dismiss()
        self._thread = None

    def _poke(self) -> None:
        with contextlib.suppress(OSError):
            self._wake.send(None)

    def _run(self) -> None:
        while True:
            try:
                with self._lock:
                    lanes = self._lane, self._reserve.lane
                    for lane in lanes:
                        lane.tick()
                    if self._unsaved and time.monotonic() - self._tried > SAVE_AGAIN:
                        self._save_states()
                    self._move_on()
                    self._reserve.move_on(self._quitting)
                    busy = any(lane.flow is not None for lane in lanes)
                    if self._quitting and not busy:
                        return
                    connections = [each for lane in lanes for each in lane.connections]
                    connections.append(self._woken)
            except Exception:
                log.exception("the supervisor failed")
                with self._lock:
                    self._interrupt("Le calcul a rencontré une erreur imprévue.")
                continue
            for connection in wait(connections, 0.1 if busy else 1.0):
                if connection is self._woken:
                    self._woken.recv()

    def _interrupt(self, cause: str) -> None:
        """Pause the current test after an unexpected error."""
        self._lane.dismiss()
        self._lane.flow = None
        self._reserve.interrupt(cause)
        if self._current is not None:
            self._record(self._current, state="paused", cause=cause)
            self._current = None

    # States, even when the disk is full

    def _record(self, test: UUID, **values) -> None:
        """Change a test, now or as soon as the disk allows it."""
        # What was still waiting comes first: it must never undo what is newer.
        values = self._unsaved.pop(test, {}) | values
        try:
            self.store.update(test, **values)
        except (sqlite3.Error, OSError):
            log.exception("the state of a test could not be saved")
            self._unsaved[test] = values

    def _save_states(self) -> bool:
        """Try again to save the states that are only in memory, and tell if all of them are."""
        self._tried = time.monotonic()
        for test, values in list(self._unsaved.items()):
            try:
                self.store.update(test, **values)
            except (sqlite3.Error, OSError):
                return False
            del self._unsaved[test]
            self._look = True
            self._reserve.wake()
        return True

    def seen(self, test: SavedTest) -> SavedTest:
        """A test as it really is, even if the disk could not take its state yet."""
        values = self._unsaved.get(test.id, {})
        return replace(test, **{name: values[name] for name in SHOWN if name in values})

    # What the interface shows

    def progress(self, test: SavedTest) -> float:
        """Share of a test that is done, unfinished results included."""
        if not test.results:
            return 1.0
        done = test.computed + test.settled + (test.failed if not test.computed else 0)
        flow = self._lane.flow if test.id == self._current else None
        if test.id == self._reserve.brief:
            flow = self._reserve.lane.flow
        if flow is not None:
            done += flow.fraction
        return min(1.0, done / (2 * test.results))

    # Actions of the user

    def launch(
        self,
        game: Game,
        model: Model,
        definition: Definition,
        passes: int,
        history: HistoryVersion,
        replay_of: UUID | None = None,
    ) -> UUID:
        """Add a test to the queue."""
        planners = definition.planners(game, model, history.draws)
        counts = count_plays(planners, definition.stakes)
        with self._lock:
            test = self.store.create(game, model, definition, passes, history.id, counts, replay_of)
            self._look = True
        self._poke()
        return test

    def pause(self, test: UUID) -> None:
        """Pause the test that is running. It keeps its place, and holds the next ones."""
        with self._lock:
            if test == self._current:
                self._halt("paused")
        self._poke()

    def stop(self, test: UUID) -> None:
        """Take a test out of the queue. It can be resumed later."""
        with self._lock:
            saved = self.store.get(test)
            if test == self._current:
                self._halt("stopped")
            elif saved is not None and saved.kind == "brief" and saved.state != "finished":
                self._reserve.stop(test)
            elif saved is not None and saved.place is not None:
                self._leave_queue(test, "stopped")
        self._poke()

    def resume(self, test: UUID) -> None:
        """Go on with a paused test, or put a stopped one at the end of the queue."""
        with self._lock:
            if not self._save_states():
                return  # the disk is still full, and the test already says so
            saved = self.store.get(test)
            if saved is None or not saved.can_resume or test == self._current:
                return
            if saved.kind == "brief":
                self.store.update(test, state="waiting", cause=None)
                self._reserve.wake()
            elif saved.state == "paused":
                self.store.update(test, state="waiting", cause=None)
                self._release_queue()
            else:
                self.store.enqueue(test)
            self._look = True
        self._poke()

    def relaunch_queue(self) -> None:
        """Resume the tests that were in the queue when the app was closed."""
        with self._lock:
            self._release_queue()
            for test in self.store.queue():
                if test.state == "paused":
                    self._record(test.id, state="waiting", cause=None)
                    break
            self._look = True
        self._poke()

    # Predictions

    @property
    def demand(self) -> Demand | None:
        """The latest demand of tickets, whether it is over or not."""
        return self._reserve.demand

    def predict(self, wish: Wish, count: int) -> Demand:
        """Ask for the tickets of the next draws, apart from those that are already there.

        Raises a `CallError` if the game cannot tell its next draws.
        """
        history = self.histories.current(wish.game.key)
        draws = next_draws(wish.game, self.clock(), count)
        known = PredictionStore(self.database).coming(wish, [draw.day for draw in draws])
        now = history.id, ENGINE_VERSION, wish.game.version
        missing = tuple(
            draw for draw in draws if (found := known.get(draw.day)) is None or found.latest != now
        )
        demand = Demand(wish, missing, history, count)
        with self._lock:
            if missing:
                self._reserve.ask(demand)
            else:
                demand.state = "done"
                self._reserve.demand = demand
        self._poke()
        return demand

    def cancel_demand(self) -> None:
        with self._lock:
            self._reserve.cancel()
        self._poke()

    def find_chance(self, wish: Wish, draws: int) -> SavedTest | None:
        """The chance of winning over some draws, if it was worked out or is about to be."""
        history = self.histories.current(wish.game.key)
        found = self.store.chance(chance_of(wish, draws), history.id)
        if found is None or not self._same_versions(found, wish.game, wish.model):
            return None
        return None if found.lost else self.seen(found)

    def estimate_chance(self, wish: Wish, draws: int, table: GameTable) -> Estimate | None:
        """How long this chance would take, or None if the history is too short for it."""
        history = self.histories.current(wish.game.key)
        planners = chance_of(wish, draws).planners(wish.game, wish.model, history.draws, table)
        if not count_plays(planners, (0,))[1]:
            return None
        speeds = Speeds(self.database, wish.model, history.count)
        checks = count_checks(self.database, wish.game, wish.model, planners, (0,))
        return estimate(planners, (0,), CHANCE_PASSES, speeds, 1, checks)

    def compute_chance(self, wish: Wish, draws: int, brief: bool) -> UUID:
        """Work out this chance, apart if it is brief, otherwise after the tests.

        Two windows can ask for it at once: it is only worked out once.
        """
        history = self.histories.current(wish.game.key)
        with self._lock:
            found = self.find_chance(wish, draws)
            if found is not None:
                return found.id
            test = self.store.create(
                wish.game,
                wish.model,
                chance_of(wish, draws),
                CHANCE_PASSES,
                history.id,
                (1, 1),
                kind="brief" if brief else "chance",
            )
            self._look = True
            self._reserve.wake()
        self._poke()
        return test

    def _release_queue(self) -> None:
        self._held.clear()
        self.held = False

    def _halt(self, after: str) -> None:
        self._after = after
        self._lane.halt()

    def _leave_queue(self, test: UUID, state: str, **values) -> None:
        ended = datetime.now(UTC).isoformat()
        self._record(test, state=state, place=None, ended=ended, **values)
        self._held.discard(test)
        self.held = self.held and bool(self._held)
        self._look = True

    # The queue

    @property
    def current(self) -> UUID | None:
        return self._current

    def _move_on(self) -> None:
        """End the current test if it is over, then start the next one."""
        if self._current is not None:
            if not self._lane.over:
                return
            self._end_current()
        if self._unsaved or self._quitting or self.held or not self._look:
            return
        self._look = False
        queue = self.store.queue()
        if queue and queue[0].state != "paused":
            self._look = not self._begin(queue[0])

    def _end_current(self) -> None:
        test, lane = self._current, self._lane
        finished = lane.flow.over and lane.problem is None
        lane.finish()
        self._current, after, self._after = None, self._after, None
        if finished and lane.problem is None:
            self._leave_queue(test, "finished", cause=None)
        elif lane.problem is not None and after != "stopped":
            self._record(test, state="paused", cause=lane.problem)
        elif after == "stopped":
            self._leave_queue(test, "stopped")
        else:
            self._record(test, state=after or "paused")

    def _begin(self, test: SavedTest) -> bool:
        """Start a test, and return False if it cannot be: the next one is then looked at."""
        try:
            if not self._start(self._lane, test):
                return False
        except (sqlite3.Error, OSError) as error:
            log.exception("a test could not start")
            self._lane.flow = None
            self._record(test.id, state="paused", cause=why_not_saved(error))
            return True
        self._current = test.id
        return True

    def _start(self, lane: Lane, test: SavedTest) -> bool:
        """Give a test to a lane, if it can still be played with what is installed."""
        game, model = self.catalog.game(test.game), self.catalog.model(test.model)
        if game is None or model is None:
            if test.begun or test.kind != "test":
                cause = GONE if test.kind == "test" else ABANDONED
                self._leave_queue(test.id, "stopped", lost=1, cause=cause)
            else:
                left = test.results
                self._leave_queue(
                    test.id, "finished", lost=1, cause=GONE, settled=left, failed=left
                )
            return False
        fixed = test.begun or test.kind != "test"
        if fixed and not self._same_versions(test, game, model):
            cause = CHANGED if test.kind == "test" else ABANDONED
            self._leave_queue(test.id, "stopped", lost=1, cause=cause)
            return False
        try:
            test, planners = self._prepare(test, game, model)
            flow = self._flow(test, game, model, planners)
        except CallError as error:
            log.error("%s\n%s", error, error.detail)
            self._leave_queue(test.id, "stopped", cause=str(error))
            return False
        version = self.histories.get(test.history)
        scene = Scene(
            self.database.path,
            game_file(game),
            model_file(model),
            test.id,
            version.id,
            tuple(flow.passes.values()),
            test.indicators,
        )
        lane.start(flow, scene, game.name, model.name)
        self.store.update(test.id, state="running", cause=None)
        return True

    def _scene_of(self, demand: Demand) -> Scene:
        """Set up a worker that knows the draws to come."""
        wish = demand.wish
        return Scene(
            self.database.path,
            game_file(wish.game),
            model_file(wish.model),
            wish.test.id,
            demand.history.id,
            (),
            wish.test.indicators,
            tuple(draw.day for draw in demand.draws),
        )

    @staticmethod
    def _same_versions(test: SavedTest, game: Game, model: Model) -> bool:
        now = ENGINE_VERSION, game.version, model.fingerprint
        return now == (test.engine, test.game_version, test.version)

    def _prepare(
        self, test: SavedTest, game: Game, model: Model
    ) -> tuple[SavedTest, list[Planner]]:
        """Bring a test that has not begun up to date, and list what it plays."""
        if test.kind != "test":  # the chance of a prediction keeps its history
            version = self.histories.get(test.history)
            return test, test.definition.planners(game, model, version.draws)
        latest = self.histories.current(game.key)
        keeps_history = test.begun or test.replay_of is not None or latest is None
        version = self.histories.get(test.history) if keeps_history else latest
        planners = test.definition.planners(game, model, version.draws)
        if not test.begun:
            counts = count_plays(planners, test.definition.stakes)
            same = test.history == version.id and self._same_versions(test, game, model)
            # What has failed before the first trial is only worth something if nothing changed.
            failed = self.store.failures(test.id) if same else self.store.forget_failures(test.id)
            lost = max(0, test.results - counts[1])
            self.store.refresh(test.id, game, model, version.id, counts, lost, failed)
            test = self.store.get(test.id)
        return test, planners

    def _flow(self, test: SavedTest, game: Game, model: Model, planners: list[Planner]) -> Flow:
        version = self.histories.get(test.history)
        count = max(test.passes, margin_passes(model.declares_law))
        flow = Flow(
            TestLedger(self.database, test, planners),
            model,
            timelines(game, version),
            Passes(self.database).first(count),
            Answers(self.database),
            Speeds(self.database, model, version.count),
            test.id,
            test.passes,
        )
        flow.add_checks(self._checks(test, game, model, planners))
        return flow

    def _checks(
        self, test: SavedTest, game: Game, model: Model, planners: list[Planner]
    ) -> list[tuple[CheckUnit, str | None]]:
        """List the checks of the model that are not done, or that have failed."""
        if self.trusted(model.key, model.fingerprint):
            return []
        forms = {}
        for planner in planners:
            needed = planner.needed_tickets(test.definition.stakes)
            forms |= {key: form for key, (form, _) in needed.items()}
        every = {**forms, **self._other_forms(game, forms)}
        parameters = [each for planner in planners for each in planner.parameters]
        crossed = model.crossed_parameters(
            game,
            {line.key: [value.key for value in line.values] for line in model.parameters(game)},
        )
        checks = []
        for form in forms.values():
            for each in parameters:
                steps = (*range(COMPARED), LAW) if model.declares_law else tuple(range(COMPARED))
                unit = CheckUnit(
                    form,
                    each,
                    tuple(other for other in every.values() if other != form),
                    tuple(other for other in crossed if other != each),
                    dict(test.definition.typed),
                    frozenset(),
                    steps,
                )
                done, problem = checked_grains(self.database, check_key(test, unit))
                left = tuple(step for step in steps if step not in done)
                if problem or left:
                    checks.append((CheckUnit(**(vars(unit) | {"grains": left})), problem))
        return checks

    @staticmethod
    def _other_forms(game: Game, known: dict) -> dict:
        """Find another form of ticket, to check that the model tells them apart."""
        for setting in call_game(game, game.every_setting):
            if call_game(game, game.is_allowed, setting):
                form = call_game(game, game.form, setting).form
                if form.key not in known:
                    return {form.key: form}
        return {}

    def _give_up_lost_tests(self) -> None:
        """Tell which unfinished tests can never be resumed with what is installed."""
        for test in self.store.all():
            fixed = test.begun or test.kind != "test"
            if test.state == "finished" or test.lost or not fixed:
                continue
            game, model = self.catalog.game(test.game), self.catalog.model(test.model)
            cause = GONE if game is None or model is None else None
            if cause is None and not self._same_versions(test, game, model):
                cause = CHANGED
            if cause is not None:
                cause = cause if test.kind == "test" else ABANDONED
                self._record(test.id, state="stopped", place=None, lost=1, cause=cause)


def next_draws(game: Game, now: datetime, count: int) -> tuple[NextDraw, ...]:
    """Ask a game for its next draws."""
    return tuple(call_game(game, game.next_draws, now, count))


def chance_of(wish: Wish, draws: int) -> Definition:
    """What has to be played to know the chance of winning over some draws."""
    typed = {} if wish.typed is None else {wish.form.key: [list(each) for each in wish.typed]}
    return Definition(
        (0,),
        pairs=((wish.setting, wish.parameters),),
        typed=typed,
        chance=(draws, wish.count),
    )


def count_checks(
    database: Database, game: Game, model: Model, planners: list[Planner], stakes: Sequence[int]
) -> int:
    """Count the checks that a test of this model would have to run first."""
    if is_trusted(model.key, model.fingerprint):
        return 0
    versions = game.key, game.version, model.key, model.fingerprint
    left = 0
    for planner in planners:
        for form in planner.needed_tickets(stakes):
            for parameters in planner.parameters:
                done, problem = checked_grains(database, check_name(versions, form, parameters))
                left += not done and problem is None
    return left


def count_plays(planners: list[Planner], stakes: tuple[int, ...]) -> tuple[int, int]:
    """Count the settings and the results of a test."""
    counts = [planner.count(stakes) for planner in planners]
    return sum(settings for settings, _ in counts), sum(results for _, results in counts)
