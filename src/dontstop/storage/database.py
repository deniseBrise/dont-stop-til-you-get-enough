"""The SQLite database: connections, transactions and conversions between versions."""

import json
import os
import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from dontstop.storage import ids

type Migration = Callable[[sqlite3.Connection], None]

WAIT = 30.0
"""Seconds to wait for another thread that is writing."""


MOST_INDICATORS = 10
"""The five common indicators, and up to five of a game."""
OBJECTIVE_COUNT = 4


class DatabaseError(Exception):
    """The data cannot be opened. The message says what to do, in French."""


def _create(connection: sqlite3.Connection) -> None:
    for statement in (
        # One state of a draw. A correction adds a row, and the old versions keep theirs.
        """CREATE TABLE draws (
            id BLOB PRIMARY KEY,
            draw BLOB NOT NULL,
            game TEXT NOT NULL,
            day TEXT NOT NULL,
            content TEXT NOT NULL,
            digest TEXT NOT NULL
        )""",
        # `draws` joins the 16-byte keys of the rows above, in date order.
        """CREATE TABLE history_versions (
            id BLOB PRIMARY KEY,
            game TEXT NOT NULL,
            number INTEGER NOT NULL,
            created TEXT NOT NULL,
            digest TEXT NOT NULL,
            layout TEXT NOT NULL,
            draws BLOB NOT NULL,
            count INTEGER NOT NULL,
            first_day TEXT NOT NULL,
            last_day TEXT NOT NULL,
            seed TEXT,
            UNIQUE (game, number)
        )""",
        # What the user said about a known draw that a file changes or leaves out.
        """CREATE TABLE draw_answers (
            id BLOB PRIMARY KEY,
            game TEXT NOT NULL,
            draw BLOB NOT NULL,
            known TEXT NOT NULL,
            offered TEXT,
            content TEXT,
            follow INTEGER,
            asked TEXT NOT NULL,
            UNIQUE (draw, known, offered)
        )""",
        """CREATE TABLE passes (
            id BLOB PRIMARY KEY,
            number INTEGER NOT NULL UNIQUE,
            seed BLOB NOT NULL
        )""",
        # Only for models. `draw` and `past` tell when the value was kept: it is given back
        # only for that draw or a later one of the same history. Typed tickets have none.
        """CREATE TABLE model_data (
            id BLOB PRIMARY KEY,
            model TEXT NOT NULL,
            version TEXT NOT NULL,
            element BLOB NOT NULL,
            name TEXT NOT NULL,
            draw BLOB,
            past BLOB NOT NULL,
            value BLOB NOT NULL
        )""",
        "CREATE INDEX model_data_by_element ON model_data (element, name, model)",
        # `definition` says what to play; `names` keeps the texts to show once the file of
        # the game or of the model is gone. `place` orders the queue, and is empty outside.
        """CREATE TABLE tests (
            id BLOB PRIMARY KEY,
            number INTEGER NOT NULL UNIQUE,
            kind TEXT NOT NULL,
            game TEXT NOT NULL,
            game_version TEXT NOT NULL,
            model TEXT NOT NULL,
            model_number INTEGER NOT NULL,
            version TEXT NOT NULL,
            engine INTEGER NOT NULL,
            app TEXT NOT NULL,
            history BLOB NOT NULL,
            definition TEXT NOT NULL,
            names TEXT NOT NULL,
            indicators TEXT NOT NULL,
            passes INTEGER NOT NULL,
            state TEXT NOT NULL,
            place INTEGER,
            begun INTEGER NOT NULL DEFAULT 0,
            lost INTEGER NOT NULL DEFAULT 0,
            cause TEXT,
            note TEXT,
            replay_of BLOB,
            settings INTEGER NOT NULL DEFAULT 0,
            results INTEGER NOT NULL DEFAULT 0,
            computed INTEGER NOT NULL DEFAULT 0,
            settled INTEGER NOT NULL DEFAULT 0,
            failed INTEGER NOT NULL DEFAULT 0,
            created TEXT NOT NULL,
            ended TEXT
        )""",
        # What a setting plays, and the choices that lead to it.
        """CREATE TABLE settings (
            id BLOB PRIMARY KEY,
            game TEXT NOT NULL,
            definition TEXT NOT NULL
        )""",
        """CREATE TABLE choice_sets (
            id BLOB PRIMARY KEY,
            game TEXT NOT NULL,
            content TEXT NOT NULL
        )""",
        """CREATE TABLE variants (
            id BLOB PRIMARY KEY,
            model TEXT NOT NULL,
            version TEXT NOT NULL,
            number INTEGER NOT NULL,
            parameters TEXT NOT NULL
        )""",
        # One narrow row per result, to sort and filter many of them. For the indicator at
        # place n: value v, half width of its margin m, and partial score p. For the
        # objective at place n: margin o of the score, to rank without the details.
        f"""CREATE TABLE results (
            id BLOB PRIMARY KEY,
            test BLOB NOT NULL,
            game TEXT NOT NULL,
            setting BLOB NOT NULL,
            choices BLOB NOT NULL,
            variant BLOB NOT NULL,
            stake INTEGER NOT NULL,
            real_stake REAL,
            highest_stake INTEGER NOT NULL,
            draws INTEGER NOT NULL,
            passes INTEGER NOT NULL,
            trials INTEGER NOT NULL,
            state TEXT NOT NULL,
            weakness TEXT,
            cause TEXT,
            created TEXT NOT NULL,
            {", ".join(f"v{n} REAL, m{n} REAL, p{n} REAL" for n in range(MOST_INDICATORS))},
            {", ".join(f"o{n} REAL" for n in range(OBJECTIVE_COUNT))}
        )""",
        "CREATE INDEX results_by_test ON results (test, stake, setting)",
        "CREATE INDEX results_by_setting ON results (game, setting, stake)",
        # What only matters for one result at a time, or to work out the margin of a score.
        """CREATE TABLE result_details (
            id BLOB PRIMARY KEY,
            play TEXT NOT NULL,
            yardstick TEXT,
            tally BLOB,
            exact TEXT,
            samples BLOB
        )""",
        # Parts of unfinished results, and checks of the models, with the exact grains.
        """CREATE TABLE work_units (
            id BLOB PRIMARY KEY,
            test BLOB,
            kind TEXT NOT NULL,
            key TEXT NOT NULL,
            grains TEXT NOT NULL,
            content BLOB NOT NULL
        )""",
        "CREATE INDEX work_units_by_key ON work_units (kind, key)",
        "CREATE INDEX work_units_by_test ON work_units (test)",
        # Answers of the models, kept for the other stakes, options and tests. `moments`
        # tells, for each draw, what was known then, and `made_up` if the history was.
        """CREATE TABLE model_tickets (
            id BLOB PRIMARY KEY,
            key TEXT NOT NULL,
            made_up INTEGER NOT NULL,
            moments BLOB NOT NULL,
            content BLOB NOT NULL
        )""",
        "CREATE INDEX model_tickets_by_key ON model_tickets (key)",
        """CREATE TABLE timings (
            id BLOB PRIMARY KEY,
            key TEXT NOT NULL UNIQUE,
            seconds REAL NOT NULL,
            grains REAL NOT NULL
        )""",
        "CREATE TABLE preferences (name TEXT PRIMARY KEY, value TEXT NOT NULL)",
        # `setting` is what is played at one draw, whatever the stake it was tested with.
        # `digest` tells the tickets, so that the same ones are not saved twice.
        """CREATE TABLE predictions (
            id BLOB PRIMARY KEY,
            setting BLOB NOT NULL,
            day TEXT NOT NULL,
            digest BLOB NOT NULL,
            game TEXT NOT NULL,
            game_version TEXT NOT NULL,
            model TEXT NOT NULL,
            version TEXT NOT NULL,
            engine INTEGER NOT NULL,
            history BLOB NOT NULL,
            last_day TEXT NOT NULL,
            passage BLOB NOT NULL,
            result BLOB NOT NULL,
            play TEXT NOT NULL,
            extra INTEGER NOT NULL,
            tickets BLOB NOT NULL,
            deadline TEXT NOT NULL,
            created TEXT NOT NULL,
            UNIQUE (setting, day, digest)
        )""",
        "CREATE INDEX predictions_by_game ON predictions (game, day)",
        """CREATE TRIGGER predictions_never_change BEFORE UPDATE ON predictions
            BEGIN SELECT RAISE(ABORT, 'a prediction never changes'); END""",
        """CREATE TRIGGER predictions_stay BEFORE DELETE ON predictions
            BEGIN SELECT RAISE(ABORT, 'a prediction is never deleted'); END""",
        # What the last check of a prediction found, to tell when a correction changes it.
        # The key is the one of the prediction.
        """CREATE TABLE prediction_checks (
            id BLOB PRIMARY KEY,
            digest BLOB NOT NULL,
            game_version TEXT NOT NULL,
            gain INTEGER NOT NULL,
            corrected_from INTEGER
        )""",
    ):
        connection.execute(statement)


def _add_prediction_times(connection: sqlite3.Connection) -> None:
    """Note each time a prediction was made: the same tickets can come back after others.

    Some data of the first version already have this table, as it was there for a few hours.
    """
    connection.execute(
        """CREATE TABLE IF NOT EXISTS prediction_times (
            id BLOB PRIMARY KEY,
            prediction BLOB NOT NULL,
            history BLOB NOT NULL,
            engine INTEGER NOT NULL,
            game_version TEXT NOT NULL,
            created TEXT NOT NULL,
            UNIQUE (prediction, history, engine, game_version)
        )"""
    )
    # The predictions that are already there were made once.
    made = connection.execute(
        "SELECT id, history, engine, game_version, created FROM predictions ORDER BY created, rowid"
    ).fetchall()
    connection.executemany(
        "INSERT OR IGNORE INTO prediction_times VALUES (?, ?, ?, ?, ?, ?)",
        [(ids.new().bytes, *tuple(row)) for row in made],
    )


MIGRATIONS: list[Migration] = [_create, _add_prediction_times]
"""Each one brings the database from the previous version to the next. Never edit a
migration that has been released: add another one."""


class _Handle:
    """Closes the connection of a thread when the thread ends."""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def __del__(self):
        self.connection.close()


class Database:
    """One connection per thread. Reads never wait, and writes wait for each other."""

    def __init__(
        self,
        path: Path,
        migrations: Sequence[Migration] = MIGRATIONS,
        progress: Callable[[int, int], None] | None = None,
    ):
        self.path = Path(path)
        self._local = threading.local()
        self._generation = 0
        try:
            self._migrate(migrations, progress)
        except BaseException:
            self.close()
            raise

    # Access

    @property
    def connection(self) -> sqlite3.Connection:
        handle = getattr(self._local, "handle", None)
        if handle is None or self._local.generation != self._generation:
            connection = sqlite3.connect(
                self.path, timeout=WAIT, isolation_level=None, check_same_thread=False
            )
            connection.row_factory = sqlite3.Row
            try:
                connection.execute("PRAGMA journal_mode = WAL")
                connection.execute("PRAGMA synchronous = FULL")
            except sqlite3.Error:  # not a database, or a folder that is protected
                connection.close()
                raise
            self._local.handle = handle = _Handle(connection)
            self._local.generation = self._generation
        return handle.connection

    def read(self, query: str, parameters: Sequence | dict = ()) -> list[sqlite3.Row]:
        return self.connection.execute(query, parameters).fetchall()

    def one(self, query: str, parameters: Sequence | dict = ()) -> sqlite3.Row | None:
        return self.connection.execute(query, parameters).fetchone()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """Save everything done inside, or nothing at all if an error occurs."""
        connection = self.connection
        connection.execute("BEGIN IMMEDIATE")
        try:
            yield connection
            connection.execute("COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise

    def close(self) -> None:
        """Close the connection of this thread. The others close with their thread."""
        self._generation += 1
        self._local.__dict__.clear()

    # Preferences

    def preference(self, name: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM preferences WHERE name = ?", (name,))
        return default if row is None else json.loads(row["value"])

    def set_preference(self, name: str, value: Any) -> None:
        with self.write() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO preferences VALUES (?, ?)", (name, json.dumps(value))
            )

    # Conversions

    @property
    def backup_path(self) -> Path:
        return self.path.with_name(f"{self.path.stem}.backup{self.path.suffix}")

    def _migrate(self, migrations: Sequence[Migration], progress) -> None:
        version = self.one("PRAGMA user_version")[0]
        if version > len(migrations):
            raise DatabaseError(
                "Vos données viennent d'une version plus récente de l'appli. Installez cette "
                "version pour les ouvrir."
            )
        if version == len(migrations):
            return
        if version > 0:
            self._back_up()
        todo = migrations[version:]
        try:
            with self.write() as connection:
                for done, migration in enumerate(todo, start=1):
                    migration(connection)
                    if progress is not None:
                        progress(done, len(todo))
                connection.execute(f"PRAGMA user_version = {len(migrations)}")
        except Exception as error:
            raise DatabaseError(
                "L'appli n'a pas pu convertir vos données à sa nouvelle version. Elles sont "
                f"intactes dans {self.path}. Relancez l'appli, ou revenez à la version précédente."
            ) from error

    def _back_up(self) -> None:
        """Copy the database. The previous copy is replaced only once this one is complete."""
        temporary = self.backup_path.with_name(self.backup_path.name + ".tmp")
        try:
            if temporary.is_file():
                temporary.unlink()
            copy = sqlite3.connect(temporary)
            try:
                self.connection.backup(copy)
            finally:
                copy.close()
            os.replace(temporary, self.backup_path)
        except (OSError, sqlite3.Error) as error:
            raise DatabaseError(
                "L'appli n'a pas pu faire une copie de vos données avant de les convertir. "
                f"Elles sont intactes dans {self.path}. Libérez de la place sur le disque, puis "
                "relancez l'appli."
            ) from error
