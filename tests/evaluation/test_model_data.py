"""What a model can keep, and what it can read again, without ever reading the future."""

import numpy as np
import pytest

from dontstop.catalog.choices import Form
from dontstop.evaluation.calls import CallError, ask_tickets
from dontstop.evaluation.model_data import ModelDataTable
from dontstop.evaluation.passes import Passage
from dontstop.evaluation.timeline import Timeline
from dontstop.storage import ids
from dontstop.storage.database import Database
from tests.fakes import BALLS, FakeGame, FakeModel, fake_history

PAIR = Form((BALLS,), (2,))
TEST = ids.new()
game = FakeGame()


@pytest.fixture
def table(tmp_path):
    database = Database(tmp_path / "fake.sqlite3")
    yield ModelDataTable(database)
    database.close()


def real(count=30, **options):
    return Timeline.real(game.key, fake_history(count, **options))


def made_up(seed=5, number=0):
    return Timeline.made_up(game.key, fake_history(30, seed=seed), seed, number)


def play(table, model, index, line=None, passage=None):
    """Call the model for one draw, and keep what it stored, as a test does."""
    line = line or real()
    view = table.view(model, line, index)
    passage = passage or Passage(ids.new(), 1, 77)
    tickets = ask_tickets(model, game, PAIR, {}, 1, passage, line, index, TEST, view)
    table.save(view.pending)
    return tickets


class Slow(FakeModel):
    """Keeps a long computation under the draw it plays."""

    key = "fake-slow"
    fingerprint = "aaaa"
    computed = 0

    def tickets(self, form, parameters, context, count, rng):
        if context.data.get(context.draw, "work") is None:
            type(self).computed += 1
            context.data.put(context.draw, "work", np.arange(3))
        return super().tickets(form, parameters, context, count, rng)


class Hoarder(FakeModel):
    """Keeps every draw it sees, and notes what it finds again."""

    key = "fake-hoarder"
    fingerprint = "bbbb"
    shelf = TEST

    def __init__(self):
        self.found = []

    def tickets(self, form, parameters, context, count, rng):
        self.found.append(context.data.get(self.shelf, "seen"))
        context.data.put(self.shelf, "seen", context.history["balls"].tolist())
        return super().tickets(form, parameters, context, count, rng)


def test_a_computation_is_read_again_by_another_pass(table):
    Slow.computed = 0

    play(table, Slow(), 12)
    play(table, Slow(), 12)

    assert Slow.computed == 1


def test_a_computation_is_read_again_after_a_restart(table, tmp_path):
    Slow.computed = 0
    play(table, Slow(), 12)

    reopened = Database(tmp_path / "fake.sqlite3")
    play(ModelDataTable(reopened), Slow(), 12)

    assert Slow.computed == 1
    reopened.close()


def test_nothing_from_a_later_draw_is_given_back(table):
    hoarder = Hoarder()

    play(table, hoarder, 25)
    play(table, hoarder, 10)

    assert hoarder.found == [None, None]


def test_what_was_kept_at_an_earlier_draw_is_given_back(table):
    hoarder = Hoarder()

    for index in (3, 7, 9):
        play(table, hoarder, index)

    assert [None if found is None else len(found) for found in hoarder.found] == [None, 3, 7]


def test_the_latest_draw_wins_whatever_the_order_of_the_calls(table):
    hoarder = Hoarder()

    for index in (7, 3, 9):
        play(table, hoarder, index)

    assert len(hoarder.found[-1]) == 7


def test_made_up_histories_and_the_real_one_share_nothing(table):
    hoarder = Hoarder()

    play(table, hoarder, 5, made_up(number=0))
    play(table, hoarder, 9, real())
    play(table, hoarder, 9, made_up(number=1))

    assert hoarder.found == [None, None, None]


def test_even_the_first_draw_of_two_histories_share_nothing(table):
    hoarder = Hoarder()

    play(table, hoarder, 0, made_up(number=0))
    play(table, hoarder, 1, real())

    assert hoarder.found == [None, None]


def test_a_corrected_draw_hides_what_was_kept_after_it(table):
    hoarder = Hoarder()
    for index in (5, 15):
        play(table, hoarder, index)
    corrected = fake_history(30)
    corrected["balls"][10] = [1, 2] if corrected["balls"][10].tolist() != [1, 2] else [3, 4]

    play(table, hoarder, 20, Timeline.real(game.key, corrected))

    assert len(hoarder.found[-1]) == 5


def test_an_interrupted_call_keeps_nothing(table):
    class Breaks(Hoarder):
        def tickets(self, *args):
            super().tickets(*args)
            raise RuntimeError("fictional")

    line, model = real(), Breaks()
    view = table.view(model, line, 5)
    with pytest.raises(CallError):
        ask_tickets(model, game, PAIR, {}, 1, Passage(ids.new(), 1, 7), line, 5, TEST, view)

    assert view.pending == []


@pytest.mark.parametrize("change", [{"fingerprint": "cccc"}, {"key": "fake-other"}])
def test_another_version_or_model_reads_nothing(table, change):
    play(table, Hoarder(), 5)
    other = type("Other", (Hoarder,), change)()

    play(table, other, 9)

    assert other.found == [None]


def test_typed_tickets_are_read_by_every_version(table):
    typed = [[1, 2], [3, 4]]
    with table.database.write() as connection:
        table.keep_typed(connection, "fake-hoarder", TEST, {"2": typed})
    for version in ("bbbb", "cccc"):
        model = type("Version", (Hoarder,), {"fingerprint": version})()
        for index in (0, 20):
            view = table.view(model, real(), index)
            assert view.get(TEST, "typed 2") == typed


def test_a_value_that_is_read_cannot_change_what_is_kept(table):
    view = table.view(Hoarder(), real(), 5)
    value = [1, 2]
    view.put(TEST, "list", value)
    value.append(3)
    view.get(TEST, "list").append(4)

    assert view.get(TEST, "list") == [1, 2]


def test_what_is_kept_while_predicting_serves_when_the_draw_is_known(table):
    hoarder, known = Hoarder(), real(20)
    future = known.with_next([known.draws.day(19) + _one_day()])

    play(table, hoarder, 20, future)
    play(table, hoarder, 20, real(30))

    assert len(hoarder.found[-1]) == 20


def _one_day():
    from datetime import timedelta

    return timedelta(days=1)
