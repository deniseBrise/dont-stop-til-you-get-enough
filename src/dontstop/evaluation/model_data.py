"""The table where models keep what they want, which never tells them the future."""

import pickle
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from dontstop.catalog.model import TYPED, Model
from dontstop.evaluation.timeline import Timeline
from dontstop.storage import ids
from dontstop.storage.database import Database


@dataclass(frozen=True)
class Kept:
    """A value kept by a model, with what was known at that time."""

    model: str
    version: str
    element: UUID
    name: str
    value: bytes
    draw: UUID | None
    """Draw that was being played. None for the tickets typed by the user."""
    past: bytes
    """Fingerprint of the draws known then."""

    @classmethod
    def typed(cls, tickets: list[list[int]], model="", element=None, name="") -> "Kept":
        return cls(model, "", element, name, pickle.dumps(tickets), None, b"")


type Finder = Callable[[Model, UUID, str], Iterable[Kept]]


class DataView:
    """What a model can keep and read while it plays one draw."""

    def __init__(self, model: Model, timeline: Timeline, index: int, find: Finder):
        self._model = model
        self._timeline = timeline
        self._index = index
        self._find = find
        self.pending: list[Kept] = []
        """Values to save with the answer of the model. An interrupted call saves none."""

    def put(self, element: UUID, name: str, value: Any) -> None:
        self.pending.append(
            Kept(
                self._model.key,
                self._model.fingerprint,
                element,
                name,
                pickle.dumps(value),
                self._timeline.ids[self._index],
                self._timeline.past(self._index),
            )
        )

    def get(self, element: UUID, name: str) -> Any:
        """Return the value kept at the latest draw the model may know, or None."""
        found, latest = None, -2
        pending = [row for row in self.pending if (row.element, row.name) == (element, name)]
        for row in (*self._find(self._model, element, name), *pending):
            position = self._position(row)
            if position is not None and position >= latest:
                found, latest = row, position
        return None if found is None else pickle.loads(found.value)

    def _position(self, row: Kept) -> int | None:
        """Place of the draw where the value was kept, or None if it must stay hidden."""
        if row.draw is None:
            return -1
        position = self._timeline.positions.get(row.draw)
        if position is None or position > self._index:
            return None
        return position if self._timeline.past(position) == row.past else None


class ModelDataTable:
    def __init__(self, database: Database):
        self.database = database

    def view(self, model: Model, timeline: Timeline, index: int) -> DataView:
        return DataView(model, timeline, index, self.find)

    def find(self, model: Model, element: UUID, name: str) -> list[Kept]:
        """Read the values of this version of the model, oldest first."""
        rows = self.database.read(
            "SELECT * FROM model_data WHERE element = ? AND name = ? AND model = ?"
            " AND version IN (?, '') ORDER BY rowid",
            (element.bytes, name, model.key, model.fingerprint),
        )
        return [
            Kept(
                row["model"],
                row["version"],
                element,
                name,
                row["value"],
                None if row["draw"] is None else UUID(bytes=row["draw"]),
                row["past"],
            )
            for row in rows
        ]

    def save(self, kept: list[Kept], connection=None) -> None:
        """Save values, within the transaction of `connection` if it is given."""
        if connection is None:
            if kept:
                with self.database.write() as connection:
                    self.save(kept, connection)
            return
        connection.executemany(
            "INSERT INTO model_data VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    ids.new().bytes,
                    row.model,
                    row.version,
                    row.element.bytes,
                    row.name,
                    None if row.draw is None else row.draw.bytes,
                    row.past,
                    row.value,
                )
                for row in kept
            ],
        )

    def keep_typed(self, connection, model: str, test: UUID, tickets: dict) -> None:
        """Keep the tickets typed for a test, by form. Every version can read them."""
        rows = [
            Kept.typed(typed, model, test, f"{TYPED} {form}") for form, typed in tickets.items()
        ]
        self.save(rows, connection)
