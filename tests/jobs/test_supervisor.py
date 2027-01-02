"""Tests that run in the background: order, progress, pause, stop and recovery."""

import time

import pytest

from dontstop.evaluation.passes import Passes
from dontstop.jobs import flow
from dontstop.jobs.definition import Definition
from tests.jobs.office import Office

SIX = {"bonus": ["no", "yes"], "level": [1, 2], "tickets": [1, 2]}


@pytest.fixture
def office(tmp_path):
    office = Office(tmp_path)
    yield office
    office.close()


def test_a_test_goes_from_waiting_to_finished(office):
    test = office.launch(stakes=(15, 30), **SIX)
    assert office.test(test).state in ("waiting", "running")

    done = office.finish(test)

    assert (done.settings, done.results) == (6, 12)
    assert (done.computed, done.settled, done.failed) == (12, 12, 0)
    assert office.rows(test, "state") == [("done",)] * 12
    assert all(value > 0 for row in office.rows(test, "v0", "m0", "v4") for value in row[:2])


def test_every_setting_is_computed_before_the_first_margin(office):
    test = office.launch(stakes=(15, 30), **SIX)
    seen = []

    def watch():
        found = office.test(test)
        seen.append((found.computed, found.settled))
        return found.state == "finished"

    office.until(watch)

    assert all(computed == 12 for computed, settled in seen if settled)
    assert any(settled < computed for computed, settled in seen)


def test_tests_run_one_after_the_other(office):
    first, second = office.launch(**SIX), office.launch()
    office.until(lambda: office.in_state(first, "running"))
    assert office.test(second).state == "waiting"

    office.finish(second)

    assert office.test(first).state == "finished"
    assert office.test(first).ended < office.test(second).ended


def test_a_paused_test_holds_the_next_ones_until_it_is_stopped(office):
    office.order(delay=0.02)
    first, second = office.launch("fake-asked", passes=10), office.launch()
    office.until(lambda: office.in_state(first, "running"))
    office.supervisor.pause(first)
    office.until(lambda: office.in_state(first, "paused"), 5)
    time.sleep(0.5)
    assert office.test(second).state == "waiting"

    office.supervisor.stop(first)

    office.finish(second)
    assert office.test(first).state == "stopped"


def test_a_stopped_test_goes_back_to_the_end_of_the_queue(office):
    office.order(delay=0.05)
    first = office.launch("fake-asked", passes=3)
    office.until(lambda: office.in_state(first, "running"))
    office.supervisor.stop(first)
    office.until(lambda: office.in_state(first, "stopped"), 5)
    second = office.launch(**SIX)
    office.order()

    office.supervisor.resume(first)

    office.finish(first)
    assert office.test(second).ended < office.test(first).ended


@pytest.mark.parametrize("model", ["random", "fake-asked"])
def test_the_results_do_not_depend_on_the_cores_nor_on_the_units(tmp_path, monkeypatch, model):
    found = []
    for cores, seconds in ((1, 2.0), (2, 0.01)):
        monkeypatch.setattr(flow, "UNIT_SECONDS", seconds)
        folder = tmp_path / str(cores)
        folder.mkdir()
        if found:
            # The same installation: passes keep their seeds, and histories their identity.
            (folder / "fake.sqlite3").write_bytes((tmp_path / "1" / "empty").read_bytes())
        office = Office(folder, cores)
        if not found:
            Passes(office.database).first(10)
            office.database.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            (folder / "empty").write_bytes((folder / "fake.sqlite3").read_bytes())
        test = office.launch(model, passes=3, stakes=(10, 31), tickets=[1])
        office.finish(test)
        found.append(office.results(test))
        office.close()

    assert found[0] == found[1]
    assert len(found[0]) == 2


def _dies_at_once(send):
    import os

    os._exit(4)


def test_processes_that_cannot_even_start_do_not_go_on_for_ever(office, monkeypatch):
    monkeypatch.setattr("dontstop.jobs.lane.start_bench", _dies_at_once)
    test = office.launch()

    paused = office.until(lambda: office.in_state(test, "paused"), 20)

    assert "démarrage" in paused.cause


def test_listing_the_tests_never_reads_all_that_they_play(office, monkeypatch):
    """The screens list every test each second, and some hold thousands of settings."""
    test = office.launch(stakes=(15, 30), **SIX)
    office.finish(test)
    read = []
    monkeypatch.setattr(
        Definition,
        "from_json",
        lambda content, own=Definition.from_json: read.append(1) or own(content),
    )

    (listed,) = office.supervisor.store.all()
    assert office.supervisor.seen(listed).state == "finished"
    assert read == []

    assert listed.definition.stakes == (1_500, 3_000)
    assert dict(listed.definition.choices) == SIX
    assert read == [1]  # once for all its uses
