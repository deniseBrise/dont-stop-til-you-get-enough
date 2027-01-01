"""The help, and the definitions shown where a word is used."""

import re

import pytest

from tests.history.files import fake_file, loto_rows

pytestmark = pytest.mark.e2e


def words(locator):
    return " ".join(locator.inner_text().split())


def test_the_help_has_every_word_and_where_to_get_help(stage, visit):
    app = stage(games=("loto",))
    app.add_loto()
    page = visit(app, "/aide")
    search = page.get_by_role("searchbox", name="Chercher un mot")
    for asked in ("battu", "BATTU", "bâttu"):
        search.fill(asked)
        found = page.locator("#help-words dt")
        found.first.wait_for()
        assert "Battu" in words(found.first)
    search.fill("un mot fictif")
    page.get_by_text("Aucun mot ne correspond à cette recherche.").wait_for()
    shown = words(page.locator("main"))
    assert "joueurs-info-service.fr" in shown
    assert "09 74 75 13 13" in shown
    assert str(app.session.folder.path) in shown
    # Ways to play that are left out, and why.
    assert "Jeu en groupe" in shown
    assert "Packs MultiChances" in shown


def test_a_word_is_defined_without_leaving_the_screen(stage, visit):
    app = stage()
    app.add_history(draws=150)
    page = visit(app)
    page.locator("#summary h2").wait_for()

    page.locator("summary", has_text="réglage").first.click()

    page.get_by_role("link", name=re.compile("aide")).first.click()
    page.get_by_role("heading", name="Aide et vocabulaire").wait_for()
    page.locator("dt", has_text="Réglage").first.wait_for()


def test_the_official_logo_is_only_a_picture(stage, visit):
    app = stage(games=("loto",))
    app.add_loto()
    picture = b"<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'><script/></svg>"
    (app.session.folder.logos / "loto.svg").write_bytes(picture)

    page = visit(app)

    page.get_by_role("button", name="Loto 12 tirages").get_by_role("img", name="Loto").wait_for()


def test_a_file_that_changes_a_known_draw_asks_a_question(stage, visit):
    app = stage(games=("loto",))
    app.add_loto()
    page = visit(app)
    page.get_by_role("button", name="Loto 12 tirages").wait_for()
    rows = loto_rows(12)
    rows[3]["boule_1"] = "49"
    file = {"name": "fake.csv", "mimeType": "text/csv", "buffer": fake_file(rows).content}
    page.get_by_text("Historique").first.click()

    page.locator("#import input[type=file]").set_input_files(file)

    question = page.get_by_role("heading", name="Une question sur l'historique")
    question.wait_for()
    before = app.session.history("loto").draws["numbers"][3].tolist()
    assert 49 not in before
    page.get_by_role("button", name="Prendre celles du fichier").click()
    question.wait_for(state="detached")
    assert 49 in app.session.history("loto").draws["numbers"][3].tolist()
