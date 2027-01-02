"""Workers that go through one flow at a time."""

import contextlib
import errno
import logging
import sqlite3
import time
from dataclasses import dataclass

from dontstop.evaluation.calls import CallError
from dontstop.jobs.flow import Flow, Task
from dontstop.jobs.process import Done, Failed, Grains, Stale, Worker
from dontstop.jobs.units import ChainUnit, MarginUnit, PlayUnit, Scene, Step, start_bench
from dontstop.storage.database import Database

log = logging.getLogger(__name__)

PATIENCE = 3.0
"""Seconds left to a grain once it is asked to stop. Its process is killed afterwards."""
SAVE_EVERY = 0.5
MOST_HANGS = 3
"""A model or a game stuck that many times in a test is not tried any more."""

DISK_FULL = (
    "Le disque est plein : les derniers calculs n'ont pas pu être enregistrés. Libérez de la "
    "place, puis reprenez."
)
CANNOT_SAVE = (
    "Les derniers calculs n'ont pas pu être enregistrés. Vérifiez le disque et le dossier de "
    "données, puis reprenez."
)
STALE = (
    "Des fichiers de l'appli ont changé depuis son démarrage. Quittez-la et relancez-la pour "
    "continuer."
)


@dataclass(eq=False)
class _Seat:
    """A worker, and what it is doing."""

    worker: Worker
    scene: Scene | None = None
    number: int = 0
    task: Task | None = None
    preparing: bool = False
    """Whether it is loading the scene."""
    step: str = ""
    """Step of a check that can be skipped if the model gets stuck there."""
    asked: float | None = None
    """When it was asked to stop."""

    @property
    def busy(self) -> bool:
        return self.preparing or self.task is not None


class Lane:
    def __init__(self, database: Database, size: int, fingerprint: str | None = None):
        self.database = database
        self.size = size
        self.fingerprint = fingerprint
        self.flow: Flow | None = None
        self.scene: Scene | None = None
        self.names = {"model": "", "game": ""}
        self.problem: str | None = None
        """Why the flow cannot go on, for a reason that is nobody's fault."""
        self.seats: list[_Seat] = []
        self.halting = False
        self._numbers = 0
        self._hangs = {"model": 0, "game": 0}
        self._crashes: dict[object, int] = {}
        self._saved = time.monotonic()

    def start(self, flow: Flow, scene: Scene, game: str, model: str) -> None:
        """Go through a flow. The names of its game and its model are for the messages."""
        self.flow, self.scene = flow, scene
        self.names = {"model": model, "game": game}
        self.problem, self.halting = None, False
        self._hangs = {"model": 0, "game": 0}
        self._crashes.clear()

    @property
    def connections(self) -> list:
        return [seat.worker.connection for seat in self.seats]

    @property
    def over(self) -> bool:
        """Whether nothing is left to do, or to wait for before stopping."""
        if self.flow is None:
            return True
        idle = not any(seat.busy for seat in self.seats)
        return idle and (self.halting or self.problem is not None or self.flow.over)

    def halt(self) -> None:
        """Give out nothing more, and ask the workers to stop after their grain."""
        self.halting = True
        now = time.monotonic()
        for seat in self.seats:
            if seat.busy and seat.asked is None:
                seat.asked = now
                seat.worker.shared.ask_to_stop()

    def finish(self) -> None:
        """Leave the flow, once it is over. What came back is saved."""
        self._save()
        self.flow = None

    def tick(self) -> None:
        """Take in the messages, look after the workers, save, and give out work."""
        for seat in list(self.seats):
            self._listen(seat)
        for seat in list(self.seats):
            self._watch(seat)
        if self.flow is None:
            return
        due = time.monotonic() - self._saved > SAVE_EVERY and self.flow.anything_to_save
        if self.flow.urgent or due:
            self._save()
        if self.problem is not None and not self.halting:
            self.halt()
        if not self.halting:
            self._give_out()

    # Messages

    def _listen(self, seat: _Seat) -> None:
        connection = seat.worker.connection
        try:
            while connection.poll():
                self._receive(seat, connection.recv())
        except (EOFError, OSError):
            self._bury(seat)

    def _receive(self, seat: _Seat, message: object) -> None:
        if message is None:
            seat.worker.ready = True
            if self.flow is not None:
                self.flow.speeds.learn_new_process(time.monotonic() - seat.worker.began)
        elif isinstance(message, Stale):
            self.problem = STALE
        elif isinstance(message, Step):
            seat.step = message.name
        elif message_is_old(seat, message):
            return
        elif isinstance(message, Grains) and seat.task is not None:
            self.flow.receive(seat.task, message.grains, message.content)
            if isinstance(seat.task.unit, ChainUnit):
                seconds = message.content.seconds
                self.flow.speeds.learn_answers(seat.task.unit.chain, 1, seconds)
        elif isinstance(message, Failed):
            log.error("%s\n%s", message.error, message.error.detail)
            if seat.task is not None:
                self.flow.fail(seat.task, message.error)
                self._stop_hopeless()
            elif self.problem is None:
                self.problem = str(message.error)
        elif isinstance(message, Done):
            self._end_task(seat, message.work)

    def _end_task(self, seat: _Seat, work: float) -> None:
        seat.asked, seat.preparing = None, False
        task, seat.task = seat.task, None
        if task is None:
            return
        unit = task.unit
        done = len(unit.grains) - len(task.left)
        if isinstance(unit, PlayUnit | MarginUnit) and done and work:
            margins = isinstance(unit, MarginUnit)
            self.flow.speeds.learn_play(unit.play, margins, done, work)
        self.flow.release(task)

    # Processes that are stuck, or gone

    def _watch(self, seat: _Seat) -> None:
        now = time.monotonic()
        if seat.asked is not None:
            if now - seat.asked > PATIENCE:
                self._remove(seat)
            return
        culprit = seat.worker.overdue(now)
        if culprit is None or seat.task is None:
            return
        task, step = seat.task, seat.step
        seat.task = None
        self._remove(seat)
        if step:
            self.flow.skipped.add(step)
            self.flow.release(task)
            return
        problem = "est trop lent ou bloqué : il n'a pas répondu en 5 minutes"
        self._blame(task, CallError(culprit, self.names[culprit], problem))
        self._hangs[culprit] += 1
        if self._hangs[culprit] >= MOST_HANGS:
            problem = (
                f"s'est bloqué {MOST_HANGS} fois pendant ce test : ce réglage n'a pas été essayé"
            )
            self.flow.abandon(str(CallError(culprit, self.names[culprit], problem)))

    def _bury(self, seat: _Seat) -> None:
        """A process has ended by itself: find out whose fault it is."""
        culprit, task, step = seat.worker.blame(), seat.task, seat.step
        seat.task = None
        self._remove(seat)
        if task is None or self.halting:
            if task is not None:
                self.flow.release(task)
            elif self.problem is None and (seat.preparing or not seat.worker.ready):
                self._crash("scene")
            return
        if culprit and step:
            self.flow.skipped.add(step)
            self.flow.release(task)
        elif culprit:
            problem = "a fait planter son processus"
            self._blame(task, CallError(culprit, self.names[culprit], problem))
        elif self._crash(task.work):
            problem = "s'est arrêté brutalement sur ce réglage"
            self._blame(task, CallError("engine", "", problem))
        else:
            self.flow.release(task)

    def _crash(self, key: object) -> bool:
        """Count the crashes that nobody explains. The second one is not tried again."""
        self._crashes[key] = self._crashes.get(key, 0) + 1
        if self._crashes[key] < 2:
            return False
        if key == "scene":
            self.problem = (
                "Les processus de calcul s'arrêtent dès leur démarrage. Le détail est dans le "
                "journal de l'appli."
            )
        return True

    def _blame(self, task: Task, error: CallError) -> None:
        log.error("%s", error)
        self.flow.fail(task, error)
        self.flow.release(task)
        self._stop_hopeless()

    def _stop_hopeless(self) -> None:
        """Stop the other workers that are on something that has just failed.

        They may well be stuck on the same question: it counts as a single failure.
        """
        for seat in self.seats:
            if seat.task is not None and seat.asked is None and self.flow.is_hopeless(seat.task):
                seat.asked = time.monotonic()
                seat.worker.shared.ask_to_stop()

    def _remove(self, seat: _Seat) -> None:
        """Kill a process. Its task, if it still has one, is given to another later."""
        task, seat.task = seat.task, None
        seat.worker.kill()
        with contextlib.suppress(ValueError):
            self.seats.remove(seat)
        if task is not None and self.flow is not None:
            self.flow.release(task)

    def dismiss(self) -> None:
        """Kill every process."""
        for seat in list(self.seats):
            seat.worker.kill()
        self.seats.clear()

    # Work

    def _save(self) -> None:
        self._saved = time.monotonic()
        flow = self.flow
        try:
            with self.database.write() as connection:
                flow.save(connection)
        except (sqlite3.Error, OSError) as error:
            log.exception("nothing could be saved")
            self.problem = why_not_saved(error)
            return
        flow.saved()

    def _give_out(self) -> None:
        for seat in self.seats:
            if seat.worker.ready and not seat.busy:
                self._employ(seat)
        # New processes are only started for work that is there.
        starting = sum(not seat.worker.ready for seat in self.seats)
        if len(self.seats) < self.size and not starting:
            task = self.flow.next_task()
            if task is not None:
                self.flow.release(task)
                worker = Worker(start_bench, self.fingerprint)
                self.seats.append(_Seat(worker))

    def _employ(self, seat: _Seat) -> None:
        if seat.scene is not self.scene:
            if seat.scene is not None and _stage(seat.scene) != _stage(self.scene):
                # What a game or a model keeps in memory never serves another one.
                self._remove(seat)
                return
            seat.scene, seat.preparing = self.scene, True
            self._send(seat, self.scene)
            return
        task = self.flow.next_task()
        if task is not None:
            seat.task = task
            self._send(seat, task.unit)

    def _send(self, seat: _Seat, message: object) -> None:
        self._numbers += 1
        seat.number, seat.step = self._numbers, ""
        with contextlib.suppress(OSError):  # a dead process is noticed when listening to it
            seat.worker.send(seat.number, message)


def is_full(error: Exception) -> bool:
    """Tell if an error comes from a disk without any room left."""
    return "full" in str(error) or getattr(error, "errno", None) == errno.ENOSPC


def why_not_saved(error: Exception) -> str:
    """Say what the user can do when the disk refuses to save."""
    return DISK_FULL if is_full(error) else CANNOT_SAVE


def _stage(scene: Scene) -> tuple:
    return scene.game, scene.model


def message_is_old(seat: _Seat, message: object) -> bool:
    """Tell if a message is about a task that was taken back."""
    return getattr(message, "task", seat.number) != seat.number
