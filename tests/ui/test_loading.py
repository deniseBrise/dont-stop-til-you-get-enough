"""Saved results can be read while the files of the games and of the models still load."""

import pytest

from dontstop.catalog.discovery import Found
from dontstop.ui import compare, data
from tests.ranking.results import add_results, add_test
from tests.ui.stage import Stage

GAME = "fake-quick"
REMOVED = "a été retiré"


@pytest.fixture
def loading(tmp_path, monkeypatch):
    """An app with fictional results whose files are still loading, and what ends that."""
    first = Stage(tmp_path)
    version = first.add_history()
    with first.session.database.write() as connection:
        test = add_test(connection, 1, version.id, game=GAME, model="random")
        add_results(connection, test, 12, game=GAME)
    first.close()

    app = Stage(tmp_path, opened=False)
    catalog, then = app.session.catalog, []
    found, catalog.found = catalog.found, Found()
    catalog._loaded.clear()
    monkeypatch.setattr(catalog, "load_in_background", then.append)
    app.open()

    def end():
        catalog.found = found
        catalog._loaded.set()
        then.pop()()

    yield app.session, end
    app.close()


def shown(session, screen):
    return str(screen.layout(session, session.current_game()))


@pytest.mark.parametrize("screen", [compare, data])
@pytest.mark.parametrize("chosen", [False, True])
def test_results_can_be_read_while_the_files_load(loading, screen, chosen):
    session, end = loading
    if chosen:
        session.choose_game(GAME)
    assert session.ready.is_set() and session.loading

    for _ in ("loading", "loaded"):
        text = shown(session, screen)
        assert "Aucun résultat pour l'instant" not in text
        assert "Jeu fictif" in text
        assert REMOVED not in text
        if session.loading:
            end()


def test_nothing_is_said_to_be_gone_before_the_files_are_loaded(loading):
    session, end = loading

    def said():
        board, _ = compare.board_of(session, GAME, [1], None, ())
        return {each for row in range(len(board)) for each in board.mentions(row)}

    assert said() == set()
    end()
    assert said() == {"modèle retiré"}  # the results are those of a fictional one


def test_a_game_without_its_file_is_only_said_gone_once_all_is_loaded(loading):
    session, end = loading
    assert REMOVED not in shown(session, data)

    end()
    session.catalog.found = Found()

    assert REMOVED in shown(session, data)
