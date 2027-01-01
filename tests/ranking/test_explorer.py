"""Every saved result of a game: sorted, filtered, and read a page at a time."""

import time

import numpy as np
import pytest

from dontstop.catalog.choices import canonical
from dontstop.evaluation.indicators import COMMON
from dontstop.jobs.store import TestStore
from dontstop.ranking.explorer import Explorer, Query, Range
from dontstop.ranking.score import default_weights, scores
from dontstop.storage import ids
from dontstop.storage.database import Database
from tests.ranking.results import add_results, add_test

HISTORY = ids.new()
WEIGHTS = {tuple(COMMON): default_weights("least_loss", COMMON)}


@pytest.fixture
def database(tmp_path):
    database = Database(tmp_path / "fake.sqlite3")
    yield database
    database.close()


@pytest.fixture
def explorer(database):
    """Two tests of 20 results, and one of another game."""
    with database.write() as connection:
        for number, count in ((1, 20), (2, 20)):
            test = add_test(connection, number, HISTORY)
            add_results(connection, test, count, seed=number, stakes=(11_000, 33_000))
        other = add_test(connection, 3, HISTORY, game="other")
        add_results(connection, other, 5, game="other")
    return Explorer(database, TestStore(database).all("fake"))


def ask(explorer, **options):
    return explorer.find(Query(weights=WEIGHTS, **options))


def column(explorer, order, name):
    return [row[name] for row in explorer.rows(order, 0, len(order))]


def test_every_result_of_the_game_is_there_latest_first(explorer):
    order = ask(explorer)

    assert len(order) == 40
    numbers = [explorer.test_of(row).number for row in explorer.rows(order, 0, 40)]
    assert numbers == [2] * 20 + [1] * 20


def test_failed_settings_have_no_line(database, explorer):
    with database.write() as connection:
        connection.execute("UPDATE results SET state = 'failed' WHERE stake = 11000")

    assert len(ask(explorer)) == 20


@pytest.mark.parametrize(
    ("sort", "column_name"),
    [
        ("return", "v0"),
        ("margin:return", "m0"),
        ("win", "v2"),
        ("stake", "stake"),
        ("real_stake", "real_stake"),
        ("trials", "trials"),
    ],
)
@pytest.mark.parametrize("down", [False, True])
def test_a_column_is_sorted(explorer, sort, column_name, down):
    found = column(explorer, ask(explorer, sort=sort, down=down), column_name)

    assert found == sorted(found, reverse=down)


def test_the_median_is_sorted_and_filtered_in_euros(explorer):
    order = ask(explorer, sort="median", ranges={"median": Range(low=10_000)})

    euros = [row["v1"] * row["real_stake"] for row in explorer.rows(order, 0, len(order))]
    assert euros == sorted(euros)
    assert 0 < len(euros) <= 20
    assert min(euros) >= 10_000


def test_the_score_follows_the_weights(explorer):
    for weights in (WEIGHTS[tuple(COMMON)], default_weights("big_win", COMMON)):
        query = Query(weights={tuple(COMMON): weights}, sort="score", down=True)
        rows = explorer.rows(explorer.find(query), 0, 40)

        partials = np.array([[row[f"p{n}"] for n in range(5)] for row in rows])
        expected = scores(partials, weights)
        assert expected.tolist() == sorted(expected, reverse=True)
        assert [row["score"] for row in explorer.with_scores(rows, query.weights)] == (
            pytest.approx(expected)
        )


def test_results_without_a_margin_come_last_both_ways(database, explorer):
    with database.write() as connection:
        connection.execute("UPDATE results SET m0 = NULL WHERE stake = 11000")

    for down in (False, True):
        found = column(explorer, ask(explorer, sort="margin:return", down=down), "m0")
        assert found[-20:] == [None] * 20
        assert None not in found[:20]


def test_an_option_is_sorted_in_the_order_of_its_values(explorer):
    order = ask(explorer, sort="option:tickets")

    first = [explorer.choices(row)[0]["tickets"] for row in explorer.rows(order, 0, 40)]
    assert first == sorted(first)


def test_a_parameter_is_sorted_in_the_order_of_its_values(explorer):
    order = ask(explorer, sort="parameter:numbers", down=True)

    found = [explorer.variant(row)["parameters"]["numbers"] for row in explorer.rows(order, 0, 40)]
    low = found.count("low")
    assert 0 < low < 40
    assert found == ["low"] * low + ["all"] * (40 - low)


def test_filters_add_up(explorer):
    values = np.array(column(explorer, ask(explorer), "v0"))
    limit = float(np.median(values))

    order = ask(explorer, choices={"bonus": ["yes"]}, ranges={"return": Range(low=limit)})

    rows = explorer.rows(order, 0, len(order))
    assert 0 < len(rows) < 20
    assert all(row["v0"] >= limit for row in rows)
    assert all(explorer.choices(row)[0]["bonus"] == "yes" for row in rows)


def test_a_result_that_holds_for_several_choices_is_found_by_each(database, explorer):
    choices = [{"bonus": "no", "tickets": count} for count in (1, 2, 5)]
    with database.write() as connection:
        key = connection.execute("SELECT choices FROM results LIMIT 1").fetchone()["choices"]
        connection.execute(
            "UPDATE choice_sets SET content = ? WHERE id = ?", (canonical(choices), key)
        )
    for count in (1, 2, 5):
        found = explorer.rows(ask(explorer, choices={"tickets": [count]}), 0, 40)
        assert key in [row["choices"] for row in found]


def test_tests_models_and_dates_are_filtered(explorer):
    first = min(explorer.tests, key=lambda test: test.number)

    assert len(ask(explorer, ranges={"test": Range(low=2)})) == 20
    assert len(ask(explorer, ranges={"test": Range(low=1, high=1)})) == 20
    assert len(ask(explorer, models=["fake-model"])) == 40
    assert len(ask(explorer, models=["another"])) == 0
    assert len(ask(explorer, ranges={"stake": Range(high=11_000)})) == 20
    day = first.created.astimezone().date().isoformat()
    assert len(ask(explorer, ranges={"created": Range(low=day)})) == 40
    assert len(ask(explorer, ranges={"created": Range(high="2000-01-01")})) == 0


def test_an_indicator_of_the_game_keeps_its_column_wherever_it_is(database):
    """A new version of a game may list its own indicators in another order."""
    with database.write() as connection:
        for number, own in ((1, ["own:a"]), (2, ["own:b", "own:a"])):
            test = add_test(connection, number, HISTORY, indicators=canonical([*COMMON, *own]))
            values = {
                f"v{5 + place}": {"own:a": 7.0, "own:b": 3.0}[name] + number
                for place, name in enumerate(own)
            }
            add_results(connection, test, 2, seed=number, **values)
    explorer = Explorer(database, TestStore(database).all("fake"))

    order = explorer.find(Query(weights={}, sort="own:a", down=True))

    assert explorer.own == ["own:b", "own:a"]
    rows = explorer.rows(order, 0, 4)
    assert [explorer.value(row, "own:a")[0] for row in rows] == [9, 9, 8, 8]
    assert [explorer.value(row, "own:b")[0] for row in rows] == [5, 5, None, None]


def test_a_page_at_the_end_of_the_table(explorer):
    order = ask(explorer, sort="return")
    every = column(explorer, order, "v0")

    assert [row["v0"] for row in explorer.rows(order, 30, 50)] == every[30:]


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="the time zone cannot be changed here")
def test_dates_are_those_of_the_test_as_they_are_shown(database, monkeypatch):
    """At 0:30 in Paris on 2 January, it is still 1 January in universal time."""
    monkeypatch.setenv("TZ", "Europe/Paris")
    time.tzset()
    with database.write() as connection:
        for number, moment in ((1, "2027-01-01T12:00:00"), (2, "2027-01-01T23:30:00")):
            test = add_test(connection, number, HISTORY, created=f"{moment}+00:00")
            add_results(connection, test, 1, seed=number, created=f"{moment}+00:00")
    explorer = Explorer(database, TestStore(database).all("fake"))

    def numbers(**options):
        order = ask(explorer, **options)
        return [explorer.test_of(row).number for row in explorer.rows(order, 0, 9)]

    assert numbers(ranges={"created": Range(low="2027-01-02")}) == [2]
    assert numbers(ranges={"created": Range(high="2027-01-01")}) == [1]
    assert numbers(sort="created") == [1, 2]
    assert numbers(sort="created", down=True) == [2, 1]
    monkeypatch.undo()
    time.tzset()
