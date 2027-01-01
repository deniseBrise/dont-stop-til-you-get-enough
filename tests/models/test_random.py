"""The random model."""

from datetime import date

import numpy as np
import pytest

from dontstop.catalog.choices import Form, Pool
from dontstop.catalog.discovery import app_folders, discover
from dontstop.games.loto import Loto
from dontstop.models.random import RandomModel
from tests.fakes import FakeGame
from tests.games.loto_fakes import fake_draws, setting

loto, model = Loto(), RandomModel()
SIMPLE = loto.form(setting()).form


def pick(count, numbers="all", form=SIMPLE, seed=3):
    rng = np.random.default_rng(seed)
    return model.tickets(form, {"numbers": numbers}, None, count, rng)


def frequencies_are_fair(tickets, column, pool, allowed):
    picked = tickets[:, column]
    seen = np.bincount(picked.ravel(), minlength=pool.high + 1)[pool.low :]
    expected = np.where(np.isin(pool.numbers, allowed), picked.size / len(allowed), 0)
    return np.abs(seen - expected).max() < 5 * np.sqrt(expected.max())


@pytest.mark.parametrize(
    ("numbers", "allowed"),
    [("all", range(1, 50)), ("low", range(1, 32)), ("high", range(32, 50))],
)
def test_every_allowed_number_comes_as_often(numbers, allowed):
    tickets = pick(40_000, numbers)

    assert loto.is_valid(tickets, SIMPLE)
    assert frequencies_are_fair(tickets, slice(0, 5), loto.NUMBERS, allowed)
    assert frequencies_are_fair(tickets, slice(5, 6), loto.CHANCES, range(1, 11))


def test_pairs_of_numbers_are_as_likely_as_each_other():
    form = Form((Pool("balls", "Boules", 1, 5),), (2,))
    tickets = np.sort(pick(20_000, form=form), axis=1)

    _, seen = np.unique(tickets, axis=0, return_counts=True)
    assert len(seen) == 10
    assert np.abs(seen - 2000).max() < 5 * np.sqrt(2000)


def test_asking_for_more_tickets_does_not_change_the_first_ones():
    assert (pick(200)[:7] == pick(7)).all()


def test_the_parameter_follows_the_numbers_of_the_game():
    (numbers,) = model.parameters(loto)

    assert [value.label for value in numbers.values] == ["tous", "1 à 31", "32 à 49"]
    assert numbers.checked == ("all",)
    assert "FDJ" in numbers.help


def test_a_game_with_few_numbers_only_has_all_of_them():
    class Small(FakeGame):
        @property
        def largest_form(self):
            return Form((Pool("balls", "Boules", 1, 20),), (5,))

    (numbers,) = model.parameters(Small())

    assert [value.key for value in numbers.values] == ["all"]


def test_a_range_too_small_for_the_largest_ticket_is_not_proposed():
    class Tight(FakeGame):
        @property
        def largest_form(self):
            return Form((Pool("balls", "Boules", 1, 35),), (5,))

    (numbers,) = model.parameters(Tight())

    assert [value.key for value in numbers.values] == ["all", "low"]


@pytest.mark.parametrize("numbers", ["all", "low", "high"])
@pytest.mark.parametrize("counts", [{}, {"numbers": 7, "chances": 2}])
def test_the_declared_law_agrees_with_the_tickets(numbers, counts):
    """The odds of each outcome, from the law, match what real tickets pay."""
    choices = setting(second_draw="yes", **counts)
    form = loto.form(choices).form
    draws = fake_draws(numbers=(3, 17, 32, 40, 49), chance=4, second=(3, 17, 31, 33, 48))
    law = loto.outcome_law(choices, model.ticket_law(form, {"numbers": numbers}, None), draws)
    size = 200_000

    tickets = pick(size, numbers, form)[None].astype(np.uint8)
    paid = loto.payout(choices, tickets, draws)[0][0]

    for amount in np.unique(law.amounts[law.probabilities > 1e-4]):
        expected = law.probabilities[law.amounts == amount].sum()
        error = 5 * np.sqrt(expected * (1 - expected) / size)
        assert (paid == amount).mean() == pytest.approx(expected, abs=error)


def test_the_law_never_looks_at_the_history():
    assert model.law_depends_on_history is False


def test_the_model_is_found_by_the_app():
    found = discover(app_folders())

    assert found.problems == []
    assert [game.key for game in found.games] == ["loto"]
    assert {each.key for each in found.models} == {"random", "fixed"}
    assert loto.price_dates == (date(2019, 11, 6),)
