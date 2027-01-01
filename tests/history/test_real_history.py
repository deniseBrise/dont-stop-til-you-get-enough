"""Checks on the official file of the Loto."""

from datetime import date

import pytest

from dontstop.games.loto import Loto
from dontstop.history.calendar import draw_days

pytestmark = pytest.mark.history


def test_the_official_file_holds_every_draw(real_read):
    draws = real_read.draws

    assert len(draws) >= 1119
    assert draws.day(0) == date(2019, 11, 6)
    assert draws.days.tolist() == draw_days(Loto(), draws.day(0), draws.day(len(draws) - 1))


def test_the_period_of_the_specs(real_history):
    assert len(real_history) == 1119
    assert real_history.day(1118) == date(2026, 12, 28)


def test_the_payouts_are_plausible(real_history):
    assert (real_history["ranks"] > 0).all()
    assert (real_history["second_ranks"] > 0).all()
    assert (real_history["ranks"][:, 0] < 100_000_000).sum() == 2
    assert (real_history["second_ranks"][:, 0] >= 100_000_000).sum() == 1
    assert (real_history["codes"] == 10).all()
    assert (real_history["code_payout"] == 2_000_000).all()
