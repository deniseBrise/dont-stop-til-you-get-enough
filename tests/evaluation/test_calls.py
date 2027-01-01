"""What a model receives when it is called, and what the engine accepts from it."""

from datetime import date

import numpy as np
import pytest

from dontstop.catalog.choices import Form
from dontstop.catalog.laws import TicketLaw
from dontstop.evaluation.calls import CallError, ask_law, ask_tickets
from dontstop.evaluation.passes import Passage, model_rng
from dontstop.evaluation.timeline import Timeline
from dontstop.storage import ids
from tests.fakes import BALLS, FakeGame, FakeModel, MemoryData, fake_history

PAIR = Form((BALLS,), (2,))
PASSAGE = Passage(ids.new(), 1, 1234)
TEST = ids.new()
game = FakeGame()


def timeline(count=30):
    return Timeline.real(game.key, fake_history(count))


def ask(model, index=10, count=3, passage=PASSAGE, history=None, form=PAIR):
    line = history or timeline()
    data = MemoryData().view(model, line, index)
    return ask_tickets(model, game, form, {}, count, passage, line, index, TEST, data)


class Spy(FakeModel):
    """Keeps everything it receives."""

    def __init__(self):
        self.seen = []

    def tickets(self, form, parameters, context, count, rng):
        self.seen.append(context)
        return super().tickets(form, parameters, context, count, rng)

    def ticket_law(self, form, parameters, context):
        self.seen.append(context)
        return TicketLaw((tuple(range(1, 7)),))


def test_a_model_only_sees_the_earlier_draws():
    spy, line = Spy(), timeline()

    ask(spy, index=10, history=line)

    (context,) = spy.seen
    assert len(context.history) == len(context.history_ids) == 10
    assert context.day == date(2020, 1, 11)
    assert context.history.day(9) == date(2020, 1, 10)
    assert context.draw == line.ids[10]
    assert context.draw not in context.history_ids
    for column in (context.history.days, *context.history.columns.values()):
        assert column.base is None


def test_the_first_draw_is_played_without_any_past():
    spy = Spy()

    ask(spy, index=0)

    assert len(spy.seen[0].history) == 0


def test_the_law_of_a_model_is_asked_with_the_earlier_draws_only():
    spy, line = Spy(), timeline()

    ask_law(spy, game, PAIR, {}, line, 10, TEST, MemoryData().view(spy, line, 10))

    (context,) = spy.seen
    assert len(context.history) == 10
    assert (context.passage, context.seed) == (None, None)


def test_a_law_said_to_ignore_the_history_receives_none():
    class Liar(Spy):
        law_depends_on_history = False

    spy, line = Liar(), timeline()

    ask_law(spy, game, PAIR, {}, line, 10, TEST, MemoryData().view(spy, line, 10))

    assert len(spy.seen[0].history) == 0


def test_a_model_that_changes_the_history_changes_it_for_nobody_else():
    class Vandal(FakeModel):
        def tickets(self, form, parameters, context, count, rng):
            context.history["balls"][:] = 0
            context.history.days[:] = np.datetime64("1999-01-01")
            return super().tickets(form, parameters, context, count, rng)

    line = timeline()
    ask(Vandal(), index=20, history=line)
    spy = Spy()
    ask(spy, index=20, history=line)

    assert (spy.seen[0].history["balls"] == fake_history(30)["balls"][:20]).all()


# Randomness


def test_a_pass_always_gets_the_same_tickets_for_a_draw():
    first = ask(FakeModel(), index=10)
    longer = ask(FakeModel(), index=10, history=timeline(200))

    assert (first == longer).all()


def test_another_pass_draw_form_or_game_changes_the_randomness():
    day = date(2020, 1, 11)
    numbers = {
        model_rng(seed, key, when, form).integers(2**60)
        for seed, key, when, form in (
            (1, "fake", day, PAIR),
            (2, "fake", day, PAIR),
            (1, "other", day, PAIR),
            (1, "fake", date(2020, 1, 12), PAIR),
            (1, "fake", 11, PAIR),
            (1, "fake", day, Form((BALLS,), (3,))),
        )
    }

    assert len(numbers) == 6


# Answers that are refused


@pytest.mark.parametrize(
    ("answer", "cause"),
    [
        (lambda count: np.tile([1, 1], (count, 1)), "grille invalide"),
        (lambda count: np.tile([1, 2, 3], (count, 1)), "grille invalide"),
        (lambda count: np.tile([1, 99], (count, 1)), "grille invalide"),
        (lambda count: np.tile([1, 2], (count - 1, 1)), "2 grilles au lieu de 3"),
        (lambda count: None, "grille invalide"),
        (lambda count: "x", "grille invalide"),
        (lambda count: 1 / 0, "ZeroDivisionError"),
    ],
)
def test_a_wrong_answer_names_the_model_and_the_cause(answer, cause):
    class Wrong(FakeModel):
        name = "Maladroit fictif"

        def tickets(self, form, parameters, context, count, rng):
            return answer(count)

    with pytest.raises(CallError) as failure:
        ask(Wrong())

    assert "Maladroit fictif" in str(failure.value)
    assert cause in str(failure.value) + failure.value.detail
    assert failure.value.culprit == "model"


def test_the_numbers_of_a_ticket_are_put_in_order():
    class Messy(FakeModel):
        def tickets(self, form, parameters, context, count, rng):
            return [[5, 2]] * count

    tickets = ask(Messy())

    assert tickets.tolist() == [[2, 5]] * 3
    assert tickets.dtype == np.uint8


@pytest.mark.parametrize(
    "law",
    [
        TicketLaw(((1, 1, 2),)),
        TicketLaw(((1, 99),)),
        TicketLaw(((1,),)),
        TicketLaw(((1, 2), (1, 2))),
        "uniform",
        (),
    ],
)
def test_a_wrong_law_is_refused(law):
    class Wrong(FakeModel):
        def ticket_law(self, form, parameters, context):
            return law

    line = timeline()
    with pytest.raises(CallError, match="loi"):
        ask_law(Wrong(), game, PAIR, {}, line, 3, TEST, MemoryData().view(Wrong(), line, 3))


def test_an_error_of_the_game_is_not_blamed_on_the_model():
    class Broken(FakeGame):
        name = "Jeu cassé fictif"

        def is_valid(self, tickets, form):
            raise RuntimeError("fictional")

    line = timeline()
    with pytest.raises(CallError) as failure:
        ask_tickets(
            FakeModel(),
            Broken(),
            PAIR,
            {},
            1,
            PASSAGE,
            line,
            3,
            TEST,
            MemoryData().view(FakeModel(), line, 3),
        )

    assert failure.value.culprit == "game"
    assert "Jeu cassé fictif" in str(failure.value)
