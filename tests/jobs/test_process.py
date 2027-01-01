"""Worker processes: who is stuck, and what happens when the app disappears."""

import os
import subprocess
import sys
import time

import pytest

from dontstop.evaluation.calls import CallError, call_game, handed_to
from dontstop.jobs.process import Done, Failed, Grains, Stale, Worker
from tests.fakes import FakeGame


def fake_tasks(send):
    """What the workers of these tests do: each task is the name of a fictional job."""
    game = FakeGame()

    def run(task):
        if task == "count":
            for number in range(3):
                yield (number,), number * 10
        elif task == "model stuck":
            with handed_to("model", "Fictif", 1):
                while True:
                    pass
        elif task == "frozen":  # as a computer that stops for a while, then goes on
            time.sleep(0.4)
            yield (0,), None
        elif task == "game stuck":
            call_game(game, time.sleep, 60)
        elif task == "fails":
            with handed_to("model", "Fictif"):
                raise ValueError("fictional")
            yield (), None
        elif task == "dies":
            with handed_to("model", "Fictif"):
                os._exit(7)
        elif task == "endless":
            for number in range(10**9):
                time.sleep(0.01)
                yield (number,), None

    return run


@pytest.fixture
def worker():
    worker = Worker(fake_tasks)
    assert worker.connection.recv() is None
    yield worker
    worker.kill()


def until(condition, delay=5):
    end = time.monotonic() + delay
    while not condition():
        assert time.monotonic() < end
        time.sleep(0.01)


def test_results_come_grain_by_grain(worker):
    worker.send(5, "count")

    found = [worker.connection.recv() for _ in range(4)]

    assert found[:3] == [Grains(5, (number,), number * 10) for number in range(3)]
    assert isinstance(found[3], Done)


def test_the_work_of_the_processor_is_told_from_the_time_that_passes(worker):
    """A speed learnt while the computer was frozen would spoil every later estimate."""
    worker.send(1, "frozen")
    assert isinstance(worker.connection.recv(), Grains)

    done = worker.connection.recv()

    assert done.seconds >= 0.4
    assert done.work < 0.1


@pytest.mark.parametrize(("task", "culprit"), [("model stuck", "model"), ("game stuck", "game")])
def test_the_one_who_is_stuck_is_named(worker, task, culprit):
    worker.send(1, task)
    until(lambda: worker.shared.culprit)
    now = time.monotonic()
    assert worker.overdue(now) is None

    looks = [worker.overdue(now + seconds) for seconds in range(1, 302)]

    assert looks[298] is None
    assert looks[300] == worker.blame() == culprit


def test_the_time_asleep_does_not_count(worker):
    worker.send(1, "model stuck")
    until(lambda: worker.shared.culprit)
    now = time.monotonic()
    worker.overdue(now)

    assert worker.overdue(now + 8 * 3600) is None


def test_more_tickets_leave_more_time(worker):
    worker.send(1, "model stuck")
    until(lambda: worker.shared.culprit)
    worker.shared.values[2] = 250
    now = time.monotonic()
    looks = [worker.overdue(now + seconds) for seconds in range(752)]

    assert looks[740] is None
    assert looks[751] == "model"


def test_an_error_is_sent_and_the_worker_goes_on(worker):
    worker.send(1, "fails")
    failed = worker.connection.recv()

    assert isinstance(failed, Failed)
    assert isinstance(failed.error, CallError)
    assert "Fictif" in str(failed.error)
    assert isinstance(worker.connection.recv(), Done)
    worker.send(2, "count")
    assert worker.connection.recv() == Grains(2, (0,), 0)


def test_a_dead_process_tells_who_had_control(worker):
    worker.send(1, "dies")

    with pytest.raises(EOFError):
        worker.connection.recv()
    assert worker.blame() == "model"


def test_a_worker_stops_after_its_grain(worker):
    worker.send(1, "endless")
    worker.connection.recv()
    worker.shared.ask_to_stop()

    until(lambda: isinstance(worker.connection.recv(), Done))


def test_a_changed_app_is_noticed():
    worker = Worker(fake_tasks, fingerprint="another version")

    assert worker.connection.recv() == Stale()
    worker.kill()


@pytest.mark.parametrize("task", ["model stuck", "endless"])
def test_no_worker_outlives_the_app(task):
    code = f"""
import sys, time
from dontstop.jobs.process import Worker
from tests.jobs.test_process import fake_tasks
if __name__ == "__main__":
    worker = Worker(fake_tasks)
    worker.connection.recv()
    worker.send(1, {task!r})
    print(worker.process.pid, flush=True)
    time.sleep(60)
"""
    app = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    pid = int(app.stdout.readline())
    time.sleep(0.2)
    app.kill()
    app.wait()
    app.stdout.close()

    def gone():
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        return False

    until(gone)
