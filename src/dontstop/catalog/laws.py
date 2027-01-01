"""Probability laws exchanged between models, games and the engine."""

import math
from dataclasses import dataclass

import numpy as np

from dontstop.catalog.choices import Form


@dataclass(frozen=True)
class TicketLaw:
    """Law of tickets picked uniformly among the numbers allowed in each pool.

    A pool that allows just as many numbers as the form asks for leaves a single
    possible choice: this is how a ticket typed by the user is described.
    """

    allowed: tuple[tuple[int, ...], ...]
    """For each pool of the form, the numbers the model can pick."""

    def possible(self, form: Form) -> int:
        """Count the different tickets that the model can pick."""
        pairs = zip(self.allowed, form.counts, strict=True)
        return math.prod(math.comb(len(numbers), wanted) for numbers, wanted in pairs)


@dataclass(frozen=True)
class OutcomeLaw:
    """Paying outcomes of one item for each draw. What is missing to 1 pays nothing.

    A single row stands for every draw when the law never changes.
    """

    probabilities: np.ndarray
    """Shape (draws, outcomes)."""
    amounts: np.ndarray
    """Shape (draws, outcomes), in whole cents."""
    first_rank: np.ndarray
    """Part of each amount that comes from the top prize, same shape."""


@dataclass(frozen=True)
class SideLaw:
    """Law of winnings that do not depend on the numbers played, such as a raffle code."""

    key: str
    label: str
    law: OutcomeLaw
    count: int
    """How many independent items of this kind are played at each draw."""
