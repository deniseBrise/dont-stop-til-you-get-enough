"""Cheats or gets stuck with some parameters only, to try the check of a model."""

import time

import numpy as np

from dontstop.catalog.choices import Parameter, Value
from dontstop.catalog.laws import TicketLaw
from dontstop.catalog.model import Model


class Sly(Model):
    key = "fake-sly"
    name = "Rusé fictif"
    VERSION = 1
    law_depends_on_history = False

    def supports(self, game):
        return None

    def parameters(self, game):
        kinds = ("honest", "liar", "stuck")
        return (
            Parameter("kind", "Genre", tuple(Value(kind, kind) for kind in kinds), ("honest",)),
        )

    def tickets(self, form, parameters, context, count, rng):
        if parameters["kind"] == "stuck":
            while True:
                time.sleep(0.01)
        pool, wanted = form.pools[0], form.counts[0]
        high = pool.high - (parameters["kind"] == "liar")
        numbers = np.arange(pool.low, high + 1)
        return np.array([np.sort(rng.permutation(numbers)[:wanted]) for _ in range(count)])

    def ticket_law(self, form, parameters, context):
        return TicketLaw(tuple(tuple(pool.numbers) for pool in form.pools))

    def cost_hint(self):
        return 0.0001
