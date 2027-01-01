import time

import pytest

from dontstop.catalog.discovery import discover
from tests.catalog.dropped import GAME, MODEL
from tests.fakes import write_module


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


def test_a_file_that_never_loads_is_given_up_after_the_delay(folders):
    games, models = folders
    write_module(games.path, "good", GAME.format(key="good"))
    write_module(models.path, "stuck", "while True: pass")

    start = time.monotonic()
    found = discover([games, models], delay=2)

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
