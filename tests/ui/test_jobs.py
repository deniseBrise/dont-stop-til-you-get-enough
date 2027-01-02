"""The list of tests in a real browser: progress, pause, resuming, replay."""

import re
import time

import pytest

from dontstop.evaluation import version as engine
from tests.ranking.results import add_test
from tests.ui.stage import Stage
from tests.ui.test_tester import count, press

pytestmark = pytest.mark.e2e


def job(page, number):
    """The block of a test in the list."""
    return page.locator(".job").filter(has_text=f"Test n° {number} ")


def act(page, number, label):
    page.get_by_role("button", name=f"{label} : test n° {number}", exact=True).click()


def launch(page):
    page.get_by_role("button", name="Lancer le test").click()


def launch_long(page):
    """Launch a test that lasts long enough to be paused."""
    press(page, "Nombre de passages", "End")
    page.get_by_text("1\N{NARROW NO-BREAK SPACE}000 passages").wait_for()
    launch(page)


def test_a_test_from_its_launch_to_its_results_and_its_replay(stage, visit, monkeypatch):
    app = stage()
    version = app.add_history(draws=150)
    page = visit(app)
    count(page, "1 réglage")
    press(page, "Nombre de passages", "ArrowLeft")
    page.get_by_text("10 passages, soit").wait_for()

    launch(page)
    job(page, 1).filter(has_text="Terminé").wait_for(timeout=40_000)

    assert "3 résultats" in job(page, 1).inner_text()
    app.add_history(draws=151)  # the replay keeps the history of the first test
    monkeypatch.setattr("dontstop.ui.tester.ENGINE_VERSION", engine.ENGINE_VERSION + 1)
    act(page, 1, "Rejouer")
    panel = page.locator("#replay")
    panel.get_by_role("heading", name="Rejouer le test n° 1").wait_for()
    shown = " ".join(panel.inner_text().split())
    for expected in (
        "1 réglage, 3 résultats.",
        "3 mises : 110, 220 et 330 €.",
        "10 passages",
        "150 tirages",
        "Durée estimée",
        "les résultats peuvent différer",
    ):
        assert expected in shown
    assert len(app.session.tests.all()) == 1  # nothing starts before the user agrees
    panel.get_by_role("button", name="Lancer le calcul").click()
    job(page, 2).filter(has_text="Terminé").wait_for(timeout=40_000)
    again, first = app.session.tests.all()
    assert (again.passes, again.history, again.replay_of) == (10, version.id, first.id)

    act(page, 1, "Voir les résultats")
    page.get_by_role("heading", name="Comparer les réglages : Rapide fictif").wait_for()
    page.locator(".ag-center-cols-container .ag-row").first.wait_for()


def test_a_test_is_paused_resumed_and_stopped(stage, visit):
    app = stage(games=("loto",))
    app.add_loto(160)
    page = visit(app)
    count(page, "8 réglages")
    launch_long(page)
    job(page, 1).filter(has_text="En cours").wait_for(timeout=20_000)
    launch(page)
    job(page, 2).filter(has_text="En attente").wait_for(timeout=20_000)

    # The other screens answer at once, and show the progress.
    status = page.locator("#status")
    status.filter(has_text=re.compile(r"Test n° 1\s: \d+")).wait_for()
    spent = []
    for name, title in (("Aide", "Aide et vocabulaire"), ("Tester", "Tester des réglages : Loto")):
        for _ in range(4):  # the computer is busy, and may freeze for a while
            page.get_by_role("link", name="Prédire", exact=True).click()
            page.locator("#menu [aria-current=page]", has_text="Prédire").wait_for(timeout=20_000)
            began = time.perf_counter()
            page.get_by_role("link", name=name, exact=True).click()
            page.get_by_role("heading", name=title).wait_for()
            spent.append(time.perf_counter() - began)
    assert min(spent[:4]) < 1
    assert min(spent[4:]) < 1
    assert status.inner_text().startswith("Test n° 1")

    page.get_by_role("link", name="Aide", exact=True).click()
    status.get_by_role("link").click()
    page.locator("#jobs-list").filter(has=job(page, 1)).wait_for()
    assert page.url.endswith("/tester#jobs-list")
    act(page, 1, "Mettre en pause")
    job(page, 1).filter(has_text="En pause").wait_for(timeout=20_000)
    job(page, 2).filter(
        has_text="Attend que le test n° 1, en pause, soit repris ou arrêté."
    ).wait_for()
    done = app.session.tests.all()[1].computed
    act(page, 1, "Reprendre")
    job(page, 1).filter(has_text="En cours").wait_for(timeout=20_000)
    act(page, 1, "Arrêter")
    job(page, 1).filter(has_text="Arrêté").wait_for(timeout=20_000)
    job(page, 2).filter(has_text="En cours").wait_for(timeout=20_000)
    assert app.session.tests.all()[1].computed >= done
    act(page, 2, "Arrêter")
    job(page, 2).filter(has_text="Arrêté").wait_for(timeout=20_000)


def test_nothing_resumes_by_itself_after_a_restart(stage, visit, tmp_path):
    first = Stage(tmp_path / "same", games=("loto",))
    first.add_loto(160)
    page = visit(first)
    count(page, "8 réglages")
    launch_long(page)
    job(page, 1).filter(has_text="En cours").wait_for()
    page.goto("about:blank")
    first.close()

    second = Stage(tmp_path / "same", games=("loto",))
    try:
        page = visit(second)
        page.get_by_text("Rien ne reprend seul.").wait_for()
        assert "En pause" in job(page, 1).inner_text()
        page.get_by_role("link", name="Des tests attendent votre accord pour reprendre").wait_for()

        page.get_by_role("button", name="Reprendre les tests").click()

        job(page, 1).filter(has_text="En cours").wait_for()
        page.goto("about:blank")
    finally:
        second.close()


def test_older_tests_are_shown_when_asked_for(stage, visit):
    app = stage()
    version = app.add_history()
    with app.session.database.write() as connection:
        for number in range(1, 31):
            add_test(connection, number, version.id, game="fake-quick", computed=1)
    page = visit(app)
    job(page, 30).wait_for()
    assert page.locator(".job").count() == 25

    page.get_by_role("button", name="Afficher les calculs plus anciens (5)").click()

    page.get_by_role("button", name="Rejouer : test n° 1", exact=True).wait_for()
    assert page.locator(".job").count() == 30
    act(page, 1, "Rejouer")
    page.get_by_role("heading", name="Rejouer le test n° 1").wait_for()
    assert page.locator(".job").count() == 30
