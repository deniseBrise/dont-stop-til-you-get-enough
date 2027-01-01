"""The engine against results worked out another way, on fictional draws."""

import itertools
from datetime import date

import numpy as np
import pytest

from dontstop.catalog.game import Indicator
from dontstop.catalog.rules import Schedule
from dontstop.evaluation.engine import KnownLaw
from dontstop.evaluation.passes import derived_rng
from dontstop.evaluation.tally import Tally
from dontstop.games.loto import Loto
from tests.evaluation.plays import (
    laws_of,
    loto,
    loto_history,
    loto_play,
    passes,
    play_of,
    real_pass,
    real_passes,
)
from tests.fakes import FakeGame, fake_history
from tests.games.loto_fakes import fake_draws, setting

fake = FakeGame()
PLAIN = {"bonus": "no", "tickets": 1}


def known(history, play, game=fake, **options):
    return KnownLaw(game, play, laws_of(play), history, **options)


# Exact results, on a game where everything can be listed


def test_the_exact_return_is_the_average_over_every_ticket():
    history = fake_history(30, payout=2_000)
    play = play_of(history, PLAIN, stake=30, game=fake)

    # One pair out of the 15 wins 20 € for 3 €.
    assert known(history, play).exact.value("return") == pytest.approx(20 / 15 / 3)


@pytest.mark.parametrize("stake", [15, 30, 60])
def test_a_big_win_is_the_chance_of_at_least_one(stake):
    history = fake_history(30, payout=100_000)
    play = play_of(history, PLAIN, stake=stake, game=fake)

    expected = 1 - (14 / 15) ** play.tickets_per_trial
    assert known(history, play).exact.value("big_win") == pytest.approx(expected)


def test_two_wins_of_600_euros_are_not_a_big_win():
    history = fake_history(30, payout=60_000)
    play = play_of(history, PLAIN | {"tickets": 2}, stake=30, game=fake)

    assert known(history, play).exact.value("big_win") == 0


def exact_gains(play, chance, prize):
    """Work out the law of the gains of a trial of independent tickets."""
    law = {0: 1.0}
    for _ in range(play.tickets_per_trial):
        following = {}
        for gains, probability in law.items():
            following[gains] = following.get(gains, 0) + probability * (1 - chance)
            following[gains + prize] = following.get(gains + prize, 0) + probability * chance
        law = following
    return law


@pytest.mark.parametrize(("payout", "stake"), [(2_000, 30), (1_500, 31), (900, 90)])
def test_simulated_gains_follow_the_law_of_independent_tickets(payout, stake):
    history = fake_history(30, payout=payout)
    play = play_of(history, PLAIN, stake=stake, game=fake)
    law = exact_gains(play, 1 / 15, payout)
    cost = play.highest_stake

    found = passes(known(history, play), 400)

    trials = 400 * 30
    assert found.trials == trials
    wins = sum(probability for gains, probability in law.items() if gains > cost)
    assert found.wins / trials == pytest.approx(wins, abs=5 * np.sqrt(wins / trials))
    for gains, probability in law.items():
        share = found.brackets[min(gains * 1000 // cost, 3000)] / trials
        assert share == pytest.approx(probability, abs=5 * np.sqrt(probability / trials) + 1e-9)


def test_getting_the_exact_stake_back_is_not_a_win():
    history = fake_history(30, payout=300)
    history["balls"][:] = [2, 5]
    play = play_of(history, PLAIN, stake=10, game=fake, typed=[(2, 5)])

    found = known(history, play).run(derived_rng(1, 1))

    assert (found.wins, found.brackets[1000], found.trials) == (0, 30, 30)


def test_the_whole_simulation_agrees_with_the_exact_return():
    history = loto_history()
    play = loto_play(history, stake=100, second_draw="yes", numero7="1")
    source = KnownLaw(loto, play, laws_of(play), history)

    found = passes(source, 3_000)

    # Without Numéro7 games, whose rare top prizes would blur the average.
    gains = found.gains["tickets"] / 3_000
    assert gains == pytest.approx(source.exact.gains["tickets"], rel=0.02)
    assert found.stakes == {name: stake * 3_000 for name, stake in source.exact.stakes.items()}


# Real tickets


@pytest.mark.parametrize("choices", [{"stake": 22}, {"stake": 60, "numero7": "2+"}], ids=str)
@pytest.mark.parametrize("count", [1, 3])
def test_both_ways_to_compute_agree_for_typed_tickets(choices, count):
    history = loto_history(40)
    typed = [(3, 9, 17, 25, 40, 2), (1, 2, 3, 4, 5, 6), (11, 22, 33, 44, 49, 10)][:count]
    play = loto_play(history, typed=typed, tickets=count if count == 1 else 2, **choices)
    source = KnownLaw(loto, play, laws_of(play), history)

    drawn, real = source.run(derived_rng(1, 1)), real_pass(loto, play, history, 1)

    # Nothing is random in the gains of these tickets.
    assert real.gains["tickets"] == drawn.gains["tickets"]
    assert source.exact.gains["tickets"] == pytest.approx(drawn.gains["tickets"])
    assert real.jackpot_chance == pytest.approx(source.exact.value("jackpot"), abs=1e-12)
    if choices == {"stake": 22}:
        assert (real.brackets[:1001] == drawn.brackets[:1001]).all()


def test_codes_and_numero7_count_as_single_wins():
    history = fake_draws(count=20, codes=10, winners=(5, 5, 5))  # one code in 11 wins
    play = loto_play(history, stake=22)
    source = KnownLaw(loto, play, laws_of(play), history)

    assert source.exact.gains["codes"] > 0
    without = KnownLaw(loto, play, laws_of(play), history, without=("codes",))
    assert source.exact.value("big_win") > 0.3 > without.exact.value("big_win")


@pytest.mark.parametrize(
    ("ranks", "second_ranks", "big"),
    [
        # 600 € at the main draw and 400 € at the second one, on one ticket.
        ([0, 0, 0, 60_000, 0, 0, 0, 0, 0], [0, 40_000, 0, 0], True),
        ([0, 0, 0, 60_000, 0, 0, 0, 0, 0], [0, 39_900, 0, 0], False),
    ],
)
def test_a_ticket_adds_its_two_draws_for_a_big_win(ranks, second_ranks, big):
    history = fake_draws(ranks=ranks, second_ranks=second_ranks, count=20)
    ticket = (1, 2, 3, 4, 40, 9)
    play = loto_play(history, stake=10, second_draw="yes", typed=[ticket])

    source = KnownLaw(loto, play, laws_of(play), history, without=("codes",))

    assert source.exact.value("big_win") == (1 if big else 0)
    assert (real_pass(loto, play, history, 1).big_trials == 20) is big


def test_a_multiple_ticket_adds_its_combinations_for_a_big_win():
    ranks = [0, 0, 0, 40_000, 0, 2_000, 0, 500, 0]
    history = fake_draws(ranks=ranks, count=20)
    play = loto_play(history, stake=50, numbers=7, chances=1, typed=[(1, 2, 3, 4, 40, 41, 42, 9)])

    source = KnownLaw(loto, play, laws_of(play), history, without=("codes",))

    assert source.exact.gains["tickets"] == 20 * 147_000
    assert source.exact.value("big_win") == 1


def test_two_tickets_of_600_euros_do_not_make_a_big_win():
    history = fake_draws(ranks=[0, 0, 0, 60_000, 0, 0, 0, 0, 0], count=20)
    tickets = [(1, 2, 3, 4, 40, 9), (1, 2, 3, 4, 41, 9)]
    play = loto_play(history, stake=10, tickets=2, typed=tickets)

    assert real_pass(loto, play, history, 1).big_wins < 3
    source = KnownLaw(loto, play, laws_of(play), history, without=("codes",))
    assert source.exact.value("big_win") == 0


# Prices that change


class Rising(FakeGame):
    key = "fake-rising-price"
    prices = Schedule((date(2020, 1, 1), 300), (date(2020, 2, 20), 350))


def test_each_trial_is_compared_with_what_it_really_cost():
    history = fake_history(100, payout=320)
    game = Rising()
    play = play_of(history, PLAIN, stake=10, game=game)
    typed = play_of(
        history, PLAIN, stake=10, game=game, typed=[tuple(sorted(history["balls"][3].tolist()))]
    )
    assert (play.draws, typed.draws) == (2, 2)

    source = known(history, play, game)

    assert source.exact.stakes["tickets"] == 2 * (50 * 300 + 50 * 350)
    assert source.costs.min() == 600
    assert source.costs.max() == 700


def test_a_trial_follows_the_order_of_the_draws_and_goes_back_to_the_first_one():
    history = fake_history(12, payout=1_000)
    ticket = tuple(sorted(history["balls"][0].tolist()))
    wins = [tuple(sorted(row)) == ticket for row in history["balls"].tolist()]
    play = play_of(history, PLAIN, stake=15, game=fake, typed=[ticket])
    expected = [
        1_000 * sum(wins[(start + offset) % 12] for offset in range(play.draws))
        for start in range(12)
    ]

    gains = known(history, play).gains(derived_rng(1, 1))

    assert play.draws == 5
    assert gains.tolist() == expected


# Tallies


def test_tallies_add_up_in_any_order_without_loss():
    history = loto_history(40)
    play = loto_play(history, stake=50, tickets=10)
    parts = [real_pass(loto, play, history, number) for number in range(6)]

    whole = Tally.total(parts)

    for order in itertools.islice(itertools.permutations(parts), 0, 720, 97):
        left = Tally.total(list(order[:2]))
        assert Tally.total([left, *order[2:]]).to_bytes() == whole.to_bytes()
    assert Tally.from_bytes(whole.to_bytes()).to_bytes() == whole.to_bytes()


def test_the_same_couples_of_ticket_and_draw_count_once():
    history = loto_history(1_119)
    play = loto_play(history, stake=330, typed=[(1, 2, 3, 4, 5, 6)])
    same = real_passes(loto, play, history, range(20))
    others = loto_play(history, stake=330)
    various = real_passes(loto, others, history, range(20))

    assert same.couples == various.couples == 20 * 1_119
    assert same.distinct_tickets == pytest.approx(1_119, rel=0.06)
    assert various.distinct_tickets == pytest.approx(20 * 1_119, rel=0.06)


# Indicators of a game


def test_an_indicator_of_the_game_is_the_average_over_its_tickets():
    def winning(amounts):
        return amounts > 0

    class Counted(Loto):
        key = "fake-counted"
        indicators = (Indicator("winners", "Grilles gagnantes", "", winning, lambda stake: 0.1),)

    game, history = Counted(), loto_history(40)
    play = play_of(history, setting(), stake=22, game=game)
    source = KnownLaw(game, play, laws_of(play), history)

    # One simple ticket out of six wins something, whatever the draw.
    assert source.exact.value("own:winners") == pytest.approx(0.1668, abs=1e-3)
    real = real_passes(game, play, history, range(300))
    assert real.own_values == pytest.approx([0.1668], abs=0.015)


def test_reference_draws_notice_a_change_in_numpy():
    """If it fails after an update of NumPy, increase `ENGINE_VERSION` and note the new sum."""
    history = loto_history(200)
    play = loto_play(history, stake=100, second_draw="yes", numero7="1+")
    found = passes(KnownLaw(loto, play, laws_of(play), history), 5)

    assert (sum(found.gains.values()), found.wins) == (6_282_610, 24)
