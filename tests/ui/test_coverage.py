"""The view « Réglages à compléter » in a real browser, up to the prepared test."""

import re

import pytest

from dontstop.jobs.definition import Definition
from tests.ui.test_jobs import job
from tests.ui.test_tester import count, line, only, tick

pytestmark = pytest.mark.e2e


def words(locator):
    return " ".join(locator.inner_text().split())


def row(page, parameter, value):
    return (
        page.locator("#cover-rows .count")
        .filter(has=page.get_by_text(value, exact=True))
        .filter(has=page.get_by_text(parameter, exact=True))
    )


@pytest.fixture
def partly(stage, visit):
    """Two settings out of eight were tested, for 10 passes at 330 €."""
    app = stage()
    app.add_history(draws=150)
    game, model = app.session.games()[0], app.session.catalog.model("random")
    definition = Definition(
        (33_000,), {"bonus": ["no"], "level": [1], "tickets": [1, 2]}, {"numbers": ["all"]}
    )
    history = app.session.history(game.key)
    app.session.supervisor.launch(game, model, definition, 10, history)
    page = visit(app)
    job(page, 1).filter(has_text="Terminé").wait_for(timeout=40_000)
    page.get_by_role("link", name="Comparer", exact=True).click()
    page.get_by_role("link", name="Réglages à compléter").click()
    page.get_by_text("8 réglages jouables").wait_for()
    return app, page


def test_the_missing_settings_of_a_value_are_computed(partly):
    app, page = partly
    assert "2 testés, 6 manquants" in words(page.locator("#cover-summary"))
    first = words(page.locator("#cover-rows .count").first)
    assert first.startswith("avec Bonus 0 sur 6")  # the least tested value
    assert "2 sur 2" in words(row(page, "Bonus", "sans"))
    assert row(page, "Bonus", "sans").get_by_role("button").count() == 0

    page.get_by_role("button", name="Calculer les manquants : Niveau, 3").click()

    ask = page.locator("#cover-ask")
    ask.get_by_role("heading", name="2 réglages à calculer").wait_for()
    assert "Environ" in words(ask)
    assert "10 passages" in words(ask)
    assert len(app.session.tests.all()) == 1
    ask.get_by_role("button", name="Préparer ce test").click()
    page.get_by_role("heading", name="2 réglages choisis").wait_for()
    assert "Mise : 330 €. 10 passages." in words(page.locator("#page"))
    page.get_by_text("Consulter la liste").click()
    assert page.get_by_text("Niveau : 3").count() == 2
    count(page, "2 réglages")
    assert "Environ" in words(page.locator("#summary"))
    assert len(app.session.tests.all()) == 1  # still nothing before the user agrees
    page.get_by_role("button", name="Lancer le test").click()
    job(page, 2).filter(has_text="Terminé").wait_for(timeout=40_000)

    page.get_by_role("link", name="Comparer", exact=True).click()
    page.get_by_role("link", name="Réglages à compléter").click()
    page.get_by_text("4 testés, 4 manquants").wait_for()
    assert "2 sur 2" in words(row(page, "Niveau", "3"))


def test_a_prepared_list_can_be_given_up(partly):
    _, page = partly
    page.get_by_role("button", name="Calculer tous les manquants (6)").click()
    page.get_by_role("button", name="Préparer ce test").click()
    page.get_by_role("heading", name="6 réglages choisis").wait_for()
    assert page.get_by_role("group", name="Bonus", exact=True).count() == 0

    page.get_by_role("button", name="Renoncer à cette liste").click()

    line(page, "Bonus").wait_for()
    only(page, "Bonus", "sans")
    tick(page, "Grilles", "2")
    count(page, "2 réglages")


def test_results_of_an_old_history_and_failures_are_told_apart(partly):
    app, page = partly
    app.add_history(draws=151)
    page.get_by_text(re.compile("2 à actualiser")).wait_for(timeout=20_000)

    page.get_by_role("button", name="Calculer tous les manquants (8)").click()

    page.get_by_role("heading", name="8 réglages à calculer").wait_for()
    assert "Dont 2 à actualiser" in words(page.locator("#cover-ask"))
    page.get_by_role("button", name="Annuler").click()
    page.get_by_role("heading", name="8 réglages à calculer").wait_for(state="detached")
    with app.session.database.write() as connection:
        connection.execute("UPDATE results SET state = 'margin_failed'")
        latest = app.session.history("fake-quick").id.bytes
        connection.execute("UPDATE tests SET history = ?, failed = 2", (latest,))
    page.get_by_role("button", name="Réessayer 2 réglages en échec").click(timeout=20_000)
    page.get_by_role("heading", name="2 réglages à calculer").wait_for()


def test_nothing_to_compute_and_a_test_to_resume(partly):
    app, page = partly
    with app.session.database.write() as connection:
        connection.execute("UPDATE results SET state = 'computed' WHERE rowid = 1")
        connection.execute("UPDATE tests SET state = 'stopped', settled = 1")
    page.get_by_text("Le test n° 1 a été arrêté avant la fin de ses marges.").wait_for(
        timeout=20_000
    )

    page.get_by_role("button", name="Reprendre le test n° 1").click()

    job(page, 1).filter(has_text="Terminé").wait_for(timeout=40_000)
    page.get_by_role("button", name="Tout cocher").first.click()
    line(page, "Niveau").get_by_role("button").click()
    tick(page, "Grilles", "1", "2")
    count(page, "8 réglages")
