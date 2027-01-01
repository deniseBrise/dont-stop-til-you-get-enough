"""Sums over consecutive draws, where the last draw is followed by the first one."""

import numpy as np


def sliding_sum(values: np.ndarray, length: int) -> np.ndarray:
    """Sum `length` values in a row, from each of them on, going back to the first one."""
    if length == 0:
        return np.zeros_like(values)
    looped = np.concatenate([values, values[: length - 1]])
    total = np.concatenate([np.zeros(1, dtype=values.dtype), np.cumsum(looped)])
    return total[length:] - total[:-length]
