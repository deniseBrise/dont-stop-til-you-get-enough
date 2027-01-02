"""Opening the data, when something is wrong with them."""

import os
import sqlite3
import sys
import time

import pytest

from dontstop.cli import main
from dontstop.storage.folder import DataFolder
from dontstop.ui.session import Session
from tests.jobs.office import catalog_of

as_root = not hasattr(os, "geteuid") or os.geteuid() == 0


def open_session(path):
    session = Session(DataFolder(path), catalog_of())
    session.open()
    return session


def test_damaged_data_are_explained(tmp_path):
    (tmp_path / "dontstop.sqlite3").write_bytes(b"not a database, fictional" * 200)

    session = open_session(tmp_path)

    assert not session.ready.is_set()
    assert "abîmé" in session.problem
    assert str(session.folder.log) in session.problem
    assert "database" not in session.problem


@pytest.mark.skipif(as_root, reason="nothing is forbidden to this user")
def test_a_protected_folder_is_explained(tmp_path):
    folder = DataFolder(tmp_path / "fake")
    folder.path.chmod(0o500)
    try:
        session = open_session(folder.path)
    finally:
        folder.path.chmod(0o700)

    assert not session.ready.is_set()
    assert "protégé" in session.problem


@pytest.mark.skipif(as_root or sys.platform == "win32", reason="rights work another way")
def test_the_command_explains_a_folder_it_cannot_use(tmp_path, monkeypatch, capsys):
    tmp_path.chmod(0o500)
    monkeypatch.setenv("DONTSTOP_DATA_DIR", str(tmp_path / "fake"))
    try:
        assert main(["--sans-navigateur"]) == 1
    finally:
        tmp_path.chmod(0o700)

    said = capsys.readouterr().out
    assert str(tmp_path / "fake") in said
    assert "DONTSTOP_DATA_DIR" in said


def test_a_full_disk_is_not_the_fault_of_the_game(tmp_path, monkeypatch):
    session = open_session(tmp_path)
    game = session.games()[0]

    def full():
        raise sqlite3.OperationalError("database or disk is full")

    try:
        session.run_errand(game, "Lecture fictive…", full)
        while session.errand.running:
            time.sleep(0.01)

        assert "disque est plein" in session.errand.problem
        assert game.name not in session.errand.problem
    finally:
        session.close()
