"""Answers of the models, kept so that no question is asked twice.

A chain is what a model answers for the draws of a history, one after the other: its
tickets for a pass, or the law of its tickets. An answer stays good as long as what was
known before the draw has not changed.
"""

import hashlib
import json
import pickle
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import Form, Setting, canonical
from dontstop.evaluation.model_data import ModelDataTable
from dontstop.evaluation.timeline import Timeline
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.storage import ids
from dontstop.storage.database import Database

MOMENT = 16
"""Bytes that tell which draw was played, and everything known then."""


@dataclass(frozen=True)
class Chain:
    """A series of answers of one version of a model."""

    game: str
    model: str
    version: str
    form: Form
    parameters: str
    """Parameters of the model, as text."""
    count: int = 0
    """Tickets asked for at each draw, or 0 for the law of the tickets."""
    passage: UUID | None = None
    """None for a law, which holds for every pass."""
    test: UUID | None = None
    """Test that holds the typed tickets, for a model that plays them."""
    timeless: bool = False
    """True for a law that ignores the history: a single answer is enough."""

    @property
    def key(self) -> str:
        return canonical(
            [
                "law" if self.count == 0 else "tickets",
                ENGINE_VERSION,
                self.game,
                self.model,
                self.version,
                self.form.key,
                self.parameters,
                self.count,
                None if self.passage is None else str(self.passage),
                None if self.test is None else str(self.test),
            ]
        )

    @property
    def question(self) -> tuple[str, str, int]:
        """What is asked, whatever the pass and the draw: an error holds for all of them."""
        return self.form.key, self.parameters, self.count

    def moment(self, timeline: Timeline, index: int) -> bytes:
        """Name the situation in which the draw at `index` is played."""
        if self.timeless:
            return bytes(MOMENT)
        draw = timeline.ids[index].bytes
        return hashlib.blake2b(timeline.past(index) + draw, digest_size=MOMENT).digest()

    def length(self, timeline: Timeline) -> int:
        """Count the answers that playing the whole history takes."""
        return 1 if self.timeless else len(timeline)


def parameters_key(parameters: Setting) -> str:
    return canonical(dict(parameters))


class Answers:
    """Chains kept in the database, in parts of a few draws in a row."""

    def __init__(self, database: Database):
        self.database = database
        self.table = ModelDataTable(database)

    def load(self, chain: Chain) -> dict[bytes, object]:
        """Return the answers already known, by moment."""
        found: dict[bytes, object] = {}
        query = "SELECT moments, content FROM model_tickets WHERE key = ? ORDER BY rowid"
        for row in self.database.read(query, (chain.key,)):
            moments = row["moments"]
            keys = [moments[at : at + MOMENT] for at in range(0, len(moments), MOMENT)]
            found |= dict(zip(keys, unpack_answers(row["content"]), strict=True))
        return found

    @staticmethod
    def save(
        connection, chain: Chain, made_up: bool, moments: Sequence[bytes], answers: Sequence
    ) -> None:
        """Keep answers for several draws in a row, in a transaction of the caller."""
        connection.execute(
            "INSERT INTO model_tickets VALUES (?, ?, ?, ?, ?)",
            (
                ids.new().bytes,
                chain.key,
                int(made_up),
                b"".join(moments),
                pack_answers(answers),
            ),
        )

    def kept(self, version: str) -> dict[tuple[tuple[str, str, int], bool], int]:
        """Count the answers of a version of a model, by question and kind of history."""
        found: dict = {}
        rows = self.database.read(
            "SELECT key, made_up, SUM(LENGTH(moments)) AS size FROM model_tickets"
            " WHERE instr(key, ?) > 0 GROUP BY key, made_up",
            (f'"{version}"',),
        )
        for row in rows:
            _, _, _, _, _, form, parameters, count, *_ = json.loads(row["key"])
            place = (form, parameters, count), bool(row["made_up"])
            found[place] = found.get(place, 0) + row["size"] // MOMENT
        return found


def pack_answers(answers: Sequence) -> bytes:
    """Write answers as bytes. Tickets of the same size are put side by side."""
    if isinstance(answers[0], np.ndarray):
        return pickle.dumps(np.stack(answers), protocol=5)
    return pickle.dumps(list(answers), protocol=5)


def unpack_answers(content: bytes) -> list:
    return list(pickle.loads(content))
