"""Results gathered from one or several tests, with their scores, ranks and mentions."""

import time

import numpy as np
import pytest

from dontstop.catalog.choices import canonical
from dontstop.evaluation.indicators import COMMON
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.jobs.store import TestStore
from dontstop.ranking.board import Board, Installed, why_apart
from dontstop.ranking.score import OBJECTIVES, default_weights
from dontstop.storage import ids
from dontstop.storage.database import Database
from tests.ranking.results import VERSION, add_results, add_test

HISTORY = ids.new()
NOW = Installed(history=HISTORY, engine=ENGINE_VERSION, game="1", models={"fake-model": VERSION})
LEAST_LOSS = default_weights("least_loss", COMMON)


@pytest.fixture
def database(tmp_path):
    database = Database(tmp_path / "fake.sqlite3")
    yield database
    database.close()


def board_of(database, *tests, now=NOW):
    store = TestStore(database)
    return Board(database, [store.get(test) for test in tests], now)


def one_test(database, count=12, number=1, seed=1, changes=None, **options):
    changes = dict(changes or {})
    history = changes.pop("history", HISTORY)
    with database.write() as connection:
        test = add_test(connection, number, history, **changes)
        add_results(connection, test, count, seed, **options)
    return test


def test_a_test_gives_scores_ranks_and_margins(database):
    board = board_of(database, one_test(database))

    standing = board.standing(LEAST_LOSS)

    assert len(board) == 12
    assert 30 < standing.scores.min() < standing.scores.max() < 70
    assert (standing.margins > 0).all()
    best = standing.order[0]
    assert standing.ranks[best] == 1
    assert standing.scores[best] == standing.scores.max()
    assert standing.pending == 0


def test_a_few_rows_can_be_read_alone(database):
    board = board_of(database, one_test(database))

    (second, first) = board.rows([7, 2])

    assert [second[f"v{n}"] for n in range(5)] == board.values[7].tolist()
    assert [first[f"m{n}"] for n in range(5)] == board.halves[2].tolist()


def test_changing_the_weights_keeps_the_indicators(database):
    board = board_of(database, one_test(database))
    before = board.values.copy()

    scores = {name: board.standing(default_weights(name, COMMON)).scores for name in OBJECTIVES}

    assert (board.values == before).all()
    assert not np.allclose(scores["win"], scores["big_win"])


def test_settings_that_could_be_anywhere_are_uncertain(database):
    test = one_test(database, 30, stakes=(11_000, 22_000, 33_000))
    with database.write() as connection:
        rows = connection.execute("SELECT id FROM results WHERE stake = 22000").fetchall()
        connection.execute("UPDATE results SET o0 = 50 WHERE id = ?", (rows[3]["id"],))
    board = board_of(database, test)

    found = board.standing(LEAST_LOSS).uncertain(list(range(30)))

    doubtful = [row for row, uncertain in found.items() if uncertain]
    assert board.ids.index(rows[3]["id"]) in doubtful
    store = TestStore(database)
    for stake in (11_000, 22_000, 33_000):  # the same as if it were alone
        alone = Board(database, [store.get(test)], NOW, stake=stake)
        again = alone.standing(LEAST_LOSS).uncertain(list(range(10)))
        rows = {alone.ids[row] for row, uncertain in again.items() if uncertain}
        assert rows == {board.ids[row] for row in doubtful if board.stakes[row] == stake}


def test_margins_saved_for_an_objective_are_those_of_its_weights(database):
    board = board_of(database, one_test(database))

    for objective in OBJECTIVES:
        weights = default_weights(objective, COMMON)
        saved = board.standing(weights).margins
        again = board.standing(weights, details=True).margins
        assert saved == pytest.approx(again, rel=1e-5)


def test_each_stake_has_its_own_ranks(database):
    board = board_of(database, one_test(database, 30, stakes=(11_000, 22_000, 33_000)))

    standing = board.standing(LEAST_LOSS)

    for stake in (11_000, 22_000, 33_000):
        assert standing.ranks[board.stakes == stake].min() == 1
        assert (board.stakes == stake).sum() == 10


# The table « Qui est classé »


@pytest.mark.parametrize(
    ("result", "test", "now", "mention", "ranked"),
    [
        ({}, {}, {}, None, True),
        ({}, {}, {"history": ids.new()}, "à actualiser", True),
        ({}, {}, {"engine": 99}, "à actualiser", True),
        ({}, {}, {"game": "2"}, "à actualiser", True),
        ({}, {}, {"models": {"fake-model": "b" * 64}}, "ancienne version du modèle", True),
        ({"state": "computed"}, {"state": "running", "place": 1}, {}, "marge en attente", False),
        ({"state": "computed"}, {"state": "stopped"}, {}, "marge en attente", False),
        ({"state": "computed"}, {"state": "stopped", "lost": 1}, {}, "marge non calculée", False),
        ({"state": "margin_failed"}, {}, {}, "marge impossible à calculer", False),
        ({"weakness": "variety"}, {}, {}, "marge non fiable", False),
    ],
)
def test_who_is_ranked(database, result, test, now, mention, ranked):
    state = result.pop("state", "done")
    saved = one_test(database, 6, changes=test, state=state, **result)
    board = board_of(database, saved, now=Installed(**(vars(NOW) | now)))

    standing = board.standing(LEAST_LOSS)

    assert all(
        (mention in board.mentions(row)) if mention else not board.mentions(row) for row in range(6)
    )
    assert (standing.ranks > 0).tolist() == [ranked] * 6


def test_a_better_setting_without_a_margin_takes_no_rank(database):
    with database.write() as connection:
        test = add_test(connection, 1, HISTORY, state="stopped")
        add_results(connection, test, 4, seed=1)
        add_results(connection, test, 1, seed=2, state="computed", p0=99.0, p1=99.0)
    board = board_of(database, test)

    standing = board.standing(LEAST_LOSS)

    first, second = standing.order[:2]
    assert (standing.ranks[first], standing.ranks[second]) == (0, 1)
    assert standing.pending == 1


def test_failed_settings_are_counted_with_their_cause(database):
    with database.write() as connection:
        test = add_test(connection, 1, HISTORY)
        add_results(connection, test, 3)
        add_results(connection, test, 2, seed=5, state="failed", cause="Le modèle a échoué.")
    board = board_of(database, test)

    assert len(board) == 3
    assert board.failures == {"Le modèle a échoué.": 2}


# Gathering tests


def test_a_setting_found_in_two_tests_appears_once(database):
    first = one_test(database, 5, number=1)
    second = one_test(database, 5, number=2)

    board = board_of(database, first, second)

    assert len(board) == 5
    assert {board.test_of(row).number for row in range(5)} == {2}


def test_a_result_with_a_margin_wins_over_a_later_one_without(database):
    first = one_test(database, 5, number=1)
    second = one_test(database, 5, number=2, state="computed")

    board = board_of(database, first, second)

    assert {board.test_of(row).number for row in range(5)} == {1}


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"passes": 10}, "passages"),
        ({"history": ids.new()}, "historique"),
        ({"engine": 99}, "moteur"),
        ({"game_version": "2"}, "jeu"),
        ({"game": "other"}, "jeu"),
        (
            {"indicators": '["return", "median", "win", "big_win", "jackpot", "own:x"]'},
            "indicateurs",
        ),
        ({}, None),
        ({"version": "b" * 64}, None),
    ],
)
def test_tests_that_cannot_be_gathered_say_why(database, changes, reason):
    first = one_test(database, 2, number=1)
    second = one_test(database, 2, number=2, seed=9, changes=changes)
    store = TestStore(database)

    found = why_apart([store.get(first), store.get(second)])

    assert (reason is None and found is None) or reason in found


# From one stake to the next


def add_setting(connection, test, stake, counts, seed):
    """Add a result for settings of these numbers of tickets, which play the same."""
    choices = [{"bonus": "no", "tickets": count} for count in counts]
    key = ids.named("choices", "fake", choices)
    connection.execute(
        "INSERT OR IGNORE INTO choice_sets VALUES (?, 'fake', ?)", (key.bytes, canonical(choices))
    )
    add_results(connection, test, 1, seed, stakes=(stake,), choices=key.bytes)


def test_a_setting_is_followed_from_one_stake_to_the_next(database):
    with database.write() as connection:
        test = add_test(connection, 1, HISTORY)
        add_setting(connection, test, 2_000, [1, 2, 5], 1)
        for place, count in enumerate((1, 2, 5)):
            add_setting(connection, test, 33_000, [count], place + 2)
    for stake in (None, 2_000, 33_000):  # even when a single stake is shown
        store = TestStore(database)
        board = Board(database, [store.get(test)], NOW, stake=stake)
        row = int(np.argmin(board.stakes))

        found = board.across_stakes(row)

        counts = [choice["tickets"] for choice, _ in found]
        assert counts == ([1, 2, 5] if stake != 33_000 else counts[:1])
        assert all([saved["stake"] for saved in rows] == [2_000, 33_000] for _, rows in found)


# Filters


def test_a_filter_hides_rows_without_changing_ranks(database):
    board = board_of(database, one_test(database, 40))
    standing = board.standing(LEAST_LOSS)

    shown = board.matching({"bonus": ["yes"]}, {"numbers": ["low"]})

    assert 0 < shown.sum() < 40
    assert all(board.choices(row)[0]["bonus"] == "yes" for row in np.flatnonzero(shown))
    assert (board.standing(LEAST_LOSS).ranks == standing.ranks).all()


def test_a_result_with_several_choices_matches_each_of_them(database):
    board = board_of(database, one_test(database, 40))

    shown = board.matching({"tickets": [399]}, {})

    assert shown.sum() == 6  # one setting out of seven has this other choice


# 35,000 settings


@pytest.fixture(scope="module")
def large(tmp_path_factory):
    path = tmp_path_factory.mktemp("large") / "fake.sqlite3"
    database = Database(path)
    with database.write() as connection:
        test = add_test(connection, 1, HISTORY)
        add_results(connection, test, 35_000)
    yield database, test
    database.close()


def timed(action):
    """Return the shortest of a few tries: this machine can freeze for a while."""
    spent = []
    for _ in range(3):
        began = time.perf_counter()
        action()
        spent.append(time.perf_counter() - began)
    return min(spent)


def test_35000_settings_open_and_are_ranked_again_quickly(large):
    database, test = large

    assert timed(lambda: board_of(database, test).standing(LEAST_LOSS)) < 1.0
    board = board_of(database, test)
    weights = iter(np.linspace(0.3, 0.6, 3))
    changed = lambda: board.standing(  # noqa: E731
        default_weights("win", COMMON) | {"win": float(next(weights))}
    )
    assert timed(changed) < 0.6


def test_35000_settings_are_said_beaten_within_three_seconds(large):
    database, test = large
    board = board_of(database, test)

    def find():
        board.__dict__.pop("_beaten", None)
        board.beaten(LEAST_LOSS)

    assert timed(find) < 2.5
    assert 0 < board.beaten(LEAST_LOSS).sum() < 35_000


def test_a_game_or_a_model_that_is_gone_is_said(database):
    test = one_test(database, 2)

    no_game = Installed(**(vars(NOW) | {"game": None}))
    no_model = Installed(**(vars(NOW) | {"models": {}}))

    assert board_of(database, test, now=no_game).mentions(0) == ["jeu retiré"]
    assert board_of(database, test, now=no_model).mentions(0) == ["modèle retiré"]
    assert (board_of(database, test, now=no_model).standing(LEAST_LOSS).ranks > 0).all()
