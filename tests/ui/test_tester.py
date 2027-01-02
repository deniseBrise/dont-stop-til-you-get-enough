"""The screen « Tester » in a real browser: what is ticked, typed and launched."""

import re
import time

import pytest

pytestmark = pytest.mark.e2e


def line(page, name):
    """One option or parameter, with its boxes."""
    return page.get_by_role("group", name=name, exact=True)


def tick(page, name, *labels, state=True):
    for label in labels:
        line(page, name).get_by_role("checkbox", name=label, exact=True).set_checked(state)


def only(page, name, *labels):
    """Tick these values of a line, and no other."""
    tick(page, name, *labels)
    for box in line(page, name).get_by_role("checkbox").all():
        label = box.locator("xpath=ancestor::label").inner_text().strip()
        if label not in labels:
            box.uncheck()


def count(page, text):
    """Wait for the summary to announce this many settings."""
    page.locator("#summary h2", has_text=re.compile(f"^{text}$")).wait_for()


def checked(page, name):
    boxes = line(page, name).get_by_role("checkbox", checked=True).all()
    return [box.locator("xpath=ancestor::label").inner_text().strip() for box in boxes]


def press(page, name, key, times=1):
    slider = page.get_by_role("slider", name=name, exact=True)
    slider.focus()
    for _ in range(times):
        page.keyboard.press(key)


@pytest.fixture
def loto(stage, visit):
    app = stage(games=("loto",))
    app.add_loto(160)
    page = visit(app)
    count(page, "8 réglages")
    return app, page


def test_the_options_of_the_loto(loto):
    _, page = loto

    assert checked(page, "2nd tirage") == ["sans", "avec"]
    assert checked(page, "Numéro7") == ["aucun jeu", "1\N{NO-BREAK SPACE}€ avec +ou–1"]
    assert checked(page, "Grilles multiples") == ["non"]
    assert checked(page, "Grilles par tirage") == ["1 grille", "10 grilles"]
    assert line(page, "Numéro7").get_by_role("checkbox").count() == 15
    assert line(page, "Grilles par tirage").get_by_role("checkbox").count() == 6
    assert "24 résultats" in page.locator("#summary").inner_text()
    stakes = " ".join(page.locator("#stake-list").inner_text().split())
    assert "3 mises : 110, 220 et 330 €." in stakes
    assert "16 000 essais par réglage : une précision adaptée" in " ".join(
        page.locator("#passes-text").inner_text().split()
    )
    # These lines only appear with multiple tickets, already ticked.
    assert not line(page, "Numéros cochés").is_visible()
    tick(page, "Grilles multiples", "oui")
    line(page, "Numéros cochés").wait_for()
    assert checked(page, "Numéros cochés") == ["7 numéros"]
    assert line(page, "Numéros cochés").get_by_role("checkbox").count() == 5
    assert checked(page, "Numéros Chance") == ["1 numéro Chance"]
    assert line(page, "Numéros Chance").get_by_role("checkbox").count() == 10
    # The parameters of the model are apart from the options of the game.
    parameter = line(page, "Numéros tirés par le modèle")
    assert "Ce n'est pas une option de la FDJ" in parameter.inner_text()
    above = page.get_by_role("heading", name="Le modèle de prédiction").bounding_box()["y"]
    assert line(page, "Grilles par tirage").bounding_box()["y"] < above
    assert parameter.bounding_box()["y"] > above


def test_lines_are_crossed_emptied_and_filled(loto):
    _, page = loto
    only(page, "Numéro7", "aucun jeu")
    tick(page, "Grilles par tirage", "2 grilles")
    count(page, "6 réglages")

    line(page, "2nd tirage").get_by_role("button", name="Tout décocher").click()
    page.get_by_text("Cochez au moins une valeur sur la ligne « 2nd tirage ».").wait_for()
    assert page.get_by_role("button", name="Lancer le test").is_disabled()
    line(page, "2nd tirage").get_by_role("button", name="Tout cocher").click()
    count(page, "6 réglages")

    only(page, "2nd tirage", "sans")
    only(page, "Grilles par tirage", "1 grille")
    tick(page, "Grilles multiples", "oui")
    tick(page, "Numéros Chance", "2 numéros Chance")
    count(page, "3 réglages")
    only(page, "Grilles multiples", "oui")
    only(page, "Numéros cochés", "5 numéros")
    only(page, "Numéros Chance", "1 numéro Chance")
    count(page, "0 réglage")
    assert "est une grille simple" in page.locator("#summary").inner_text()
    assert page.get_by_role("button", name="Lancer le test").is_disabled()


def test_the_stakes_are_chosen_with_the_keyboard(loto):
    _, page = loto

    press(page, "Mise la plus haute", "ArrowLeft", 22)  # the highest one joins the lowest
    page.get_by_text("Une seule mise : 110 €.").wait_for()
    page.get_by_text("Une seule mise est testée : le pas ne sert pas.").wait_for()
    press(page, "Mise la plus haute", "End")
    page.get_by_text("Le pas passe à").wait_for()  # the other slider can move again
    press(page, "Pas entre deux mises", "Home")

    page.get_by_text("Le pas passe à 200 €, le plus petit qui donne au plus 50 mises.").wait_for()
    page.get_by_text("50 mises : 110, 310, 510, 710…").wait_for()


def test_everything_ticked_is_counted_quickly(loto):
    _, page = loto
    tick(page, "Grilles multiples", "oui")
    for name in ("Numéro7", "Numéros cochés", "Numéros Chance", "Grilles par tirage"):
        line(page, name).get_by_role("button").click()
    press(page, "Mise la plus haute", "End")
    press(page, "Pas entre deux mises", "Home")
    page.get_by_text("Le pas passe à 200 €").wait_for()
    page.wait_for_timeout(1500)
    title = page.locator("#summary h2").inner_text()
    spent = []
    for state in (False, True, False, True):
        began = time.perf_counter()
        tick(page, "Grilles par tirage", "100 grilles", state=state)
        page.wait_for_function(
            "before => document.querySelector('#summary h2').innerText !== before", arg=title
        )
        spent.append(time.perf_counter() - began)
        title = page.locator("#summary h2").inner_text()

    assert min(spent) < 1


def test_typed_tickets_are_filled_in_like_a_paper_slip(stage, visit):
    app = stage()
    app.add_history(draws=150)
    page = visit(app)
    count(page, "1 réglage")
    tick(page, "Grilles", "2")
    page.get_by_role("radio", name=re.compile("Grille fixe")).check()
    page.get_by_text("Encore 2 grilles à saisir").wait_for()
    assert checked(page, "Grilles") == ["1", "2"]  # only the model has changed
    launch = page.get_by_role("button", name="Lancer le test")
    add = page.get_by_role("button", name="Ajouter cette grille")

    def fill(*numbers):
        for number in numbers:
            page.locator("#draft").get_by_role("checkbox", name=str(number), exact=True).check()

    fill(1)
    page.get_by_text("Il reste à cocher : 1 en boules.").wait_for()
    fill(3, 4)
    page.get_by_text("Trop de cases cochées : 1 en boules.").wait_for()
    assert add.is_disabled()
    page.locator("#draft").get_by_role("checkbox", name="4", exact=True).uncheck()
    add.click()
    page.get_by_text("1. 1 3", exact=True).wait_for()
    fill(3, 1)
    page.get_by_text("Cette grille est déjà dans votre liste.").wait_for()
    assert add.is_disabled()
    assert launch.is_disabled()
    page.locator("#draft").get_by_role("checkbox", name="1", exact=True).uncheck()
    fill(5)
    add.click()
    page.get_by_text("2. 3 5", exact=True).wait_for()

    launch.click()
    page.get_by_text("Le test n° 1 est dans la liste des calculs.").wait_for()

    test = app.session.tests.all()[0]
    assert test.definition.typed == {"2": [[1, 3], [3, 5]]}
    # Fewer are needed: the others stay in the list. The next test starts from them.
    tick(page, "Grilles", "2", state=False)
    page.get_by_role("button", name=re.compile("1 grille, complet")).wait_for()
    assert page.get_by_text("2. 3 5", exact=True).is_visible()
    again = visit(app)
    again.get_by_role("radio", name=re.compile("Grille fixe")).check()
    again.get_by_text("2. 3 5", exact=True).wait_for()
    again.get_by_role("button", name="Retirer la grille 1 3").click()
    again.get_by_text("1. 3 5", exact=True).wait_for()


def test_what_cannot_be_evaluated_and_what_is_made_up_say_so(stage, visit):
    app = stage(games=("modest",))
    page = visit(app)
    page.get_by_role("button", name="Créer les tirages").click()
    count(page, "1 réglage")

    page.get_by_role("button", name="Modeste fictif 50 tirages, données générées").wait_for()
    assert "données générées" in page.locator("#banner summary").inner_text()
    shown = line(page, "Bonus")
    assert shown.get_by_role("checkbox", name=re.compile("en or")).is_disabled()
    assert "non évaluable pour l'instant" in shown.inner_text()
    assert "Ses gains fictifs ne sont pas publiés." in shown.inner_text()
    shown.get_by_role("button", name="Tout décocher").click()
    shown.get_by_role("button", name="Tout cocher").click()
    count(page, "1 réglage")


def test_typed_tickets_stay_when_the_user_reads_the_help(stage, visit):
    app = stage()
    app.add_history(draws=150)
    page = visit(app)
    count(page, "1 réglage")
    page.get_by_role("radio", name=re.compile("Grille fixe")).check()
    for number in (2, 5):
        page.locator("#draft").get_by_role("checkbox", name=str(number), exact=True).check()
    page.get_by_role("button", name="Ajouter cette grille").click()
    page.get_by_text("1. 2 5", exact=True).wait_for()

    page.get_by_role("link", name="Aide", exact=True).click()
    page.get_by_role("heading", name="Aide et vocabulaire").wait_for()
    page.get_by_role("link", name="Tester", exact=True).click()

    page.get_by_text("1. 2 5", exact=True).wait_for()
    page.get_by_role("button", name=re.compile("1 grille, complet")).wait_for()


def test_replaying_an_old_test_keeps_the_tickets_being_typed(stage, visit):
    app = stage()
    app.add_history(draws=150)
    page = visit(app)
    count(page, "1 réglage")
    page.get_by_role("radio", name=re.compile("Grille fixe")).check()

    def add(*numbers):
        for number in numbers:
            page.locator("#draft").get_by_role("checkbox", name=str(number), exact=True).check()
        page.get_by_role("button", name="Ajouter cette grille").click()

    add(1, 3)
    page.get_by_text("1. 1 3", exact=True).wait_for()
    press(page, "Nombre de passages", "Home")
    page.get_by_role("button", name="Lancer le test").click()
    page.locator(".job", has_text="Test n° 1 ").filter(has_text="Terminé").wait_for(timeout=40_000)
    add(2, 5)
    page.get_by_text("2. 2 5", exact=True).wait_for()

    page.get_by_role("button", name="Rejouer : test n° 1").click()
    page.locator("#replay").get_by_role("button", name="Lancer le calcul").click()
    page.locator(".job", has_text="Test n° 2 ").wait_for()
    page.get_by_role("link", name="Aide", exact=True).click()
    page.get_by_role("heading", name="Aide et vocabulaire").wait_for()
    page.get_by_role("link", name="Tester", exact=True).click()

    page.get_by_text("2. 2 5", exact=True).wait_for()
