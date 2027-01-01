import time

import pytest

from dontstop.catalog.discovery import Folder, discover
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from tests.fakes import write_module

GAME = """
    from tests.fakes import FakeGame

    class Dropped(FakeGame):
        key = "{key}"
        name = "Jeu déposé"
"""
MODEL = """
    from tests.fakes import FakeModel

    class Dropped(FakeModel):
        key = "{key}"
"""


@pytest.fixture
def folders(tmp_path, monkeypatch):
    """Two empty packages, importable like those of the app."""
    monkeypatch.syspath_prepend(str(tmp_path))
    games, models = (f"{kind}_{tmp_path.name.replace('-', '_')}" for kind in ("games", "models"))
    for package in (games, models):
        (tmp_path / package).mkdir()
        (tmp_path / package / "__init__.py").touch()
    return Folder(games, tmp_path / games, Game), Folder(models, tmp_path / models, Model)


def test_a_dropped_file_is_enough_to_add_a_game(folders):
    games, models = folders
    write_module(games.path, "one", GAME.format(key="one"))
    write_module(models.path, "robot", MODEL.format(key="robot"))

    found = discover([games, models])

    assert found.problems == []
    assert [game.key for game in found.games] == ["one"]
    assert [model.key for model in found.models] == ["robot"]


def test_games_come_in_their_declared_order(folders):
    games, _ = folders
    for order, key in ((3, "c"), (1, "b"), (2, "a")):
        write_module(games.path, key, GAME.format(key=key) + f"        order = {order}\n")

    assert [game.key for game in discover([games]).games] == ["b", "a", "c"]


@pytest.mark.parametrize(
    ("code", "missing"),
    [
        ("import missing_module_of_a_fake_game", "missing_module_of_a_fake_game"),
        ("def broken(:", "SyntaxError"),
        ("x = 1", "aucun jeu"),
        (GAME.format(key="bad") + "        source_page = None\n", "source_page"),
        (
            "from dontstop.catalog.game import Game\nclass Half(Game):\n    key = 'half'",
            "outcome_law",
        ),
        ("import os\nos._exit(3)", "s'est arrêté"),
    ],
)
def test_an_invalid_game_is_named_and_the_others_stay(folders, code, missing):
    games, _ = folders
    write_module(games.path, "good", GAME.format(key="good"))
    write_module(games.path, "wrong", code)

    found = discover([games])

    assert [game.key for game in found.games] == ["good"]
    assert [problem.files for problem in found.problems] == [("wrong.py",)]
    assert missing in found.problems[0].message


def test_two_files_with_the_same_model_are_both_left_out(folders):
    _, models = folders
    write_module(models.path, "a", MODEL.format(key="twin"))
    write_module(models.path, "b", MODEL.format(key="twin"))
    write_module(models.path, "c", MODEL.format(key="alone"))

    found = discover([models])

    assert [model.key for model in found.models] == ["alone"]
    assert [problem.files for problem in found.problems] == [("a.py", "b.py")]
    assert "twin" in found.problems[0].message


def test_a_slow_twin_is_still_noticed(folders):
    _, models = folders
    write_module(models.path, "a", MODEL.format(key="twin"))
    write_module(models.path, "b", "import time\ntime.sleep(1.5)\n" + _flat(MODEL, "twin"))

    found = discover([models])

    assert found.models == []
    assert found.problems[0].files == ("a.py", "b.py")


def test_a_file_that_never_loads_is_given_up_after_the_delay(folders):
    games, models = folders
    write_module(games.path, "good", GAME.format(key="good"))
    write_module(models.path, "stuck", "while True: pass")

    start = time.monotonic()
    found = discover([games, models], delay=3)

    assert time.monotonic() - start < 8
    assert [game.key for game in found.games] == ["good"]
    assert [problem.files for problem in found.problems] == [("stuck.py",)]
    assert "charger" in found.problems[0].message


def test_discovery_never_asks_a_model_for_tickets(folders):
    _, models = folders
    code = MODEL.format(key="lazy") + (
        "        def tickets(self, *args):\n            while True: pass\n"
        "        def ticket_law(self, *args):\n            while True: pass\n"
    )
    write_module(models.path, "lazy", code)

    assert [model.key for model in discover([models]).models] == ["lazy"]


def test_a_model_keeps_the_text_read_at_startup(folders):
    _, models = folders
    path = write_module(models.path, "robot", MODEL.format(key="robot"))

    model = discover([models]).models[0]
    before = model.fingerprint
    path.write_text(path.read_text() + "\n# a comment\n")

    assert model.fingerprint == before
    assert discover([models]).models[0].fingerprint != before


def test_line_endings_do_not_change_the_fingerprint(folders):
    _, models = folders
    path = write_module(models.path, "robot", MODEL.format(key="robot"))
    unix = discover([models]).models[0].fingerprint
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))

    assert discover([models]).models[0].fingerprint == unix


def _flat(code, key):
    import textwrap

    return textwrap.dedent(code.format(key=key))
