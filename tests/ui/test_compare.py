"""The screen « Comparer » in a real browser."""

import re
import time

import pytest

from dontstop.catalog.choices import canonical
from dontstop.evaluation.indicators import COMMON
from dontstop.games.loto import Loto
from dontstop.jobs.names import describe_parameter
from dontstop.ui import compare
from tests.ranking.results import NAMES, add_results, add_test

pytestmark = pytest.mark.e2e


def words(locator):
    return " ".join(locator.inner_text().split())


def rows(page):
    """Texts of the first rows, in their order on the screen."""
    first = page.locator(".ag-center-cols-container .ag-row[row-index='0']")
    first.filter(has_text="demandé").wait_for()
    return page.evaluate(
        """() => [...document.querySelectorAll('.ag-center-cols-container .ag-row')]
            .sort((a, b) => a.getAttribute('row-index') - b.getAttribute('row-index'))
            .map(row => row.innerText.split(/\\s+/).join(' '))"""
    )


def settle(page, change, before=None):
    """Do something, and wait for the table to be different. Return the seconds it took."""
    before = before or rows(page)
    began = time.perf_counter()
    change()
    while rows(page) == before:
        assert time.perf_counter() - began < 8, "the table never changed"
        page.wait_for_timeout(20)
    return time.perf_counter() - began


def objective(page, name):
    page.get_by_role("group", name="Objectif").get_by_role("button", name=name).click()


def test_the_ranking_its_objectives_and_its_weights(filled, visit):
    app = filled()
    page = visit(app, "/comparer")

    first = rows(page)
    scores = [float(re.search(r"(\d\d,\d) ±", row).group(1).replace(",", ".")) for row in first]
    assert scores == sorted(scores, reverse=True)
    assert first[0].startswith("1er")
    context = words(page.locator("#context"))
    assert "Mise : 330 €" in context
    assert "15 000 essais par réglage" in context
    assert "Historique du 1er janvier 2020 au 29 mai 2020" in context
    # The bounds of a margin can be read, and not only seen.
    scale = page.get_by_role("img", name=re.compile("entre 0,.* et 0,.* €. Trait pointillé"))
    assert scale.first.is_visible()

    settle(page, lambda: objective(page, "Viser un gros gain"))
    weight = page.get_by_role("slider", name="Poids : Gros gain")
    assert weight.get_attribute("aria-valuenow") == "60"

    def press(times=1):
        weight.focus()
        for _ in range(times):
            page.keyboard.press("ArrowLeft")

    assert min(settle(page, press) for _ in range(4)) < 1
    page.get_by_text("56 %", exact=True).wait_for()
    again = visit(app, "/comparer")  # the weights are kept
    again.get_by_text("56 %", exact=True).wait_for()
    settle(page, page.get_by_role("button", name="Revenir aux poids de l'objectif").click)
    page.get_by_text("60 %", exact=True).wait_for()


def test_the_loss_is_next_to_every_return(filled, visit):
    page = visit(filled(), "/comparer")

    for row in rows(page):
        value = re.search(r"(0,\d+) ± [\d,]+ €", row).group(1)
        lost = re.search(r"(0,\d+) € perdu", row).group(1)
        assert float(lost.replace(",", ".")) == pytest.approx(
            1 - float(value.replace(",", ".")), abs=0.006
        )


def test_an_indicator_of_the_game_has_its_column_and_its_weight(filled, visit):
    own = {"own:fake": ["Compteur fictif", "Ce qu'un jeu fictif compte."]}
    page = visit(
        filled(
            {
                "indicators": canonical([*COMMON, "own:fake"]),
                "names": canonical(NAMES | {"indicators": own}),
                "row": {"v5": 1.5, "m5": 0.1, "p5": 60.0},
            }
        ),
        "/comparer",
    )
    rows(page)

    weight = page.get_by_role("slider", name="Poids : Compteur fictif")
    assert weight.get_attribute("aria-valuenow") == "10"
    headers = "dash_ag_grid.getApi('ranking').getColumnDefs().map(each => each.headerName)"
    assert "Compteur fictif" in page.evaluate(headers)


def test_beaten_settings_are_said_and_can_be_hidden(filled, visit):
    page = visit(filled(), "/comparer")
    count = page.locator("#beaten-count")
    count.filter(has_text="réglages battus").wait_for()
    beaten = int(words(count).split()[0])
    last = page.locator(".ag-center-cols-container .ag-row[row-index='11']")
    last.filter(has_text=", battu").wait_for()  # said in words, without any other action

    page.get_by_role("checkbox", name="Masquer les réglages battus").check()

    count.filter(has_text=f"{beaten} réglages masqués").wait_for()
    page.locator(".ag-row", has_text=", battu").first.wait_for(state="detached")
    page.get_by_role("checkbox", name="Masquer les réglages battus").uncheck()
    page.locator(".ag-row", has_text=", battu").first.wait_for()


def test_a_filter_keeps_the_ranks(filled, visit):
    page = visit(filled(), "/comparer")
    page.locator("#beaten-count", has_text="battu").wait_for()
    page.wait_for_timeout(700)  # the mentions of beaten settings are in place
    ranks = {re.sub(r"^\S+ ", "", row): row.split()[0] for row in rows(page)}
    page.get_by_text("Filtrer par option ou par paramètre").click()

    def choose():
        group = page.get_by_role("group", name="Bonus", exact=True)
        group.get_by_role("checkbox", name="avec").check()

    settle(page, choose)

    kept = rows(page)
    assert 0 < len(kept) < 12
    assert all("bonus" in row for row in kept)
    assert all(ranks[re.sub(r"^\S+ ", "", row)] == row.split()[0] for row in kept)


def test_the_detail_of_a_setting(filled, visit):
    typed = {"stakes": [1_000, 33_000], "choices": {}, "parameters": {}, "pairs": None}
    choices = [{"bonus": "no", "tickets": count} for count in (1, 2)]
    app = filled(
        {"count": 2, "stakes": (1_000, 33_000), "definition": canonical(typed | {"typed": {}})},
        draws=60,
    )
    with app.session.database.write() as connection:
        connection.execute("UPDATE choice_sets SET content = ?", (canonical(choices),))
        connection.execute("UPDATE results SET variant = (SELECT min(id) FROM variants)")
        connection.execute("UPDATE result_details SET play = ?", ('{"typed": [[1, 3], [2, 6]]}',))
    page = visit(app, "/comparer")
    rows(page)

    page.locator(".ag-center-cols-container .ag-row").first.click()

    detail = page.locator("#detail")
    detail.get_by_text("pour l'objectif « Perdre le moins possible »").wait_for()
    text = words(detail)
    assert re.search(
        r"Il rend 0,\d\d € par euro joué, entre 0,\d\d et 0,\d\d € avec sa marge", text
    )
    assert "perdu en moyenne par euro joué" in text
    assert "L'historique ne compte que 60 tirages" in text
    assert "1 3" in detail.get_by_role("list").last.inner_text()
    assert "2 6" in detail.get_by_role("list").last.inner_text()
    # Each choice that plays the same is followed from one stake to the other.
    tables = detail.get_by_role("table")
    assert tables.count() == 2
    for table in tables.all():
        assert [words(head) for head in table.get_by_role("rowheader").all()] == ["10 €", "330 €"]
    detail.get_by_role("link", name="Prédire avec ce réglage").click()
    page.wait_for_url(re.compile(r"/predire\?resultat=[0-9a-f]{32}"))


def test_tests_are_gathered_or_refused_with_the_reason(filled, visit):
    page = visit(filled({}, {"passes": 10}, {"count": 6}), "/comparer")
    assert len(rows(page)) == 6  # the latest test alone
    page.get_by_text("Tests comparés").click()
    boxes = page.locator("#tests").get_by_role("checkbox")

    boxes.nth(1).check()

    alert = page.locator("#apart")
    alert.filter(has_text="Les tests n° 3 et 2 n'ont pas le même nombre de passages.").wait_for()
    boxes.nth(1).uncheck()
    boxes.nth(2).check()
    page.locator(".ag-center-cols-container .ag-row[row-index='10']").wait_for()
    assert words(alert) == ""


def test_two_versions_of_a_model_are_told_apart(filled, visit):
    app = filled({}, {"version": "b" * 64})
    with app.session.database.write() as connection:
        new = connection.execute("SELECT max(number), id FROM tests").fetchone()["id"]
        connection.execute(
            "INSERT INTO variants SELECT randomblob(16), model, ?, 2, parameters FROM variants",
            ("b" * 64,),
        )
        connection.execute(
            "UPDATE results SET variant = (SELECT id FROM variants WHERE number = 2 LIMIT 1),"
            " setting = randomblob(16) WHERE test = ?",
            (new,),
        )
    page = visit(app, "/comparer?tests=1,2")

    shown = " ".join(rows(page))

    assert "version aaaaaa" in shown
    assert "version bbbbbb" in shown


def test_the_mentions_of_the_loto(stage, visit):
    app = stage(games=("loto",))
    app.add_loto(160)
    options = [describe_parameter(each) for each in Loto().parameters()]
    base = {"numero7": "none", "multiple": "no", "tickets": 1}
    with app.session.database.write() as connection:
        history = app.session.history("loto")
        names = canonical(NAMES | {"game": "Loto", "options": options})
        test = add_test(connection, 1, history.id, game="loto", names=names)
        add_results(connection, test, 2, game="loto")
        for number, second in enumerate(("no", "yes")):
            content = canonical([base | {"second_draw": second}])
            connection.execute(
                "UPDATE choice_sets SET content = ? WHERE rowid = ?", (content, number + 1)
            )
    page = visit(app, "/comparer")
    rows(page)

    notes = page.locator("#mentions")
    notes.get_by_text("Gains des codes estimés.").wait_for()
    notes.get_by_text("Promotions passées du 2nd tirage.").wait_for()
    assert "2nd tirage, 1 grille" in " ".join(rows(page))
    assert "1 € demandé" not in " ".join(rows(page))


def test_35000_settings_open_sort_and_change_quickly(filled, visit):
    app = filled({"count": 35_000})
    page = visit(app, "/aide")
    spent = []
    for _ in range(3):
        page.get_by_role("heading", name="Aide et vocabulaire").wait_for()
        compare._board.forget()  # as if the test had just finished
        compare._standing.forget()
        app.session.ranked = None
        page.wait_for_timeout(3000)  # what the user does before looking at the results
        began = time.perf_counter()
        page.get_by_role("link", name="Comparer", exact=True).click()
        rows(page)
        shown = time.perf_counter() - began
        page.locator("#beaten-count", has_text="réglages battus").wait_for()
        spent.append((shown, time.perf_counter() - began))
        page.get_by_role("link", name="Aide", exact=True).click()
    page.get_by_role("link", name="Comparer", exact=True).click()
    rows(page)
    weight = page.get_by_role("slider", name="Poids : Finir gagnant")

    def press():
        weight.focus()
        page.keyboard.press("ArrowRight")

    changed = min(settle(page, press) for _ in range(3))
    title = page.locator(".ag-header-cell", has_text="Finir gagnant")
    sorted_in = min(settle(page, title.click) for _ in range(2))

    assert min(shown for shown, _ in spent) < 1
    assert min(beaten for _, beaten in spent) < 3
    assert changed < 1
    assert sorted_in < 2


def test_more_settings_have_to_be_narrowed_down(filled, visit, monkeypatch):
    monkeypatch.setattr("dontstop.ranking.board.MOST_ROWS", 20)
    app = filled({"count": 24, "stakes": (11_000, 33_000)})
    page = visit(app, "/comparer")
    alert = page.locator("#apart")
    alert.filter(has_text="Limitez-la à une mise").wait_for()

    page.locator("#stake").click()
    page.get_by_role("option", name="330 €").click()

    shown = rows(page)
    assert len(shown) > 5
    assert all("330 € demandés" in row for row in shown)
