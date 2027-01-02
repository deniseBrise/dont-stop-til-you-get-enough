"""The standard lottery, against values worked out another way."""

import numpy as np
import pytest

from dontstop.evaluation.yardstick import PRIZES, yardstick

# The table of the specs, in euros: prize and "one chance in".
TABLE = {
    5_000_000: 20_000_000,
    100_000: 2_000_000,
    10_000: 1_000_000,
    3_000: 300_000,
    1_000: 300_000,
    500: 10_000,
    50: 2_000,
    20: 200,
    10: 150,
    5: 20,
    2: 10,
}


def by_fourier(tickets, cost):
    """Chance to win more than `cost` euros, and median, with a Fourier transform.

    A prize of 500 € or more is a win whatever the rest: only small prizes are added up.
    """
    size = 2**14
    law = np.zeros(size)
    large = 0
    for prize, one_in in TABLE.items():
        if prize >= 500:
            large += 1 / one_in
        else:
            law[prize] = 1 / one_in
    law[0] = 1 - large - law.sum()
    total = np.fft.irfft(np.fft.rfft(law) ** tickets, size)
    return 1 - total[: cost + 1].sum(), int(np.searchsorted(np.cumsum(total), 0.5))


def by_long_fourier(tickets, cost):
    """The same for a large cost, where a single prize is not always a win.

    The transform is long enough for a total never to reach its end.
    """
    size = 2**21
    law = np.zeros(size)
    large = 0
    for prize, one_in in TABLE.items():
        if prize > cost:
            large += 1 / one_in
        else:
            law[prize] = 1 / one_in
    law[0] = 1 - large - law.sum()
    total = np.cumsum(np.fft.irfft(np.fft.rfft(law) ** tickets, size)[: cost + 1])
    return 1 - total[-1], int(np.searchsorted(total, 0.5))


def test_the_prizes_are_those_of_the_specs():
    assert {prize // 100: one_in for prize, one_in in PRIZES} == TABLE


def test_the_exact_values_for_330_euros():
    found = yardstick(33_000)

    assert found["return"] == pytest.approx(0.5075)
    assert found["win"] == pytest.approx(0.0177, abs=5e-5)
    assert found["median"] == pytest.approx(0.312, abs=5e-4)
    assert found["big_win"] == pytest.approx(0.00135, abs=5e-6)
    assert 1 / found["jackpot"] == pytest.approx(121_213, abs=1)


@pytest.mark.parametrize("euros", [10, 100, 200, 330])
def test_wins_and_median_agree_with_another_method(euros):
    found = yardstick(euros * 100)

    win, median = by_fourier(euros // 2, euros)
    assert found["win"] == pytest.approx(win, rel=1e-6)
    assert found["median"] == pytest.approx(median / euros)


@pytest.mark.parametrize("euros", [9_998, 10_000, 10_002, 10_560, 33_334, 100_000])
def test_ten_draws_can_cost_more_than_the_highest_stake(euros):
    """The chance to win over some draws goes up to 10 draws at 10,000 € each."""
    found = yardstick(euros * 100)

    win, median = by_long_fourier(euros // 2, euros)
    assert found["win"] == pytest.approx(win, rel=1e-6)
    assert found["median"] == pytest.approx(median / euros)
    assert found["return"] == pytest.approx(0.5075)
    assert 0 < found["jackpot"] < found["big_win"] < 1


@pytest.mark.parametrize(
    ("stake", "tickets"), [(600, 4), (18_480, 92), (1_000_000, 5_000), (799, 4), (1_000, 5)]
)
def test_the_number_of_tickets(stake, tickets):
    big = 1 - (1 - sum(1 / one_in for prize, one_in in TABLE.items() if prize >= 1000)) ** tickets

    found = yardstick(stake)
    assert found["big_win"] == pytest.approx(big)
    assert found["median"] > 0


def test_no_value_is_ever_zero():
    for stake in (600, 1_000, 5_000, 1_000_000):
        assert all(value > 0 for value in yardstick(stake).values())
