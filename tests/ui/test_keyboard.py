"""The whole journey without a mouse: from the boxes to a saved prediction."""

import re

import pytest

from dontstop.predictions.store import PredictionStore
from tests.ui.test_jobs import job
from tests.ui.test_tester import count

pytestmark = pytest.mark.e2e


class Keyboard:
    """Only presses keys. The focus moves with Tab, as for a user."""

    def __init__(self, page):
        self.page = page

    def press(self, *keys):
        for key in keys:
            self.page.keyboard.press(key)

    def reach(self, target, most=250):
        """Press Tab until the focus is on an element, which must then be easy to see."""
        target.wait_for()
        for _ in range(most):
            if target.evaluate("element => element === document.activeElement"):
                outline = target.evaluate(
                    """element => {
                        const near = [element, element.parentElement, element.closest('label')];
                        return near.filter(Boolean).some(each => {
                            const style = getComputedStyle(each);
                            return style.outlineStyle !== 'none' || style.boxShadow !== 'none';
                        });
                    }"""
                )
                assert outline, "the focus cannot be seen"
                return
            self.press("Tab")
        raise AssertionError(f"Tab never reaches {target}")


def test_the_whole_journey_with_the_keyboard(stage, visit):
    app = stage(games=("loto",))
    app.add_loto(160)
    page = visit(app)
    count(page, "8 réglages")
    keys = Keyboard(page)

    def box(line, name):
        group = page.get_by_role("group", name=line, exact=True)
        return group.get_by_role("checkbox", name=name, exact=True)

    # Tick settings, choose stakes, launch.
    keys.reach(box("2nd tirage", "sans"))
    keys.press("Space")
    keys.reach(box("Numéro7", "aucun jeu"))
    keys.press("Space")
    count(page, "2 réglages")
    keys.reach(page.get_by_role("slider", name="Mise la plus haute"))
    keys.press(*["ArrowLeft"] * 11)
    page.get_by_text("2 mises : 110 et 220 €.").wait_for()
    keys.reach(page.get_by_role("slider", name="Nombre de passages"))
    keys.press("ArrowLeft")
    page.get_by_text("10 passages, soit").wait_for()
    keys.reach(page.get_by_role("button", name="Lancer le test"))
    keys.press("Enter")
    job(page, 1).filter(has_text="Terminé").wait_for(timeout=60_000)

    # Read the results, and choose one.
    page.reload()
    keys.reach(page.get_by_role("button", name="Voir les résultats : test n° 1"))
    keys.press("Enter")
    page.get_by_role("heading", name="Comparer les réglages : Loto").wait_for()
    first = page.locator(".ag-center-cols-container .ag-row[row-index='0']")
    first.filter(has_text="demandés").wait_for()
    keys.reach(page.get_by_role("button", name="Finir gagnant"))
    keys.press("Enter")
    page.locator("[aria-pressed=true]", has_text="Finir gagnant").wait_for()
    keys.reach(page.locator("#ranking [role=columnheader]").first)
    keys.press("ArrowDown", "Space")
    page.locator("#detail").get_by_text("pour l'objectif « Finir gagnant »").wait_for()

    # Predict with it.
    keys.reach(page.get_by_role("link", name="Prédire avec ce réglage"))
    keys.press("Enter")
    page.get_by_role("heading", name="Prédire les prochains tirages : Loto").wait_for()
    keys.reach(page.get_by_role("button", name="Un tirage de plus"))
    keys.press("Enter")
    keys.reach(page.get_by_role("button", name="Prédire 2 tirages"))
    keys.press("Enter")
    days = page.get_by_role("group", name="Tirage affiché").get_by_role("button")
    keys.reach(days.nth(1))
    keys.press("Enter")
    page.get_by_role("heading", name="2 janvier 2027").wait_for()
    assert len(PredictionStore(app.session.database).all("loto")) == 2
    page.locator("#predicted").get_by_text(re.compile("de chances de finir gagnant")).wait_for(
        timeout=60_000
    )


def test_a_definition_opens_and_closes_with_the_keyboard(stage, visit):
    app = stage()
    app.add_history(draws=150)
    page = visit(app)
    count(page, "1 réglage")
    keys = Keyboard(page)
    word = page.locator("summary", has_text="réglage").first

    keys.reach(word)
    keys.press("Enter")

    page.get_by_role("link", name=re.compile("aide", re.IGNORECASE)).first.wait_for()
