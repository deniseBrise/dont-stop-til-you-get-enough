"""The fixed ticket model, and the versions of the models that come with the app."""

import numpy as np

from dontstop.catalog.discovery import fingerprint, read_source
from dontstop.catalog.model import typed_name
from dontstop.evaluation.calls import ask_law, ask_tickets
from dontstop.evaluation.passes import Passage
from dontstop.evaluation.timeline import Timeline
from dontstop.evaluation.trusted import TRUSTED
from dontstop.games.loto import Loto
from dontstop.models import fixed, random
from dontstop.models.fixed import FixedModel
from dontstop.storage import ids
from tests.fakes import MemoryData
from tests.games.loto_fakes import fake_draws, setting

loto, model = Loto(), FixedModel()
SIMPLE = loto.form(setting()).form
MULTIPLE = loto.form(setting(numbers=7, chances=1)).form
TEST = ids.new()
TYPED = [[1, 2, 3, 4, 5, 6], [7, 8, 9, 10, 11, 1], [20, 21, 22, 23, 24, 9]]


def view(line, index=4):
    data = MemoryData()
    data.typed[TEST, typed_name(SIMPLE)] = TYPED
    data.typed[TEST, typed_name(MULTIPLE)] = [[1, 2, 3, 4, 5, 6, 7, 8]]
    return data.view(model, line, index)


def ask(count, form=SIMPLE, index=4, number=1):
    line = Timeline.real("loto", fake_draws(count=10))
    passage = Passage(ids.new(), number, number)
    return ask_tickets(model, loto, form, {}, count, passage, line, index, TEST, view(line))


def test_the_first_typed_tickets_are_played_at_every_draw():
    for index, number in ((0, 1), (9, 2)):
        assert ask(1, index=index, number=number).tolist() == TYPED[:1]
        assert ask(3, index=index, number=number).tolist() == TYPED


def test_each_form_has_its_own_tickets():
    assert ask(1, MULTIPLE).tolist() == [[1, 2, 3, 4, 5, 6, 7, 8]]


def test_its_law_leaves_one_choice_per_ticket():
    line = Timeline.real("loto", fake_draws(count=10))

    laws = ask_law(model, loto, SIMPLE, {}, line, 0, TEST, view(line))

    assert [law.allowed for law in laws] == [(tuple(t[:5]), (t[5],)) for t in TYPED]
    won = loto.payout(setting(), np.array([TYPED[:1]]), fake_draws())[0][0, 0]
    law = loto.outcome_law(setting(), laws[0], fake_draws())
    assert (law.amounts * law.probabilities).sum() == won


def test_it_has_no_parameter_and_plays_any_game():
    assert model.parameters(loto) == ()
    assert model.supports(loto) is None
    assert model.typed_tickets


def test_the_models_of_the_app_are_the_ones_the_project_has_checked():
    """After a change to one of them, run the model checks again, then note its new print."""
    for module, key in ((random, "random"), (fixed, "fixed")):
        from pathlib import Path

        assert TRUSTED[key] == fingerprint(read_source(Path(module.__file__))), key
