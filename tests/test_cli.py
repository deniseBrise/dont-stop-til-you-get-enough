"""The command that starts the app, as the user runs it."""

import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

from dontstop.cli import default_cores, parse


def test_every_core_but_one_by_default():
    assert default_cores() == max(1, (os.cpu_count() or 1) - 1)
    assert parse([]).cores is None
    assert parse(["--cores", "1"]).cores == 1


def test_the_address_is_the_same_at_every_start():
    assert parse([]).port == 7777
    assert parse(["--port", "8050"]).port == 8050


@pytest.mark.parametrize("cores", ["0", "-1", "abc", str((os.cpu_count() or 1) + 1)])
def test_an_impossible_number_of_cores_is_explained(capsys, cores):
    with pytest.raises(SystemExit):
        parse([f"--cores={cores}"])

    assert f"un nombre de 1 à {os.cpu_count()} est attendu" in capsys.readouterr().err


@pytest.mark.parametrize("port", ["-1", "65536", "abc", "²"])
def test_an_impossible_port_is_explained(capsys, port):
    with pytest.raises(SystemExit):
        parse([f"--port={port}"])

    assert "un nombre de 0 à 65535 est attendu" in capsys.readouterr().err


@pytest.fixture
def start(tmp_path):
    """Run the command on an empty data folder and a free port, without opening a browser."""
    running = []

    def run(*options):
        app = subprocess.Popen(
            [sys.executable, "-m", "dontstop.cli", "--no-browser", "--port=0", *options],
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
    first = start("--cores", "1")
    url = address(first)
    with urllib.request.urlopen(url, timeout=10) as answer:
        assert answer.status == 200
    assert time.monotonic() - began < 10

    second, _ = start().communicate(timeout=20)
    third, _ = start("--cores", str(os.cpu_count())).communicate(timeout=20)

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


def test_a_port_that_is_taken_is_explained(start):
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]
        app = start(f"--port={port}")
        said, _ = app.communicate(timeout=20)

    assert app.returncode == 1
    assert said.splitlines() == [
        f"Le port {port} n'est pas disponible : un autre programme l'utilise sans doute.",
        "Fermez ce programme, ou choisissez un autre port avec --port.",
    ]
