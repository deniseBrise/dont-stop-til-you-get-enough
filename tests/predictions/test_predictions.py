"""Tickets for the next draws, asked in a process apart and saved before them."""

import sqlite3
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from dontstop.evaluation.calls import ask_tickets
from dontstop.evaluation.model_data import DataView
from dontstop.evaluation.passes import Passes
from dontstop.evaluation.timeline import Timeline
from dontstop.jobs.supervisor import ABANDONED, CHANCE_PASSES
from dontstop.predictions.checks import Verifier
from dontstop.predictions.known import known_return
from dontstop.predictions.store import PredictionStore
from dontstop.predictions.wish import NotPlayableError, read_wish
from tests.fakes import fake_history
from tests.jobs.office import Office, catalog_of, model_of

GAME = "fake-coming"
MODELS = ("random", "fixed", "asked", "follower")
NOON = datetime(2020, 1, 31, 12, tzinfo=UTC)
"""The day after the last known draw."""


class Clock:
    def __init__(self, *moments):
        self.moments = list(moments) or [NOON]

    def __call__(self):
        return self.moments.pop(0) if len(self.moments) > 1 else self.moments[0]


@pytest.fixture
def office(tmp_path):
    office = Office(tmp_path, catalog=catalog_of(("coming",), MODELS), draws=30)
    office.supervisor.clock = office.supervisor._reserve.clock = Clock()
    yield office
    office.close()


def play_one(office, model="random", stakes=(30,), **options):
    """Play a small test, and return what is needed to predict with its first result."""
    test = office.launch(model=model, game=GAME, stakes=stakes, passes=1, **options)
    office.finish(test)
    return wishes(office, test)[0]


def wishes(office, test):
    rows = office.rows(test, "id")
    return [read_wish(office.database, office.catalog, row[0]) for row in rows]


def predict(office, wish, count=1, delay=20):
    demand = office.supervisor.predict(wish, count)
    office.until(lambda: demand.over, delay)
    return demand


def saved(office):
    return PredictionStore(office.database).all(GAME)


def days(predictions):
    return [each.day for each in predictions]


FEBRUARY = [date(2020, 1, 31), date(2020, 2, 1), date(2020, 2, 2)]


# Producing


@pytest.mark.parametrize("model", ["random", "fake-asked"])
def test_the_tickets_are_those_the_first_pass_will_play(office, model):
    """Once the draws are known, a test gives the same tickets to the pass number 1."""
    wish = play_one(office, model, tickets=[2])

    demand = predict(office, wish, 3)

    assert (demand.state, demand.cause) == ("done", None)
    found = saved(office)
    assert days(found) == FEBRUARY
    passage = Passes(office.database).first(1)[0]
    later = Timeline.real(GAME, fake_history(33))
    for index, prediction in enumerate(found, start=30):
        view = DataView(wish.model, later, index, lambda *_: [])
        common = wish.model, wish.game, wish.form, wish.parameters, 2, passage
        expected = ask_tickets(*common, later, index, wish.test.id, view)
        assert prediction.tickets.tolist() == expected.tolist()
        assert prediction.deadline == datetime.combine(
            prediction.day, datetime.min.time(), UTC
        ) + timedelta(hours=19)


def test_the_leftover_stake_is_rounded_down_for_each_draw(office):
    """20 € buy 3 draws of 2 tickets at 3 €, and no more; 2 more euros stay unused."""
    wish = play_one(office, stakes=(27,), tickets=[2])

    assert (wish.count, wish.extra) == (2, 0)
    assert (wish.cost(date(2020, 1, 31)), wish.stake) == (600, 2700)
    predict(office, wish)
    assert saved(office)[0].tickets.shape == (2, 2)


def test_typed_tickets_are_predicted_as_they_are(office):
    wish = play_one(office, "fixed", tickets=[2], typed={"2": [[1, 3], [2, 6]]})

    predict(office, wish)

    assert saved(office)[0].tickets.tolist() == [[1, 3], [2, 6]]


def test_asking_again_changes_nothing_and_only_adds_the_new_draws(office):
    wish = play_one(office)
    predict(office, wish, 3)
    first = [(each.id, each.tickets.tolist()) for each in saved(office)]

    predict(office, wish, 5)

    found = [(each.id, each.tickets.tolist()) for each in saved(office)]
    assert found[:3] == first
    assert len(found) == 5


def test_an_update_only_adds_predictions_if_the_model_uses_the_history(office):
    plain, follower = play_one(office), play_one(office, "fake-follower")
    for wish in (plain, follower):
        predict(office, wish, 2)
    draws = fake_history(30)
    draws.columns["balls"][-1] = [5, 6] if draws["balls"][-1].tolist() != [5, 6] else [1, 2]
    office.histories.save(GAME, draws)

    for wish in (plain, follower):
        assert predict(office, wish, 2).state == "done"

    found = saved(office)
    assert len([each for each in found if each.model == "random"]) == 2
    others = [each for each in found if each.model == "fake-follower"]
    assert days(others) == [*FEBRUARY[:2], *FEBRUARY[:2]]
    assert others[2].tickets.tolist() != others[0].tickets.tolist()


def ending_with(*balls):
    """A fictional history whose last draw holds these numbers."""
    draws = fake_history(30)
    draws.columns["balls"][-1] = balls
    return draws


def test_tickets_that_come_back_are_the_latest_again(office):
    """A model gives A, then B after an update, then A again: A is what counts."""
    office.histories.save(GAME, ending_with(1, 2))
    wish = play_one(office, "fake-follower")
    predict(office, wish)
    for last in ((5, 6), (1, 2)):
        office.histories.save(
            GAME,
            ending_with(
                *last,
            ),
        )
        predict(office, wish)

    shown = PredictionStore(office.database).coming(wish, FEBRUARY[:1])[FEBRUARY[0]]
    assert shown.tickets.tolist() == [[1, 2]]
    assert len(saved(office)) == 2  # the same tickets are not saved twice
    assert saved(office)[-1].id == shown.id
    counted = Verifier(office.database, wish.game, office.histories.current(GAME)).counted
    assert counted[shown.setting, shown.day].id == shown.id


def test_the_same_question_is_not_asked_again_after_an_update(office):
    """The random model gives the same tickets: once asked for a history, it is over."""
    wish = play_one(office)
    predict(office, wish)
    office.histories.save(GAME, ending_with(5, 6))
    assert len(predict(office, wish).draws) == 1

    assert predict(office, wish).draws == ()
    assert len(saved(office)) == 1


def test_a_draw_whose_deadline_is_past_is_left_out(office):
    office.supervisor.clock = Clock(datetime(2020, 1, 31, 19, 0, 1, tzinfo=UTC))
    wish = play_one(office)

    demand = predict(office, wish, 2)

    assert [draw.day for draw in demand.draws] == FEBRUARY[1:]


def test_predictions_stop_with_the_known_rules(office):
    clock = Clock(datetime(2020, 2, 29, 12, tzinfo=UTC))
    office.supervisor.clock = office.supervisor._reserve.clock = clock

    demand = predict(office, play_one(office), 10)

    assert [draw.day for draw in demand.draws] == [date(2020, 2, 29), date(2020, 3, 1)]


def test_tickets_that_come_too_late_are_not_saved(office):
    wish = play_one(office)
    late = datetime(2020, 2, 1, 19, 30, tzinfo=UTC)
    office.supervisor._reserve.clock = Clock(NOON, late)

    demand = predict(office, wish, 3)

    assert demand.state == "failed"
    assert "heure limite" in demand.cause
    assert days(saved(office)) == FEBRUARY[:1]  # the first one is kept


def test_a_model_that_fails_is_named_and_saves_nothing(office):
    wish = play_one(office, "fake-asked")
    office.order(**{"from": 30})
    object.__setattr__(wish, "parameters", wish.parameters | {"kind": "wrong"})

    demand = predict(office, wish, 2)

    assert demand.state == "failed"
    assert demand.cause == "Le modèle « Interrogé fictif » a rendu une grille invalide."
    assert saved(office) == []


def test_a_slow_demand_can_be_stopped(office):
    wish = play_one(office, "fake-asked")
    office.order(delay=30)
    demand = office.supervisor.predict(wish, 2)
    office.until(lambda: demand.state == "running")

    office.supervisor.cancel_demand()

    office.until(lambda: office.supervisor._reserve.lane.flow is None, 10)
    assert demand.state == "stopped"
    assert saved(office) == []
    office.order()
    assert predict(office, wish).state == "done"


def test_a_demand_with_nothing_to_prepare_gives_up_the_one_before_too(office):
    """It would otherwise go on and save its tickets, with no way left to stop it."""
    ready, slow = play_one(office), play_one(office, "fake-asked")
    predict(office, ready)
    office.order(delay=30)
    demand = office.supervisor.predict(slow, 2)
    office.until(lambda: demand.state == "running")

    assert office.supervisor.predict(ready, 1).state == "done"

    office.until(lambda: office.supervisor._reserve.lane.flow is None, 10)
    assert demand.state == "stopped"
    assert len(saved(office)) == 1


def test_a_prediction_never_waits_behind_a_test(office):
    wish = play_one(office)
    office.order(delay=20)
    slow = office.launch(model="fake-asked", game=GAME, passes=5)
    office.until(lambda: office.in_state(slow, "running"))
    assert predict(office, wish, delay=10).state == "done"

    office.supervisor.pause(slow)
    office.until(lambda: office.in_state(slow, "paused"), 10)

    assert predict(office, wish, 3, delay=10).state == "done"
    assert len(saved(office)) == 3


def test_a_prediction_never_changes(office):
    predict(office, play_one(office))

    for query in ("UPDATE predictions SET day = '2030-01-01'", "DELETE FROM predictions"):
        with pytest.raises(sqlite3.IntegrityError), office.database.write() as connection:
            connection.execute(query)


# What can still be predicted


def test_a_changed_model_is_used_as_it_is_installed(office):
    wish = play_one(office)
    assert not wish.version_changed
    source = model_of("random").source + "\n# another version\n"
    office.catalog.found.models[0] = model_of("random", source)

    again = read_wish(office.database, office.catalog, wish.result)

    assert again.version_changed
    assert again.play.id != wish.play.id


def test_what_is_gone_or_not_accepted_any_more_is_explained(office):
    wish = play_one(office, "fake-asked")

    def refusal():
        with pytest.raises(NotPlayableError) as caught:
            read_wish(office.database, office.catalog, wish.result)
        return str(caught.value)

    kinds = type(wish.model).parameters
    try:
        type(wish.model).parameters = lambda self, game: kinds(self, game)[:1]
        assert "n'accepte plus les paramètres" in refusal()
    finally:
        type(wish.model).parameters = kinds
    game = office.catalog.found.games.pop()
    assert refusal() == "Le jeu À venir fictif n'est plus proposé."
    office.catalog.found.games.append(game)
    models = office.catalog.found.models[:]
    office.catalog.found.models.clear()
    assert refusal() == "Le modèle Interrogé fictif n'est plus proposé."
    office.catalog.found.models.extend(models)


def test_stakes_that_give_the_same_tickets_are_the_same_prediction(office):
    test = office.launch(game=GAME, stakes=(27, 30), passes=1, tickets=[1])
    office.finish(test)
    low, high = wishes(office, test)

    for wish in (low, high):
        predict(office, wish)

    assert low.play.id == high.play.id
    assert len(saved(office)) == 1


# The chance of winning


def chance(office, wish, draws, brief=True):
    test = office.supervisor.compute_chance(wish, draws, brief)
    office.finish(test)
    return office.rows(test, "v0", "m0", "v2", "m2", "draws", "stake", "real_stake")[0]


def test_the_chance_of_winning_over_some_draws(office):
    """With 2 good balls out of 6, a ticket wins 20 € one time out of 15."""
    wish = play_one(office)

    value, _, win, half, draws, stake, price = chance(office, wish, 3)

    assert (draws, stake, price) == (3, 0, 900)
    assert value == pytest.approx(2000 / 15 / 300)
    assert win == pytest.approx(1 - (14 / 15) ** 3, abs=0.02)
    assert 0 < half < 0.1


def test_the_side_game_counts_in_the_chance_and_the_return(office):
    wish = play_one(office, bonus=["yes"])

    value, *_ = chance(office, wish, 1)

    assert wish.cost(date(2020, 1, 31)) == 400
    assert wish.ticket_cost(date(2020, 1, 31)) == 300
    assert value == pytest.approx((2000 / 15 + 75) / 400)


def test_a_chance_is_only_worked_out_once(office):
    wish = play_one(office)
    assert office.supervisor.find_chance(wish, 2) is None
    test = office.supervisor.compute_chance(wish, 2, True)
    office.finish(test)

    found = office.supervisor.find_chance(wish, 2)

    assert found.id == test
    assert (found.kind, found.passes, found.number) == ("brief", CHANCE_PASSES, -1)
    assert office.supervisor.find_chance(wish, 3) is None
    assert office.launch(game=GAME) and office.supervisor.store.all()[0].number == 2


def test_a_history_that_is_too_short_has_no_chance(office):
    wish = play_one(office)
    office.histories.save(GAME, fake_history(2))

    table = None
    assert office.supervisor.estimate_chance(wish, 2, table) is not None
    assert office.supervisor.estimate_chance(wish, 3, table) is None


def test_a_demand_interrupts_a_chance_that_goes_on_afterwards(office):
    wish = play_one(office, "fake-asked")
    office.order(delay=0.005)
    test = office.supervisor.compute_chance(wish, 1, True)
    saved_answers = "SELECT count(*) FROM model_tickets"
    before = office.database.one(saved_answers)[0]
    office.until(lambda: office.database.one(saved_answers)[0] > before)

    demand = predict(office, wish, 2, delay=10)

    assert demand.state == "done"
    office.until(lambda: office.in_state(test, "running"))
    office.supervisor.stop(test)
    office.until(lambda: office.in_state(test, "stopped"), 10)
    office.supervisor.resume(test)
    office.until(lambda: office.in_state(test, "running"))


def test_a_long_chance_waits_in_the_queue(office):
    wish = play_one(office)

    test = office.supervisor.compute_chance(wish, 1, False)

    assert office.test(test).kind == "chance"
    office.finish(test)


def test_a_chance_keeps_the_history_of_its_prediction(office):
    wish = play_one(office)
    first = office.histories.current(GAME)
    office.order(delay=20)
    slow = office.launch(model="fake-asked", game=GAME, passes=5)
    office.until(lambda: office.in_state(slow, "running"))
    test = office.supervisor.compute_chance(wish, 1, False)
    office.histories.save(GAME, fake_history(31))

    office.supervisor.stop(slow)

    assert office.finish(test).history == first.id


def test_a_chance_is_given_up_when_what_computes_it_has_changed(tmp_path):
    first = Office(tmp_path, catalog=catalog_of(("coming",), MODELS), draws=30)
    wish = play_one(first)
    first.order(delay=20)
    slow = first.launch(model="fake-asked", game=GAME, passes=5)
    first.until(lambda: first.in_state(slow, "running"))
    queued = first.supervisor.compute_chance(wish, 1, False)
    brief = first.supervisor.compute_chance(wish, 2, True)
    first.finish(brief)
    other = first.supervisor.compute_chance(wish, 3, True)
    first.close()

    source = model_of("random").source + "\n# another version\n"
    models = [model_of("random", source), "asked"]
    second = Office(tmp_path, catalog=catalog_of(("coming",), models))
    try:
        for test in (queued, other):
            found = second.test(test)
            if found.state == "finished":
                continue
            assert (found.state, found.lost, found.cause) == ("stopped", True, ABANDONED)
    finally:
        second.close()


def test_a_chance_interrupted_by_the_end_of_the_app_can_be_resumed(tmp_path):
    models = catalog_of(("coming",), MODELS)
    first = Office(tmp_path, catalog=models, draws=30)
    wish = play_one(first, "fake-asked")
    first.order(delay=0.02)
    test = first.supervisor.compute_chance(wish, 1, True)
    first.until(lambda: first.in_state(test, "running"))
    first.close()

    second = Office(tmp_path, catalog=catalog_of(("coming",), MODELS))
    try:
        found = second.test(test)
        assert (found.state, found.can_resume) == ("stopped", True)
        assert "fermée avant la fin" in found.cause
        second.order()
        second.supervisor.resume(test)
        second.finish(test, 60)
    finally:
        second.close()


def test_the_chances_never_mix_with_the_results(office):
    from dontstop.ranking.explorer import Explorer, Query

    wish = play_one(office)
    chance(office, wish, 1)

    tests = [test for test in office.supervisor.store.all(GAME) if test.kind == "test"]
    found = Explorer(office.database, tests).find(Query(weights={}))

    assert len(found) == 1
    assert np.asarray(found).dtype == np.int64


# The average return, without waiting for the chance


def known(office, wish, draws=1, checked=True):
    history = office.histories.current(GAME)
    return known_return(office.database, wish, history, draws, checked)


def test_the_return_is_exact_at_once_when_the_law_is_known(office):
    wish = play_one(office, bonus=["yes"])

    value = known(office, wish, 2)

    assert value == pytest.approx((2000 / 15 + 75) / 400)
    assert value == pytest.approx(chance(office, wish, 2)[0])


def test_the_return_of_typed_tickets_is_exact_too(office):
    wish = play_one(office, "fixed", tickets=[2], typed={"2": [[1, 3], [2, 6]]})

    assert known(office, wish) == pytest.approx(chance(office, wish, 1)[0])


def test_the_return_is_only_estimated_without_a_law_that_was_checked(office):
    assert known(office, play_one(office), checked=False) is None
    assert known(office, play_one(office, "fake-asked")) is None


def test_a_law_that_was_never_asked_for_this_history_is_not_known(office):
    wish = play_one(office)
    with office.database.write() as connection:
        connection.execute("DELETE FROM model_tickets")

    assert known(office, wish) is None
