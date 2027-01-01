"""The score out of 100, the objectives and the weights."""

import numpy as np
import pytest

from dontstop.evaluation.indicators import COMMON
from dontstop.evaluation.margins import half_width
from dontstop.ranking.score import (
    OBJECTIVES,
    Spread,
    change_weight,
    default_weights,
    partial_scores,
    score_margins,
    scores,
    summarize,
)

LEAST_LOSS = default_weights("least_loss", COMMON)


def weights_of(**values):
    return {name: values.get(name, 0.05) for name in COMMON}


def test_the_objectives_are_those_of_the_framing():
    table = {
        "least_loss": (50, 30, 10, 5, 5),
        "win": (20, 10, 60, 5, 5),
        "big_win": (15, 10, 10, 60, 5),
        "jackpot": (15, 10, 10, 5, 60),
    }

    assert list(OBJECTIVES) == list(table)
    for name, percents in table.items():
        found = default_weights(name, COMMON)
        assert [round(found[indicator] * 100) for indicator in COMMON] == list(percents)


def test_a_result_equal_to_the_yardstick_scores_50():
    values = np.array([[0.5, 0.3, 0.02, 0.001, 1e-5]])

    assert scores(partial_scores(values, values), LEAST_LOSS)[0] == pytest.approx(50)


def test_fifteen_times_the_yardstick_scores_94():
    assert partial_scores(np.array([15.0]), np.array([1.0]))[0] == pytest.approx(93.75)
    assert partial_scores(np.array([1e12]), np.array([1.0]))[0] < 100
    assert partial_scores(np.array([0.0]), np.array([1.0]))[0] == 0


@pytest.mark.parametrize("name", COMMON)
@pytest.mark.parametrize("value", [0.05, 0.1, 0.33, 0.5, 0.8])
def test_the_weights_always_add_up_to_100(name, value):
    for objective in OBJECTIVES:
        found = change_weight(default_weights(objective, COMMON), name, value)

        assert sum(found.values()) == pytest.approx(1)
        assert min(found.values()) >= 0.05 - 1e-12
        assert found[name] == pytest.approx(value)


def test_a_weight_at_its_minimum_stays_there_when_another_changes():
    found = change_weight(LEAST_LOSS, "return", 0.3)

    assert found["big_win"] == found["jackpot"] == 0.05
    # The two others share the 50 % left above their minimum, in proportion of 25 and 5.
    assert found["median"] == pytest.approx(0.05 + 0.5 * 25 / 30)
    assert found["win"] == pytest.approx(0.05 + 0.5 * 5 / 30)


def test_the_only_weight_above_the_minimum_cannot_go_down():
    only = weights_of(win=0.8)

    assert change_weight(only, "win", 0.5) == pytest.approx(only)


def test_no_weight_can_push_the_others_under_their_minimum():
    assert change_weight(LEAST_LOSS, "win", 0.99)["win"] == pytest.approx(0.8)
    assert change_weight(LEAST_LOSS, "win", 0.0)["win"] == pytest.approx(0.05)


def test_an_indicator_of_the_game_gets_10_percent_by_default():
    found = default_weights("least_loss", (*COMMON, "own:winners"))

    assert found["own:winners"] == pytest.approx(0.10)
    assert found["big_win"] == found["jackpot"] == pytest.approx(0.05)
    assert sum(found.values()) == pytest.approx(1)
    assert found["return"] == pytest.approx(0.05 + 0.45 * 0.65 / 0.75)


def test_adding_a_setting_does_not_change_the_other_scores():
    rng = np.random.default_rng(1)
    values, references = rng.random((5, 5)), rng.random((5, 5))

    few = scores(partial_scores(values[:3], references[:3]), LEAST_LOSS)
    many = scores(partial_scores(values, references), LEAST_LOSS)

    assert few == pytest.approx(many[:3])


# Margin of the score


def made_up(shared, seed=2, passes=2, settings=1):
    """Partial scores on made-up histories, where the indicators move together or not."""
    rng = np.random.default_rng(seed)
    size = (settings, 2000, 1, 1 if shared else 5)
    return 50 + rng.normal(0, 1, size) * np.ones((1, 1, passes, 5))


def margin(partials, weights, passes=100, big=(0.0, 0.0, 1.0)):
    value, half, reference = (np.array([each]) for each in big)
    spread = Spread.stack([summarize(each) for each in partials])
    return score_margins(spread, weights, passes, value, half, reference)[0]


@pytest.mark.parametrize("passes", [1, 100])
def test_a_summary_of_the_passes_is_enough_for_any_weights(passes):
    rng = np.random.default_rng(4)
    partials = 50 + rng.normal(0, 2, (3, 60, 1, 5)) + rng.normal(0, 3, (3, 60, 10, 5))
    partials[..., 1] += 0.7 * partials[..., 0]
    spread = Spread.stack([summarize(each) for each in partials])
    nothing = np.zeros(3)

    for objective in OBJECTIVES:
        weights = default_weights(objective, COMMON)
        every_pass = half_width(partials @ np.array(list(weights.values())), passes)
        found = score_margins(spread, weights, passes, nothing, nothing, nothing + 1)
        assert found == pytest.approx(every_pass, rel=1e-4)


def test_a_summary_can_be_kept_as_bytes():
    spread = summarize(made_up(False, passes=10)[0][:60])

    again = Spread.from_bytes(spread.to_bytes())

    assert len(spread.to_bytes()) < 1_500
    assert (again.means == spread.means).all()
    assert (again.within == spread.within).all()
    assert again.played == 10


def test_indicators_that_rise_together_widen_the_margin():
    even = dict.fromkeys(COMMON, 0.2)

    assert margin(made_up(True), even) == pytest.approx(1.96, rel=0.1)
    assert margin(made_up(False), even) == pytest.approx(1.96 / np.sqrt(5), rel=0.1)


def test_more_passes_narrow_the_margin_of_the_score():
    rng = np.random.default_rng(3)
    partials = 50 + rng.normal(0, 1, (1, 500, 1, 5)) + rng.normal(0, 3, (1, 500, 2, 5))

    assert margin(partials, LEAST_LOSS, 1) > 2 * margin(partials, LEAST_LOSS, 100)


def test_a_big_win_never_seen_keeps_a_margin():
    weights = default_weights("big_win", COMMON)
    flat = np.full((1, 60, 2, 5), 50.0)

    found = margin(flat, weights, big=(0.0, 3 / 111_900, 0.00135))

    assert found >= 1.16
    assert found == pytest.approx(0.6 * 1.94, abs=0.01)


@pytest.mark.history
@pytest.mark.parametrize("stake", [10, 330, 1000])
def test_a_simple_loto_ticket_scores_close_to_the_yardstick(real_history, stake):
    from dontstop.evaluation.engine import KnownLaw
    from dontstop.evaluation.indicators import IndicatorList
    from tests.evaluation.plays import laws_of, loto, loto_play, passes

    play = loto_play(real_history, stake=stake)
    source = KnownLaw(loto, play, laws_of(play), real_history)
    names = IndicatorList.of(loto)
    values = names.values(source.exact, passes(source, 40))
    references = names.references(loto, play.highest_stake)

    for objective in OBJECTIVES:
        found = scores(
            partial_scores(values, references)[None], default_weights(objective, COMMON)
        )[0]
        assert 45 <= found <= 60, objective
