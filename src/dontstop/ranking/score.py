"""The score out of 100: one partial score per indicator, and weights that the user sets."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from dontstop.evaluation.margins import width_from_means

LEAST = 0.05
"""No indicator ever counts for less."""
OWN_WEIGHT = 0.10
"""Weight that an indicator of the game gets at first."""
OBJECTIVES: dict[str, dict[str, float]] = {
    "least_loss": {"return": 0.5, "median": 0.3, "win": 0.1, "big_win": 0.05, "jackpot": 0.05},
    "win": {"return": 0.2, "median": 0.1, "win": 0.6, "big_win": 0.05, "jackpot": 0.05},
    "big_win": {"return": 0.15, "median": 0.1, "win": 0.1, "big_win": 0.6, "jackpot": 0.05},
    "jackpot": {"return": 0.15, "median": 0.1, "win": 0.1, "big_win": 0.05, "jackpot": 0.6},
}

type Weights = dict[str, float]


def default_weights(objective: str, names: Sequence[str]) -> Weights:
    """Weights of an objective, with room for the indicators of the game."""
    common = OBJECTIVES[objective]
    own = [name for name in names if name not in common]
    shared = _share(common, 1 - OWN_WEIGHT * len(own))
    return {name: shared.get(name, OWN_WEIGHT) for name in names}


def change_weight(weights: Mapping[str, float], name: str, value: float) -> Weights:
    """Set one weight. The others keep a total of 100 %.

    Those at their minimum stay there, and the rest shrink or grow in proportion of what
    they have above it: otherwise a small change would bring the jackpot above 5 %, and
    settings would stop being beaten for no reason.
    """
    others = {key: weight for key, weight in weights.items() if key != name}
    value = min(max(value, LEAST), 1 - LEAST * len(others))
    if value < weights[name] and all(weight <= LEAST + 1e-9 for weight in others.values()):
        return dict(weights)
    shared = _share(others, 1 - value)
    return {key: value if key == name else shared[key] for key in weights}


def _share(weights: Mapping[str, float], total: float) -> Weights:
    """Bring weights to a total, in proportion of what each has above the minimum."""
    above = {name: max(0.0, weight - LEAST) for name, weight in weights.items()}
    room = total - LEAST * len(weights)
    full = sum(above.values())
    return {
        name: LEAST + (room * part / full if full > 1e-9 else 0.0) for name, part in above.items()
    }


def partial_scores(values: np.ndarray, references: np.ndarray) -> np.ndarray:
    """Score of each indicator: 50 when it equals the yardstick, and never 100."""
    return 100 * values / (values + references)


def scores(partials: np.ndarray, weights: Mapping[str, float]) -> np.ndarray:
    """Weighted average of the partial scores, whose last axis follows the weights."""
    return partials @ np.array(list(weights.values()), dtype=partials.dtype)


@dataclass(frozen=True, eq=False)
class Spread:
    """How the partial scores vary over the made-up histories.

    It is all that the margin of a score needs, whatever the weights: the average of each
    history, and how the passes of a same history vary together.
    """

    means: np.ndarray
    """Shape (histories, indicators), after the settings if there are several."""
    within: np.ndarray
    """Covariance of the indicators between the passes, shape (indicators, indicators)."""
    played: np.ndarray | int
    """Passes played on each history."""

    @staticmethod
    def stack(spreads: Sequence["Spread"]) -> "Spread":
        return Spread(
            np.stack([each.means for each in spreads]),
            np.stack([each.within for each in spreads]),
            np.array([each.played for each in spreads]),
        )

    def to_bytes(self) -> bytes:
        histories, indicators = self.means.shape
        header = np.array([histories, indicators, self.played], dtype="<i4")
        return header.tobytes() + self.means.tobytes() + self.within.tobytes()

    @classmethod
    def from_bytes(cls, content: bytes) -> "Spread":
        histories, indicators, played = np.frombuffer(content[:12], dtype="<i4").tolist()
        values = np.frombuffer(content[12:], dtype="<f4")
        split = histories * indicators
        return cls(
            values[:split].reshape(histories, indicators),
            values[split:].reshape(indicators, indicators),
            played,
        )


def summarize(partials: np.ndarray) -> Spread:
    """Sum up the partial scores of a setting, shape (histories, passes, indicators)."""
    histories, played, _ = partials.shape
    means = partials.mean(axis=1)
    gaps = partials - means[:, None]
    within = np.einsum("hpi,hpj->ij", gaps, gaps) / (histories * (played - 1))
    return Spread(means.astype("<f4"), within.astype("<f4"), played)


def score_margins(
    spread: Spread,
    weights: Mapping[str, float],
    passes: int,
    big_wins: np.ndarray,
    big_win_halves: np.ndarray,
    big_win_references: np.ndarray,
) -> np.ndarray:
    """Margin of the score of each setting, for a test of `passes` passes.

    The indicators of a same history vary together, and their scores keep it. A big win
    that was never seen is not a certainty: the margin is at least what the margin of the
    big wins adds to the score.
    """
    shares = np.array(list(weights.values()), dtype=np.float32)
    means = (spread.means @ shares).astype(float)
    trials = np.einsum("...ij,i,j->...", spread.within, shares, shares).astype(float)
    half = width_from_means(means, trials, spread.played, passes)
    above = partial_scores(big_wins + big_win_halves, big_win_references)
    floor = weights["big_win"] * (above - partial_scores(big_wins, big_win_references))
    return np.maximum(half, floor)
