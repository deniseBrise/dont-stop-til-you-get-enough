"""The view « Toutes les données » in a real browser."""

import re
import threading
import time
from uuid import UUID

import numpy as np
import pytest

from dontstop.evaluation.tally import BRACKETS, Tally
from dontstop.ranking.explorer import Explorer
from tests.ranking.results import multiply_results

pytestmark = pytest.mark.e2e


def lines(page):
    """The cells of the first lines, by column."""
    first = page.locator(".ag-center-cols-container .ag-row[row-index='0']")
    first.filter(has_text=re.compile(r"\d")).wait_for()
    return page.evaluate(
        """() => [...document.querySelectorAll('.ag-center-cols-container .ag-row')]
            .sort((a, b) => a.getAttribute('row-index') - b.getAttribute('row-index'))
            .map(row => Object.fromEntries([...row.querySelectorAll('[col-id]')]
                .map(cell => [cell.getAttribute('col-id'), cell.innerText.trim()])))"""
    )


def number(text):
    return float(re.sub(r"\s", "", text).replace(",", "."))


def count(page, text):
    page.locator("#data-count").filter(has_text=re.compile(f"^{text}$")).wait_for()


def sort(page, name):
    page.locator(f"[role=columnheader][col-id='{name}'] .ag-header-cell-label").click()


def show_only(page, *names):
    """Keep a few columns, as the table only draws those that fit on the screen."""
    page.get_by_text("Choisir les colonnes").click()
    for box in page.locator("#data-columns label").all():
        box.get_by_role("checkbox").set_checked(box.inner_text().strip() in names)
    shown = "dash_ag_grid.getApi('data-table').getAllDisplayedColumns().length"
    page.wait_for_function(f"{shown} === {len(names)}")
    page.wait_for_timeout(300)  # the columns slide to their place


def narrow(page, name, condition, *values):
    """Use the filter of a column, as it is shown in the table."""
    header = page.locator(f".ag-floating-filter[col-id='{name}']")
    header.get_by_role("button").click()
    menu = page.locator(".ag-filter-menu, .ag-menu, .ag-filter")
    if condition != "Au moins":
        menu.get_by_role("combobox").first.click()
        page.get_by_role("option", name=condition).click()
    inputs = menu.get_by_role("spinbutton")
    for place, value in enumerate(values):
        inputs.nth(place).fill(value)
    page.keyboard.press("Escape")


def test_every_result_can_be_sorted_and_filtered(filled, visit):
    app = filled({"count": 20}, {"count": 20, "stakes": (11_000, 33_000)}, {"passes": 10})
    page = visit(app, "/comparer/donnees")
    count(page, "52 résultats")
    show_only(page, "Bonus", "Retour par euro joué (€)", "Mise demandée (€)", "Test n°")
    page.locator("[role=columnheader][col-id='test']").wait_for()
    assert [line["test"] for line in lines(page)][:5] == ["3"] * 5  # the latest test first

    sort(page, "return")
    page.wait_for_timeout(700)
    found = [number(line["return"]) for line in lines(page)]
    assert found == sorted(found)
    sort(page, "return")
    page.wait_for_timeout(700)
    found = [number(line["return"]) for line in lines(page)]
    assert found == sorted(found, reverse=True)

    page.get_by_text("Filtrer par option ou par paramètre").click()
    page.get_by_role("group", name="Bonus", exact=True).get_by_role("checkbox", name="avec").check()
    count(page, "26 résultats sur 52")
    narrow(page, "return", "Au moins", "0.52")
    page.wait_for_function("!document.querySelector('#data-count').innerText.startsWith('26 ')")
    kept = lines(page)
    assert all(number(line["return"]) >= 0.519 for line in kept)
    assert all("avec" in line["option:bonus"] for line in kept)

    page.get_by_role("button", name="Retirer tous les filtres").click()
    count(page, "52 résultats")


def test_the_loss_has_its_own_column(filled, visit):
    page = visit(filled(), "/comparer/donnees")
    lines(page)
    show_only(page, "Retour par euro joué (€)", "Perte par euro joué (€)")

    for line in lines(page):
        assert number(line["return"]) + number(line["loss"]) == pytest.approx(1, abs=0.002)


def test_the_chosen_columns_are_kept(filled, visit):
    page = visit(filled(), "/comparer/donnees")
    lines(page)
    page.get_by_text("Choisir les colonnes").click()
    page.locator("#data-columns").get_by_role("checkbox", name="Mentions").uncheck()
    page.locator("[role=columnheader][col-id='mentions']").wait_for(state="detached")
    first = page.locator("[role=columnheader][col-id='option:bonus']")
    first.focus()

    page.keyboard.press("Shift+ArrowRight")

    order = "dash_ag_grid.getApi('data-table').getAllDisplayedColumns().map(c => c.getColId())"
    page.wait_for_function(f"{order}[1] === 'option:bonus'")
    page.wait_for_timeout(500)
    page.reload()
    lines(page)
    assert page.evaluate(order)[:2] == ["option:tickets", "option:bonus"]


def test_the_trials_are_shown_by_slices_of_gain(filled, visit):
    app = filled()
    brackets = np.zeros(BRACKETS, dtype=np.int64)
    brackets[[100, 320, 1200]] = 50, 30, 20
    tally = Tally(trials=100, brackets=brackets)
    with app.session.database.write() as connection:
        connection.execute("UPDATE result_details SET tally = ?", (tally.to_bytes(),))
    page = visit(app, "/comparer/donnees")
    lines(page)
    page.get_by_text("L'appli ne garde pas le résultat de chaque essai").wait_for()

    page.locator(".ag-center-cols-container .ag-row").first.click()

    page.get_by_role("heading", name="Répartition des essais").wait_for()
    shown = " ".join(page.locator("#data-detail").inner_text().split())
    assert "80,0 % récupèrent moins que leur mise" in shown
    page.get_by_text("Lire ces nombres dans un tableau").click()
    page.get_by_role("row", name=re.compile("de 120 à 125 % de la mise 20")).wait_for()


def test_a_model_that_is_gone_keeps_its_results(filled, visit):
    page = visit(filled(), "/comparer/donnees")

    assert all("modèle retiré" in line["mentions"] for line in lines(page))


def test_a_late_answer_does_not_hide_that_a_sort_goes_on(filled, visit, monkeypatch):
    """The lines of the first sort come back while the second one is still going on."""
    find, going = Explorer.find, threading.Event()

    def slow(explorer, query):
        if query.sort == "return":
            going.wait(6)
        return find(explorer, query)

    page = visit(filled(), "/comparer/donnees")
    lines(page)
    show_only(page, "Note sur 100", "Retour par euro joué (€)")
    monkeypatch.setattr(Explorer, "find", slow)
    shown = page.locator("#data-busy")

    sort(page, "return")
    page.get_by_text("Tri en cours…").wait_for()
    # What an older request would answer at this very moment.
    page.evaluate("dash_clientside.set_props('data-shown', {data: [[], {}, [], []]})")
    page.wait_for_timeout(400)

    assert shown.is_visible()
    going.set()
    shown.wait_for(state="hidden")
    found = [number(line["return"]) for line in lines(page)]
    assert found == sorted(found)


@pytest.mark.parametrize("size", [700_000])
def test_a_very_large_table_is_sorted_quickly(filled, visit, size):
    app = filled({"count": 15_000})
    with app.session.database.write() as connection:
        test = connection.execute("SELECT id FROM tests").fetchone()["id"]
        multiply_results(connection, UUID(bytes=test), size)
        connection.execute("UPDATE tests SET computed = ?", (size,))
    app.session.database.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    page = visit(app, "/comparer/donnees")
    lines(page)
    show_only(page, "Note sur 100", "Retour par euro joué (€)", "Test n°")
    # The browser notes what it says: a computer that freezes could hide it from this test.
    page.evaluate(
        """() => {
            const busy = document.getElementById('data-busy');
            window.said = [];
            new MutationObserver(() => window.said.push(busy.className))
                .observe(busy, { attributes: true });
        }"""
    )
    spent = []
    for name in ("score", "return", "return"):
        page.wait_for_timeout(300)
        before = lines(page)
        began = time.perf_counter()
        sort(page, name)
        while lines(page) == before:
            page.wait_for_timeout(20)
        spent.append(time.perf_counter() - began)
        assert page.evaluate("window.said.splice(0).includes('busy on')")
        before = lines(page)
    began = time.perf_counter()
    page.evaluate(f"dash_ag_grid.getApi('data-table').ensureIndexVisible({size - 1})")
    page.locator(f".ag-row[row-index='{size - 1}']").filter(has_text=re.compile(r"\d")).wait_for()
    last_page = time.perf_counter() - began

    # The middle one: a virtual machine can freeze for seconds during one of them.
    assert sorted(spent)[1] < 3, spent
    assert last_page < 3
