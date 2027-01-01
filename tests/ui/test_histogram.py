"""The spread of the trials, by slices of what they get back."""

import numpy as np
import pytest

from dontstop.evaluation.tally import BRACKETS, Tally
from dontstop.ui.histogram import name, slices


def test_every_trial_is_in_one_slice():
    rng = np.random.default_rng(1)
    brackets = rng.integers(0, 50, BRACKETS)
    tally = Tally(trials=int(brackets.sum()), brackets=brackets)

    found = slices(tally)

    assert sum(one.share for one in found) == pytest.approx(1)
    assert found[3].share == pytest.approx(brackets[150:200].sum() / tally.trials)
    assert found[-1].share == pytest.approx(brackets[2000:].sum() / tally.trials)


def test_slices_are_named_by_their_bounds():
    tally = Tally(trials=1, brackets=np.eye(1, BRACKETS, 999, dtype=np.int64)[0])

    found = slices(tally)

    held = next(one for one in found if one.share)
    assert name(held) == "de 95 à 100 % de la mise"  # 99.9 %: less than the stake
    assert name(found[-1]) == "200 % de la mise ou plus"
