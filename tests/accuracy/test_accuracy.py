"""The accuracy check: it succeeds, and it fails as soon as a payout is wrong."""

from dataclasses import replace

import numpy as np
import pytest

from dontstop.accuracy.check import check_accuracy
from dontstop.games.loto import Loto
from tests.games.loto_fakes import fake_draws

loto = Loto()


def failures(report):
    return [line for line in report if not line.ok]


@pytest.fixture(scope="module")
def history():
    """Fictional draws, with a jackpot and payouts that change from one draw to another."""
    draws = loto.redraw(fake_draws(), 120, np.random.default_rng(3))
    draws["ranks"][::2] *= 2
    draws["ranks"][5, 0] = 90_000_000
    draws["second_ranks"][7, 0] = 100_000_000
    return draws


def test_every_option_of_the_game_is_checked(history):
    report = check_accuracy(loto, history, passes=20, stake=22_000)

    assert failures(report) == []
    names = " ".join(line.setting for line in report)
    for option in ("2nd tirage", "Numéro7", "7 numéros", "grille simple", "codes"):
        assert option in names
    assert {line.indicator for line in report} >= {"return", "big_win", "jackpot", "win"}


def wrong(**methods):
    return type("Wrong", (Loto,), methods)()


def one_euro_too_many(self, setting, draws):
    main, first, second = Loto._ticket_amounts(self, setting, draws)
    main = main.copy()
    main[:, 2, 0] += 100 * (main[:, 2, 0] > 0)
    return main, first, second


def generous_numero7(self, setting, combinations, draws):
    sides = Loto.side_law(self, setting, combinations, draws)
    return tuple(
        replace(side, law=replace(side.law, amounts=side.law.amounts + 10))
        if side.key == "numero7"
        else side
        for side in sides
    )


def flat_jackpot(self, setting, tickets, draws):
    return np.full(len(draws), 1e-7)


@pytest.mark.parametrize(
    ("game", "setting", "indicator"),
    [
        (wrong(_ticket_amounts=one_euro_too_many), "grille simple", "return"),
        (wrong(side_law=generous_numero7), "Numéro7 à 1 €", "return"),
        (wrong(jackpot_probability=flat_jackpot), "grille simple", "jackpot"),
    ],
    ids=["a rank", "Numéro7", "jackpot"],
)
def test_a_wrong_payout_is_noticed(game, setting, indicator, history):
    report = check_accuracy(game, history, passes=2, stake=22_000, trials=100, only=(setting,))

    assert indicator in {line.indicator for line in failures(report)}


@pytest.mark.history
def test_the_real_history_passes_the_check(real_history):
    report = check_accuracy(loto, real_history, passes=30)

    assert failures(report) == []
