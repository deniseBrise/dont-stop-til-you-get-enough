"""The queue of the tests, run in the background by a single thread of the app."""

import atexit
import contextlib
import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from functools import cache
from multiprocessing.connection import wait
from uuid import UUID

from dontstop.catalog.catalog import Catalog
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.answers import Answers
from dontstop.evaluation.calls import CallError, call_game
from dontstop.evaluation.margins import margin_passes
from dontstop.evaluation.modelcheck import COMPARED
from dontstop.evaluation.passes import Passes
from dontstop.evaluation.planning import Planner
from dontstop.evaluation.timeline import Timeline
from dontstop.evaluation.trusted import is_trusted
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.history.store import Histories, HistoryVersion
from dontstop.jobs.definition import Definition
from dontstop.jobs.flow import Flow
from dontstop.jobs.lane import Lane
from dontstop.jobs.ledger import TestLedger, check_key, checked_grains
from dontstop.jobs.process import CONTEXT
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
        self._lane = Lane(database, cores, fingerprint)
        self._current: UUID | None = None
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
                    self.store.update(test.id, state="paused")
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
        self._poke()
        self._thread.join(10)
        self._lane.dismiss()
        self._thread = None

    def _poke(self) -> None:
        with contextlib.suppress(OSError):
            self._wake.send(None)

    def _run(self) -> None:
        while True:
            try:
                with self._lock:
                    self._lane.tick()
                    self._move_on()
                    if self._quitting and self._current is None:
                        return
                    busy = self._lane.flow is not None
                    connections = [*self._lane.connections, self._woken]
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
        if self._current is not None:
            self.store.update(self._current, state="paused", cause=cause)
            self._current = None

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
            if test == self._current:
                self._halt("stopped")
            else:
                saved = self.store.get(test)
                if saved is not None and saved.place is not None:
                    self._leave_queue(test, "stopped")
        self._poke()

    def resume(self, test: UUID) -> None:
        """Go on with a paused test, or put a stopped one at the end of the queue."""
        with self._lock:
            saved = self.store.get(test)
            if saved is None or not saved.can_resume or test == self._current:
                return
            if saved.state == "paused":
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
                    self.store.update(test.id, state="waiting", cause=None)
                    break
            self._look = True
        self._poke()

    def _release_queue(self) -> None:
        self._held.clear()
        self.held = False

    def _halt(self, after: str) -> None:
        self._after = after
        self._lane.halt()

    def _leave_queue(self, test: UUID, state: str, **values) -> None:
        self.store.update(
            test, state=state, place=None, ended=datetime.now(UTC).isoformat(), **values
        )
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
        if self._quitting or self.held or not self._look:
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
            self.store.update(test, state="paused", cause=lane.problem)
        elif after == "stopped":
            self._leave_queue(test, "stopped")
        else:
            self.store.update(test, state=after or "paused")

    def _begin(self, test: SavedTest) -> bool:
        """Start a test, and return False if it cannot be: the next one is then looked at."""
        game, model = self.catalog.game(test.game), self.catalog.model(test.model)
        if game is None or model is None:
            if test.begun:
                self._leave_queue(test.id, "stopped", lost=1, cause=GONE)
            else:
                left = test.results
                self._leave_queue(
                    test.id, "finished", lost=1, cause=GONE, settled=left, failed=left
                )
            return False
        if test.begun and not self._same_versions(test, game, model):
            self._leave_queue(test.id, "stopped", lost=1, cause=CHANGED)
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
        self._lane.start(flow, scene, game.name, model.name)
        self._current = test.id
        self.store.update(test.id, state="running", cause=None)
        return True

    @staticmethod
    def _same_versions(test: SavedTest, game: Game, model: Model) -> bool:
        now = ENGINE_VERSION, game.version, model.fingerprint
        return now == (test.engine, test.game_version, test.version)

    def _prepare(
        self, test: SavedTest, game: Game, model: Model
    ) -> tuple[SavedTest, list[Planner]]:
        """Bring a test that has not begun up to date, and list what it plays."""
        latest = self.histories.current(game.key)
        keeps_history = test.begun or test.replay_of is not None or latest is None
        version = self.histories.get(test.history) if keeps_history else latest
        planners = test.definition.planners(game, model, version.draws)
        if not test.begun:
            counts = count_plays(planners, test.definition.stakes)
            planned = test.results - test.failed
            lost = test.failed + max(0, planned - counts[1])
            self.store.refresh(test.id, game, model, version.id, counts, lost)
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
            if test.state == "finished" or test.lost or not test.begun:
                continue
            game, model = self.catalog.game(test.game), self.catalog.model(test.model)
            cause = GONE if game is None or model is None else None
            if cause is None and not self._same_versions(test, game, model):
                cause = CHANGED
            if cause is not None:
                self.store.update(test.id, state="stopped", place=None, lost=1, cause=cause)


def count_plays(planners: list[Planner], stakes: tuple[int, ...]) -> tuple[int, int]:
    """Count the settings and the results of a test."""
    counts = [planner.count(stakes) for planner in planners]
    return sum(settings for settings, _ in counts), sum(results for _, results in counts)
