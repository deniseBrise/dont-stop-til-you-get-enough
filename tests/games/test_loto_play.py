"""Tickets, prices and winnings of the Loto, on fictional draws."""

import itertools
import math
from datetime import date

import numpy as np
import pytest

from dontstop.catalog.game import check_parameters
from dontstop.catalog.laws import TicketLaw
from dontstop.catalog.rules import UnknownRulesError
from dontstop.games.loto import Loto
from tests.games.loto_fakes import RANKS, SECOND, MiniLoto, fake_draws, setting

DAY = date(2026, 12, 28)
loto = Loto()


def pay(ticket, draws, **choices):
    numbers, chances = ticket
    choices = setting(**choices)
    if len(numbers) > 5 or len(chances) > 1:
        choices |= {"multiple": "yes", "numbers": len(numbers), "chances": len(chances)}
    tickets = np.array([[[*numbers, *chances]]], dtype=np.uint8)
    return int(loto.payout(choices, tickets, draws)[0][0, 0])


# Prices


@pytest.mark.parametrize(
    ("choices", "tickets", "side"),
    [
        ({}, 220, 0),
        ({"second_draw": "yes"}, 300, 0),
        ({"tickets": 100}, 22_000, 0),
        ({"numbers": 7, "chances": 2}, 9_240, 0),
        ({"numbers": 7, "chances": 4}, 18_480, 0),
        ({"numbers": 6, "chances": 3, "second_draw": "yes"}, 3_960 + 480, 0),
        ({"numero7": "2+"}, 220, 400),
        ({"numero7": "1&2+", "tickets": 10}, 2_200, 500),
    ],
)
def test_the_price_of_a_draw(choices, tickets, side):
    assert loto.cost(setting(**choices), DAY) == (tickets, side)


@pytest.mark.parametrize("day", [date(2019, 11, 5), date(2027, 10, 4)])
def test_a_day_outside_the_known_rules_has_no_price(day):
    with pytest.raises(UnknownRulesError):
        loto.cost(setting(), day)


def test_seven_numbers_and_two_chance_numbers_are_worth_42_combinations():
    plan = loto.form(setting(numbers=7, chances=2, tickets=5))

    assert (plan.form.counts, plan.count, plan.combinations) == ((7, 2), 5, 42)


def test_the_allowed_multiple_tickets_are_those_of_the_rules():
    allowed = {
        (numbers, chances)
        for numbers in range(5, 10)
        for chances in range(1, 11)
        if (numbers, chances) != (5, 1)
        and loto.is_allowed(setting(numbers=numbers, chances=chances))
    }

    assert allowed == {
        *((5, chances) for chances in range(2, 11)),
        *((6, chances) for chances in range(1, 11)),
        *((7, chances) for chances in range(1, 9)),
        *((8, chances) for chances in range(1, 4)),
        (9, 1),
    }


def test_the_leftover_stake_buys_simple_tickets_with_the_second_draw_but_no_numero7():
    assert loto.filler(setting(second_draw="yes", numero7="2+"))(DAY) == 300
    assert loto.filler(setting())(DAY) == 220


def test_a_multiple_ticket_leaves_the_rest_of_the_stake_unplayed():
    assert loto.filler(setting(numbers=7, chances=1)) is None


# Options


def ticked(parameters, **changes):
    return {line.key: [value.key for value in line.values] for line in parameters} | changes


def test_the_options_are_well_formed():
    check_parameters(loto.parameters())


def test_the_proposed_values():
    lines = ticked(loto.parameters())

    assert list(lines) == ["second_draw", "numero7", "multiple", "numbers", "chances", "tickets"]
    assert len(lines["numero7"]) == 15
    assert lines["numbers"] == [5, 6, 7, 8, 9]
    assert lines["chances"] == list(range(1, 11))
    assert lines["tickets"] == [1, 2, 5, 10, 30, 100]


def test_the_values_ticked_at_first_give_eight_settings():
    first = {line.key: line.checked for line in loto.parameters()}

    assert first["numero7"] == ("none", "1+")
    assert (first["numbers"], first["chances"]) == ((7,), (1,))
    assert len(loto.settings(first).settings) == 8


def test_every_value_ticked():
    found = loto.settings(ticked(loto.parameters()))
    allowed = [item for item in found.settings if loto.is_allowed(item)]

    # 180 settings of simple tickets, and 31 kinds of multiple tickets.
    assert len(allowed) == 180 + 31 * 180


def test_five_numbers_and_one_chance_number_are_not_a_multiple_ticket():
    only = {
        "second_draw": ["no"],
        "numero7": ["none"],
        "multiple": ["yes"],
        "numbers": [5],
        "chances": [1],
        "tickets": [1],
    }

    found = loto.settings(only)

    assert found.settings == []
    assert "grille simple" in found.removed[0][1]


def test_simple_and_multiple_tickets_together():
    both = {
        "second_draw": ["no"],
        "numero7": ["none"],
        "multiple": ["no", "yes"],
        "numbers": [7],
        "chances": [1, 2],
        "tickets": [1],
    }

    assert len(loto.settings(both).settings) == 3


# Winnings


@pytest.mark.parametrize(
    ("numbers", "chance", "rank"),
    [
        ((1, 2, 3, 4, 5), 1, 1),
        ((1, 2, 3, 4, 5), 2, 2),
        ((1, 2, 3, 4, 9), 1, 3),
        ((1, 2, 3, 4, 9), 2, 4),
        ((1, 2, 3, 8, 9), 1, 5),
        ((1, 2, 3, 8, 9), 2, 6),
        ((1, 2, 7, 8, 9), 1, 7),
        ((1, 2, 7, 8, 9), 2, 8),
        ((1, 6, 7, 8, 9), 1, 9),
        ((6, 7, 8, 9, 10), 1, 9),
        ((1, 6, 7, 8, 9), 2, None),
        ((6, 7, 8, 9, 10), 2, None),
    ],
)
def test_a_combination_is_paid_at_its_highest_rank(numbers, chance, rank):
    expected = RANKS[rank - 1] if rank else 0

    assert pay((numbers, (chance,)), fake_draws()) == expected


def test_a_multiple_ticket_adds_up_its_combinations():
    won = pay(((1, 2, 3, 4, 9, 10), (2,)), fake_draws())

    assert won == 2 * RANKS[3] + 4 * RANKS[5]


@pytest.mark.parametrize(("good", "rank"), [(5, 1), (4, 2), (3, 3), (2, 4), (1, None), (0, None)])
def test_the_second_draw_is_added_to_the_main_one(good, rank):
    draws = fake_draws(numbers=(40, 41, 42, 43, 44), chance=1, second=(1, 2, 3, 4, 5))
    ticket = ((*range(1, good + 1), *range(20, 25 - good)), (1,))
    main = RANKS[8]

    assert pay(ticket, draws) == main
    assert pay(ticket, draws, second_draw="yes") == main + (SECOND[rank - 1] if rank else 0)


def test_the_part_of_the_first_rank_is_given_apart():
    tickets = np.array([[[1, 2, 3, 4, 5, 9, 1]]], dtype=np.uint8)

    _, first_rank = loto.payout(setting(numbers=6, chances=1), tickets, fake_draws())

    assert first_rank[0, 0] == RANKS[0]


def brute_force(numbers, chances, draws, second_draw):
    """Pay every simple combination of a ticket one by one, straight from the rules."""
    drawn, chance = set(draws["numbers"][0].tolist()), int(draws["chance"][0, 0])
    second = set(draws["second"][0].tolist())
    table = {(5, 1): 1, (5, 0): 2, (4, 1): 3, (4, 0): 4, (3, 1): 5, (3, 0): 6, (2, 1): 7, (2, 0): 8}
    table |= {(1, 1): 9, (0, 1): 9}
    total = 0
    for combination in itertools.combinations(numbers, 5):
        for one in chances:
            rank = table.get((len(drawn & set(combination)), int(one == chance)))
            total += RANKS[rank - 1] if rank else 0
        good = len(second & set(combination))
        if second_draw == "yes" and good >= 2:
            total += SECOND[5 - good]
    return total


@pytest.mark.parametrize("second_draw", ["no", "yes"])
@pytest.mark.parametrize("counts", [(5, 1), (5, 2), (6, 1), (6, 2), (7, 1)])
@pytest.mark.parametrize("allowed", [range(1, 9), range(2, 9)])
def test_the_law_of_a_ticket_matches_a_full_enumeration(second_draw, counts, allowed):
    mini = MiniLoto()
    draws = fake_draws(numbers=(1, 2, 3, 5, 8), chance=3, second=(2, 3, 4, 6, 8))
    choices = setting(second_draw=second_draw)
    if counts != (5, 1):
        choices |= {"multiple": "yes", "numbers": counts[0], "chances": counts[1]}
    every = [
        (numbers, chances)
        for numbers in itertools.combinations(allowed, counts[0])
        for chances in itertools.combinations(range(1, 4), counts[1])
    ]
    expected = [brute_force(*ticket, draws, second_draw) for ticket in every]

    tickets = np.array([[[*numbers, *chances] for numbers, chances in every]], dtype=np.uint8)
    law = mini.outcome_law(choices, TicketLaw((tuple(allowed), (1, 2, 3))), draws)

    assert mini.payout(choices, tickets, draws)[0][0].tolist() == expected
    for amount in {*expected, *law.amounts[0].tolist()} - {0}:
        probability = law.probabilities[0][law.amounts[0] == amount].sum()
        assert probability == pytest.approx(expected.count(amount) / len(every), abs=1e-12)
        above = mini.win_probability(choices, TicketLaw((tuple(allowed), (1, 2, 3))), draws, amount)
        share = sum(won >= amount for won in expected) / len(every)
        assert above[0] == pytest.approx(share, abs=1e-12)


def test_the_law_of_a_typed_ticket_leaves_one_outcome():
    law = loto.outcome_law(setting(), TicketLaw(((1, 2, 3, 8, 9), (1,))), fake_draws())

    kept = law.probabilities[0] > 0
    assert law.probabilities[0][kept].tolist() == [1.0]
    assert law.amounts[0][kept].tolist() == [RANKS[4]]


def test_good_numbers_are_told_apart_for_each_draw_of_the_day():
    draws = fake_draws(numbers=(1, 2, 3, 4, 5), chance=7, second=(5, 6, 7, 8, 9))
    ticket = np.array([1, 5, 9, 20, 30, 7])

    main, second = loto.matches(setting(second_draw="yes"), ticket, draws, 0)

    assert main.good == {"numbers": [1, 5], "chance": [7]}
    assert second.good == {"numbers": [5, 9]}
    assert second.drawn == {"numbers": [5, 6, 7, 8, 9]}
    assert len(loto.matches(setting(), ticket, draws, 0)) == 1


# Jackpot

COMBINATIONS = 19_068_840
ANY = TicketLaw((tuple(range(1, 50)), tuple(range(1, 11))))
HIGH = TicketLaw((tuple(range(32, 50)), tuple(range(1, 11))))


def jackpot(tickets, draws=None, **choices):
    return loto.jackpot_probability(setting(**choices), tickets, draws or fake_draws())[0]


def test_all_numbers_have_the_same_chance_of_jackpot():
    assert jackpot((ANY, 1)) == pytest.approx(1 / COMBINATIONS)
    assert jackpot((HIGH, 1)) == pytest.approx(1 / COMBINATIONS)


def test_a_multiple_ticket_has_the_chances_of_its_combinations():
    assert jackpot((ANY, 1), numbers=7, chances=1) == pytest.approx(21 / COMBINATIONS)


def test_the_same_ticket_played_ten_times_counts_once():
    same = np.tile(np.array([3, 9, 27, 31, 48, 5], dtype=np.uint8), (1, 10, 1))

    assert jackpot(same) == pytest.approx(1 / COMBINATIONS)


def test_multiple_tickets_that_overlap_count_their_different_combinations():
    tickets = np.array([[[1, 2, 3, 4, 5, 6, 7], [1, 2, 3, 4, 5, 9, 7], [1, 2, 3, 4, 5, 6, 8]]])

    # 6 combinations each; the first two share 1, 2, 3, 4, 5 with the Chance number 7.
    assert jackpot(tickets, numbers=6, chances=1) == pytest.approx(17 / COMBINATIONS)


def test_random_tickets_can_repeat_a_combination():
    size = math.comb(18, 5) * 10
    expected = size * (1 - (1 - 1 / size) ** 100) / COMBINATIONS

    assert jackpot((HIGH, 100)) == pytest.approx(expected)
    assert jackpot((HIGH, 100)) < 100 / COMBINATIONS


def test_a_shared_first_rank_below_a_million_is_not_a_jackpot():
    assert jackpot((ANY, 1), fake_draws(ranks=[99_999_999, *RANKS[1:]])) == 0


def test_the_second_draw_counts_when_it_pays_a_million():
    rich = fake_draws(second_ranks=[100_000_000, *SECOND[1:]])
    both = 1 - (1 - 1 / COMBINATIONS) * (1 - 1 / 1_906_884)

    assert jackpot((ANY, 1), rich, second_draw="yes") == pytest.approx(both)
    assert jackpot((ANY, 1), rich) == pytest.approx(1 / COMBINATIONS)


# Contract


def test_cost_winnings_and_jackpot_can_be_computed_for_every_allowed_setting():
    draws = fake_draws()
    for choices in loto.settings(ticked(loto.parameters(), tickets=[1])).settings:
        if not loto.is_allowed(choices):
            continue
        form = loto.form(choices).form
        ticket = np.array([[[*range(1, form.counts[0] + 1), *range(1, form.counts[1] + 1)]]])
        assert sum(loto.cost(choices, DAY)) > 0
        assert loto.payout(choices, ticket, draws)[0][0, 0] >= RANKS[0]
        assert loto.outcome_law(choices, ANY, draws).probabilities.sum() <= 1
        assert loto.jackpot_probability(choices, (ANY, 1), draws)[0] > 0
        assert loto.side_law(choices, 1, draws)


def test_the_ways_to_play_left_out_are_explained():
    texts = " ".join(f"{note.title} {note.text}" for note in loto.notes() if note.place == "help")

    for words in ("Jeu en groupe", "Packs MultiChances", "même forme", "testé séparément"):
        assert words in texts


def test_the_mentions_shown_with_results():
    shown = lambda choices: " ".join(  # noqa: E731
        note.text for note in loto.notes() if note.place == "results" and note.concerns(choices)
    )

    assert "estimé" in shown(setting())
    assert "promotions" not in shown(setting())
    assert "promotions" in shown(setting(second_draw="yes"))


def test_numero7_cannot_be_predicted():
    assert loto.unpredictable(setting()) is None
    assert "FDJ" in loto.unpredictable(setting(numero7="1"))


def test_the_help_of_multiple_tickets():
    help_text = next(line.help for line in loto.parameters() if line.key == "multiple")

    assert "21 grilles simples" in help_text
    assert "au moins 3 numéros en commun" in help_text
