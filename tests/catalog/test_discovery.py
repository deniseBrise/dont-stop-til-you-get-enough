import textwrap

from dontstop.catalog.discovery import discover
from tests.catalog.dropped import GAME, MODEL
from tests.fakes import write_module


def _flat(key):
    return textwrap.dedent(MODEL.format(key=key))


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
    write_module(models.path, "b", "import time\ntime.sleep(0.4)\n" + _flat("twin"))

    found = discover([models])

    assert found.models == []
    assert found.problems[0].files == ("a.py", "b.py")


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


def test_a_file_can_hold_an_abstract_class_too(folders):
    games, _ = folders
    base = "from dontstop.catalog.game import Game\nclass Base(Game):\n    pass\n"
    write_module(games.path, "one", base + textwrap.dedent(GAME.format(key="one")))

    assert [game.key for game in discover([games]).games] == ["one"]
