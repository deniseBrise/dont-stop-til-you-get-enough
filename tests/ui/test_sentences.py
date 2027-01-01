"""Sentences that the screens only say in some cases."""

from dataclasses import replace
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest

from dontstop.evaluation.indicators import COMMON
from dontstop.games.loto import Loto
from dontstop.jobs.estimate import Estimate
from dontstop.predictions.checks import Checked
from dontstop.ranking.score import default_weights
from dontstop.storage.database import Database
from dontstop.ui import compare, predict, tester
from dontstop.ui.tester import summary
from tests.jobs.office import model_of
from tests.ranking.results import NAMES, add_results, add_test
from tests.ranking.test_board import HISTORY, board_of
from tests.ui.stage import Stage
from tests.ui.test_preparation import USUAL, ask, world  # noqa: F401


def read(component) -> str:
    """The text of a component, and of everything in it."""
    if isinstance(component, list | tuple):
        return " ".join(map(read, component))
    if component is None or isinstance(component, str | int | float):
        return "" if component is None else str(component)
    return read(getattr(component, "children", None))


def words(component) -> str:
    return " ".join(read(component).split())


# Before a test


@pytest.mark.parametrize(("seconds", "said"), [(599, False), (601, True)])
def test_a_very_long_test_is_said_to_be_long_and_can_start(world, seconds, said):  # noqa: F811
    found = ask(world, USUAL)
    found.estimate = Estimate(first=30, total=seconds, approximate=False)

    text = words(summary(found, model_of("random"), {}))

    assert ("C'est un long test." in text) == said
    assert "approximative" not in text
    assert found.can_start


def test_a_first_estimate_and_settings_without_a_rank_are_said(world):  # noqa: F811
    found = replace(ask(world, USUAL), unranked=True)

    text = words(summary(found, model_of("random"), {}))

    assert "durée approximative" in text
    assert "Premiers résultats en" in text
    assert "Des réglages ne seront pas classés" in text


# The ranking


def state_of(tmp_path, *parts, **changes):
    database = Database(tmp_path / "fake.sqlite3")
    with database.write() as connection:
        test = add_test(connection, 1, HISTORY, **changes)
        for seed, (count, options) in enumerate(parts, start=1):
            add_results(connection, test, count, seed, **options)
    board = board_of(database, test)
    text = words(compare._state(board, board.standing(default_weights("win", COMMON))))
    database.close()
    return text


def test_a_ranking_is_provisional_while_margins_are_missing(tmp_path):
    waiting = state_of(tmp_path, (3, {}), (2, {"state": "computed"}), state="running", place=1)

    assert waiting.startswith("Classement provisoire")
    assert "2 réglages non classés." in waiting
    assert "les rangs peuvent changer" in waiting


def test_settings_that_will_never_have_a_rank_are_counted_by_cause(tmp_path):
    text = state_of(
        tmp_path,
        (3, {}),
        (2, {"state": "failed", "cause": "Le modèle fictif a échoué."}),
        (1, {"state": "margin_failed"}),
    )

    assert "provisoire" not in text
    assert "2 réglages sans rang : Le modèle fictif a échoué." in text
    assert "1 réglage sans rang : Marge impossible à calculer." in text


@pytest.mark.parametrize(
    ("weakness", "said", "never"),
    [
        ("variety", "Les grilles manquent de variété", "passages sont trop peu"),
        ("passes", "Les passages sont trop peu nombreux", "variété"),
    ],
)
def test_an_unreliable_margin_says_what_is_missing(tmp_path, weakness, said, never):
    stage = Stage(tmp_path)
    version = stage.add_history(draws=150)
    with stage.session.database.write() as connection:
        test = add_test(connection, 1, version.id, game="fake-quick", game_version="1")
        add_results(connection, test, 2, game="fake-quick", weakness=weakness)
    try:
        board, _ = compare.board_of(stage.session, "fake-quick", [1], None, ())
        standing, weights = compare.standing_of(stage.session, board)
        detail = words(compare._detail(stage.session, board, standing, weights, 0))
    finally:
        stage.close()

    assert said in detail
    assert never not in detail


def test_a_test_behind_a_paused_prediction_says_so():
    names = {"game": "Jeu fictif", "model": "Modèle"}
    common = {"names": names, "cause": None, "note": None, "can_resume": False, "results": 1}
    common |= {"computed": 0, "settled": 0, "failed": 0, "lost": False, "id": uuid4()}
    waiting = SimpleNamespace(**common, number=4, kind="test", state="waiting")
    ahead = SimpleNamespace(**common, number=-3, kind="chance", state="paused")

    text = words(tester._job(SimpleNamespace(supervisor=None), waiting, ahead))

    assert "Attend que la chance d'une prédiction, en pause, soit reprise ou arrêtée." in text


# Predictions


def row_of(**changes):
    play = {"setting": {"bonus": "no", "tickets": 2}, "parameters": {"numbers": "all"}}
    prediction = SimpleNamespace(id=uuid4(), result=b"", play=play, day=date(2026, 12, 30))
    values = {"replaced": False, "corrected_from": None} | changes
    checked = Checked(prediction, None, np.array([0, 2000]), 600, **values)
    session = SimpleNamespace(
        database=SimpleNamespace(one=lambda *_: {"test": uuid4().bytes}),
        tests=SimpleNamespace(get=lambda _: SimpleNamespace(names=NAMES)),
    )
    return words(predict._check_row(session, Loto(), checked, opened=False, page=0))


def test_a_checked_prediction_tells_what_it_cost_and_won():
    text = row_of()

    assert "30 décembre 2026" in text
    assert "1 grille gagnante sur 2 6 € misés 20 € gagnés" in text
    assert "Remplacée" not in text
    assert "Corrigée" not in text


def test_a_replaced_or_corrected_prediction_says_so():
    assert "Remplacée : une prédiction plus récente compte" in row_of(replaced=True)
    assert "Corrigée : ce tirage, ou son calcul, donnait 50 € auparavant" in row_of(
        corrected_from=5000
    )


@pytest.mark.parametrize(
    ("test", "expected"),
    [
        ({"state": "stopped", "cause": "Fermée trop tôt."}, "Fermée trop tôt. Reprendre le calcul"),
        ({"state": "stopped", "cause": None}, "Ce calcul est arrêté. Reprendre le calcul"),
        ({"state": "waiting", "kind": "chance"}, "attend son tour dans la liste des calculs"),
        ({"state": "running"}, "Calcul de la chance de finir gagnant : 40 %"),
    ],
)
def test_an_unfinished_chance_tells_where_it_is(test, expected):
    test = SimpleNamespace(**({"cause": None, "kind": "brief"} | test))
    session = SimpleNamespace(supervisor=SimpleNamespace(progress=lambda _: 0.4))

    assert expected in words(predict._unfinished(session, test, "de finir gagnant", None))


def test_a_chance_whose_margin_failed_gives_the_cause():
    row = {"v2": 0.05, "m2": None, "state": "margin_failed", "cause": "Le modèle fictif bloque."}

    text = words(predict._chance_line(row, "de finir gagnant"))

    assert text == (
        "5,0 % de chances de finir gagnant, marge impossible à calculer. Le modèle fictif bloque."
    )
