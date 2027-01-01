"""Models whose law changes with the history: one law per draw."""

import numpy as np
import pytest

from dontstop.catalog.laws import TicketLaw
from dontstop.evaluation.engine import KnownLaw
from dontstop.evaluation.passes import derived_rng
from tests.evaluation.plays import laws_of, loto, loto_history, loto_play

CHANCES = tuple(range(1, 11))


def law(*numbers):
    return (TicketLaw((tuple(numbers), CHANCES)),)


@pytest.mark.parametrize("choices", [{}, {"second_draw": "yes"}, {"tickets": 10}], ids=str)
def test_the_same_law_at_every_draw_changes_nothing(choices):
    history = loto_history(40)
    play = loto_play(history, stake=60, **choices)
    laws = laws_of(play)

    once = KnownLaw(loto, play, laws, history)
    every = KnownLaw(loto, play, [laws] * 40, history)

    assert every.exact == once.exact
    assert (every.gains(derived_rng(1)) == once.gains(derived_rng(1))).all()


def test_each_draw_follows_its_own_law():
    history = loto_history(40)
    play = loto_play(history, stake=22)
    low, high = law(*range(1, 32)), law(*range(32, 50))
    laws = [low if draw % 3 else high for draw in range(40)]

    mixed = KnownLaw(loto, play, laws, history).exact

    by_draw = []
    for draw, each in enumerate(laws):
        alone = history.take(np.array([draw]))
        found = loto.outcome_law(play.setting, each[0], alone)
        by_draw.append((found.amounts * found.probabilities).sum() * play.draws)
    assert mixed.gains["tickets"] == pytest.approx(sum(by_draw))


def test_the_jackpot_counts_the_numbers_of_each_law():
    history = loto_history(40)
    history["ranks"][:, 0] = 100_000_000
    play = loto_play(history, stake=300, tickets=100)
    few, many = law(1, 2, 3, 4, 5, 6), law(*range(1, 50))

    mixed = KnownLaw(loto, play, [few, many] * 20, history).exact.value("jackpot")
    bounds = [KnownLaw(loto, play, each, history).exact.value("jackpot") for each in (few, many)]

    assert mixed == pytest.approx(sum(bounds) / 2)
