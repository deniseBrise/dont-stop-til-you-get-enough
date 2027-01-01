"""The command that starts the app, as the user runs it."""

import os
import re
import signal
import subprocess
import sys
import time
import urllib.request

import pytest

from dontstop.cli import default_cores, parse


def test_every_core_but_one_by_default():
    assert default_cores() == max(1, (os.cpu_count() or 1) - 1)
    assert parse([]).coeurs is None
    assert parse(["--coeurs", "1"]).coeurs == 1


@pytest.mark.parametrize("cores", ["0", "-1", "abc", str((os.cpu_count() or 1) + 1)])
def test_an_impossible_number_of_cores_is_explained(capsys, cores):
    with pytest.raises(SystemExit):
        parse([f"--coeurs={cores}"])

    assert f"un nombre de 1 à {os.cpu_count()} est attendu" in capsys.readouterr().err


@pytest.fixture
def start(tmp_path):
    """Run the command on an empty data folder, without opening a browser."""
    running = []

    def run(*options):
        app = subprocess.Popen(
            [sys.executable, "-m", "dontstop.cli", "--sans-navigateur", *options],
            env=os.environ | {"DONTSTOP_DATA_DIR": str(tmp_path)},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        running.append(app)
        return app

    yield run
    for app in running:
        if app.poll() is None:
            app.kill()
        app.communicate()


def address(app):
    return re.search(r"http://127\.0\.0\.1:\d+", app.stdout.readline()).group()


@pytest.mark.skipif(sys.platform == "win32", reason="signals are not the same on Windows")
def test_a_single_app_runs_at_a_time(start):
    began = time.monotonic()
    first = start("--coeurs", "1")
    url = address(first)
    with urllib.request.urlopen(url, timeout=10) as answer:
        assert answer.status == 200
    assert time.monotonic() - began < 10

    second, _ = start().communicate(timeout=20)
    third, _ = start("--coeurs", str(os.cpu_count())).communicate(timeout=20)

    assert second.splitlines() == [f"L'appli est déjà lancée : {url}"]
    assert third.splitlines()[0] == second.strip()
    if os.cpu_count() > 1:
        assert "Pour changer le nombre de cœurs, quittez-la d'abord" in third

    first.send_signal(signal.SIGTERM)
    assert first.wait(timeout=10) == 0
    again = start()
    assert address(again)
    again.send_signal(signal.SIGINT)
    assert again.wait(timeout=10) == 0
