"""The check of a model before its first test, on fictional models."""

import numpy as np
import pytest

from dontstop.catalog.discovery import load_model
from dontstop.evaluation.modelcheck import (
    COMPARED,
    ModelCheck,
    fictional_histories,
    law_problem,
)
from dontstop.models.random import RandomModel
from tests.evaluation.checked_models import ACCEPTED, FRAGILE, REFUSED
from tests.evaluation.plays import loto, loto_history
from tests.games.loto_fakes import setting

SIMPLE = loto.form(setting()).form
MULTIPLE = loto.form(setting(numbers=7, chances=2)).form
HISTORY = loto_history(300)
SPEEDS = ({"speed": 1}, {"speed": 2})


def load(source):
    return load_model("tests.fake_models", "checked", "checked.py", source)


def check(source, form=SIMPLE, parameters=None, draws=None, typed=None):
    """Check a model. A fresh copy of its file stands for a new process."""
    checked = ModelCheck(
        game=loto,
        model=load(source),
        form=form,
        parameters=parameters or SPEEDS[0],
        other_forms=(MULTIPLE,) if form is SIMPLE else (SIMPLE,),
        other_parameters=SPEEDS,
        histories=fictional_histories(loto, HISTORY),
        typed=typed or {},
        fresh=lambda question: question.answer(load(source)),
    )
    return checked.problem(draws or range(COMPARED))


@pytest.mark.parametrize("name", REFUSED)
def test_a_cheating_model_is_refused(name):
    assert check(REFUSED[name]) is not None


@pytest.mark.parametrize("name", ACCEPTED)
def test_a_careful_model_is_accepted(name):
    typed = {SIMPLE.key: [[1, 2, 3, 4, 5, 6]], MULTIPLE.key: [[1, 2, 3, 4, 5, 6, 7, 8, 9]]}

    assert check(ACCEPTED[name], typed=typed) is None


def test_the_reason_tells_what_is_wrong():
    assert "appels précédents" in check(REFUSED["remembers the draws it receives"])
    assert "loi" in check(REFUSED["says uniform but plays all even or all odd"])


def test_other_parameters_that_fail_do_not_count_against_these():
    assert check(FRAGILE, parameters=SPEEDS[0]) is None


def test_the_fictional_history_is_as_long_as_the_real_one_and_at_least_1000_draws():
    first, second = fictional_histories(loto, HISTORY)

    assert len(first) == len(second) == 1000
    assert first.ids == second.ids
    assert (first.draws["numbers"] != second.draws["numbers"]).any()
    assert len(fictional_histories(loto, loto_history(1_200))[0]) == 1_200


@pytest.mark.parametrize("numbers", ["all", "low", "high"])
@pytest.mark.parametrize("counts", [(5, 1), (5, 10), (6, 4), (7, 8), (8, 3), (9, 1)])
def test_the_law_of_the_random_model_is_always_accepted(numbers, counts):
    """Every kind of ticket of the Loto, with each range, many times over."""
    model, parameters = RandomModel(), {"numbers": numbers}
    choices = setting()
    if counts != (5, 1):
        choices = setting(numbers=counts[0], chances=counts[1])
    form = loto.form(choices).form
    law = model.ticket_law(form, parameters, None)
    for seed in range(6):
        rng = np.random.default_rng([seed, *counts])
        tickets = [model.tickets(form, parameters, None, 20, rng) for _ in range(50)]

        assert law_problem(form, tickets, [law] * 50) is None


def test_a_range_that_is_not_the_declared_one_is_noticed():
    model = RandomModel()
    law = model.ticket_law(SIMPLE, {"numbers": "all"}, None)
    rng = np.random.default_rng(1)
    tickets = [model.tickets(SIMPLE, {"numbers": "low"}, None, 20, rng) for _ in range(50)]

    assert law_problem(SIMPLE, tickets, [law] * 50) is not None
