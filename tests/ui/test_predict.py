"""The screen « Prédire » in a real browser."""

import re
from datetime import UTC, datetime

import pytest

from dontstop.jobs.definition import Definition
from dontstop.predictions.store import PredictionStore
from tests.history.files import fake_file, loto_rows

pytestmark = pytest.mark.e2e

ONE = {"second_draw": ["no"], "numero7": ["none"], "multiple": ["no"], "tickets": [1]}


def words(locator):
    return " ".join(locator.inner_text().split())


@pytest.fixture
def loto(stage, visit):
    """Run a small real test of the Loto, and open the screen on its only result."""

    def create(stake=330, model="random", typed=None, **choices):
        app = stage(games=("loto",))
        app.add_loto(160)
        session = app.session
        definition = Definition(
            (stake * 100,),
            ONE | choices,
            {"numbers": ["all"]} if model == "random" else {},
            typed=typed or {},
        )
        game = session.catalog.game("loto")
        found = session.catalog.model(model)
        test = session.supervisor.launch(game, found, definition, 2, session.history("loto"))
        page = visit(app, "/predire")
        page.wait_for_function("() => true")
        for _ in range(600):
            if session.tests.get(test).state == "finished":
                break
            page.wait_for_timeout(100)
        row = session.database.one("SELECT id FROM results WHERE test = ?", (test.bytes,))
        page.goto(f"{app.url}/predire?resultat={row['id'].hex()}")
        page.locator("#wish-about").filter(has_text="Rang").wait_for()
        return app, page

    return create


def more(page, times):
    for _ in range(times):
        page.get_by_role("button", name="Un tirage de plus").click()


def predict(page, text):
    page.get_by_role("button", name=text, exact=True).click()


def test_many_simple_tickets_for_several_draws(loto):
    app, page = loto(tickets=[100])
    page.get_by_text("Prochain tirage : 30 décembre 2026.").wait_for()
    assert PredictionStore(app.session.database).all("loto") == []  # nothing before the button
    more(page, 2)

    predict(page, "Prédire 3 tirages")

    panel = page.locator("#predicted")
    panel.get_by_role("heading", name="30 décembre 2026").wait_for()
    assert "150 grilles simples, pour 330 €, sur au moins 25 bulletins." in words(panel)
    assert "À jouer avant 20 h 15, heure de Paris." in words(panel)
    days = panel.get_by_role("group", name="Tirage affiché").get_by_role("button")
    days.nth(2).wait_for()
    assert [words(day) for day in days.all()] == [
        "30 décembre 2026",
        "2 janvier 2027",
        "4 janvier 2027",
    ]
    assert panel.get_by_role("listitem").count() == 100
    assert "Grilles 1 à 100 sur 150" in words(panel)
    first = words(panel.get_by_role("listitem").first)
    panel.get_by_role("button", name="Page suivante").click()
    panel.get_by_text("Grilles 101 à 150 sur 150").wait_for()
    assert panel.get_by_role("listitem").count() == 50
    days.nth(1).click()
    panel.get_by_role("heading", name="2 janvier 2027").wait_for()
    assert words(panel.get_by_role("listitem").first) != first
    # The chance of winning is worked out by itself, as it is short.
    panel.get_by_text("de chances de finir gagnant sur ces 3 tirages").wait_for(timeout=40_000)
    text = words(panel)
    assert "990 € à miser pour ces 3 tirages" in text
    assert "reviennent en moyenne, soit" in text
    assert "estimation" not in text
    saved = PredictionStore(app.session.database).all("loto")
    assert [len(each.tickets) for each in saved] == [150, 150, 150]
    assert "3 prédictions attendent leur tirage" in words(page.locator("#checked"))

    # A draw is published: the prediction is checked, with its winning tickets first.
    game = app.session.catalog.game("loto")
    app.now = datetime(2026, 12, 31, 12, tzinfo=UTC)
    rows = loto_rows(160)
    from tests.history.files import fake_row

    numbers = saved[0].tickets[6].tolist()
    drawn = {f"boule_{n + 1}": str(number) for n, number in enumerate(numbers[:5])}
    day = saved[0].day
    rows.append(fake_row(day, 3, **drawn, numero_chance=str(numbers[5])))
    app.session.updater.import_file(game, fake_file(rows), app.now)
    checked = page.locator("#checked")
    checked.get_by_text("330 € misés").first.wait_for(timeout=20_000)
    shown = words(checked)
    assert "1 prédiction comptée, pertes comprises." in shown
    assert "Codes Loto" in shown  # left out, and said
    assert "Bon numéro : il était dans la grille prédite" in shown
    checked.get_by_role("button", name=re.compile("Grilles du 30 décembre 2026")).click()
    best = checked.get_by_role("listitem").first
    best.wait_for()
    assert words(best).split()[0] == "7"  # the seventh ticket holds every number
    assert best.locator(".hit").count() == 6
    assert "3 000 000 €" in words(best)
    assert "2 prédictions attendent leur tirage" in words(checked)


def test_a_multiple_ticket_with_the_second_draw_and_numero7(loto):
    _, page = loto(
        1000, second_draw=["yes"], numero7=["2"], multiple=["yes"], numbers=[9], chances=[1]
    )

    predict(page, "Prédire 1 tirage")

    panel = page.locator("#predicted")
    panel.get_by_role("heading", name="30 décembre 2026").wait_for()
    text = words(panel)
    assert "1 grille multiple de 9 numéros et 1 numéro Chance, qui vaut 126 grilles simples" in text
    assert "pour 380 €" in text  # 277,20 € and 100,80 € for the second draw, and 2 €
    assert "attribué par la FDJ au moment de jouer" in text
    slip = panel.get_by_role("img", name=re.compile("^Numéros : "))
    assert slip.locator(".on").count() == 9


def test_a_price_of_a_multiple_ticket(loto):
    _, page = loto(330, multiple=["yes"], numbers=[9], chances=[1])

    predict(page, "Prédire 1 tirage")

    panel = page.locator("#predicted")
    panel.get_by_text("pour 277,20 €").wait_for()


def test_fewer_draws_at_the_end_of_the_known_rules(loto):
    app, page = loto()
    app.now = datetime(2027, 10, 1, 12, tzinfo=UTC)
    page.get_by_text("Un tirage a eu lieu le").first.wait_for(timeout=20_000)
    more(page, 2)

    predict(page, "Prédire 3 tirages")

    panel = page.locator("#predicted")
    panel.get_by_role("heading", name="2 octobre 2027").wait_for()
    assert "Un seul tirage peut être prédit" in words(panel)
    assert "après le 3 octobre 2027" in words(panel)
    assert "pour ces" not in words(panel)


def test_a_setting_that_cannot_be_predicted_any_more_is_explained(loto):
    app, page = loto()
    app.session.catalog.found.models = [
        model for model in app.session.catalog.found.models if model.key != "random"
    ]

    page.reload()

    alert = page.locator("#wish-about").get_by_role("alert")
    alert.filter(has_text="Le modèle Aléatoire n'est plus proposé.").wait_for()
    assert page.get_by_role("button", name="Prédire 1 tirage").is_disabled()


def test_a_long_chance_is_only_worked_out_if_the_user_agrees(loto, monkeypatch):
    monkeypatch.setattr("dontstop.ui.predict.BRIEF", 0)
    app, page = loto()

    predict(page, "Prédire 1 tirage")

    panel = page.locator("#predicted")
    button = panel.get_by_role("button", name=re.compile("Calculer la chance de finir gagnant"))
    button.wait_for()
    assert "environ" in words(button)
    assert "reviennent en moyenne" in words(panel)  # exact: the law of the tickets is known
    assert "estimation" not in words(panel)
    assert app.session.tests.all()[0].kind == "test"
    button.click()
    panel.get_by_text("de chances de finir gagnant").wait_for(timeout=40_000)
    page.get_by_role("link", name="Tester", exact=True).click()
    job = page.locator(".job", has_text="Chance d'une prédiction : Loto, aléatoire")
    job.filter(has_text="Terminé").wait_for()
    job.get_by_role("button", name=re.compile("Voir la prédiction")).click()
    page.get_by_role("heading", name="Prédire les prochains tirages : Loto").wait_for()
