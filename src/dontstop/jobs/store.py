"""Tests and their results in the database."""

import importlib.metadata
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cached_property, lru_cache
from typing import Literal
from uuid import UUID

from dontstop import french
from dontstop.catalog.choices import canonical
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.indicators import IndicatorList
from dontstop.evaluation.model_data import ModelDataTable
from dontstop.evaluation.planning import Play
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.jobs.definition import Definition
from dontstop.jobs.names import describe_test
from dontstop.storage import ids
from dontstop.storage.database import Database

type Kind = Literal["test", "chance", "brief"]
"""« chance » is the long calculation of a prediction, which waits in the queue as a test does.
« brief » is a short one, which runs at once in a process apart."""
type State = Literal["waiting", "running", "paused", "stopped", "finished"]
IN_QUEUE = ("waiting", "running", "paused")


@lru_cache
def app_version() -> str:
    return importlib.metadata.version("dontstop")


@dataclass(frozen=True)
class SavedTest:
    id: UUID
    number: int
    kind: Kind
    game: str
    game_version: str
    model: str
    model_number: int
    version: str
    """Fingerprint of the file of the model."""
    engine: int
    app: str
    history: UUID
    definition_text: str
    names: dict
    indicators: IndicatorList
    passes: int
    state: State
    place: int | None
    begun: bool
    """Whether a trial has been played: the test then keeps its history and its versions."""
    lost: bool
    """Whether it can never be resumed, because a version or a file is gone."""
    cause: str | None
    """Why it is paused or stopped, when it is not the choice of the user."""
    note: str | None
    """What differs from what was asked for."""
    replay_of: UUID | None
    settings: int
    results: int
    computed: int
    settled: int
    """Results that will not change any more: with their margins, or failed."""
    failed: int
    created: datetime
    ended: datetime | None

    @cached_property
    def definition(self) -> Definition:
        """What it plays. It can be a list of thousands of settings, and the screens list every
        test each second: it is only decoded for those that need it."""
        return Definition.from_json(json.loads(self.definition_text))

    @property
    def can_resume(self) -> bool:
        return self.state in ("paused", "stopped") and not self.lost


class TestStore:
    __test__ = False  # not a test for pytest

    def __init__(self, database: Database):
        self.database = database

    def create(
        self,
        game: Game,
        model: Model,
        definition: Definition,
        passes: int,
        history: UUID,
        counts: tuple[int, int],
        replay_of: UUID | None = None,
        kind: Kind = "test",
    ) -> UUID:
        """Add a test at the end of the queue, with the tickets typed for it.

        The chance of a prediction has a number below 0: it takes none from the tests.
        """
        test = ids.new()
        with self.database.write() as connection:
            row = {
                "id": test.bytes,
                "number": self._next(connection, "number")
                if kind == "test"
                else self._below(connection),
                "kind": kind,
                "definition": canonical(definition.to_json()),
                "passes": passes,
                "state": "waiting",
                "place": None if kind == "brief" else self._next(connection, "place"),
                "replay_of": None if replay_of is None else replay_of.bytes,
                "settings": counts[0],
                "results": counts[1],
                "created": datetime.now(UTC).isoformat(),
                "app": app_version(),
                **self._versions(game, model, history),
            }
            names, marks = ", ".join(row), ", ".join("?" * len(row))
            connection.execute(f"INSERT INTO tests ({names}) VALUES ({marks})", [*row.values()])
            if definition.typed:
                ModelDataTable(self.database).keep_typed(
                    connection, model.key, test, definition.typed
                )
        return test

    @staticmethod
    def _next(connection, column: str) -> int:
        return connection.execute(f"SELECT COALESCE(MAX({column}), 0) + 1 FROM tests").fetchone()[0]

    @staticmethod
    def _below(connection) -> int:
        lowest = connection.execute("SELECT MIN(number) FROM tests").fetchone()[0]
        return min(lowest or 0, 0) - 1

    @staticmethod
    def _versions(game: Game, model: Model, history: UUID) -> dict:
        """What a test that has not played anything yet takes up to date."""
        return {
            "game": game.key,
            "game_version": game.version,
            "model": model.key,
            "model_number": model.VERSION,
            "version": model.fingerprint,
            "engine": ENGINE_VERSION,
            "history": history.bytes,
            "names": json.dumps(describe_test(game, model), ensure_ascii=False),
            "indicators": json.dumps(IndicatorList.of(game).names),
        }

    def refresh(
        self,
        test: UUID,
        game: Game,
        model: Model,
        history: UUID,
        counts: tuple[int, int],
        lost: int,
        failed: int = 0,
    ) -> None:
        """Bring a test that has not begun to the current versions.

        `lost` counts the results that were planned but cannot be played any more: they
        fail without being tried. `failed` counts those that are in the plan, and whose
        failure is already saved.
        """
        note = None
        if lost:
            count = french.count(lost, "résultat prévu", "résultats prévus")
            verb = "ne sont plus acceptés ou plus jouables" if lost > 1 else "n'est plus jouable"
            note = f"{count} {verb} avec l'historique et les règles actuels."
        self.update(
            test,
            **self._versions(game, model, history),
            settings=counts[0],
            results=counts[1] + lost,
            settled=lost + failed,
            failed=lost + failed,
            note=note,
            app=app_version(),
        )

    def failures(self, test: UUID) -> int:
        """Count the results of a test that has not begun: they can only be failures."""
        query = "SELECT COUNT(*) FROM results WHERE test = ?"
        return self.database.one(query, (test.bytes,))[0]

    def forget_failures(self, test: UUID) -> int:
        """Start from nothing with a test that has not begun, and return 0 failures."""
        with self.database.write() as connection:
            query = "DELETE FROM result_details WHERE id IN (SELECT id FROM results WHERE test = ?)"
            connection.execute(query, (test.bytes,))
            connection.execute("DELETE FROM results WHERE test = ?", (test.bytes,))
        return 0

    def update(self, test: UUID, **values) -> None:
        with self.database.write() as connection:
            self.update_in(connection, test, **values)

    @staticmethod
    def update_in(connection, test: UUID, **values) -> None:
        changes = ", ".join(f"{name} = ?" for name in values)
        connection.execute(
            f"UPDATE tests SET {changes} WHERE id = ?", [*values.values(), test.bytes]
        )

    def enqueue(self, test: UUID) -> None:
        """Put a stopped test back at the end of the queue."""
        with self.database.write() as connection:
            place = self._next(connection, "place")
            self.update_in(connection, test, state="waiting", place=place, cause=None, ended=None)

    # Reading

    def get(self, test: UUID) -> SavedTest | None:
        row = self.database.one("SELECT * FROM tests WHERE id = ?", (test.bytes,))
        return None if row is None else _test(row)

    def queue(self) -> list[SavedTest]:
        """Tests that are waiting, running or paused, in order. Brief ones have no place."""
        marks = ", ".join("?" * len(IN_QUEUE))
        query = f"SELECT * FROM tests WHERE state IN ({marks}) AND place IS NOT NULL ORDER BY place"
        return [_test(row) for row in self.database.read(query, IN_QUEUE)]

    def all(self, game: str | None = None) -> list[SavedTest]:
        """Every test, latest first."""
        query, values = "SELECT * FROM tests", ()
        if game is not None:
            query, values = f"{query} WHERE game = ?", (game,)
        return [_test(row) for row in self.database.read(f"{query} ORDER BY number DESC", values)]

    def brief(self) -> list[SavedTest]:
        """Short calculations of the predictions that are not over, oldest first."""
        query = "SELECT * FROM tests WHERE kind = 'brief' AND state != 'finished' ORDER BY rowid"
        return [_test(row) for row in self.database.read(query)]

    def chance(self, definition: Definition, history: UUID) -> SavedTest | None:
        """The calculation of this chance with this history, if it was ever asked for."""
        query = (
            "SELECT * FROM tests WHERE kind != 'test' AND definition = ? AND history = ?"
            " ORDER BY rowid DESC LIMIT 1"
        )
        row = self.database.one(query, (canonical(definition.to_json()), history.bytes))
        return None if row is None else _test(row)


def _test(row) -> SavedTest:
    return SavedTest(
        id=UUID(bytes=row["id"]),
        number=row["number"],
        kind=row["kind"],
        game=row["game"],
        game_version=row["game_version"],
        model=row["model"],
        model_number=row["model_number"],
        version=row["version"],
        engine=row["engine"],
        app=row["app"],
        history=UUID(bytes=row["history"]),
        definition_text=row["definition"],
        names=json.loads(row["names"]),
        indicators=IndicatorList(tuple(json.loads(row["indicators"]))),
        passes=row["passes"],
        state=row["state"],
        place=row["place"],
        begun=bool(row["begun"]),
        lost=bool(row["lost"]),
        cause=row["cause"],
        note=row["note"],
        replay_of=None if row["replay_of"] is None else UUID(bytes=row["replay_of"]),
        settings=row["settings"],
        results=row["results"],
        computed=row["computed"],
        settled=row["settled"],
        failed=row["failed"],
        created=datetime.fromisoformat(row["created"]),
        ended=None if row["ended"] is None else datetime.fromisoformat(row["ended"]),
    )


def play_to_json(play: Play) -> str:
    """Write what is played, to predict with it or to show it later."""
    return canonical(
        {
            "setting": play.setting,
            "choices": play.choices,
            "parameters": play.parameters,
            "form": list(play.form.counts),
            "count": play.count,
            "extra": play.extra,
            "draws": play.draws,
            "combinations": play.combinations,
            "typed": None if play.typed is None else [list(ticket) for ticket in play.typed],
        }
    )


def choices_id(game: str, choices: Sequence[dict]) -> UUID:
    return ids.named("choices", game, list(choices))


def variant_id(model: str, version: str, parameters: dict) -> UUID:
    return ids.named("variant", model, version, parameters)
