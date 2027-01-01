"""The figures of the specs, on the real history of the Loto."""

import pytest

from dontstop.evaluation.engine import KnownLaw
from tests.evaluation.plays import laws_of, loto, loto_play

pytestmark = pytest.mark.history


def exact(history, without=("codes",), **choices):
    play = loto_play(history, **choices)
    return KnownLaw(loto, play, laws_of(play), history, without=without)


def test_the_return_of_a_simple_ticket(real_history):
    assert exact(real_history).exact.value("return") == pytest.approx(0.539, abs=1e-3)


def test_the_return_with_the_second_draw(real_history):
    found = exact(real_history, second_draw="yes").exact.value("return")

    assert found == pytest.approx(0.562, abs=1e-3)


def test_the_share_of_winning_tickets(real_history):
    source = exact(real_history)
    law = source.components[0].law

    assert law.probabilities.sum(axis=1).mean() == pytest.approx(0.167, abs=1e-3)


def test_big_wins_and_jackpot_of_a_simple_ticket(real_history):
    found = exact(real_history).exact

    assert found.value("big_win") == pytest.approx(0.00122, abs=1e-5)
    assert 1 / found.value("jackpot") == pytest.approx(127_354, abs=1)


def test_a_ticket_of_seven_numbers_returns_as_much_with_more_big_wins(real_history):
    simple = exact(real_history).exact
    multiple = exact(real_history, numbers=7, chances=1).exact

    assert multiple.value("return") == pytest.approx(simple.value("return"))
    assert multiple.value("big_win") == pytest.approx(0.00494, abs=1e-5)


def test_the_second_draw_lowers_the_chance_of_jackpot(real_history):
    found = exact(real_history, second_draw="yes").exact

    assert 1 / found.value("jackpot") == pytest.approx(172_123, abs=1)


def test_codes_change_the_big_wins_of_a_small_stake(real_history):
    with_codes = exact(real_history, stake=10, without=()).exact.value("big_win")
    without = exact(real_history, stake=10).exact.value("big_win")

    assert without == pytest.approx(0.000032, abs=1e-6)
    assert with_codes == pytest.approx(0.00004, abs=3e-6)


def test_every_number_has_the_same_chance_of_jackpot(real_history):
    chances = [exact(real_history, picked=each).exact.value("jackpot") for each in ("all", "high")]

    assert chances[0] == pytest.approx(chances[1])
