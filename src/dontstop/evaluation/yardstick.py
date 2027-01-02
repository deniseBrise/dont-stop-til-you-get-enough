"""The standard lottery: a fictional ticket at 2 €, the same yardstick for every game."""

from functools import cache

import numpy as np

TICKET = 200
"""Price of a ticket, in cents."""
FEWEST = 4
"""With fewer tickets, more than half of the trials would win nothing."""
PRIZES = (
    (500_000_000, 20_000_000),
    (10_000_000, 2_000_000),
    (1_000_000, 1_000_000),
    (300_000, 300_000),
    (100_000, 300_000),
    (50_000, 10_000),
    (5_000, 2_000),
    (2_000, 200),
    (1_000, 150),
    (500, 20),
    (200, 10),
)
"""Each prize in cents, and the number of tickets for one that wins it. Never change them
without increasing the version of the engine."""
_SIZES = (250, 1_000, 5_000)
"""Tickets of each table. The last one holds the highest stake, but 10 draws can cost more."""


def yardstick(stake: int) -> dict[str, float]:
    """Exact indicators of the standard lottery for a stake in cents."""
    tickets = max(FEWEST, stake // TICKET)
    size = next((size for size in _SIZES if size >= tickets), None)
    if size is None:
        win, median = _beyond(tickets)
    else:
        wins, medians = _table(size)
        win, median = float(wins[tickets]), float(medians[tickets])

    def at_least_one(lowest: int) -> float:
        chance = sum(1 / one_in for prize, one_in in PRIZES if prize >= lowest)
        return float(-np.expm1(tickets * np.log1p(-chance)))

    return {
        "return": sum(prize / one_in for prize, one_in in PRIZES) / TICKET,
        "median": median / (tickets * TICKET // 100),
        "win": win,
        "big_win": at_least_one(100_000),
        "jackpot": at_least_one(100_000_000),
    }


@cache
def _table(most: int) -> tuple[np.ndarray, np.ndarray]:
    """Chance to win more than the price, and median win in euros, for each ticket count.

    Tickets are added one by one to the law of the total. Totals above the highest price
    are left out of the law: they always win, and never hold the median.
    """
    euros = TICKET // 100
    size = most * euros + 1
    nothing, prizes = _one_ticket(size)
    law = np.zeros(size)
    law[0] = 1.0
    wins, medians = np.zeros(most + 1), np.zeros(most + 1)
    for tickets in range(1, most + 1):
        following = law * nothing
        for prize, chance in prizes:
            following[prize:] += law[:-prize] * chance
        law = following
        below = np.cumsum(law[: tickets * euros + 1])
        wins[tickets] = 1 - below[-1]
        medians[tickets] = np.searchsorted(below, 0.5)
    return wins, medians


@cache
def _beyond(tickets: int) -> tuple[float, float]:
    """The same for a single count of tickets, too large to add them one by one.

    The law of the total is doubled instead, which takes a fraction of a second.
    """
    size = tickets * TICKET // 100 + 1
    nothing, prizes = _one_ticket(size)
    one = np.zeros(size)
    one[0] = nothing
    for prize, chance in prizes:
        one[prize] = chance
    length = 2 ** (2 * size - 1).bit_length()  # a product never comes back to the low totals

    def product(left: np.ndarray, right: np.ndarray) -> np.ndarray:
        return np.fft.irfft(np.fft.rfft(left, length) * np.fft.rfft(right, length), length)[:size]

    law = one
    for digit in f"{tickets:b}"[1:]:
        law = product(law, law)
        if digit == "1":
            law = product(law, one)
    below = np.cumsum(law)
    return float(1 - below[-1]), float(np.searchsorted(below, 0.5))


def _one_ticket(size: int) -> tuple[float, list[tuple[int, float]]]:
    """Chance that a ticket wins nothing, and its prizes in euros below `size`."""
    prizes = [(prize // 100, 1 / one_in) for prize, one_in in PRIZES if prize // 100 < size]
    return 1 - sum(1 / one_in for _, one_in in PRIZES), prizes
