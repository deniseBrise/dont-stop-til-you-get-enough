"""Pause, stop, crash and restart: nothing is lost, and nothing is mixed up."""

import json
import os
import signal
import subprocess
import sys
import time

import numpy as np
import pytest

from dontstop.catalog.draws import Draws
from dontstop.jobs.ledger import TestLedger
from tests.fakes import fake_history
from tests.jobs.office import Office, Stopwatch, catalog_of, model_of

SIX = {"bonus": ["no", "yes"], "level": [1, 2], "tickets": [1, 2]}


@pytest.fixture
def offices(tmp_path):
    """Open the app several times on the same data."""
    opened = []

    def open_office(path=tmp_path, **options):
        if opened:
            opened[-1].close()
        opened.append(Office(path, **options))
        return opened[-1]

    yield open_office
    if opened:
        opened[-1].close()


def busy_workers(office):
    """Count the processes that are computing."""
    seats = office.supervisor._lane.seats
    return sum(seat.busy for seat in seats)


@pytest.mark.parametrize("action", ["pause", "stop"])
def test_a_slow_model_stops_within_five_seconds_and_loses_one_answer(offices, action):
    office = offices(draws=12)
    office.order(delay=30, log=True)
    test = office.launch("fake-asked", passes=1)
    office.until(lambda: office.calls)
    watch = Stopwatch()

    getattr(office.supervisor, action)(test)

    state = "paused" if action == "pause" else "stopped"
    office.until(lambda: office.in_state(test, state))
    assert watch.stop() < 5
    assert busy_workers(office) == 0
    office.order(log=True)
    office.supervisor.resume(test)
    office.until(lambda: office.test(test).computed)
    first_pass = [call for call in office.calls if call.split()[0] == office.calls[0].split()[0]]
    real = {str(each) for each in office.histories.current("fake-quick").draw_ids}
    answers = [call for call in first_pass if call.split()[1] in real]
    # 12 draws, and the answer that was interrupted.
    assert len(answers) == 13


def test_answers_are_shared_by_stakes_and_options(offices):
    office = offices(draws=12)
    office.order(log=True)
    test = office.launch("fake-asked", stakes=(15, 30), bonus=["no", "yes"], passes=1)
    assert office.finish(test).results == 4

    real = {str(each) for each in office.histories.current("fake-quick").draw_ids}
    answers = [call for call in office.calls if call.split()[1] in real]
    assert len(answers) == 12

    again = office.launch("fake-asked", stakes=(15, 30), bonus=["no", "yes"], passes=1)
    office.finish(again)
    assert len(office.calls) == 12 + 12 * 60 * 2
    assert office.results(again) == office.results(test)


def grow(office, count, change=None):
    """Add draws to the history, and maybe correct an old one."""
    from tests.fakes import fake_history

    draws = fake_history(count)
    if change is not None:
        draws["balls"][change] = [1, 2] if draws["balls"][change].tolist() != [1, 2] else [3, 4]
    office.histories.save("fake-quick", draws)


@pytest.mark.parametrize("model", ["fixed", "fake-copied"])
def test_typed_tickets_are_never_those_of_another_test(offices, model):
    """A model that plays them may not describe its law: its answers hold for one test only."""
    office = offices(draws=12, catalog=catalog_of(models=("fixed", "copied")))
    drawn = {tuple(sorted(each)) for each in fake_history(12)["balls"].tolist()}
    every = [(one, other) for one in range(1, 7) for other in range(one + 1, 7)]
    never = next(pair for pair in every if pair not in drawn)
    returns = []
    for ticket in (min(drawn), never):
        test = office.launch(model, passes=1, typed={"2": [list(ticket)]})
        office.finish(test)
        returns.append(office.rows(test, "v0")[0][0])

    assert returns[0] > 0
    assert returns[1] == 0


@pytest.mark.parametrize(("change", "asked"), [(None, 3), (4, 3 + 7)])
def test_only_new_situations_are_asked_again(offices, change, asked):
    office = offices(draws=12)
    office.finish(office.launch("fake-asked", passes=1))
    office.order(log=True)

    grow(office, 15, change)
    test = office.launch("fake-asked", passes=1)
    office.finish(test)

    real = {str(each) for each in office.histories.current("fake-quick").draw_ids}
    # After a correction of the 5th draw, the 7 draws that followed it are asked again too.
    assert sum(call.split()[1] in real for call in office.calls) == asked


KILLED = """
import sys, time
from dontstop.jobs import lane
from tests.jobs.office import Office
if __name__ == "__main__":
    # A fast computer can play the whole test between two saves of the app.
    lane.SAVE_EVERY = 0.02
    office = Office(sys.argv[1], cores=2)
    office.order(delay=float(sys.argv[2]))
    first = office.launch(sys.argv[3], stakes=(15, 30), bonus=["no", "yes"], level=[1, 2],
                          tickets=[1, 2], passes=int(sys.argv[4]))
    office.launch("random", tickets=[2])
    office.launch("random", tickets=[1])
    moment = sys.argv[5]
    def reached():
        test = office.test(first)
        if moment == "play":
            return test.begun and test.computed < test.results
        return test.settled > 0 and test.settled < test.results
    end = time.monotonic() + 90
    while not reached():
        # Too fast to be caught, and the test asks for a longer one. Or stopped by an error.
        if office.test(first).state not in ("waiting", "running") or time.monotonic() > end:
            office.close()
            sys.exit()
        time.sleep(0.005)
    pids = [seat.worker.process.pid for seat in office.supervisor._lane.seats]
    print(*pids, flush=True)
    time.sleep(60)
"""


def kill_halfway(tmp_path, model, delay, passes, moment):
    """Run an app, and kill it in the middle of its first test. Return its folder, the passes
    of this test, and its processes.

    A fast computer can still end the test between two looks at it: it is then made longer.
    """
    for attempt in range(6):
        path = tmp_path / str(attempt)
        path.mkdir()
        arguments = [str(path), str(delay), model, str(passes), moment]
        app = subprocess.Popen(
            [sys.executable, "-c", KILLED, *arguments], stdout=subprocess.PIPE, text=True
        )
        pids = [int(pid) for pid in app.stdout.readline().split()]
        app.send_signal(signal.SIGKILL)
        app.wait()
        app.stdout.close()
        if pids:
            return path, passes, pids
        passes *= 8
    raise AssertionError("the app always ends its test before it can be killed")


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.mark.parametrize(
    ("model", "delay", "passes", "moment"),
    [
        ("random", 0, 400, "play"),
        ("random", 0, 1, "play"),  # too quick at first, as on a fast computer
        ("random", 0, 2, "margins"),
        ("fake-asked", 0.0005, 2, "play"),
    ],
)
def test_a_killed_app_goes_on_where_it_was(tmp_path, offices, model, delay, passes, moment):
    path, passes, pids = kill_halfway(tmp_path, model, delay, passes, moment)

    office = offices(path, cores=2)
    office.order()
    tests = [test.id for test in reversed(office.supervisor.store.all())]
    # A process that was still starting finishes to load before it sees that the app is gone.
    office.until(lambda: not any(alive(pid) for pid in pids))
    assert [office.test(test).state for test in tests] == ["paused", "waiting", "waiting"]
    assert office.supervisor.held
    assert office.test(tests[0]).settled < 12

    office.supervisor.relaunch_queue()
    office.finish(tests[0])

    # The same test, never interrupted, gives the same results.
    office.finish(tests[2])
    ends = [office.test(test).ended for test in tests]
    assert ends == sorted(ends)  # the queue has kept its order
    saved = office.test(tests[0])
    again = office.supervisor.launch(
        office.catalog.game("fake-quick"),
        office.catalog.model(model),
        saved.definition,
        passes,
        office.histories.current("fake-quick"),
    )
    office.finish(again)
    assert office.results(tests[0]) == office.results(again)


def paused_queue(offices, **options):
    """Leave a test that has begun and one that has not, then close the app."""
    office = offices(draws=12)
    office.order(delay=0.05)
    begun = office.launch("fake-asked", stakes=(30, 15), passes=2)
    waiting = office.launch("random", **options)
    office.until(lambda: office.test(begun).computed)
    return office, begun, waiting


def test_the_queue_waits_for_the_user_after_a_restart(offices):
    office, begun, waiting = paused_queue(offices)
    office = offices()
    office.order()
    new = office.launch("random", tickets=[2])
    time.sleep(0.5)

    assert [office.test(test).state for test in (begun, waiting, new)] == [
        "paused",
        "waiting",
        "waiting",
    ]
    office.supervisor.stop(begun)
    time.sleep(0.5)
    assert office.test(waiting).state == "waiting"

    # Once the tests of the last session are gone, a new one starts without waiting.
    office.supervisor.stop(waiting)
    office.finish(new)


# The table « Changement pendant la pause ou l'attente »


def test_a_test_that_has_begun_keeps_its_history(offices):
    office, begun, waiting = paused_queue(offices)
    before = office.histories.current("fake-quick")
    office = offices()
    grow(office, 15)
    office.order()

    office.supervisor.relaunch_queue()

    assert office.finish(begun).history == before.id
    assert office.finish(waiting).history == office.histories.current("fake-quick").id
    assert office.rows(waiting, "trials") == [(30,)]


def changed(name):
    """Return a catalog where the file of a model has another comment."""
    source = model_of(name).source + "\n# changed\n"
    kept = [each for each in ("random", "fixed", "asked") if each != name]
    return catalog_of(models=[*kept, model_of(name, source)])


def test_a_test_that_has_begun_is_never_resumed_with_another_version(offices):
    _, begun, waiting = paused_queue(offices)

    office = offices(catalog=changed("asked"))

    lost = office.test(begun)
    assert (lost.state, lost.lost, lost.can_resume) == ("stopped", True, False)
    assert "ne peut plus être repris" in lost.cause
    assert ("computed",) in office.rows(begun, "state")
    # It does not hold the next ones.
    office.supervisor.relaunch_queue()
    office.finish(waiting)


def test_a_test_that_has_not_begun_takes_the_current_version(offices):
    _, _begun, waiting = paused_queue(offices)
    office = offices(catalog=changed("random"))
    office.order()

    office.supervisor.relaunch_queue()

    assert office.finish(waiting).version == office.catalog.model("random").fingerprint


def test_a_test_whose_model_is_gone(offices):
    _, begun, waiting = paused_queue(offices)

    office = offices(catalog=catalog_of(models=["fixed"]))

    assert office.test(begun).lost
    office.supervisor.relaunch_queue()
    gone = office.finish(waiting)
    assert (gone.results, gone.failed) == (1, 1)
    assert "n'est plus proposé" in gone.cause


def test_a_setting_that_is_not_playable_any_more_fails_without_being_tried(offices):
    office, _begun, waiting = paused_queue(offices, stakes=(36,), tickets=[1, 2])
    assert office.test(waiting).results == 2
    office = offices()
    history = office.histories.current("fake-quick").draws
    shorter = Draws(history.days[:10], {name: each[:10] for name, each in history.columns.items()})
    office.histories.save("fake-quick", shorter)  # 12 draws for 36 € do not fit any more
    office.order()

    office.supervisor.relaunch_queue()

    done = office.finish(waiting)
    assert (done.results, done.failed, done.settled) == (2, 1, 2)
    assert "plus jouable" in done.note


def refused(office, test):
    """Save a failure before the first trial, as when the check has refused a model."""
    saved = office.test(test)
    game, model = office.catalog.game(saved.game), office.catalog.model(saved.model)
    history = office.histories.get(saved.history)
    planners = saved.definition.planners(game, model, history.draws)
    ledger = TestLedger(office.database, saved, planners)
    play = next(ledger.plays())
    with office.database.write() as connection:
        ledger.save_failure(play, False, "Le modèle fictif est refusé.")(connection)
    office.supervisor.store.update(test, state="paused")


def test_a_failure_before_the_first_trial_is_counted_once(offices):
    office = offices()
    office.supervisor.held = True
    test = office.launch(tickets=[1, 2])
    refused(office, test)

    office.supervisor.relaunch_queue()

    done = office.finish(test)
    assert (done.results, done.failed, done.settled, done.computed) == (2, 1, 2, 1)
    assert done.note is None
    assert len(office.rows(test, "id")) == 2


def test_a_failure_on_an_old_history_is_tried_on_the_latest_one(offices):
    """The test has played nothing: it takes the latest history, and starts from nothing."""
    office = offices()
    office.supervisor.held = True
    test = office.launch(tickets=[1, 2])
    refused(office, test)
    office.histories.save("fake-quick", fake_history(13))

    office.supervisor.relaunch_queue()

    done = office.finish(test)
    assert (done.results, done.failed, done.settled, done.computed) == (2, 0, 2, 2)
    assert len(office.rows(test, "id")) == 2


def test_quitting_pauses_the_test(offices):
    office = offices(draws=12)
    office.order(delay=0.1)
    test = office.launch("fake-asked", passes=1)
    office.until(lambda: office.test(test).begun or office.in_state(test, "running"))

    office.supervisor.quit()

    assert office.test(test).state == "paused"


def test_a_full_disk_pauses_the_test_without_blaming_any_setting(offices, monkeypatch):
    import sqlite3

    from dontstop.jobs.flow import Flow

    office = offices()
    save = Flow.save

    def full(flow, connection):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(Flow, "save", full)
    test = office.launch(**SIX)
    paused = office.until(lambda: office.in_state(test, "paused"))
    assert "disque est plein" in paused.cause
    assert paused.failed == 0

    monkeypatch.setattr(Flow, "save", save)
    office.supervisor.resume(test)
    assert office.finish(test).failed == 0


def test_changed_files_of_the_app_ask_for_a_restart(offices, monkeypatch):
    office = offices()
    office.supervisor._lane.fingerprint = "another version"

    test = office.launch()

    paused = office.until(lambda: office.in_state(test, "paused"))
    assert "relancez-la" in paused.cause


def test_a_test_is_described_even_without_its_files(offices):
    office = offices()
    test = office.launch()

    names = office.test(test).names

    assert (names["game"], names["model"]) == ("Rapide fictif", "Aléatoire")
    assert json.dumps(names["options"]).count("Bonus") == 1
    assert np.array(office.test(test).indicators.names).tolist()[0] == "return"
