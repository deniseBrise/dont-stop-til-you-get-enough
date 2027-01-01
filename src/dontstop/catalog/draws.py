"""The draws of a game, one array per column."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date

import numpy as np

from dontstop.catalog.rules import Day


class Draws:
    """Draws in date order. Every column has one row per draw; its content is up to the game."""

    def __init__(self, days: np.ndarray, columns: Mapping[str, np.ndarray]):
        self.days = np.asarray(days)
        self.columns = {name: np.asarray(column) for name, column in columns.items()}
        for name, column in self.columns.items():
            if len(column) != len(self.days):
                raise ValueError(f"Column {name} does not have one row per draw")

    def __len__(self) -> int:
        return len(self.days)

    def __getitem__(self, name: str) -> np.ndarray:
        return self.columns[name]

    def day(self, index: int) -> Day:
        """Return the date of a draw, or its rank when the draws are generated."""
        value = self.days[index].item()
        return value if isinstance(value, date) else int(value)

    def take(self, selection: slice | np.ndarray) -> Draws:
        """Return a copy of some draws, which shares no memory with this history."""
        return Draws(
            self.days[selection].copy(),
            {name: column[selection].copy() for name, column in self.columns.items()},
        )

    def before(self, index: int) -> Draws:
        """Return a copy of the draws that come before the one at `index`.

        A view would not do: its `base` attribute would give access to the whole history,
        and a model that sorts it would change what the next trials play.
        """
        return self.take(slice(0, index))

    @staticmethod
    def join(parts: list[Draws]) -> Draws:
        """Put several groups of draws of the same game one after the other."""
        return Draws(
            np.concatenate([part.days for part in parts]),
            {
                name: np.concatenate([part.columns[name] for part in parts])
                for name in parts[0].columns
            },
        )


def made_up_days(days: np.ndarray, count: int) -> np.ndarray:
    """Return `count` days in order for made-up draws: real ones, then earlier ones if needed."""
    if not np.issubdtype(days.dtype, np.datetime64):
        return np.arange(count)
    missing = count - len(days)
    if missing <= 0:
        return days[:count].copy()
    earlier = days[0] - np.arange(missing, 0, -1).astype("timedelta64[D]")
    return np.concatenate([earlier, days])
