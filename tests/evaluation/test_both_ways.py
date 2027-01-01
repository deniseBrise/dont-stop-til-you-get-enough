"""The two ways to compute a result agree, for every kind of option of the Loto."""

import pytest

from dontstop.evaluation.engine import KnownLaw
from tests.evaluation.plays import laws_of, loto, loto_history, loto_play, passes, real_passes

SETTINGS = [
    {"stake": 22},
    {"stake": 31, "second_draw": "yes"},
    {"stake": 40, "numero7": "1+&2"},
    {"stake": 50, "tickets": 10},
    {"stake": 100, "numbers": 7, "chances": 1},
]


@pytest.mark.parametrize("choices", SETTINGS, ids=str)
def test_both_ways_to_compute_agree_for_random_tickets(choices):
    history = loto_history(40)
    play = loto_play(history, **choices)
    source = KnownLaw(loto, play, laws_of(play), history)

    drawn = passes(source, 1_500)
    real = real_passes(loto, play, history, range(1_500))

    trials = drawn.trials
    assert real.trials == trials
    assert real.stakes == drawn.stakes
    # Trials of a pass share their tickets: its results are less precise, hence the margins.
    assert real.gains["tickets"] == pytest.approx(1_500 * source.exact.gains["tickets"], rel=0.08)
    assert real.wins / trials == pytest.approx(drawn.wins / trials, abs=0.012)
    assert real.median == pytest.approx(drawn.median, abs=0.03)
    assert real.big_trials / trials == pytest.approx(source.exact.value("big_win"), abs=0.004)
    assert real.jackpot_chance == pytest.approx(source.exact.value("jackpot"), rel=1e-3)
