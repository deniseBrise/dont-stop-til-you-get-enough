"""The draws that a pass plays one after the other, and what is known before each."""

import hashlib
from collections.abc import Sequence
from functools import cached_property
from uuid import UUID

import numpy as np

from dontstop.catalog.draws import Draws
from dontstop.catalog.rules import Day
from dontstop.storage import ids


class Timeline:
    """A history, real or made up, followed by the draws to predict if there are any."""

    def __init__(self, game: str, draws: Draws, draw_ids: Sequence[UUID], future: tuple = ()):
        self.game = game
        self.draws = draws
        self.ids = tuple(draw_ids)
        self.future = future

    @classmethod
    def real(cls, game: str, draws: Draws) -> "Timeline":
        return cls(game, draws, [ids.real_draw(game, draws.day(n)) for n in range(len(draws))])

    @classmethod
    def made_up(cls, game: str, draws: Draws, seed: int, number: int | None) -> "Timeline":
        """Draws made from a seed. `number` tells the made-up histories apart."""
        made = [ids.made_up_draw(game, seed, number, rank) for rank in range(len(draws))]
        return cls(game, draws, made)

    def with_next(self, days: Sequence[Day]) -> "Timeline":
        """Add draws to come, which are played with everything known so far."""
        coming = [ids.real_draw(self.game, day) for day in days]
        return Timeline(self.game, self.draws, [*self.ids, *coming], tuple(days))

    def __len__(self) -> int:
        """Count the known draws."""
        return len(self.draws)

    def day(self, index: int) -> Day:
        known = len(self.draws)
        return self.draws.day(index) if index < known else self.future[index - known]

    @cached_property
    def _past(self) -> list[bytes]:
        """Fingerprint of the first draws, for each count of them."""
        columns = [self.draws.days, *(self.draws[name] for name in sorted(self.draws.columns))]
        rows = np.hstack(
            [
                np.ascontiguousarray(column).view(np.uint8).reshape(len(self.draws), -1)
                for column in columns
            ]
            if len(self.draws)
            else [np.empty((0, 1), dtype=np.uint8)]
        )
        prints = [hashlib.blake2b(self.game.encode(), digest_size=16).digest()]
        for row in rows:
            prints.append(hashlib.blake2b(prints[-1] + row.tobytes(), digest_size=16).digest())
        return prints

    def past(self, index: int) -> bytes:
        """Fingerprint of everything known when the draw at `index` is played."""
        return self._past[min(index, len(self.draws))]

    @cached_property
    def positions(self) -> dict[UUID, int]:
        return {draw: index for index, draw in enumerate(self.ids)}
