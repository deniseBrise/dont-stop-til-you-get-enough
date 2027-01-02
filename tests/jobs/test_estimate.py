"""How long a test will take is told before anything is played."""

import time

import pytest

from dontstop.jobs.estimate import estimate
from dontstop.jobs.speeds import Speeds
from tests.jobs.office import Office

MANY = {"bonus": ["no", "yes"], "level": [1, 2, 3], "tickets": [1, 2]}


@pytest.fixture
def office(tmp_path):
    office = Office(tmp_path)
    yield office
    office.close()


def guess(office, test, checks=0):
    """Estimate a test that was already launched, from what is known now."""
    saved = office.test(test)
    game, model = office.catalog.game(saved.game), office.catalog.model(saved.model)
    history = office.histories.current(saved.game)
    planners = saved.definition.planners(game, model, history.draws)
    speeds = Speeds(office.database, model, history.count)
    return estimate(planners, saved.definition.stakes, saved.passes, speeds, 1, checks)


def test_the_first_estimate_says_that_it_is_approximate(office):
    office.supervisor.held = True  # nothing starts
    test = office.launch(**MANY, passes=10)

    found = guess(office, test)

    assert found.approximate
    assert 0 < found.first < found.total
    assert office.rows(test, "id") == []
    assert office.test(test).begun is False


def work(office):
    """Seconds that the workers have spent so far, whatever else the computer was doing.

    A clock would not do: a virtual machine can freeze for seconds while a test runs.
    """
    return office.database.one("SELECT SUM(seconds) FROM timings")[0]


@pytest.mark.parametrize("model", ["random", "fake-asked"])
def test_after_a_first_test_the_estimate_is_within_a_factor_of_two(office, model):
    # As many passes as a real first test: a few milliseconds of work would teach nothing.
    office.finish(office.launch(model, tickets=[1, 2], passes=100))
    # Another size, and other questions for the model.
    options = {"tastes": [1, 2]} if model == "fake-asked" else MANY
    passes = 40 if model == "fake-asked" else 400
    office.supervisor.held = True
    test = office.launch(model, stakes=(15, 30), passes=passes, **options)
    found = guess(office, test)
    before = work(office)
    office.supervisor.relaunch_queue()

    office.finish(test, 90)

    spent = work(office) - before
    assert not found.approximate
    assert spent / 2 < found.total < spent * 2


def test_answers_that_are_kept_are_not_counted_again(office):
    office.order(delay=0.01)
    office.finish(office.launch("fake-asked", passes=1))
    office.supervisor.held = True
    same, other = (office.launch("fake-asked", tastes=[taste], passes=1) for taste in (0, 1))

    assert guess(office, same).first < guess(office, other).first / 3


def test_a_check_is_counted(office):
    office.supervisor.held = True
    test = office.launch("random")

    assert guess(office, test, checks=1).first > guess(office, test).first + 5


def test_an_estimate_is_quick_even_with_everything_ticked():
    from dontstop.evaluation.planning import GameTable, Planner
    from dontstop.games.loto import Loto
    from dontstop.models.random import RandomModel
    from dontstop.storage.database import Database
    from tests.games.loto_fakes import fake_draws

    loto, history = Loto(), fake_draws(count=1_119, day="2020-01-01")
    parameters = [{"numbers": numbers} for numbers in ("all", "low", "high")]
    table = GameTable(loto, history)
    database = Database(":memory:")
    speeds = Speeds(database, RandomModel(), 1_119)
    stakes = [20_000 * (number + 1) for number in range(50)]
    spent = []
    for _ in range(3):  # the best of a few tries: this is about the code, not the computer
        began = time.perf_counter()
        planner = Planner(
            loto, RandomModel(), history, loto.every_setting(), parameters, None, table
        )
        counts, found = planner.count(stakes), estimate([planner], stakes, 100, speeds, 1)
        spent.append(time.perf_counter() - began)

    assert min(spent) < 1, spent
    assert counts[1] > 700_000
    assert found.total > 3600
