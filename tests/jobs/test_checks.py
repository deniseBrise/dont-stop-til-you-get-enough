"""A model is checked before its first test, apart from its discovery."""

import pytest

from dontstop.jobs import lane, process
from tests.jobs.office import Office, catalog_of, model_of


@pytest.fixture
def office(tmp_path, monkeypatch):
    monkeypatch.setattr(process, "MODEL_DELAY", 1.5)
    monkeypatch.setattr(process, "LONGEST_TICK", 0.15)
    monkeypatch.setattr(lane, "PATIENCE", 1.0)
    office = Office(tmp_path, catalog=catalog_of(models=["random", "sly"]), checks=True)
    yield office
    office.close()


def launch(office, *kinds, model="fake-sly"):
    """Launch a test of one setting for each kind of this model."""
    from dontstop.jobs.definition import Definition

    game, model = office.catalog.game("fake-quick"), office.catalog.model(model)
    choices = {"bonus": ["no"], "level": [1], "tickets": [1]}
    definition = Definition((3_000,), choices, {"kind": list(kinds)})
    version = office.histories.current("fake-quick")
    return office.supervisor.launch(game, model, definition, 2, version)


def checks(office):
    rows = office.database.read("SELECT grains, content FROM work_units WHERE kind = 'check'")
    return [(row["grains"], bool(row["content"])) for row in rows]


def states(office, test):
    query = (
        "SELECT json_extract(parameters, '$.kind') AS kind, state, cause FROM results"
        " JOIN variants ON variants.id = results.variant WHERE test = ?"
    )
    rows = office.database.read(query, (test.bytes,))
    return {row["kind"]: (row["state"], row["cause"]) for row in rows}


def test_only_the_settings_that_lie_are_refused(office):
    test = launch(office, "honest", "liar")

    done = office.finish(test, 60)

    found = states(office, test)
    assert found["honest"] == ("done", None)
    assert found["liar"][0] == "failed"
    assert "Rusé fictif" in found["liar"][1]
    assert "loi" in found["liar"][1]
    assert done.failed == 1

    # A check is done once for a version: the next test does not repeat it.
    before = len(checks(office))
    again = launch(office, "honest", "liar")
    office.finish(again, 60)
    assert len(checks(office)) == before
    assert states(office, again)["liar"][0] == "failed"


def test_other_parameters_that_get_stuck_do_not_count(office):
    """Checking « honest » calls the next parameters too: here, « liar » then « stuck »."""
    catalog = office.catalog
    source = model_of("sly").source.replace('("honest", "liar", "stuck")', '("honest", "stuck")')
    catalog.found.models = [model_of("random"), model_of("sly", source)]

    test = launch(office, "honest")

    office.finish(test, 90)
    assert states(office, test)["honest"] == ("done", None)


def test_a_model_stuck_during_its_check_only_loses_these_parameters(office):
    test = launch(office, "honest", "stuck")

    office.finish(test, 90)

    found = states(office, test)
    assert found["honest"] == ("done", None)
    assert found["stuck"][0] == "failed"
    assert "bloqué" in found["stuck"][1]


def test_a_changed_file_is_checked_again_even_for_a_model_of_the_app(office):
    office.finish(office.launch("random"))
    assert checks(office) == []

    source = model_of("random").source + "\n# a comment\n"
    office.catalog.found.models = [model_of("random", source)]
    test = office.launch("random")
    office.finish(test, 60)

    assert len(checks(office)) == 11
    assert not any(failed for _, failed in checks(office))
    assert office.rows(test, "state") == [("done",)]


def test_a_process_never_serves_two_games(tmp_path):
    """The same model and the same form of ticket, but other numbers."""
    office = Office(tmp_path, catalog=catalog_of(games=["quick", "wide"]))
    from tests.fakes import fake_history

    wide = office.catalog.game("fake-wide")
    import numpy as np

    draws = wide.redraw(fake_history(12), 12, np.random.default_rng(3))
    office.histories.save("fake-wide", draws)
    pids = []
    for game in ("fake-quick", "fake-wide", "fake-quick"):
        test = office.launch("random", game=game)
        office.finish(test)
        pids += [seat.worker.process.pid for seat in office.supervisor._lane.seats]
    first, second, third = pids
    assert first != second != third
    chances = [row["v0"] for row in office.database.read("SELECT v0 FROM results ORDER BY rowid")]
    # 1 chance in 15, then 1 in 36, to win 20 € for 3 €.
    assert chances == pytest.approx([20 / 15 / 3, 20 / 36 / 3, 20 / 15 / 3])
    office.close()
