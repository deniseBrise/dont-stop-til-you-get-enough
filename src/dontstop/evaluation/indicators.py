"""The indicators of a result, always in the same order."""

from dataclasses import dataclass

import numpy as np

from dontstop.catalog.game import Game
from dontstop.evaluation.engine import Exact
from dontstop.evaluation.tally import Tally
from dontstop.evaluation.yardstick import yardstick

COMMON = ("return", "median", "win", "big_win", "jackpot")
"""Indicators that every game has."""
SHARES = ("win", "big_win", "jackpot")
"""Indicators that cannot go above 1."""
MEASURED_BY_BIG_WINS = ("return", "big_win")
"""Indicators that depend on rare wins, whose margin may not be reliable."""


@dataclass(frozen=True)
class IndicatorList:
    """Names of the indicators computed for a game, set before a test starts."""

    names: tuple[str, ...]

    @classmethod
    def of(cls, game: Game) -> "IndicatorList":
        return cls((*COMMON, *(f"own:{indicator.key}" for indicator in game.indicators)))

    def values(self, exact: Exact | None, tally: Tally) -> np.ndarray:
        """Gather what was worked out and what was counted, in the order of the names."""
        own = [name for name in self.names if name.startswith("own:")]
        if exact is not None:
            found = {name: exact.value(name) for name in ("return", "big_win", "jackpot", *own)}
        else:
            found = {
                "return": tally.returned,
                "big_win": tally.big_win_share,
                "jackpot": tally.jackpot_chance,
                **dict(zip(own, tally.own_values, strict=True)),
            }
        found |= {"median": tally.median, "win": tally.win_share}
        return np.array([found[name] for name in self.names])

    def references(self, game: Game, stake: int) -> np.ndarray:
        """Values of the yardstick for a real stake in cents."""
        common = yardstick(stake)
        own = {f"own:{each.key}": float(each.reference(stake)) for each in game.indicators}
        return np.array([(common | own)[name] for name in self.names])
