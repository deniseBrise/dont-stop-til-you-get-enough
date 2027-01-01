"""Margins of error."""

import numpy as np
import pytest

from dontstop.catalog.laws import TicketLaw
from dontstop.evaluation.engine import KnownLaw
from dontstop.evaluation.margins import (
    big_win_floor,
    half_width,
    interval,
    reliability,
)
from dontstop.evaluation.passes import derived_rng
from dontstop.evaluation.tally import Tally
from tests.evaluation.plays import laws_of, loto, loto_history, loto_play, real_passes
from tests.games.loto_fakes import fake_draws


def samples(between, within, histories=4000, passes=2, seed=3):
    """Results of fictional made-up histories, with a known spread."""
    rng = np.random.default_rng(seed)
    centre = rng.normal(0.5, between, (histories, 1))
    return centre + rng.normal(0, within, (histories, passes))


def test_an_exact_indicator_has_the_same_margin_whatever_the_passes():
    exact = samples(0.1, 0)

    assert half_width(exact, 1) == pytest.approx(half_width(exact, 1000))
    assert half_width(exact, 1) == pytest.approx(1.96 * 0.1, rel=0.1)


@pytest.mark.parametrize("passes", [1, 10, 100])
def test_the_margin_follows_the_passes_of_the_test(passes):
    found = half_width(samples(0.1, 0.3), passes)

    assert found == pytest.approx(1.96 * np.sqrt(0.1**2 + 0.3**2 / passes), rel=0.2)


def test_only_the_part_of_the_trials_shrinks():
    many = half_width(samples(0.1, 0.3), 10**9)

    assert many == pytest.approx(1.96 * 0.1, rel=0.15)


def test_histories_that_all_give_the_same_value():
    assert half_width(np.zeros((60, 2)), 1) == 0


def test_the_wider_side_counts_on_both_sides():
    skewed = np.zeros((60, 2))
    skewed[:3] = 1.0

    assert half_width(skewed, 1) == pytest.approx(1 - 3 / 60)


@pytest.mark.parametrize(
    ("value", "half", "share", "expected"),
    [
        (0.02, 0.05, True, (0, 0.07)),
        (0.98, 0.05, True, (0.93, 1)),
        (1.2, 0.5, False, (0.7, 1.7)),
        (0.2, 0.5, False, (0, 0.7)),
    ],
)
def test_an_interval_stays_within_the_possible_values(value, half, share, expected):
    assert interval(value, half, share) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("seen", "draws", "trials", "expected"),
    [(0, 1, 111_900, 3 / 111_900), (0, 110, 111_900, 330 / 111_900), (3, 1, 1000, 5 / 1000)],
)
def test_a_big_win_never_seen_still_has_a_margin(seen, draws, trials, expected):
    assert big_win_floor(seen, draws, trials) == pytest.approx(expected)


# Reliability: are there enough different tickets to measure wins of 1,000 €?


def full_history():
    return loto_history(1_119)


def known(play, history):
    return reliability(loto, play, laws_of(play), None, history)


@pytest.mark.parametrize("picked", ["all", "low", "high"])
def test_random_tickets_are_varied_enough(picked):
    history = full_history()

    assert known(loto_play(history, picked=picked), history) is None


@pytest.mark.parametrize("count", [1, 100])
def test_a_few_typed_tickets_are_not(count):
    history = full_history()
    typed = [(n // 45 + 1, n // 45 + 2, n // 45 + 3, n % 45 + 4, 49, 1) for n in range(count)]
    play = loto_play(history, tickets=count, typed=typed)

    assert known(play, history) == "variety"


def test_a_single_lucky_win_does_not_make_a_typed_ticket_reliable():
    history = full_history()
    drawn = history["numbers"][5].tolist()
    play = loto_play(history, typed=[(*sorted(drawn), int(history["chance"][5, 0]))])

    assert known(play, history) == "variety"


def real(play, history, passes, same=False):
    numbers = [1] * passes if same else range(passes)
    return reliability(loto, play, None, real_passes(loto, play, history, numbers), history)


def test_too_few_passes_are_told_apart_from_tickets_all_alike():
    history = full_history()
    play = loto_play(history)

    assert real(play, history, 20) == "passes"
    assert real(play, history, 20, same=True) == "variety"


def test_the_same_ticket_played_more_than_600000_times_is_still_not_enough():
    history = full_history()
    play = loto_play(history, typed=[(3, 9, 17, 25, 40, 2)])
    one = real_passes(loto, play, history, [1])

    repeated = Tally.total([one] * 540)

    assert repeated.couples == 540 * 1_119 > 600_000
    assert reliability(loto, play, None, repeated, history) == "variety"


def test_many_passes_are_enough():
    history = full_history()
    play = loto_play(history, tickets=100)

    assert real(play, history, 8) is None


def test_a_game_that_never_pays_a_big_win_has_nothing_to_measure():
    history = fake_draws(ranks=[900] * 9, second_ranks=[900] * 4, count=1_119, day="2020-01-01")
    play = loto_play(history, typed=[(3, 9, 17, 25, 40, 2)])

    assert known(play, history) is None


def test_the_margin_of_an_exact_result_comes_from_the_history_alone():
    history = loto_history(200)
    play = loto_play(history, stake=22)
    law = laws_of(play)
    assert isinstance(law[0], TicketLaw)
    values = []
    for number in range(20):
        made_up = loto.redraw(history, 200, np.random.default_rng(number))
        source = KnownLaw(loto, play, law, made_up)
        assert source.run(derived_rng(1, number)).trials == 200
        values.append([source.exact.value("return")] * 2)

    assert half_width(np.array(values), 1) == half_width(np.array(values), 100) > 0
