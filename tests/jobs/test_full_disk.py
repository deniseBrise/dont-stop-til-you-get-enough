"""Nothing is lost, and nothing is blamed, while the disk takes no more data."""

import sqlite3
import time
from contextlib import contextmanager

import pytest

from dontstop.jobs.flow import Flow
from dontstop.jobs.ledger import TestLedger
from dontstop.ranking.board import Board, Installed
from tests.jobs.office import Office, catalog_of

SLOW = {"passes": 20, "tickets": [1, 2]}


@pytest.fixture
def office(tmp_path):
    office = Office(tmp_path)
    yield office
    office.close()


@pytest.fixture
def disk(office, monkeypatch):
    """A disk that refuses every write of the app while `full` is set."""
    state = {"full": False}
    write = office.database.write

    @contextmanager
    def maybe():
        if state["full"]:
            raise sqlite3.OperationalError("database or disk is full")
        with write() as connection:
            yield connection

    monkeypatch.setattr(office.database, "write", maybe)
    yield state
    state["full"] = False


def seen(office, test):
    return office.supervisor.seen(office.test(test))


def test_a_test_is_paused_even_if_its_state_cannot_be_saved(office, disk):
    office.order(delay=0.01)
    test = office.launch("fake-asked", **SLOW)
    office.until(lambda: office.test(test).begun)

    disk["full"] = True

    office.until(lambda: seen(office, test).state == "paused")
    assert "disque est plein" in seen(office, test).cause
    assert seen(office, test).can_resume
    assert office.supervisor._thread.is_alive()
    disk["full"] = False
    office.supervisor.resume(test)  # at once, before the app has tried again by itself
    office.order()
    done = office.finish(test)
    assert (done.failed, done.settled) == (0, done.results)


def test_the_state_is_saved_as_soon_as_there_is_room(office, disk):
    office.order(delay=0.01)
    test = office.launch("fake-asked", **SLOW)
    office.until(lambda: office.test(test).begun)
    disk["full"] = True
    office.until(lambda: seen(office, test).state == "paused")

    disk["full"] = False

    assert "disque est plein" in office.until(lambda: office.in_state(test, "paused")).cause


def test_a_test_that_cannot_even_start_says_why(office, disk):
    office.supervisor.held = True
    test = office.launch()
    disk["full"] = True

    office.supervisor.held = False
    office.supervisor._look = True

    office.until(lambda: seen(office, test).state == "paused")
    assert "disque est plein" in seen(office, test).cause


def test_an_unexpected_error_never_ends_the_supervisor(office, disk, monkeypatch):
    office.order(delay=0.01)
    test = office.launch("fake-asked", **SLOW)
    office.until(lambda: office.test(test).begun)
    tick = office.supervisor._lane.tick

    def fail():
        monkeypatch.setattr(office.supervisor._lane, "tick", tick)
        disk["full"] = True
        raise RuntimeError("fictional")

    monkeypatch.setattr(office.supervisor._lane, "tick", fail)

    office.until(lambda: seen(office, test).state == "paused")
    assert office.supervisor._thread.is_alive()
    disk["full"] = False
    office.until(lambda: office.in_state(test, "paused"))


def test_a_save_that_is_undone_forgets_nothing(office, monkeypatch):
    """The first save writes everything, then fails: the second one has to write it again."""
    save, failed = Flow.save, []

    def once(flow, connection):
        save(flow, connection)
        if flow._writes and not failed:
            failed.append(True)
            raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(Flow, "save", once)
    test = office.launch(tickets=[1, 2], passes=2)
    office.until(lambda: office.in_state(test, "paused", "finished"))
    office.supervisor.resume(test)
    done = office.finish(test)

    assert failed
    query = (
        "SELECT COUNT(*) FROM results JOIN settings ON settings.id = setting"
        " JOIN choice_sets ON choice_sets.id = choices JOIN variants ON variants.id = variant"
    )
    assert office.database.one(query)[0] == done.results
    now = Installed(None, 0, None, {})
    board = Board(office.database, [done], now)
    assert all(board.choices(row) and board.variant(row) for row in range(len(board)))


def test_a_chance_is_stopped_even_if_its_state_cannot_be_saved(tmp_path, monkeypatch):
    from tests.predictions.test_predictions import MODELS, play_one

    office = Office(tmp_path, catalog=catalog_of(("coming",), MODELS), draws=30)
    try:
        wish = play_one(office, "fake-asked")
        office.order(delay=0.01)
        test = office.supervisor.compute_chance(wish, 1, True)
        office.until(lambda: office.in_state(test, "running"))
        write, full = office.database.write, [True]

        @contextmanager
        def maybe():
            if full:
                raise sqlite3.OperationalError("database or disk is full")
            with write() as connection:
                yield connection

        monkeypatch.setattr(office.database, "write", maybe)
        office.until(lambda: seen(office, test).state == "stopped")
        assert "disque est plein" in seen(office, test).cause
        full.clear()
        office.until(lambda: office.in_state(test, "stopped"))
    finally:
        office.close()


def prediction_office(tmp_path):
    from tests.predictions.test_predictions import MODELS, Clock, play_one

    office = Office(tmp_path, catalog=catalog_of(("coming",), MODELS), draws=30)
    office.supervisor.clock = office.supervisor._reserve.clock = Clock()
    return office, play_one(office)


def test_a_prediction_says_that_the_disk_is_full(tmp_path, monkeypatch):
    office, wish = prediction_office(tmp_path)
    write = office.database.write
    try:

        @contextmanager
        def full():
            raise sqlite3.OperationalError("database or disk is full")
            yield

        monkeypatch.setattr(office.database, "write", full)
        office.supervisor._unsaved[wish.test.id] = {"state": "finished"}

        demand = office.supervisor.predict(wish, 1)

        office.until(lambda: demand.over, 15)
        assert demand.state == "failed"
        assert "disque est plein" in demand.cause
    finally:
        monkeypatch.setattr(office.database, "write", write)
        office.close()


def test_a_state_to_save_never_holds_a_prediction_behind_a_test(tmp_path):
    office, wish = prediction_office(tmp_path)
    try:
        office.order(delay=20)
        slow = office.launch("fake-asked", game="fake-coming", passes=5)
        office.until(lambda: office.in_state(slow, "running"))
        office.supervisor._unsaved[wish.test.id] = {"state": "finished"}

        demand = office.supervisor.predict(wish, 1)

        office.until(lambda: demand.state == "done", 15)
        office.until(lambda: not office.supervisor._unsaved, 5)
        assert office.in_state(slow, "running")
    finally:
        office.close()


def test_a_newer_state_is_never_undone_by_an_older_one(office):
    office.supervisor.held = True
    test = office.launch()
    with office.supervisor._lock:
        office.supervisor._unsaved[test] = {
            "state": "paused",
            "cause": "Une vieille cause fictive.",
        }

        office.supervisor.stop(test)

    office.until(lambda: not office.supervisor._unsaved)
    time.sleep(0.3)
    found = office.test(test)
    assert (found.state, found.place) == ("stopped", None)


def test_saving_a_result_does_not_slow_down_as_a_test_grows(office):
    """A test can have hundreds of thousands of results: each has to cost the same."""
    office.supervisor.held = True
    test = office.test(office.launch(tickets=[1, 2]))
    game, model = office.catalog.game(test.game), office.catalog.model(test.model)
    planners = test.definition.planners(game, model, office.histories.get(test.history).draws)
    ledger = TestLedger(office.database, test, planners)
    play = next(ledger.plays())

    def spent():
        began = time.perf_counter()
        with office.database.connection as connection:
            for _ in range(300):
                ledger._describe(connection, play)
        return time.perf_counter() - began

    spent()
    few = min(spent() for _ in range(5))
    ledger._described |= {number.to_bytes(16) for number in range(200_000)}
    many = min(spent() for _ in range(5))

    assert many < 4 * few
