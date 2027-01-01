"""The frame around every screen, in a real browser."""

from datetime import UTC, datetime, timedelta

import pytest

from dontstop.storage.database import Database
from dontstop.ui.app import disk_text
from tests.ranking.results import add_results, add_test

GB = 1000**3


def text(value):
    """Read a text without its special spaces."""
    return " ".join(value.split())


@pytest.mark.parametrize(
    ("used", "free", "shown", "style"),
    [
        (1.2 * GB, 35 * GB, "Données : 1,2 Go sur 35 Go libres", ""),
        (35 * GB, 35 * GB, "Données : 35 Go sur 35 Go libres, disque bientôt plein", "full"),
        (3.4e6, 2 * GB, "Données : 3,4 Mo sur 2 Go libres", ""),
    ],
)
def test_the_footer_tells_the_room_on_the_disk(used, free, shown, style):
    found, kind = disk_text(round(used), round(free))

    assert (text(found), kind) == (shown, style)


@pytest.mark.e2e
def test_every_screen_opens_from_every_other(stage, visit):
    app = stage()
    app.add_history()
    page = visit(app)

    for start in ("Tester", "Comparer", "Prédire", "Aide"):
        for name in ("Tester", "Comparer", "Prédire", "Aide"):
            page.get_by_role("navigation", name="Navigation principale").get_by_role(
                "link", name=start
            ).click()
            page.get_by_role("link", name=name, exact=True).click()
            current = page.locator("#menu [aria-current=page]")
            current.filter(has_text=name).wait_for()
            page.locator("h1").first.wait_for()
    assert "Données :" in text(page.locator("#footer").inner_text())


@pytest.mark.e2e
def test_the_chosen_game_holds_for_every_screen_and_the_next_time(stage, visit, tmp_path):
    app = stage(games=("quick", "wide"))
    app.add_history()
    page = visit(app, "/comparer")
    games = page.get_by_role("navigation", name="Jeu affiché")
    games.get_by_role("button", name="Rapide fictif 12 tirages").wait_for()

    games.get_by_role("button", name="Large fictif pas encore d'historique").click()
    page.get_by_role("link", name="Tester", exact=True).click()

    page.get_by_role("heading", name="Tester des réglages : Large fictif").wait_for()
    page.get_by_role(
        "heading", name="Il faut d'abord l'historique du jeu : Large fictif"
    ).wait_for()
    assert app.session.errand is None  # nothing was downloaded
    assert app.session.tests.all() == []
    later = visit(app)
    later.get_by_role("heading", name="Tester des réglages : Large fictif").wait_for()


@pytest.mark.e2e
def test_an_empty_comparison_leads_to_the_tests(stage, visit):
    app = stage()
    app.add_history()
    page = visit(app, "/comparer")

    page.get_by_role("heading", name="Aucun résultat pour l'instant").wait_for()
    page.get_by_role("link", name="Tester des réglages").click()

    page.get_by_role("heading", name="Tester des réglages : Rapide fictif").wait_for()


@pytest.mark.e2e
def test_a_game_that_is_gone_keeps_its_results(stage, visit):
    app = stage()
    version = app.add_history()
    with app.session.database.write() as connection:
        test = add_test(connection, 1, version.id, game="gone")
        add_results(connection, test, 3, game="gone")
    page = visit(app)

    page.get_by_role("button", name="Jeu fictif fichier retiré ou illisible").click()
    page.get_by_role("heading", name="Ce jeu ne peut plus être testé").wait_for()
    page.get_by_role("link", name="Voir ses résultats").click()

    page.get_by_role("heading", name="Comparer les réglages : Jeu fictif").wait_for()
    page.locator(".ag-center-cols-container .ag-row").first.wait_for()


@pytest.mark.e2e
def test_the_opening_shows_how_the_conversion_goes(stage, visit):
    app = stage(opened=False)
    page = visit(app)
    page.get_by_text("Ouverture de vos données…").wait_for()

    app.session.conversion = 1, 3
    page.get_by_text("Conversion de vos données à la nouvelle version : 1 sur 3.").wait_for()
    app.open()

    page.get_by_role("heading", name="Tester des réglages", exact=False).wait_for()


@pytest.mark.e2e
def test_data_that_cannot_be_opened_are_explained(stage, visit):
    app = stage(opened=False)
    Database(app.session.folder.database, migrations=[lambda connection: None] * 9).close()
    app.open()

    page = visit(app)

    page.get_by_text("Vos données viennent d'une version plus récente de l'appli.").wait_for()


@pytest.mark.e2e
def test_an_unexpected_error_is_a_plain_sentence(stage, visit, monkeypatch):
    app = stage()
    app.add_history()
    page = visit(app)
    page.get_by_role("heading", name="Tester des réglages : Rapide fictif").wait_for()

    def fail(*_, **__):
        raise RuntimeError("a fake technical detail")

    monkeypatch.setattr("dontstop.ui.tester.prepare", fail)
    page.get_by_role("checkbox", name="avec").check()

    shown = page.get_by_role("alert").filter(has_text="Cette action a rencontré une erreur")
    shown.wait_for()
    assert str(app.session.folder.log) in shown.inner_text()
    assert "technical" not in page.locator("body").inner_text()
    page.get_by_role("link", name="Aide", exact=True).click()
    page.get_by_role("heading", name="Aide et vocabulaire").wait_for()


@pytest.mark.e2e
def test_a_game_that_fails_is_named_and_the_others_still_work(stage, visit):
    app = stage(games=("quick", "wide"))
    for key in ("fake-quick", "fake-wide"):
        app.add_history(key, draws=150)
    wide = app.session.catalog.game("fake-wide")
    wide.cost = lambda *_: 1 / 0
    page = visit(app)
    page.get_by_text("1 réglage", exact=True).wait_for()

    page.get_by_role("button", name="Large fictif").click()

    alert = page.locator("#unexpected")
    alert.filter(has_text="Le jeu « Large fictif » a provoqué une erreur").wait_for()
    page.get_by_role("button", name="Rapide fictif").click()
    page.get_by_text("1 réglage", exact=True).wait_for()
    assert alert.inner_text() == ""


@pytest.mark.e2e
def test_leaving_pauses_the_app(stage, visit):
    app = stage()
    page = visit(app)

    page.get_by_role("button", name="Quitter").click()

    page.get_by_role("heading", name="L'appli est fermée").wait_for()
    assert app.session.quit_requested.is_set()


@pytest.mark.e2e
@pytest.mark.parametrize("path", ["/tester", "/comparer", "/predire", "/aide"])
def test_a_narrow_page_never_scrolls_sideways(stage, visit, path):
    app = stage(games=("loto", "quick"))
    app.add_loto()
    page = visit(app, path, width=390, height=800)
    page.locator("h1").first.wait_for()

    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    if path != "/aide":
        games = page.locator("#games").bounding_box()
        assert games["y"] + games["height"] <= page.locator("h1").first.bounding_box()["y"]


# History


@pytest.mark.e2e
def test_nothing_is_downloaded_before_the_user_asks(stage, visit, monkeypatch):
    """Every request of the app goes through one client, which is replaced here."""
    asked = []
    monkeypatch.setattr("dontstop.ui.session.Client", lambda hosts: asked.append(hosts) or 1 / 0)
    app = stage(games=("loto", "quick"))
    app.add_history()
    page = visit(app)
    first = page.get_by_role("heading", name="Il faut d'abord l'historique du jeu : Loto")
    first.wait_for()
    assert "fdj.fr" in page.locator("#banner").inner_text()
    page.get_by_role("button", name="Rapide fictif").click()
    page.get_by_role("heading", name="Tester des réglages : Rapide fictif").wait_for()
    page.get_by_role("button", name="Loto").click()
    first.wait_for()
    assert asked == []

    page.get_by_role("button", name="Télécharger l'historique").click()

    page.get_by_text("Le jeu Loto a provoqué une erreur.").wait_for()
    assert len(asked) == 1


@pytest.mark.e2e
def test_an_official_file_can_be_imported(stage, visit):
    from tests.history.files import fake_file, fake_rows

    app = stage(games=("loto",))
    page = visit(app)
    page.get_by_role("button", name="Importer un fichier").wait_for()

    def give(name, content):
        file = {"name": name, "mimeType": "text/csv", "buffer": content}
        page.locator("#import input[type=file]").set_input_files(file)

    give("fake.csv", b"not;a;history")
    page.get_by_text("Ce fichier ne contient aucun tirage.").wait_for()
    give("fake_loto.csv", fake_file(fake_rows()).content)

    page.get_by_text("12 tirages ajoutés.").wait_for()
    page.get_by_role("button", name="Loto 12 tirages").wait_for()
    assert app.session.history("loto").count == 12


@pytest.mark.e2e
def test_an_update_is_offered_after_a_new_draw(stage, visit):
    app = stage(games=("loto",))
    app.add_loto()
    page = visit(app)
    page.get_by_role("heading", name="Tester des réglages : Loto").wait_for()
    assert "Un tirage a eu lieu" not in page.locator("#banner").inner_text()

    app.now = datetime(2026, 12, 30, 23, tzinfo=UTC) + timedelta(hours=1)

    page.get_by_text("Un tirage a eu lieu le 30 décembre 2026").wait_for()
    page.get_by_role("button", name="Mettre à jour : Loto").first.wait_for()
