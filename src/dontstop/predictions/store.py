"""Predictions, saved once and for all before their draw."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import Form, canonical
from dontstop.catalog.game import NextDraw
from dontstop.evaluation.passes import Passage
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.history.store import HistoryVersion
from dontstop.predictions.wish import Wish
from dontstop.storage import ids
from dontstop.storage.database import Database

READ = (
    "SELECT predictions.*, MAX(times.rowid) AS turn, times.history AS last_history,"
    " times.engine AS last_engine, times.game_version AS last_version"
    " FROM predictions JOIN prediction_times AS times ON times.prediction = predictions.id"
)
LATEST_LAST = "GROUP BY predictions.id ORDER BY turn"


@dataclass(frozen=True)
class Prediction:
    id: UUID
    setting: UUID
    """What is played at the draw: the same for every stake that gives the same tickets."""
    day: date
    game: str
    game_version: str
    model: str
    version: str
    engine: int
    history: UUID
    last_day: date
    result: bytes
    play: dict
    extra: int
    tickets: np.ndarray
    """Shape: (tickets, numbers)."""
    deadline: datetime
    created: datetime
    latest: tuple[UUID, int, str]
    """History, engine and version of the game when these tickets were last given."""


class PredictionStore:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def save(
        connection,
        wish: Wish,
        draw: NextDraw,
        tickets: np.ndarray,
        history: HistoryVersion,
        passage: Passage,
        now: datetime,
    ) -> None:
        """Save a prediction, unless the same tickets are already there for this draw.

        Either way, note that they were given now: if others came in between, these are the
        latest again.
        """
        play = wish.play
        content = tickets.astype("<u2").tobytes()
        row = {
            "id": ids.new().bytes,
            "setting": play.id.bytes,
            "day": draw.day.isoformat(),
            "digest": hashlib.blake2b(content, digest_size=16).digest(),
            "game": play.game,
            "game_version": wish.game.version,
            "model": play.model,
            "version": play.version,
            "engine": ENGINE_VERSION,
            "history": history.id.bytes,
            "last_day": history.last_day.isoformat(),
            "passage": passage.id.bytes,
            "result": wish.result,
            "play": canonical(
                {
                    "setting": wish.setting,
                    "parameters": wish.parameters,
                    "form": list(wish.form.counts),
                    "typed": wish.typed,
                }
            ),
            "extra": wish.extra,
            "tickets": content,
            "deadline": draw.deadline.isoformat(),
            "created": now.isoformat(),
        }
        names, marks = ", ".join(row), ", ".join("?" * len(row))
        connection.execute(
            f"INSERT OR IGNORE INTO predictions ({names}) VALUES ({marks})", [*row.values()]
        )
        given = ("history", "engine", "game_version", "created")
        same = ("setting", "day", "digest")
        connection.execute(
            "INSERT OR IGNORE INTO prediction_times SELECT ?, id, ?, ?, ?, ? FROM predictions"
            " WHERE setting = ? AND day = ? AND digest = ?",
            (ids.new().bytes, *(row[name] for name in (*given, *same))),
        )

    def all(self, game: str) -> list[Prediction]:
        """Every prediction of a game, from the oldest to the one that was made last."""
        query = f"{READ} WHERE game = ? {LATEST_LAST}"
        return [_prediction(row) for row in self.database.read(query, (game,))]

    def coming(self, wish: Wish, days: list[date]) -> dict[date, Prediction]:
        """The latest prediction of a setting for each of these days."""
        query = f"{READ} WHERE setting = ? AND day >= ? {LATEST_LAST}"
        if not days:
            return {}
        rows = self.database.read(query, (wish.play.id.bytes, min(days).isoformat()))
        found = {each.day: each for each in map(_prediction, rows)}
        return {day: found[day] for day in days if day in found}


def _prediction(row) -> Prediction:
    play = json.loads(row["play"])
    tickets = np.frombuffer(row["tickets"], dtype="<u2").reshape(-1, sum(play["form"]))
    return Prediction(
        id=UUID(bytes=row["id"]),
        setting=UUID(bytes=row["setting"]),
        day=date.fromisoformat(row["day"]),
        game=row["game"],
        game_version=row["game_version"],
        model=row["model"],
        version=row["version"],
        engine=row["engine"],
        history=UUID(bytes=row["history"]),
        last_day=date.fromisoformat(row["last_day"]),
        result=row["result"],
        play=play,
        extra=row["extra"],
        tickets=tickets,
        deadline=datetime.fromisoformat(row["deadline"]),
        created=datetime.fromisoformat(row["created"]),
        latest=(UUID(bytes=row["last_history"]), row["last_engine"], row["last_version"]),
    )


def form_of(game, prediction: Prediction) -> Form:
    return Form(game.largest_form.pools, tuple(prediction.play["form"]))
