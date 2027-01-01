"""Versions of the history of each game. None is ever changed or deleted."""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import cached_property
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import canonical
from dontstop.catalog.draws import Draws
from dontstop.catalog.rules import Day
from dontstop.storage import ids
from dontstop.storage.database import Database


def to_contents(draws: Draws) -> dict[Day, str]:
    """Write each draw as text, by day."""
    names = list(draws.columns)
    rows = zip(*(draws.columns[name].tolist() for name in names), strict=True)
    days = [draws.day(index) for index in range(len(draws))]
    return {
        day: canonical(dict(zip(names, row, strict=True)))
        for day, row in zip(days, rows, strict=True)
    }


def layout_of(draws: Draws) -> dict[str, str]:
    return {name: column.dtype.str for name, column in draws.columns.items()}


def from_contents(contents: dict[Day, str], layout: dict[str, str]) -> Draws:
    """Read back draws written by `to_contents`."""
    days = sorted(contents)
    rows = [json.loads(contents[day]) for day in days]
    real = not days or isinstance(days[0], date)
    return Draws(
        np.array(days, dtype="datetime64[D]" if real else np.int64),
        {name: np.array([row[name] for row in rows], dtype=kind) for name, kind in layout.items()},
    )


@dataclass(frozen=True, eq=False)
class HistoryVersion:
    id: UUID
    game: str
    number: int
    created: datetime
    digest: str
    count: int
    first_day: Day
    last_day: Day
    seed: int | None
    """Seed of generated draws."""
    _database: Database
    _layout: str
    _rows: bytes

    @cached_property
    def _stored(self) -> list:
        keys = [self._rows[at : at + 16] for at in range(0, len(self._rows), 16)]
        found = {}
        for start in range(0, len(keys), 500):
            part = keys[start : start + 500]
            marks = ",".join("?" * len(part))
            query = f"SELECT id, draw, day, content FROM draws WHERE id IN ({marks})"
            found |= {row["id"]: row for row in self._database.read(query, part)}
        return [found[key] for key in keys]

    @cached_property
    def contents(self) -> dict[Day, str]:
        return {_day(row["day"], self.seed): row["content"] for row in self._stored}

    @cached_property
    def draws(self) -> Draws:
        return from_contents(self.contents, json.loads(self._layout))

    @cached_property
    def draw_ids(self) -> tuple[UUID, ...]:
        return tuple(UUID(bytes=row["draw"]) for row in self._stored)


def _day(text: str, seed: int | None) -> Day:
    return date.fromisoformat(text) if seed is None else int(text)


class Histories:
    def __init__(self, database: Database):
        self.database = database

    def _version(self, row) -> HistoryVersion | None:
        if row is None:
            return None
        seed = None if row["seed"] is None else int(row["seed"])
        return HistoryVersion(
            id=UUID(bytes=row["id"]),
            game=row["game"],
            number=row["number"],
            created=datetime.fromisoformat(row["created"]),
            digest=row["digest"],
            count=row["count"],
            first_day=_day(row["first_day"], seed),
            last_day=_day(row["last_day"], seed),
            seed=seed,
            _database=self.database,
            _layout=row["layout"],
            _rows=row["draws"],
        )

    def current(self, game: str) -> HistoryVersion | None:
        """Return the latest version of the history of a game."""
        query = "SELECT * FROM history_versions WHERE game = ? ORDER BY number DESC LIMIT 1"
        return self._version(self.database.one(query, (game,)))

    def get(self, version: UUID) -> HistoryVersion | None:
        query = "SELECT * FROM history_versions WHERE id = ?"
        return self._version(self.database.one(query, (version.bytes,)))

    def save(self, game: str, draws: Draws, seed: int | None = None) -> HistoryVersion:
        """Save the draws as a new version, unless they are those of the latest one."""
        current = self.current(game)
        rows = []
        for day, content in to_contents(draws).items():
            draw = ids.real_draw(game, day)
            if seed is not None:
                draw = ids.made_up_draw(game, seed, None, day)
            digest = hashlib.sha256(content.encode()).hexdigest()
            key = ids.draw_row(draw, digest)
            rows.append((key.bytes, draw.bytes, game, str(day), content, digest))
        keys = b"".join(row[0] for row in rows)
        layout = canonical(layout_of(draws))
        digest = hashlib.sha256(layout.encode() + keys).hexdigest()
        if current is not None and current.digest == digest:
            return current
        number = 1 if current is None else current.number + 1
        version = ids.new()
        with self.database.write() as connection:
            connection.executemany("INSERT OR IGNORE INTO draws VALUES (?, ?, ?, ?, ?, ?)", rows)
            connection.execute(
                "INSERT INTO history_versions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    version.bytes,
                    game,
                    number,
                    datetime.now(UTC).isoformat(),
                    digest,
                    layout,
                    keys,
                    len(rows),
                    rows[0][3],
                    rows[-1][3],
                    None if seed is None else str(seed),
                ),
            )
        return self.get(version)
