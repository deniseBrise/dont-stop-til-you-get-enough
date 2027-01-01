"""The worker processes: created and watched by the app, and gone as soon as it is."""

import contextlib
import ctypes
import hashlib
import multiprocessing
import os
import signal
import sys
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from multiprocessing.connection import Connection, wait
from pathlib import Path
from typing import Any

import dontstop
from dontstop.evaluation.calls import WATCH, CallError

MODEL_DELAY = 300.0
"""Seconds a model has to answer for one draw, and as many per hundred tickets beyond 100."""
GAME_DELAY = 300.0
LONGEST_TICK = 2.0
"""More than this between two looks at a process is time that the computer spent asleep."""
NOBODY, MODEL, GAME = 0, 1, 2
CULPRITS = {"model": MODEL, "game": GAME}

CONTEXT = multiprocessing.get_context("spawn")


def app_fingerprint() -> str:
    """Fingerprint of the files of the app. Models have their own, as they can be edited."""
    root = Path(dontstop.__file__).parent
    print_ = hashlib.sha256()
    for file in sorted(root.rglob("*.py")):
        if file.parent != root / "models":
            print_.update(str(file.relative_to(root)).encode() + file.read_bytes())
    return print_.hexdigest()


class Shared:
    """A few numbers that the app reads while a worker is busy, even in a stuck call."""

    def __init__(self):
        self.values = CONTEXT.RawArray("d", 4)

    call = property(lambda self: self.values[0])
    """Number of the current call."""
    culprit = property(lambda self: int(self.values[1]))
    """Who has control: a model, a game, or nobody else than the engine."""
    tickets = property(lambda self: self.values[2])
    """Tickets asked for in the current call."""
    stopping = property(lambda self: self.values[3] > 0)

    def ask_to_stop(self, stop: bool = True) -> None:
        self.values[3] = float(stop)


@dataclass(frozen=True)
class Stale:
    """The files of the app have changed: a new process would not run the same code."""


@dataclass(frozen=True)
class Grains:
    """What a worker sends as soon as some grains are done."""

    task: int
    grains: tuple
    content: Any


@dataclass(frozen=True)
class Done:
    """The worker has nothing left to do, or was asked to stop."""

    task: int
    seconds: float
    work: float
    """Seconds of processor: what the computer spent frozen, or on other programs, is left out."""


@dataclass(frozen=True)
class Failed:
    task: int
    error: CallError


def follow_the_parent() -> None:
    """End this process as soon as the one that created it ends, even in a stuck call."""
    if sys.platform == "linux":
        with contextlib.suppress(OSError, AttributeError):
            ctypes.CDLL(None).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    parent = multiprocessing.parent_process()

    def watch():
        wait([parent.sentinel])
        os._exit(1)

    threading.Thread(target=watch, daemon=True, name="follow the parent").start()


def _give_way() -> None:
    """Let the rest of the computer, and the interface first, go before the computations."""
    with contextlib.suppress(OSError, AttributeError):
        if sys.platform == "win32":
            kernel = ctypes.windll.kernel32
            kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000)  # below normal
        else:
            os.nice(10)


def _watch_calls(values) -> None:
    """Note who has control before each call, for the app to see."""

    def enter(culprit: str, tickets: int) -> None:
        values[0] += 1
        values[2] = tickets
        values[1] = CULPRITS[culprit]

    def leave() -> None:
        values[1] = NOBODY

    WATCH.enter, WATCH.leave = enter, leave


def _main(connection: Connection, values, fingerprint: str | None, start: Callable) -> None:
    """Run tasks until the app closes the connection.

    `start` prepares the worker, which can send messages of its own, and returns what runs
    a task: a function that takes a task and yields its results, grain by grain.
    """
    follow_the_parent()
    _give_way()
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    _watch_calls(values)
    if fingerprint is not None and app_fingerprint() != fingerprint:
        connection.send(Stale())
        return
    run = start(connection.send)
    connection.send(None)
    with contextlib.suppress(EOFError, OSError):
        while (message := connection.recv()) is not None:
            number, task = message
            began, busy = time.monotonic(), time.process_time()
            try:
                for grains, content in run(task):
                    connection.send(Grains(number, grains, content))
                    if values[3]:
                        break
            except CallError as error:
                connection.send(Failed(number, error))
            except Exception as error:
                detail = "".join(traceback.format_exception(error))
                problem = "a rencontré une erreur imprévue"
                connection.send(Failed(number, CallError("engine", "", problem, detail)))
            used = time.process_time() - busy
            connection.send(Done(number, time.monotonic() - began, used))


class Worker:
    """A worker process, seen from the app."""

    def __init__(self, start: Callable, fingerprint: str | None = None):
        self.shared = Shared()
        self.connection, theirs = CONTEXT.Pipe()
        arguments = (theirs, self.shared.values, fingerprint, start)
        self.process = CONTEXT.Process(target=_main, args=arguments, daemon=False)
        # Not a daemon, as the check of a model starts a process of its own: the app has to
        # kill its workers before it ends.
        # The engine already uses every core it is given: no threads inside a process.
        with _one_thread():
            self.process.start()
        theirs.close()
        self.ready = False
        self.began = time.monotonic()
        self._call = -1.0
        self._busy = 0.0
        self._seen = time.monotonic()

    def send(self, number: int, task: Any) -> None:
        self.shared.ask_to_stop(False)
        self.connection.send((number, task))

    def overdue(self, now: float | None = None) -> str | None:
        """Tell who has kept control for too long, if anybody has.

        The time is added up look by look, so that a computer put to sleep does not count.
        """
        now = time.monotonic() if now is None else now
        passed, self._seen = min(now - self._seen, LONGEST_TICK), now
        shared = self.shared
        call, culprit = shared.call, shared.culprit
        if culprit == NOBODY or call != self._call:
            self._call, self._busy = call, 0.0
            return None
        self._busy += passed
        if culprit == GAME:
            return "game" if self._busy > GAME_DELAY else None
        allowed = MODEL_DELAY * max(1.0, shared.tickets / 100)
        return "model" if self._busy > allowed else None

    def blame(self) -> str | None:
        """Tell who had control when the process stopped."""
        return {MODEL: "model", GAME: "game"}.get(self.shared.culprit)

    def kill(self) -> None:
        with contextlib.suppress(Exception):
            self.process.kill()
            self.process.join(5)
        self.close()

    def quit(self) -> None:
        """Let an idle process end by itself."""
        with contextlib.suppress(OSError):
            self.connection.send(None)
        self.process.join(1)
        if self.process.is_alive():
            self.kill()
        self.close()

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self.connection.close()
        with contextlib.suppress(ValueError):
            self.process.close()


@contextlib.contextmanager
def _one_thread():
    names = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
    before = {name: os.environ.get(name) for name in names}
    os.environ.update(dict.fromkeys(names, "1"))
    try:
        yield
    finally:
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
