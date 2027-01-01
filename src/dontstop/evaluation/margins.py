"""How much a result would have changed if other numbers had been drawn."""

from typing import Literal

import numpy as np

from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game
from dontstop.catalog.laws import TicketLaw
from dontstop.evaluation.calls import call_game
from dontstop.evaluation.engine import BIG_WIN, Laws
from dontstop.evaluation.planning import Play
from dontstop.evaluation.tally import Tally

HISTORIES = 60
"""Made-up histories each setting is played on again."""
KNOWN_LAW_PASSES = 10
"""Passes on each of them when the law of the tickets is known, which makes them quick.

With only 2, the intervals of a test of 100 passes held the share of winning trials in
82 % of the cases instead of 90 % at least: `tools/margin_coverage.py` measures it."""
ASKED_PASSES = 2
"""Passes on each of them when every ticket is asked to the model."""
ENOUGH_BIG_WINS = 5
"""Below this expected count, big wins are too rare to be measured."""
MOSTLY_DIFFERENT = 0.5

type Weakness = Literal["variety", "passes"]
"""Why a margin is not reliable: tickets too much alike, or too few passes."""


def half_width(samples: np.ndarray, passes: int) -> np.ndarray:
    """Half width of the 95 % interval of a result.

    `samples` holds the results on the made-up histories, with the histories and the
    passes as its last two axes; `passes` is how many the test has. The spread between
    histories holds some of the randomness of their few passes, which is replaced by that
    of the passes of the test.
    """
    played = samples.shape[-1]
    return width_from_means(
        samples.mean(axis=-1), samples.var(axis=-1, ddof=1).mean(axis=-1), played, passes
    )


def width_from_means(
    means: np.ndarray, trials: np.ndarray, played: np.ndarray | int, passes: int
) -> np.ndarray:
    """Half width from the average result on each history, which is the last axis.

    `trials` is the variance between the `played` passes of a same history.
    """
    centre = means.mean(axis=-1)
    low, high = np.quantile(means, [0.025, 0.975], axis=-1)
    half = np.maximum(centre - low, high - centre)
    total = means.var(axis=-1, ddof=1)
    wanted = np.maximum(0, total - trials / played) + trials / passes
    factor = np.sqrt(np.divide(wanted, total, out=np.ones_like(total), where=total > 0))
    return half * factor


def margin_passes(declares_law: bool) -> int:
    """Passes to play on each made-up history, for a model with or without a known law."""
    return KNOWN_LAW_PASSES if declares_law else ASKED_PASSES


def as_medians(shares: np.ndarray, tally: Tally, passes: int) -> np.ndarray:
    """Turn the shares of trials below the median of a test into medians.

    Gains go up by steps, so the median jumps, and the spread of medians says little. The
    share of trials below a fixed amount is an average, whose margin is known. That margin
    is then read on the gains of the test: how far can the middle trial move? (Woodruff)
    `shares` has the histories and the passes as its axes.
    """
    wide = float(half_width(shares, passes))
    median = tally.median
    if wide == 0:
        return np.full_like(shares, median)
    low, high = (tally.quantile(0.5 + side * min(wide, 0.5)) for side in (-1, 1))
    half = max(median - low, high - median)
    return median - (shares - shares.mean()) * half / wide


def interval(value: float, half: float, share: bool) -> tuple[float, float]:
    """Bounds of a result, within its possible values. A share goes from 0 to 1."""
    return max(0.0, value - half), min(1.0, value + half) if share else value + half


def big_win_floor(seen: int, draws: int, trials: int) -> float:
    """Smallest margin of the big wins counted over `trials` trials of `draws` draws.

    A single big win makes every trial that plays its draw succeed.
    """
    return draws * (2 * np.sqrt(seen + 1) + 1) / trials


def rare_win_chance(game: Game, play: Play, history: Draws) -> float:
    """Average chance that any ticket of this form wins 1,000 € or more at a draw."""
    anything = TicketLaw(tuple(tuple(pool.numbers) for pool in play.form.pools))
    return float(
        call_game(game, game.win_probability, play.setting, anything, history, BIG_WIN).mean()
    )


def known_couples(play: Play, laws: Laws | list[Laws], size: int) -> float:
    """Count the different couples of a ticket and a draw that a known law allows."""
    if play.typed is not None:
        return float(size * len(set(play.typed)))
    if isinstance(laws, list):
        return float(sum(each[0].possible(play.form) for each in laws))
    return float(size * laws[0].possible(play.form))


def weakness_of(chance: float, couples: float, given: int | None = None) -> Weakness | None:
    """Tell why the return and the big wins cannot be measured, or None if they can.

    They depend on rare wins of 1,000 € or more. Enough different couples of a ticket and
    a draw are needed to expect a few of them, whatever those that the history holds.
    `given` counts the couples given by a model that does not describe its law.
    """
    if chance == 0 or couples * chance >= ENOUGH_BIG_WINS:
        return None
    if given is not None and couples >= MOSTLY_DIFFERENT * given:
        return "passes"
    return "variety"
