"""Passes and their seeds: the same player in every test, update and prediction."""

import hashlib
import secrets
from dataclasses import dataclass
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import Form, canonical
from dontstop.catalog.rules import Day
from dontstop.storage import ids
from dontstop.storage.database import Database


@dataclass(frozen=True)
class Passage:
    id: UUID
    number: int
    """From 1 on. Pass number 1 makes the predictions."""
    seed: int


class Passes:
    def __init__(self, database: Database):
        self.database = database

    def first(self, count: int) -> list[Passage]:
        """Return the first passes, and create those that have never been used."""
        query = "SELECT * FROM passes WHERE number <= ? ORDER BY number"
        rows = self.database.read(query, (count,))
        if len(rows) < count:
            with self.database.write() as connection:
                connection.executemany(
                    "INSERT OR IGNORE INTO passes VALUES (?, ?, ?)",
                    [
                        (ids.new().bytes, number, secrets.token_bytes(16))
                        for number in range(1, count + 1)
                    ],
                )
            rows = self.database.read(query, (count,))
        return [
            Passage(UUID(bytes=row["id"]), row["number"], int.from_bytes(row["seed"]))
            for row in rows
        ]


def derived_rng(seed: int, *usage: object) -> np.random.Generator:
    """Return the random numbers of one use of a seed. Another use gets other numbers."""
    print_ = hashlib.sha256(canonical(usage).encode()).digest()
    sequence = np.random.SeedSequence([seed, int.from_bytes(print_[:16])])
    return np.random.Generator(np.random.PCG64(sequence))


def model_rng(seed: int, game: str, day: Day, form: Form) -> np.random.Generator:
    """Random numbers a model gets to play a draw.

    They depend on nothing else, so that a pass keeps its tickets whatever the stake,
    the options and the trial, and when the history grows.
    """
    return derived_rng(seed, "model", game, str(day), form.key)
