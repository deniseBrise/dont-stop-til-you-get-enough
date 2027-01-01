"""Fictional Loto draws. Amounts are in cents."""

import numpy as np

from dontstop.catalog.choices import Pool
from dontstop.catalog.draws import Draws
from dontstop.games.loto import Loto

RANKS = [300_000_000, 10_000_000, 100_000, 50_000, 5_000, 2_000, 1_000, 500, 220]
SECOND = [5_000_000, 40_000, 2_000, 300]


class MiniLoto(Loto):
    """A Loto with 8 numbers and 3 Chance numbers, small enough to list every ticket."""

    key = "fake-mini-loto"
    name = "Mini-loto fictif"
    NUMBERS = Pool("numbers", "Numéros", 1, 8)
    CHANCES = Pool("chance", "Numéro Chance", 1, 3)


def fake_draws(
    numbers=(1, 2, 3, 4, 5),
    chance=1,
    second=(1, 2, 3, 4, 5),
    ranks=RANKS,
    second_ranks=SECOND,
    winners=(0, 1, 30, 300, 1900, 12_000, 30_000, 190_000, 400_000),
    codes=10,
    code_payout=2_000_000,
    day="2026-12-28",
    count=1,
):
    """Return `count` identical fictional draws, on consecutive days."""
    repeat = lambda row, kind: np.tile(np.array(row, dtype=kind), (count, 1))  # noqa: E731
    return Draws(
        np.datetime64(day) + np.arange(count).astype("timedelta64[D]"),
        {
            "numbers": repeat(numbers, np.uint8),
            "chance": repeat([chance], np.uint8),
            "second": repeat(second, np.uint8),
            "ranks": repeat(ranks, np.int64),
            "second_ranks": repeat(second_ranks, np.int64),
            "winners": repeat(winners, np.int64),
            "codes": np.full(count, codes, dtype=np.int64),
            "code_payout": np.full(count, code_payout, dtype=np.int64),
        },
    )


def setting(**choices):
    """Return a setting of simple tickets, or of multiple ones when `numbers` is given."""
    base = {"second_draw": "no", "numero7": "none", "multiple": "no", "tickets": 1}
    if "numbers" in choices:
        base["multiple"] = "yes"
    return base | choices
