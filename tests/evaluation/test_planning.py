"""Stakes, draws per trial, leftover stake and identical settings."""

from datetime import date

import numpy as np
import pytest

from dontstop.catalog.game import Cost
from dontstop.catalog.rules import Schedule
from dontstop.evaluation.planning import GameTable, Planner, draw_costs
from dontstop.games.loto import Loto
from dontstop.models.fixed import FixedModel
from dontstop.models.random import RandomModel
from tests.fakes import FakeGame, fake_history
from tests.games.loto_fakes import fake_draws, setting

loto = Loto()
HISTORY = fake_draws(count=1119, day="2020-01-01")
ALL = {"numbers": "all"}


TABLES = {}


def planner(*settings, game=loto, model=None, parameters=(ALL,), history=HISTORY, typed=None):
    key = game.key, len(history)
    table = TABLES[key] = TABLES.get(key) or GameTable(game, history)
    model = model or RandomModel()
    return Planner(game, model, history, list(settings), list(parameters), typed, table)


def only(stake, choices, **options):
    """Return the only play of a setting at a stake in euros."""
    (play,) = planner(choices, **options).plays(stake * 100)
    return play


SIMPLE_100 = [[n // 45 + 1, n // 45 + 2, n // 45 + 3, n % 45 + 4, 49, 1] for n in range(100)]


@pytest.mark.parametrize(
    ("stake", "choices", "draws", "added", "real", "typed"),
    [
        (330, setting(second_draw="yes"), 110, 0, 33_000, False),
        (110, setting(), 50, 0, 11_000, False),
        (330, setting(tickets=100), 1, 50, 33_000, False),
        (1000, setting(tickets=100), 4, 54, 99_880, False),
        (330, setting(tickets=100), 1, 0, 22_000, True),
        (330, setting(numbers=7, chances=4), 1, 0, 18_480, False),
    ],
)
def test_draws_and_leftover_stake(stake, choices, draws, added, real, typed):
    options = {"model": FixedModel(), "parameters": ({},), "typed": {"5+1": SIMPLE_100}}
    play = only(stake, choices, **(options if typed else {}))

    assert play.draws == draws
    assert play.tickets_per_trial - choices["tickets"] * draws == added
    assert play.highest_stake == real


def test_the_first_draws_get_one_more_ticket():
    play = only(1000, setting(tickets=100))

    assert [play.count_at(offset) for offset in range(4)] == [114, 114, 113, 113]


def test_every_draw_gets_the_same_number_of_added_tickets_over_a_pass():
    play = only(1000, setting(tickets=100))
    size = len(HISTORY)
    received = np.zeros(size, dtype=int)
    for first in range(size):
        for offset in range(play.draws):
            received[(first + offset) % size] += play.count_at(offset) - 100

    assert set(received.tolist()) == {54}


def test_numero7_is_paid_once_per_draw_and_never_bought_with_the_rest():
    play = only(20, setting(numero7="2+&2+", tickets=1))

    # 8 € of Numéro7 and 5 simple tickets for 11 €.
    assert (play.draws, play.count, play.highest_stake) == (1, 5, 1_900)


def test_choices_that_play_the_same_thing_make_one_setting():
    ticked = [setting(numero7="2+&2+", tickets=count) for count in (1, 2, 5)]

    (play,) = planner(*ticked).plays(2_000)

    assert [choices["tickets"] for choices in play.choices] == [1, 2, 5]
    assert len(planner(*ticked).plays(33_000)) == 3


def test_a_setting_comes_with_the_choices_that_were_not_ticked():
    play = only(20, setting(numero7="2+&2+", tickets=2))

    assert [choices["tickets"] for choices in play.choices] == [1, 2, 5]


def test_an_identity_is_what_is_played():
    one, five = (setting(numero7="2+&2+", tickets=count) for count in (1, 5))

    assert only(20, one).id == only(20, five).id
    assert only(110, setting()).id == only(330, setting()).id
    others = {
        only(330, setting()).id,
        only(330, setting(second_draw="yes")).id,
        only(330, setting(tickets=10)).id,
        only(330, setting(), parameters=({"numbers": "low"},)).id,
        only(330, setting(tickets=100)).id,
        only(1000, setting(tickets=100)).id,
        only(330, setting(numbers=7, chances=1)).id,
    }
    assert len(others) == 7


def test_another_version_of_the_model_is_another_setting():
    changed = RandomModel()
    changed.fingerprint = "other"

    assert only(330, setting()).id != only(330, setting(), model=changed).id


def test_the_same_choices_in_a_derived_game_are_another_setting():
    class Derived(Loto):
        key = "fake-derived"

    assert only(330, setting()).id != only(330, setting(), game=Derived()).id


def typed(*tickets, count=None, stake=330):
    choices = setting(tickets=count or len(tickets))
    form = {"5+1": [list(ticket) for ticket in tickets]}
    return only(stake, choices, model=FixedModel(), parameters=({},), typed=form)


def test_the_order_of_typed_tickets_does_not_matter():
    a, b, c = (1, 2, 3, 4, 5, 6), (7, 8, 9, 10, 11, 1), (1, 2, 3, 4, 5, 7)

    assert typed(a, b).id == typed(b, a).id
    assert typed(a, b).id != typed(a, c).id
    # Two tickets are typed but only the first one is played.
    assert typed(a, b, count=1).id == typed(a, count=1).id


# Settings that cannot be played


def test_the_three_reasons_not_to_play_a_combination():
    found = planner(
        setting(numbers=9, chances=2),  # forbidden
        setting(numbers=9, chances=1, tickets=2),  # 554.40 €
        setting(),  # 2.20 €, so 4545 draws for 10,000 €
        setting(tickets=10),
    )

    assert [play.choices[0]["tickets"] for play in found.plays(1_000_000)] == [10, 2]
    assert found.removed([1_000_000]) == {"forbidden": 1, "expensive": 0, "long": 1}
    assert found.removed([33_000]) == {"forbidden": 1, "expensive": 1, "long": 0}


def test_a_combination_is_removed_only_if_no_stake_can_play_it():
    found = planner(setting(tickets=100), setting())

    assert found.removed([11_000, 33_000]) == {"forbidden": 0, "expensive": 0, "long": 0}
    assert found.count([11_000, 33_000]) == (2, 3)
    assert found.partly([11_000, 33_000]) == 1


@pytest.mark.parametrize(("stake", "playable"), [(330, 7_608), (1_000, 11_070), (10_000, 15_588)])
def test_every_setting_of_the_loto(stake, playable):
    choices = {line.key: [value.key for value in line.values] for line in loto.parameters()}
    parameters = [{"numbers": numbers} for numbers in ("all", "low", "high")]
    found = Planner(loto, RandomModel(), HISTORY, loto.settings(choices).settings, parameters, None)

    assert found.count([stake * 100]) == (playable, playable)


def test_simple_tickets_at_ten_euros():
    choices = {line.key: [value.key for value in line.values] for line in loto.parameters()}
    parameters = [{"numbers": numbers} for numbers in ("all", "low", "high")]
    simple = loto.settings(choices | {"multiple": ["no"]}).settings
    found = Planner(loto, RandomModel(), HISTORY, simple, parameters, None)

    assert sum(len(play.choices) for play in found.plays(1_000)) == 153
    assert found.count([1_000])[1] == 114


def test_the_settings_ticked_at_first():
    first = {line.key: line.checked for line in loto.parameters()}
    found = planner(*loto.settings(first).settings)

    assert found.count([11_000, 22_000, 33_000]) == (8, 24)


def test_whole_cents_never_lose_a_draw_to_rounding():
    found = planner(setting())

    for euros in range(11, 2_200, 11):
        assert found.plays(euros * 100)[0].draws == euros * 5 // 11


@pytest.mark.parametrize("stake", [999, 1_000_100, 1_050])
def test_stakes_are_whole_euros_from_10_to_10_000(stake):
    with pytest.raises(ValueError, match="mise"):
        planner(setting()).plays(stake)


# Prices that change


class Rising(FakeGame):
    key = "fake-rising"
    prices = Schedule((date(2020, 1, 1), 300), (date(2020, 2, 20), 350))


class Falling(FakeGame):
    key = "fake-falling"
    prices = Schedule((date(2020, 1, 1), 350), (date(2020, 2, 20), 300))


@pytest.mark.parametrize("game", [Rising(), Falling()])
def test_the_highest_price_sets_the_length_of_a_trial(game):
    history = fake_history(300)
    choices = {"bonus": "no", "tickets": 1}

    play = only(350, choices, game=game, model=RandomModel(), history=history)
    costs = draw_costs(game, play, history)

    assert play.draws == 100
    assert set(costs.base.tolist()) == {300, 350}
    assert play.highest_stake == 35_000


def test_a_price_that_never_applied_does_not_count():
    early = fake_history(40)  # up to 9 February, before the rise

    play = only(105, {"bonus": "no", "tickets": 1}, game=Rising(), history=early)

    # 35 draws at 3 €, and not 30 at 3.50 €.
    assert play.draws == 35


def test_the_added_tickets_follow_the_price_of_the_day():
    history = fake_history(300)
    game = Rising()

    play = only(10, {"bonus": "no", "tickets": 1}, game=game, history=history)
    costs = draw_costs(game, play, history)

    assert (play.draws, play.count, play.extra) == (2, 1, 0)
    assert costs.trial(play).max() == 700
    assert costs.trial(play).min() == 600


def test_side_games_are_priced_apart():
    class Side(FakeGame):
        def cost(self, setting, day):
            return Cost(300, 120)

    history = fake_history(300)
    play = only(100, {"bonus": "no", "tickets": 1}, game=Side(), history=history)
    costs = draw_costs(Side(), play, history)

    assert costs.side[0] == 120
    assert costs.base[0] == 300 * play.count + 120
