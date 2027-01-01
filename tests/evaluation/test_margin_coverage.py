"""The margins keep their promise: the intervals hold the true values."""

import numpy as np

from dontstop.evaluation.engine import KnownLaw
from dontstop.evaluation.indicators import IndicatorList
from dontstop.evaluation.margins import half_width
from dontstop.evaluation.passes import derived_rng
from dontstop.evaluation.tally import Tally
from tests.evaluation.plays import laws_of, loto, loto_history, loto_play


def test_the_intervals_hold_the_true_values():
    """A short version of `tools/margin_coverage.py`, on the case that used to fail."""
    size, rounds = 250, 40
    base = loto_history(size)
    play = loto_play(base, stake=22, picked="low")
    laws, names = laws_of(play), IndicatorList.of(loto)

    def results(history, passes, *key):
        source = KnownLaw(loto, play, laws, history)
        return source, [source.run(derived_rng(5, *key, number)) for number in range(passes)]

    def other(history, *key):
        return loto.redraw(history, size, derived_rng(6, *key))

    many = [results(other(base, "true", n), 4, "true", n) for n in range(400)]
    whole = Tally.total(tally for _, tallies in many for tally in tallies)
    held = {"median": 0, "win": 0}
    for number in range(rounds):
        history = other(base, "round", number)
        source, tallies = results(history, 100, "round", number)
        tally = Tally.total(tallies)
        played = [results(other(history, number, n), 10, number, n) for n in range(60)]
        samples = np.array(
            [[names.sample(each.exact, one, tally.median) for one in many] for each, many in played]
        )
        halves = half_width(np.moveaxis(names.with_medians(samples, tally, 100), 2, 0), 100)
        values = names.values(source.exact, tally)
        for name, true in (("median", whole.median), ("win", whole.win_share)):
            place = names.names.index(name)
            held[name] += abs(values[place] - true) <= halves[place] + 1e-9

    # 95 % is expected: fewer than 33 out of 40 has less than one chance in a hundred.
    assert min(held.values()) >= 33
