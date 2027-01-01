"""What the screen « Prédire » may do by itself, without a browser."""

from datetime import UTC, datetime

import pytest

from dontstop.ui import predict
from tests.fakes import fake_history
from tests.jobs.office import model_of
from tests.ui.stage import Stage

NOON = datetime(2020, 1, 31, 12, tzinfo=UTC)
GAME = "fake-coming"


@pytest.fixture
def app(tmp_path):
    app = Stage(tmp_path, games=("coming", "quick"), clock=NOON)
    for key in (GAME, "fake-quick"):
        app.add_history(key, draws=150 if key == "fake-quick" else 30)
    yield app
    app.close()


def result(app, key=GAME):
    """Play a tiny test, and return its only result."""
    from dontstop.jobs.definition import Definition

    session = app.session
    definition = Definition(
        (3_000,), {"bonus": ["no"], "level": [1], "tickets": [1]}, {"numbers": ["all"]}
    )
    game, model = session.catalog.game(key), session.catalog.model("random")
    test = session.supervisor.launch(game, model, definition, 1, session.history(key))
    wait(lambda: session.tests.get(test).state == "finished")
    query = "SELECT id FROM results WHERE test = ?"
    return session.database.one(query, (test.bytes,))["id"]


def wait(condition):
    import time

    for _ in range(600):
        if condition():
            return
        time.sleep(0.05)
    raise AssertionError("nothing happened")


def chances(app):
    return [test for test in app.session.tests.all() if test.kind != "test"]


def test_a_chance_only_starts_for_the_demand_of_the_user(app):
    wish = predict.read_wish(app.session.database, app.session.catalog, result(app))
    demand = app.session.supervisor.predict(wish, 3)
    wait(lambda: demand.over)
    predict._predicted(app.session, wish, 3, None, 0)
    predict._predicted(app.session, wish, 3, None, 0)
    wait(lambda: chances(app)[0].state == "finished")
    assert len(chances(app)) == 1

    predict._predicted(app.session, wish, 2, None, 0)  # only looks at fewer draws
    app.session.histories.save(GAME, fake_history(31, payout=3000))
    predict._predicted(app.session, wish, 3, None, 0)  # the history was updated meanwhile

    assert len(chances(app)) == 1


def test_a_chance_asked_twice_at_once_is_only_worked_out_once(app):
    wish = predict.read_wish(app.session.database, app.session.catalog, result(app))

    first = app.session.supervisor.compute_chance(wish, 2, brief=True)

    assert app.session.supervisor.compute_chance(wish, 2, brief=True) == first


def test_the_result_of_another_game_is_never_used(app):
    other, own = result(app, "fake-quick"), result(app)

    page = predict.layout(app.session, GAME, asked={"resultat": other.hex()})

    def find(component, name):
        if getattr(component, "id", None) == name:
            return component
        children = getattr(component, "children", None)
        children = children if isinstance(children, list) else [children]
        found = (find(each, name) for each in children if hasattr(each, "to_plotly_json"))
        return next((each for each in found if each is not None), None)

    picker = next(found for part in page if (found := find(part, "wish")) is not None)
    assert picker.value == own.hex()
    assert other.hex() not in [option["value"] for option in picker.options]
    assert model_of("random")
