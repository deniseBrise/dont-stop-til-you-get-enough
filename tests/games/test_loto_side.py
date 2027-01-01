"""Numéro7, Loto codes, calendar and made-up histories of the Loto."""

import itertools
import math
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from dontstop.catalog.draws import Draws
from dontstop.games.loto import Loto
from tests.games.loto_fakes import fake_draws, setting

loto = Loto()
PARIS = ZoneInfo("Europe/Paris")


def numero7(formula):
    laws = loto.side_law(setting(numero7=formula), 1, fake_draws())
    return [side for side in laws if side.key == "numero7"]


def enumerate_numero7(option):
    """Work out the prizes digit by digit, from the text of the rules, in cents."""
    alone = (0, 100, 500, 5_000, 50_000, 250_000, 2_500_000, 25_000_000)
    helped = (0, 100, 150, 600, 6_000, 60_000, 300_000, 3_000_000)

    def prize(digits, moved=None):
        right = [digit == 0 or at == moved for at, digit in enumerate(digits)]
        if all(right):
            return (alone if moved is None else helped)[7]
        first, last = right.index(False), right[::-1].index(False)
        start = helped if moved is not None and moved < first else alone
        end = helped if moved is not None and moved >= 7 - last else alone
        return start[first] + end[last]

    law = {}
    # Each digit is right (1 chance in 10), one away (2 in 10) or further away (7 in 10).
    for digits in itertools.product((0, 1, 2), repeat=7):
        best = prize(digits)
        if option:
            best = max([best, *(prize(digits, at) for at in range(7) if digits[at] == 1)])
        chance = math.prod((0.1, 0.2, 0.7)[digit] for digit in digits)
        law[best] = law.get(best, 0) + chance
    del law[0]
    return law


@pytest.mark.parametrize(("formula", "option"), [("1", False), ("1+", True)])
def test_the_table_of_numero7_agrees_with_a_full_enumeration(formula, option):
    (side,) = numero7(formula)
    law = dict(zip(side.law.amounts[0].tolist(), side.law.probabilities[0], strict=True))

    # The rules round each "one chance in" to a few digits.
    assert law == pytest.approx(enumerate_numero7(option), rel=5e-3)


@pytest.mark.parametrize(
    ("formula", "cost", "mean"),
    [("1", 100, 0.566), ("1+", 200, 1.230), ("2", 200, 2 * 0.566), ("2+", 400, 2 * 1.230)],
)
def test_price_and_theoretical_return_of_numero7(formula, cost, mean):
    (side,) = numero7(formula)

    assert loto.cost(setting(numero7=formula), date(2026, 12, 28)).side == cost
    assert (side.law.amounts * side.law.probabilities).sum() / 100 == pytest.approx(mean, abs=1e-3)


def test_the_fifteen_formulas_of_numero7():
    line = next(line for line in loto.parameters() if line.key == "numero7")
    games = [sum(side.count for side in numero7(value.key)) for value in line.values]

    assert (games.count(0), games.count(1), games.count(2)) == (1, 4, 10)


def test_each_simple_combination_takes_part_in_the_codes_raffle():
    # A fictional draw with 5,000,000 combinations: what the odds of ranks 6, 8 and 9 give.
    played, odds = 5_000_000, (9460 / 2_118_760, 132_440 / 2_118_760)
    winners = [0] * 9
    winners[5] = round(played * odds[0])
    winners[7] = round(played * odds[1])
    nothing = (1_086_008 + 5 * 135_751) / 1_906_884
    winners[8] = round(played * nothing / 10)

    (side,) = loto.side_law(setting(), 42, fake_draws(winners=winners))

    assert (side.key, side.count) == ("codes", 42)
    assert side.law.amounts.tolist() == [[2_000_000]]
    assert side.law.probabilities[0, 0] == pytest.approx(10 / played, rel=1e-4)


# Calendar


def next_days(after, count=3):
    return [draw.day for draw in loto.next_draws(after, count)]


def test_the_draws_after_the_last_known_one():
    after = datetime(2026, 12, 28, 23, 59, tzinfo=PARIS)

    assert next_days(after) == [date(2026, 12, 30), date(2027, 1, 2), date(2027, 1, 4)]


def test_on_a_draw_night_the_next_draw_is_the_following_one():
    assert next_days(datetime(2026, 12, 28, 23, tzinfo=PARIS), 1) == [date(2026, 12, 30)]
    assert next_days(datetime(2026, 12, 28, 19, tzinfo=PARIS), 1) == [date(2026, 12, 28)]


def test_the_time_zone_of_the_machine_does_not_matter():
    monday_evening = datetime(2026, 12, 28, 23, tzinfo=PARIS)

    for zone in ("America/Los_Angeles", "Asia/Tokyo"):
        assert next_days(monday_evening.astimezone(ZoneInfo(zone)), 1) == [date(2026, 12, 30)]


def test_the_deadline_is_a_quarter_past_eight_in_paris():
    (draw,) = loto.next_draws(datetime(2026, 7, 1, 12, tzinfo=PARIS), 1)

    assert draw.deadline == datetime(2026, 7, 1, 20, 15, tzinfo=PARIS)
    assert draw.deadline.utcoffset().total_seconds() == 7200


def test_no_date_is_given_from_the_new_formula_on():
    assert next_days(datetime(2027, 10, 1, tzinfo=PARIS)) == [date(2027, 10, 2)]
    assert next_days(datetime(2027, 10, 4, tzinfo=PARIS)) == []


# Made-up histories


def varied_history():
    """Two fictional kinds of draws, whose payouts tell them apart."""
    poor = fake_draws(count=50, day="2020-01-01")
    rich = fake_draws(ranks=[9] * 9, winners=[7] * 9, second_ranks=[5] * 4, day="2020-03-01")
    return Draws.join([poor, rich])


def test_made_up_draws_are_fair():
    made_up = loto.redraw(varied_history(), 20_000, np.random.default_rng(5))

    for name, size, picked in (("numbers", 49, 5), ("second", 49, 5), ("chance", 10, 1)):
        column = made_up[name]
        assert column.shape == (20_000, picked)
        assert (np.diff(np.sort(column, axis=1), axis=1) > 0).all()
        seen = np.bincount(column.ravel(), minlength=size + 1)
        expected = 20_000 * picked / size
        assert seen[0] == 0
        assert np.abs(seen[1:] - expected).max() < 5 * np.sqrt(expected)


def test_made_up_draws_take_all_their_payouts_from_one_real_draw():
    made_up = loto.redraw(varied_history(), 2_000, np.random.default_rng(5))

    rich = made_up["ranks"][:, 0] == 9
    assert 0 < rich.sum() < 200
    assert (made_up["winners"][rich] == 7).all()
    assert (made_up["second_ranks"][rich] == 5).all()
    assert not (made_up["second_ranks"][~rich] == 5).any()


@pytest.mark.parametrize("count", [20, 51, 1000])
def test_made_up_draws_have_dates_in_order(count):
    made_up = loto.redraw(varied_history(), count, np.random.default_rng(5))

    assert len(made_up) == count
    assert (np.diff(made_up.days).astype(int) > 0).all()
