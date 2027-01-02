import hashlib
import sqlite3
import subprocess
import sys
import threading

import pytest

from dontstop.predictions.store import PredictionStore
from dontstop.storage.database import MIGRATIONS, Database, DatabaseError
from dontstop.storage.folder import DataFolder


def first(connection):
    connection.execute("CREATE TABLE notes (id BLOB PRIMARY KEY, text TEXT)")


def second(connection):
    connection.execute("ALTER TABLE notes ADD COLUMN stars INTEGER DEFAULT 5")


def failing(connection):
    connection.execute("DROP TABLE notes")
    raise sqlite3.OperationalError("fictional failure")


@pytest.fixture
def path(tmp_path):
    return tmp_path / "fake.sqlite3"


def notes(path, migrations):
    database = Database(path, migrations)
    rows = [tuple(row) for row in database.read("SELECT * FROM notes")]
    database.close()
    return rows


def create(path, text="kept"):
    database = Database(path, [first])
    with database.write() as connection:
        connection.execute("INSERT INTO notes VALUES (?, ?)", (b"1", text))
    database.close()


def test_the_folder_follows_the_environment_variable(tmp_path, monkeypatch):
    monkeypatch.setenv("DONTSTOP_DATA_DIR", str(tmp_path / "elsewhere"))

    folder = DataFolder.default()

    assert folder.path == tmp_path / "elsewhere"
    assert folder.path.is_dir()


def test_the_real_database_is_created_with_uuid_keys(path):
    database = Database(path)
    tables = [row["name"] for row in database.read("SELECT name FROM sqlite_master") if row["name"]]

    for table in tables:
        if table.startswith("sqlite_"):
            continue
        keys = [row for row in database.read(f"PRAGMA table_info({table})") if row["pk"]]
        if table != "preferences" and keys:
            assert [(key["name"], key["type"]) for key in keys] == [("id", "BLOB")], table
    assert {"history_versions", "draws", "draw_answers", "passes", "preferences"} <= set(tables)
    database.close()


RELEASED = {
    1: "5e398176943dbece",
    2: "a89abcada23b5d27",
}
"""Fingerprint of the tables after each migration. Data of the users exist with them: a
migration of this list never changes. To change the tables, add another one, and its line."""


@pytest.mark.parametrize("version", RELEASED)
def test_a_released_migration_never_changes(path, version):
    database = Database(path, MIGRATIONS[:version])
    query = "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY rowid"
    schema = "\n".join(row["sql"] for row in database.read(query))
    database.close()

    assert hashlib.sha256(schema.encode()).hexdigest()[:16] == RELEASED[version]
    assert len(MIGRATIONS) == len(RELEASED)


def test_predictions_of_the_first_version_are_still_there(path):
    """Before, nothing told when the same tickets had been given again."""
    old = Database(path, MIGRATIONS[:1])
    with old.write() as connection:
        for number, moment in enumerate(("2027-01-02T10:00", "2027-01-01T10:00"), start=1):
            row = {
                "id": bytes([number]) * 16,
                "setting": b"s" * 16,
                "day": f"2027-01-0{number + 2}",
                "digest": bytes([number]) * 16,
                "game": "fake",
                "game_version": "1",
                "model": "fake-model",
                "version": "fictional",
                "engine": 1,
                "history": b"h" * 16,
                "last_day": "2026-12-30",
                "passage": b"p" * 16,
                "result": b"r" * 16,
                "play": '{"form": [2], "setting": {}, "parameters": {}, "typed": null}',
                "extra": 0,
                "tickets": bytes([number, 0, 5, 0]),
                "deadline": "2027-01-09T19:15:00+00:00",
                "created": f"{moment}:00+00:00",
            }
            names, marks = ", ".join(row), ", ".join("?" * len(row))
            connection.execute(
                f"INSERT INTO predictions ({names}) VALUES ({marks})", [*row.values()]
            )
    old.close()

    database = Database(path)
    found = PredictionStore(database).all("fake")
    database.close()

    assert [each.tickets.tolist() for each in found] == [[[2, 5]], [[1, 5]]]  # oldest first
    assert found[0].latest == (found[0].history, 1, "1")
    assert path.with_name("fake.backup.sqlite3").exists()


def test_data_that_already_have_the_times_of_the_predictions_still_open(path):
    """Two commits of 1 January 2027 had this table in the first version."""
    old = Database(path, MIGRATIONS)
    with old.write() as connection:
        times = (b"t" * 16, b"p" * 16, b"h" * 16, 1, "1", "2027-01-01T22:30:00+00:00")
        connection.execute("INSERT INTO prediction_times VALUES (?, ?, ?, ?, ?, ?)", times)
        connection.execute("PRAGMA user_version = 1")
    old.close()

    database = Database(path)
    kept = [tuple(row) for row in database.read("SELECT * FROM prediction_times")]
    version = database.one("PRAGMA user_version")[0]
    database.close()

    assert kept == [times]
    assert version == len(MIGRATIONS)


def test_a_second_opening_changes_nothing(path):
    create(path)

    assert notes(path, [first]) == [(b"1", "kept")]
    assert not path.with_name("fake.backup.sqlite3").exists()


def test_a_new_version_converts_the_data_after_a_copy(path):
    create(path)
    steps = []

    database = Database(path, [first, second], progress=lambda done, total: steps.append(done))
    rows = [tuple(row) for row in database.read("SELECT * FROM notes")]
    database.close()

    assert rows == [(b"1", "kept", 5)]
    assert steps[-1] == 1
    backup = sqlite3.connect(path.with_name("fake.backup.sqlite3"))
    assert backup.execute("SELECT * FROM notes").fetchall() == [(b"1", "kept")]
    backup.close()


def test_only_the_last_copy_is_kept(path):
    create(path)
    notes(path, [first, second])
    notes(path, [first, second, lambda connection: None])

    backups = sorted(file.name for file in path.parent.iterdir() if "backup" in file.name)
    assert backups == ["fake.backup.sqlite3"]
    backup = sqlite3.connect(path.with_name(backups[0]))
    assert backup.execute("SELECT stars FROM notes").fetchall() == [(5,)]
    backup.close()


def test_a_failed_conversion_leaves_the_data_as_they_were(path):
    create(path)

    with pytest.raises(DatabaseError, match="convertir"):
        Database(path, [first, failing])

    assert notes(path, [first]) == [(b"1", "kept")]


def test_a_failed_copy_leaves_the_data_as_they_were(path):
    create(path)
    path.with_name("fake.backup.sqlite3.tmp").mkdir()  # the copy cannot be written there

    with pytest.raises(DatabaseError, match="copie"):
        Database(path, [first, second])

    assert notes(path, [first]) == [(b"1", "kept")]


def test_data_from_a_newer_version_are_refused(path):
    notes(path, [first, second])

    with pytest.raises(DatabaseError, match="plus récente"):
        Database(path, [first])


def test_a_power_cut_during_a_write_keeps_what_was_saved(path):
    create(path)
    code = f"""
import os, sys
from pathlib import Path
from dontstop.storage.database import Database
database = Database(Path({str(path)!r}), [lambda connection: None])
with database.write() as connection:
    rows = ((b"x%d" % n, "lost" * 500) for n in range(5000))
    connection.executemany("INSERT INTO notes VALUES (?, ?)", rows)
    os._exit(9)
"""
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 9

    assert notes(path, [first]) == [(b"1", "kept")]


def test_an_error_during_a_write_cancels_it(path):
    create(path)
    database = Database(path, [first])

    with pytest.raises(ZeroDivisionError), database.write() as connection:
        connection.execute("DELETE FROM notes")
        raise ZeroDivisionError

    assert len(database.read("SELECT * FROM notes")) == 1
    database.close()


def test_several_threads_can_use_the_database(path):
    create(path)
    database = Database(path, [first])
    errors = []

    def add(name):
        try:
            for number in range(20):
                with database.write() as connection:
                    row = (f"{name}{number}".encode(), name)
                    connection.execute("INSERT INTO notes VALUES (?, ?)", row)
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=add, args=(name,)) for name in "abcd"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(database.read("SELECT * FROM notes")) == 81
    database.close()


def test_preferences_are_kept(path):
    database = Database(path)
    assert database.preference("game", "loto") == "loto"

    database.set_preference("game", {"key": "other"})
    database.close()

    database = Database(path)
    assert database.preference("game") == {"key": "other"}
    database.close()


def test_every_real_migration_is_listed():
    assert len(MIGRATIONS) >= 1


def test_the_size_of_the_data_and_the_free_space(tmp_path):
    folder = DataFolder(tmp_path / "data")
    (folder.files / "fake.bin").write_bytes(b"x" * 5000)

    assert folder.size() >= 5000
    assert folder.free() > 0
