"""The score out of 100: one partial score per indicator, and weights that the user sets."""

from collections.abc import Mapping, Sequence

import numpy as np

from dontstop.evaluation.margins import half_width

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


def score_margins(
    partials: np.ndarray,
    weights: Mapping[str, float],
    passes: int,
    big_wins: np.ndarray,
    big_win_halves: np.ndarray,
    big_win_references: np.ndarray,
) -> np.ndarray:
    """Margin of each score, from the partial scores on the made-up histories.

    `partials` has the shape (settings, histories, passes, indicators): scoring each pass
    keeps the variations that the indicators have in common. A big win that was never
    seen is not a certainty: the margin is at least what its own margin adds to the score.
    """
    half = half_width(scores(partials, weights).astype(float), passes)
    above = partial_scores(big_wins + big_win_halves, big_win_references)
    floor = weights["big_win"] * (above - partial_scores(big_wins, big_win_references))
    return np.maximum(half, floor)
