"""Shortcuts to prepare a play in the tests of the engine."""

import numpy as np

from dontstop.catalog.laws import TicketLaw
from dontstop.evaluation.engine import RealTickets
from dontstop.evaluation.passes import derived_rng
from dontstop.evaluation.planning import GameTable, Planner
from dontstop.evaluation.tally import Tally
from dontstop.games.loto import Loto
from dontstop.models.fixed import FixedModel
from dontstop.models.random import RandomModel
from tests.games.loto_fakes import fake_draws, setting

loto = Loto()
NUMBERS = {"all": range(1, 50), "low": range(1, 32), "high": range(32, 50)}
_tables = {}


def play_of(history, choices, stake=330, game=loto, picked="all", typed=None):
    """Return the play of one setting with the random model, or with typed tickets."""
    key = game.key, type(game).__name__, id(history)
    table = _tables[key] = _tables.get(key) or GameTable(game, history)
    if typed is None:
        planner = Planner(
            game, RandomModel(), history, [choices], [{"numbers": picked}], None, table
        )
    else:
        form = game.form(choices).form.key
        planner = Planner(game, FixedModel(), history, [choices], [{}], {form: typed}, table)
    (play,) = planner.plays(stake * 100)
    return play


def loto_play(history, stake=330, picked="all", typed=None, **choices):
    return play_of(history, setting(**choices), stake, picked=picked, typed=typed)


def laws_of(play):
    """Return the law that the model declares for this play."""
    if play.typed is not None:
        return tuple(
            TicketLaw(
                tuple(
                    tuple(ticket[play.form.columns(pool)]) for pool in range(len(play.form.pools))
                )
            )
            for ticket in play.typed
        )
    allowed = [tuple(pool.numbers) for pool in play.form.pools]
    if len(play.form.pools) == 2:
        allowed[0] = tuple(NUMBERS[play.parameters["numbers"]])
    return (TicketLaw(tuple(allowed)),)


def passes(source, count, seed=1):
    return Tally.total([source.run(derived_rng(seed, number)) for number in range(count)])


def loto_history(count=60, seed=4):
    """Fictional varied draws, whose two best ranks pay little to keep averages steady."""
    base = fake_draws(ranks=[900_000, 300_000, 100_000, 50_000, 5_000, 2_000, 1_000, 500, 220])
    return loto.redraw(base.take(slice(0, 1)), count, np.random.default_rng(seed))


def real_passes(game, play, history, numbers):
    """Play passes with real tickets, picked as the random model does, and add them up."""
    source = RealTickets(game, play, history)

    def ask(number, count):
        if play.typed is not None:
            return np.tile(np.array(play.typed[:count], dtype=np.uint8), (len(history), 1, 1))
        rng = derived_rng(99, number, count)
        size = len(history) * count
        picked = RandomModel().tickets(play.form, play.parameters, None, size, rng)
        return picked.astype(np.uint8).reshape(len(history), count, play.form.width)

    return Tally.total(
        source.run(
            ask(number, play.count),
            ask(number, play.count + 1) if play.extra else None,
            derived_rng(7, number),
        )
        for number in numbers
    )


def real_pass(game, play, history, number):
    return real_passes(game, play, history, [number])
