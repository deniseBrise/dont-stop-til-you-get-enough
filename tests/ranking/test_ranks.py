"""Ranks, ties, uncertain and beaten settings."""

import numpy as np
import pytest

from dontstop.ranking.ranks import beaten, combined_margin, rank

ALL, LOW, HIGH = 0, 1, 2


def ranks_of(scores, margins, groups=None):
    groups = [ALL] * len(scores) if groups is None else groups
    return rank(np.array(scores), np.array(margins, dtype=float), np.array(groups))


def uncertain(ranking):
    return ranking.uncertain_at(np.arange(len(ranking.ranks))).tolist()


def test_the_combined_margin_depends_on_the_model():
    assert combined_margin(0.6, 0.6, same=True) == pytest.approx(0.85, abs=0.005)
    assert combined_margin(0.6, 0.6, same=False) == pytest.approx(1.2)


M85, M80 = 0.85 / np.sqrt(2), 0.8 / np.sqrt(2)


@pytest.mark.parametrize(
    ("scores", "margins", "groups", "expected"),
    [
        ([56.0, 55.2], [M85] * 2, None, [1, 1]),
        ([56.0, 55.0], [M85] * 2, None, [1, 2]),
        ([56.0, 55.5, 55.0], [M80] * 3, None, [1, 1, 2]),
        ([56.0, 55.1, 55.0], [0.6] * 3, [ALL, ALL, LOW], [1, 2, 2]),
        ([55.0, 56.0], [M85] * 2, None, [2, 1]),
    ],
)
def test_the_expected_ranks(scores, margins, groups, expected):
    assert ranks_of(scores, margins, groups).ranks.tolist() == expected


def test_settings_of_the_same_rank_are_tied():
    found = ranks_of([56.0, 55.2, 40.0], [M85] * 3)

    assert found.tied.tolist() == [True, True, False]


def test_a_setting_with_a_very_wide_margin_is_uncertain():
    # 13 settings: one can be anywhere from 3rd to 11th.
    scores = [70, 69, *np.linspace(52, 50, 9), 20, 19]
    margins = [0.1, 0.1, *[0.1] * 4, 3.0, *[0.1] * 4, 0.1, 0.1]

    found = ranks_of(scores, margins)

    assert uncertain(found) == [False] * 6 + [True] + [False] * 6
    assert found.ranks[6] == 3 or uncertain(found)[6]


def test_fewer_than_five_places_are_never_uncertain():
    assert not any(uncertain(ranks_of([50, 50, 50, 50], [5] * 4)))
    assert all(uncertain(ranks_of([50, 50, 50, 50, 50], [5] * 5)))


def every_pair(margins, groups):
    """Combined margin of each pair of settings, one row per setting."""
    return combined_margin(margins[:, None], margins[None, :], groups[:, None] == groups[None, :])


def naive(scores, margins, groups):
    """Compare every pair, straight from the definition of the specs."""
    size = len(scores)
    gap = scores[None, :] - scores[:, None]
    both = every_pair(margins, groups)
    ranks, worse = (gap > both).sum(axis=1) + 1, (-gap > both).sum(axis=1)
    for one in np.argsort(-scores):
        ranks[one] = max([ranks[one], *ranks[scores > scores[one]]])
    places = size - worse - ranks + 1
    return ranks, (places > 0.4 * size) & (places >= 5)


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("groups", [1, 3, 40])
def test_the_ranks_are_those_of_a_comparison_of_every_pair(seed, groups):
    rng = np.random.default_rng(seed)
    size = 250
    scores = rng.normal(50, 4, size).round(2)
    margins = rng.uniform(0.1, 6 if seed % 2 else 0.8, size)
    kinds = rng.integers(0, groups, size)

    found = ranks_of(scores, margins, kinds)
    ranks, doubtful = naive(scores, margins, kinds)

    assert found.ranks.tolist() == ranks.tolist()
    assert uncertain(found) == doubtful.tolist()


def test_nothing_to_rank():
    assert ranks_of([], []).ranks.tolist() == []


# Beaten settings


def naive_beaten(values, margins, groups, stakes, jackpot):
    """Compare every pair, straight from the definition of the specs."""
    highest = np.maximum(stakes[:, None], stakes[None, :])
    beats = np.abs(stakes[:, None] - stakes[None, :]) <= 0.05 * highest
    for column in range(5):
        gap = values[None, :, column] - values[:, None, column]
        both = every_pair(margins[:, column], groups)
        if column < 4:
            beats &= gap > both
        elif jackpot:
            beats &= gap >= -both
    return beats.any(axis=1)


@pytest.mark.parametrize("seed", range(8))
def test_beaten_settings_are_those_of_a_comparison_of_every_pair(seed):
    rng = np.random.default_rng(seed)
    size = 220
    strength = rng.normal(0, 1, (size, 1))
    values = 1 + 0.2 * strength + rng.normal(0, 0.1, (size, 5))
    values[:, 4] = 1 - 0.2 * strength[:, 0] + rng.normal(0, 0.05, size)
    margins = rng.uniform(0.01, 0.12, (size, 5))
    groups = rng.integers(0, 1 + seed % 4, size)
    stakes = rng.choice([33_000, 32_000, 18_480, 31_350], size)

    without, with_jackpot = beaten(values, margins, groups, stakes, jackpot=4)

    expected = naive_beaten(values, margins, groups, stakes, False)
    assert 0 < expected.sum() < size
    assert without.tolist() == expected.tolist()
    expected = naive_beaten(values, margins, groups, stakes, True)
    assert with_jackpot.tolist() == expected.tolist()


@pytest.mark.parametrize(
    ("stakes", "is_beaten"),
    [((880, 880), True), ((18_480, 33_000), False), ((31_350, 33_000), True)],
)
def test_a_setting_is_only_beaten_at_an_equal_stake(stakes, is_beaten):
    values = np.array([[0.5] * 5, [0.9] * 5])

    found, _ = beaten(values, np.full((2, 5), 0.01), np.zeros(2), np.array(stakes), jackpot=4)

    assert found.tolist() == [is_beaten, False]


def test_a_better_chance_of_jackpot_protects_only_when_it_matters():
    values = np.array([[0.5, 0.5, 0.5, 0.5, 2e-5], [0.9, 0.9, 0.9, 0.9, 1e-5]])
    margins = np.array([[0.01] * 4 + [1e-7]] * 2)

    without, with_jackpot = beaten(
        values, margins, np.zeros(2), np.array([33_000, 33_000]), jackpot=4
    )

    assert without.tolist() == [True, False]
    assert with_jackpot.tolist() == [False, False]


def test_an_equal_value_does_not_beat():
    values = np.array([[0.5] * 5, [0.9, 0.9, 0.9, 0.5, 0.9]])

    found, _ = beaten(values, np.zeros((2, 5)), np.zeros(2), np.array([33_000, 33_000]), jackpot=4)

    assert not found.any()
