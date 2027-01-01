"""A model or a game that fails only takes down the settings that depend on it."""

import pytest

from dontstop.jobs import lane, process
from tests.jobs.office import Office

CAUSES = {
    "wrong": "a rendu une grille invalide",
    "stuck": "trop lent ou bloqué",
    "dies": "fait planter son processus",
}


@pytest.fixture
def office(tmp_path, monkeypatch):
    monkeypatch.setattr(process, "MODEL_DELAY", 1.0)
    monkeypatch.setattr(process, "GAME_DELAY", 1.0)
    monkeypatch.setattr(process, "LONGEST_TICK", 0.15)
    monkeypatch.setattr(lane, "PATIENCE", 1.0)
    office = Office(tmp_path, cores=2, draws=12)
    yield office
    office.close()


def states(office, test):
    """Return the state of each result, by kind of model."""
    query = (
        "SELECT json_extract(parameters, '$.kind') AS kind, state, cause FROM results"
        " JOIN variants ON variants.id = results.variant WHERE test = ?"
    )
    found = {}
    for row in office.database.read(query, (test.bytes,)):
        found.setdefault(row["kind"], []).append((row["state"], row["cause"]))
    return found


@pytest.mark.parametrize("kind", CAUSES)
def test_a_failing_model_only_loses_what_depends_on_the_answer(office, kind):
    test = office.launch("fake-asked", kinds=["calm", kind], tickets=[1, 2], bonus=["no", "yes"])

    done = office.finish(test)

    found = states(office, test)
    assert [state for state, _ in found["calm"]] == ["done"] * 4
    assert [state for state, _ in found[kind]] == ["failed"] * 4
    assert all("Interrogé fictif" in cause and CAUSES[kind] in cause for _, cause in found[kind])
    assert (done.results, done.failed, done.settled) == (8, 4, 8)


def test_a_common_step_fails_once_for_every_setting(office):
    """The stakes and options of a stuck answer all fail together."""
    stakes = tuple(range(10, 30))

    test = office.launch("fake-asked", kinds=["stuck"], stakes=stakes, bonus=["no", "yes"])

    done = office.finish(test, 30)
    assert done.failed == done.results == 40


def test_a_model_stuck_three_times_is_not_tried_again(office, monkeypatch):
    tries = []
    blame = lane.Lane._blame

    def count(self, task, error):
        tries.append(task.unit)
        blame(self, task, error)

    monkeypatch.setattr(lane.Lane, "_blame", count)

    # Ten different questions.
    test = office.launch("fake-asked", kinds=["stuck"], tickets=[1, 2], tastes=[0, 1, 2, 3, 4])

    office.finish(test)
    causes = [cause for _, cause in states(office, test)["stuck"]]
    assert len(tries) == 3
    assert sum("n'a pas été essayé" in cause for cause in causes) == 7


def test_a_failure_during_the_margins_keeps_the_results(office):
    """The model only fails on made-up histories, once it is told to."""
    office.order(**{"from": 99})
    test = office.launch("fake-asked", kinds=["calm", "wrong"], passes=1)
    office.until(lambda: office.test(test).computed == 2)
    office.order()

    office.finish(test)

    found = states(office, test)
    assert found["calm"][0][0] == "done"
    assert found["wrong"][0][0] == "margin_failed"
    assert office.rows(test, "v0 IS NULL") == [(0,), (0,)]


def test_a_slow_model_with_long_trials_is_not_stuck(office):
    """Each answer is well under the limit, even if the whole trial is far above."""
    office.order(delay=0.1)

    test = office.launch("fake-asked", kinds=["calm"], stakes=(36,), passes=1)

    office.until(lambda: office.test(test).computed == 1)
    assert office.test(test).failed == 0
