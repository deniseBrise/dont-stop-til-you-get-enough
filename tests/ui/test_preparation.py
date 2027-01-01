"""What the screen « Tester » announces before a test. Nothing is played."""

import time

import pytest

from dontstop.evaluation.planning import GameTable
from dontstop.games.loto import Loto
from dontstop.history.store import Histories
from dontstop.jobs.definition import Definition
from dontstop.storage.database import Database
from dontstop.ui.preparation import NOTCHES, prepare, stakes_between
from tests.history.files import fake_file, loto_rows
from tests.jobs.office import model_of

GAME = Loto()
USUAL = {line.key: list(line.checked) for line in GAME.parameters()}
ONE = {"second_draw": ["no"], "numero7": ["none"], "multiple": ["no"], "tickets": [1]}
STAKES = (110, 220, 330)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    database = Database(tmp_path_factory.mktemp("fake") / "fake.sqlite3")
    draws = GAME.read_history(fake_file(loto_rows(160))).draws
    version = Histories(database).save("loto", draws)
    yield database, version, GameTable(GAME, version.draws)
    database.close()


def ask(world, choices, stakes=STAKES, model="random", passes=100, typed=None, parameters=None):
    database, version, table = world
    model = model_of(model)
    usual = {line.key: list(line.checked) for line in model.parameters(GAME)}
    definition = Definition(
        tuple(stake * 100 for stake in stakes), choices, parameters or usual, typed=typed or {}
    )
    return prepare(database, GAME, model, version, table, definition, passes, cores=1)


# Stakes


def test_the_sliders_go_from_10_to_10000_euros():
    assert NOTCHES[:3] == (10, 20, 30)
    assert NOTCHES[98:103] == (990, 1000, 1500, 2000, 2500)
    assert NOTCHES[-1] == 10_000


@pytest.mark.parametrize(
    ("asked", "stakes", "step"),
    [
        ((110, 330, 110), (110, 220, 330), 110),
        ((100, 330, 100), (100, 200, 300), 100),
        ((110, 110, 50), (110,), 50),
        ((10, 500, 10), tuple(range(10, 501, 10)), 10),
        ((10, 10_000, 10), tuple(range(10, 10_000, 200)), 200),
    ],
)
def test_the_stakes_of_a_range(asked, stakes, step):
    found = stakes_between(*asked)

    assert found == (stakes, step)
    assert len(stakes) <= 50


# Settings


def test_the_first_opening_offers_8_settings_and_24_results(world):
    found = ask(world, USUAL)

    assert (found.settings, found.results) == (8, 24)
    assert found.can_start
    assert found.estimate.approximate  # nothing was ever launched here


def test_values_are_crossed(world):
    ticked = {"second_draw": ["no", "yes"], "tickets": [1, 2, 5]}

    assert ask(world, ONE | ticked).settings == 6


@pytest.mark.parametrize(
    ("numbers", "chances", "multiple", "settings"),
    [([7], [1, 2], ["no", "yes"], 3), ([7, 5], [1], ["yes"], 1), ([5], [1], ["yes"], 0)],
)
def test_simple_and_multiple_tickets(world, numbers, chances, multiple, settings):
    ticked = ONE | {"multiple": multiple, "numbers": numbers, "chances": chances}

    found = ask(world, ticked)

    assert found.settings == settings
    assert found.can_start == (settings > 0)
    if not settings:
        assert "grille simple" in found.explained
        assert "« non »" in found.explained


def test_an_empty_line_is_named(world):
    found = ask(world, ONE | {"tickets": []})

    assert found.blank.label == "Grilles par tirage"
    assert not found.can_start


def test_a_line_that_does_not_apply_can_be_empty(world):
    assert ask(world, ONE | {"numbers": [], "chances": []}).can_start


def test_combinations_that_cannot_be_played_are_counted_with_their_reason(world):
    ticked = ONE | {"multiple": ["yes"], "numbers": [7, 9], "chances": [1, 10], "tickets": [1, 10]}

    found = ask(world, ticked, stakes=(110, 330))

    # 9 numbers and 10 Chance numbers are forbidden; 10 such tickets cost too much.
    assert found.removed["forbidden"] > 0
    assert found.removed["expensive"] > 0
    assert found.settings + sum(found.removed.values()) == 2 * 2 * 2
    assert found.partly > 0


def test_everything_is_counted_within_a_second(world):
    """The user changes a box: the whole game, with 50 stakes, is counted again."""
    every = {line.key: [value.key for value in line.values] for line in GAME.parameters()}
    stakes, _ = stakes_between(10, 500, 10)
    spent = []
    for _ in range(3):
        began = time.perf_counter()
        found = ask(world, every, stakes)
        spent.append(time.perf_counter() - began)

    assert found.results > 100_000
    assert min(spent) < 0.8


# Typed tickets


def test_as_many_tickets_as_the_playable_settings_need(world):
    ticked = ONE | {
        "multiple": ["no", "yes"],
        "numbers": [7],
        "chances": [1],
        "tickets": [1, 2],
    }
    some = {"5+1": [[1, 2, 3, 4, 5, 1], [6, 7, 8, 9, 10, 1]], "7+1": [[1, 2, 3, 4, 5, 6, 7, 1]]}

    found = ask(world, ticked, model="fixed", typed=some)

    assert {key: count for key, (_, count) in found.needed.items()} == {"5+1": 2, "7+1": 2}
    assert found.missing(some) == {"5+1": 0, "7+1": 1}
    assert not found.can_start
    assert found.unranked  # so few tickets never say much about big wins
    # Ten tickets of 7 numbers cost 462 €, above every stake.
    ticked["tickets"] = [10]
    needed = ask(world, ticked, model="fixed").needed
    assert {key: count for key, (_, count) in needed.items()} == {"5+1": 10}


def test_a_duration_measured_on_this_machine_is_not_rough(world):
    database = world[0]
    before = ask(world, ONE)
    with database.write() as connection:
        connection.execute("INSERT INTO timings VALUES (?, 'play', 50, 10)", (b"fake",))

    found = ask(world, ONE)

    with database.write() as connection:
        connection.execute("DELETE FROM timings")
    assert not found.estimate.approximate
    assert found.estimate.first > before.estimate.first  # five times slower than assumed
    assert found.estimate.first <= found.estimate.total
