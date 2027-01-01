"""How much a result would have changed if other numbers had been drawn."""

from typing import Literal

import numpy as np

from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game
from dontstop.catalog.laws import TicketLaw
from dontstop.evaluation.calls import call_game
from dontstop.evaluation.engine import BIG_WIN
from dontstop.evaluation.planning import Play
from dontstop.evaluation.tally import Tally

HISTORIES = 60
"""Made-up histories each setting is played on again."""
PASSES = 2
"""Passes played on each of them."""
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
    means = samples.mean(axis=-1)
    centre = means.mean(axis=-1)
    low, high = np.quantile(means, [0.025, 0.975], axis=-1)
    half = np.maximum(centre - low, high - centre)
    total = means.var(axis=-1, ddof=1)
    trials = samples.var(axis=-1, ddof=1).mean(axis=-1)
    wanted = np.maximum(0, total - trials / played) + trials / passes
    factor = np.sqrt(np.divide(wanted, total, out=np.ones_like(total), where=total > 0))
    return half * factor


def interval(value: float, half: float, share: bool) -> tuple[float, float]:
    """Bounds of a result, within its possible values. A share goes from 0 to 1."""
    return max(0.0, value - half), min(1.0, value + half) if share else value + half


def big_win_floor(seen: int, draws: int, trials: int) -> float:
    """Smallest margin of the big wins counted over `trials` trials of `draws` draws.

    A single big win makes every trial that plays its draw succeed.
    """
    return draws * (2 * np.sqrt(seen + 1) + 1) / trials


def reliability(
    game: Game,
    play: Play,
    laws: tuple[TicketLaw, ...] | None,
    tally: Tally | None,
    history: Draws,
) -> Weakness | None:
    """Tell why the return and the big wins cannot be measured, or None if they can.

    They depend on rare wins of 1,000 € or more. Enough different couples of a ticket and
    a draw are needed to expect a few of them, whatever those that the history holds.
    """
    form = play.form
    anything = TicketLaw(tuple(tuple(pool.numbers) for pool in form.pools))
    chance = call_game(game, game.win_probability, play.setting, anything, history, BIG_WIN).mean()
    if chance == 0:
        return None
    if play.typed is not None:
        couples = len(history) * len(set(play.typed))
    elif laws is not None:
        couples = len(history) * laws[0].possible(form)
    else:
        couples = tally.distinct_tickets
    if couples * chance >= ENOUGH_BIG_WINS:
        return None
    if tally is not None and laws is None and play.typed is None:
        return "passes" if couples >= MOSTLY_DIFFERENT * tally.couples else "variety"
    return "variety"
