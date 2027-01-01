"""Predictions checked against the draws, once they are known."""

from datetime import date

import numpy as np
import pytest

from dontstop.catalog.draws import Draws
from dontstop.evaluation.calls import CallError
from dontstop.games.loto import Loto
from dontstop.predictions.checks import Verifier
from dontstop.predictions.store import PredictionStore
from tests.fakes import fake_history
from tests.jobs.office import Office, catalog_of
from tests.predictions.test_predictions import GAME, MODELS, Clock, play_one, predict

FIRST, SECOND = date(2020, 1, 31), date(2020, 2, 1)
TYPED = {"2": [[1, 3], [2, 6]]}


@pytest.fixture
def office(tmp_path):
    office = Office(tmp_path, catalog=catalog_of(("coming",), MODELS), draws=30)
    office.supervisor.clock = office.supervisor._reserve.clock = Clock()
    yield office
    office.close()


def publish(office, *drawn, payout=2000):
    """Add draws after the 30 known ones, with these numbers."""
    known = fake_history(30)
    count = 30 + len(drawn)
    days = np.datetime64("2020-01-01") + np.arange(count).astype("timedelta64[D]")
    balls = np.vstack([known["balls"], np.array(drawn, dtype=np.uint8).reshape(-1, 2)])
    amounts = np.full(count, payout, dtype=np.int64)
    office.histories.save(GAME, Draws(days, {"balls": balls, "payout": amounts}))


def verifier(office):
    game = office.catalog.game(GAME)
    return Verifier(office.database, game, office.histories.current(GAME))


@pytest.fixture
def typed(office):
    """Two typed tickets, predicted for two draws, with a side game at 1 €."""
    wish = play_one(office, "fixed", tickets=[2], typed=TYPED, bonus=["yes"])
    predict(office, wish, 2)
    return wish


def test_predictions_wait_for_their_draw(office, typed):
    found = verifier(office)

    assert [each.day for each in found.waiting()] == [FIRST, SECOND]
    assert found.check() == []


def test_a_published_draw_gives_the_winnings_without_the_side_games(office, typed):
    publish(office, [3, 1])
    found = verifier(office)

    (checked,) = found.check()

    assert [each.day for each in found.waiting()] == [SECOND]
    assert checked.gains.tolist() == [2000, 0]
    assert (checked.gain, checked.winners, checked.cost) == (2000, 1, 600)  # and not 700
    (match,) = checked.matches(found.game, 1)
    assert (match.drawn, match.good) == ({"balls": [3, 1]}, {"balls": []})
    (match,) = checked.matches(found.game, 0)
    assert match.good == {"balls": [3, 1]}


def test_the_best_tickets_come_first(office):
    wish = play_one(office, "fixed", tickets=[2], typed={"2": [[1, 3], [2, 6]]})
    predict(office, wish)
    publish(office, [2, 6])

    (checked,) = verifier(office).check()

    assert checked.order == [1, 0]


def test_the_total_counts_losses_and_compares_with_what_is_expected(office, typed):
    publish(office, [3, 1], [4, 5])
    found = verifier(office)

    totals = found.totals(found.check())

    assert (totals.count, totals.stakes, totals.gains) == (2, 1200, 2000)
    # Over the 30 draws of the test, without the side game that always gives back 75 %.
    history = fake_history(30)["balls"].tolist()
    won = sum(sorted(balls) in ([1, 3], [2, 6]) for balls in history)
    assert totals.expected == pytest.approx(1200 * won * 2000 / (30 * 600))


def test_a_corrected_draw_is_checked_again_and_said(office, typed):
    publish(office, [3, 1])
    before = verifier(office)
    assert before.check()[0].corrected_from is None
    publish(office, [3, 1])
    assert verifier(office).check()[0].corrected_from is None

    publish(office, [3, 1], payout=5000)
    found = verifier(office)
    (checked,) = found.check()

    assert (checked.gain, checked.corrected_from) == (5000, 2000)
    assert found.totals([checked]).gains == 5000
    assert verifier(office).check()[0].corrected_from == 2000  # it is still said afterwards


def test_a_draw_that_is_taken_away_puts_the_prediction_back_in_waiting(office, typed):
    publish(office, [3, 1])
    assert len(verifier(office).check()) == 1

    publish(office)
    found = verifier(office)

    assert found.check() == []
    assert len(found.waiting()) == 2
    assert found.totals([]).count == 0


def test_only_the_latest_prediction_of_a_setting_counts(office):
    follower = play_one(office, "fake-follower")
    plain = play_one(office)
    predict(office, follower, 2)
    predict(office, plain, 2)
    publish(office, [5, 6])
    office.supervisor.clock = Clock()  # as if that draw were known before its deadline
    predict(office, follower, 2)
    publish(office, [5, 6], [5, 6])
    found = verifier(office)

    checked = found.check()

    shown = [(c.prediction.model, c.prediction.day, c.replaced) for c in checked]
    assert len(shown) == len(PredictionStore(office.database).all(GAME))
    replaced = [each for each in shown if each[2]]
    assert replaced == [("fake-follower", SECOND, True)] + (
        [("fake-follower", FIRST, True)] if len(shown) == 6 else []
    )
    assert found.totals(checked).count == 4


def test_a_game_that_fails_is_named(office, typed):
    publish(office, [3, 1])
    found = verifier(office)
    found.game.payout = lambda *_: 1 / 0
    try:
        with pytest.raises(CallError, match="À venir fictif"):
            found.check()
    finally:
        del found.game.payout


def test_the_price_of_the_loto_leaves_numero7_out():
    """Four draws of a ticket with the second draw: 3 € each, and not 5 €."""
    game = Loto()
    setting = {"second_draw": "yes", "numero7": "2", "multiple": "no", "tickets": 1}

    cost = game.cost(setting, date(2026, 12, 28))

    assert (cost.tickets, cost.side) == (300, 200)
