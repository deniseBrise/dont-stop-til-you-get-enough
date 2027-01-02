"""What the screen « Comparer » offers, without a browser."""

import pytest

from dontstop.catalog.choices import canonical
from dontstop.evaluation.indicators import COMMON
from dontstop.ui import compare, data
from tests.ranking.results import NAMES, add_results, add_test
from tests.ui.stage import Stage

OTHER = NAMES | {"parameters": [], "model": "Autre modèle fictif"}
OWN = {"own:fake": ["Compteur fictif", "Ce qu'un jeu fictif compte."]}


@pytest.fixture
def app(tmp_path):
    """A test, then one with one more indicator, then one of a model without parameters."""
    app = Stage(tmp_path)
    version = app.add_history(draws=150)
    with app.session.database.write() as connection:
        for number, changes in enumerate(
            (
                {},
                {
                    "names": canonical(NAMES | {"indicators": OWN}),
                    "indicators": canonical([*COMMON, "own:fake"]),
                },
                {"names": canonical(OTHER)},
            ),
            start=1,
        ):
            test = add_test(connection, number, version.id, game="fake-quick", **changes)
            more = {"v5": 1.5, "m5": 0.1, "p5": 60.0} if number == 2 else {}
            add_results(connection, test, 3, seed=number, game="fake-quick", **more)
    yield app
    app.close()


def every(component):
    """A component, and everything in it."""
    if isinstance(component, list | tuple):
        for each in component:
            yield from every(each)
    elif hasattr(component, "to_plotly_json"):
        yield component
        yield from every(getattr(component, "children", None))


def page(app, tests):
    shown = list(every(compare.layout(app.session, "fake-quick", asked={"tests": tests})))
    ids = [each.id for each in shown if getattr(each, "id", None) is not None]
    grid = next(each for each in shown if getattr(each, "id", None) == "ranking")
    return ids, [column["field"] for column in grid.columnDefs]


def test_the_filters_are_those_of_every_test_that_can_be_shown(app):
    ids, _ = page(app, "1")

    filters = {each["key"] for each in ids if isinstance(each, dict) and each["type"] == "filter"}
    assert {"bonus", "tickets", "numbers"} <= filters


@pytest.mark.parametrize(("tests", "there"), [("1", False), ("2", True)])
def test_the_indicators_are_those_of_the_tests_that_are_shown(app, tests, there):
    ids, columns = page(app, tests)

    weights = {each["name"] for each in ids if isinstance(each, dict) and each["type"] == "weight"}
    assert ("own:fake" in weights) == there
    assert ("own:fake" in columns) == there


def test_choosing_a_test_with_other_indicators_builds_the_page_again(app):
    names = tuple(COMMON)

    assert compare.other_page(app.session, "fake-quick", [2], names) == "?tests=2"
    assert compare.other_page(app.session, "fake-quick", [1, 3], names) is None
    assert compare.other_page(app.session, "fake-quick", [], names) is None


def test_the_margin_of_the_jackpot_has_its_column(app):
    shown = list(every(data.layout(app.session, "fake-quick")))

    grid = next(each for each in shown if getattr(each, "id", None) == "data-table")
    assert "margin:jackpot" in [column["field"] for column in grid.columnDefs]


def test_only_the_beaten_settings_that_the_filters_keep_are_counted(app):
    board, _ = compare.board_of(app.session, "fake-quick", [1], None, ())
    beaten = board.beaten(app.session.weights(board.names))
    beaten[:] = True  # as if every setting was beaten by another
    filters = (("game", "bonus", ("yes",)),)

    assert compare.count_beaten(board, app.session.weights(board.names), ()) == 3
    assert compare.count_beaten(board, app.session.weights(board.names), filters) == 1


@pytest.mark.parametrize("name", ["ranking", "data-table"])
def test_a_table_is_sorted_by_one_column_at_a_time(app, name):
    screen = compare if name == "ranking" else data
    shown = every(screen.layout(app.session, "fake-quick", asked={"tests": "1"}))

    grid = next(each for each in shown if getattr(each, "id", None) == name)
    assert grid.dashGridOptions["suppressMultiSort"] is True
