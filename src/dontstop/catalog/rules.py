"""Rules that hold from one date to another."""

from datetime import date, datetime
from itertools import pairwise

type Day = date | int
"""The date of a draw, or its rank when the draws are generated."""


class UnknownRulesError(LookupError):
    """The game does not know the rules in force that day."""


class Schedule[T]:
    """Values in force from given days on, up to an optional last day."""

    def __init__(self, *entries: tuple[Day, T], end: Day | None = None):
        if any(after[0] <= before[0] for before, after in pairwise(entries)):
            raise ValueError("The entries of a schedule must be in date order")
        self.entries = entries
        self.end = end

    @property
    def starts(self) -> tuple[Day, ...]:
        return tuple(start for start, _ in self.entries)

    def at(self, day: Day) -> T:
        if isinstance(day, datetime):
            raise TypeError("A schedule expects a day, not a time")
        if self.end is None or day <= self.end:
            for start, value in reversed(self.entries):
                if day >= start:
                    return value
        raise UnknownRulesError(f"No known rules on {day}")
