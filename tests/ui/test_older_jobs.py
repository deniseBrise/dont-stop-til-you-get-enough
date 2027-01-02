"""Every saved test can be reached in the list « Calculs », however many there are."""

import pytest

from dontstop.ui import tester
from tests.ranking.results import add_test
from tests.ui.stage import Stage


@pytest.fixture
def app(tmp_path):
    """An app with 30 fictional tests. The second one was stopped."""
    app = Stage(tmp_path)
    version = app.add_history()
    with app.session.database.write() as connection:
        for number in range(1, 31):
            state = "stopped" if number == 2 else "finished"
            add_test(connection, number, version.id, game="fake-quick", state=state)
    yield app
    app.close()


def listed(app, *shown):
    text = str(tester._jobs(app.session, *shown))
    return [number for number in range(1, 31) if f"Test n° {number} " in text], text


def test_the_latest_tests_are_shown_with_a_way_to_the_older_ones(app):
    numbers, text = listed(app)

    assert numbers == list(range(6, 31))
    assert "Afficher les calculs plus anciens (5)" in text


def test_older_tests_can_be_resumed_and_played_again(app):
    numbers, text = listed(app, 50)

    assert numbers == list(range(1, 31))
    assert "plus anciens" not in text
    assert "Reprendre : test n° 2" in text
    assert "Rejouer : test n° 1'" in text


def test_an_old_test_is_only_followed_while_it_is_in_the_queue(app, monkeypatch):
    monkeypatch.setattr(tester, "FOLLOWED_TESTS", 10)
    store = app.session.tests
    old = next(test for test in store.all() if test.number == 2)
    assert [each[0] for each in tester._moving(app.session)] == list(range(30, 20, -1))

    store.update(old.id, state="paused", place=1)

    assert [each[:2] for each in tester._moving(app.session)][-1] == (2, "paused")
