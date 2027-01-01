"""A browser that fails a test as soon as a page has an error, or calls another site."""

import pytest

from dontstop.catalog.choices import canonical
from tests.ranking.results import add_results, add_test
from tests.ui.stage import Stage


@pytest.fixture(scope="session")
def browser():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except api.Error as error:
            pytest.skip(f"no browser: run « uv run playwright install chromium » ({error})")
        yield browser
        browser.close()


@pytest.fixture
def visit(browser):
    """Open the app in new tabs, and check at the end that nothing went wrong in them."""
    contexts, problems = [], []

    def open_page(stage, path="/tester", width=1280, height=900):
        context = browser.new_context(viewport={"width": width, "height": height}, locale="fr-FR")
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(8_000)

        def read(message):
            if message.type in ("error", "warning"):
                problems.append(message.text)

        def sent(request):
            if not request.url.startswith((stage.url, "data:", "blob:")):
                problems.append(f"request to {request.url}")

        page.on("console", read)
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.on("request", sent)
        page.goto(stage.url + path)
        return page

    yield open_page
    for context in contexts:
        context.close()
    assert problems == []


@pytest.fixture
def stage(tmp_path):
    """Create apps on fictional data, and close them at the end."""
    stages = []

    def create(**options):
        stages.append(Stage(tmp_path / str(len(stages)), **options))
        return stages[-1]

    yield create
    for each in stages:
        each.close()


@pytest.fixture
def filled(stage):
    """An app with the results of one or several fictional tests."""

    def create(*tests, draws=150, **options):
        app = stage(**options)
        app.version = app.add_history(draws=draws)
        for number, each in enumerate(tests or [{}], start=1):
            each = dict(each)
            count, seed = each.pop("count", 12), each.pop("seed", number)
            stakes = each.pop("stakes", (33_000,))
            row, each = each.pop("row", {}), {"game": "fake-quick", "game_version": "1"} | each
            definition = {"stakes": stakes, "choices": {}, "parameters": {}, "pairs": None}
            each.setdefault("definition", canonical(definition | {"typed": {}}))
            history = each.pop("history", app.version)
            with app.session.database.write() as connection:
                test = add_test(connection, number, history.id, **each)
                game = each["game"]
                add_results(connection, test, count, seed, stakes=stakes, **{"game": game} | row)
        return app

    return create
