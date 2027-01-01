"""Picks every ticket at random. What it wins can be worked out exactly."""

import numpy as np

from dontstop.catalog.choices import Parameter, Value
from dontstop.catalog.laws import TicketLaw
from dontstop.catalog.model import Model

LAST_DAY_OF_A_MONTH = 31


class RandomModel(Model):
    key = "random"
    name = "Aléatoire"
    VERSION = 1
    help = "Choisit chaque grille au hasard, sans regarder les tirages passés."
    law_depends_on_history = False

    def supports(self, game):
        return None

    def parameters(self, game):
        form = game.largest_form
        pool, needed = form.pools[0], form.counts[0]
        low = f"{pool.low} à {LAST_DAY_OF_A_MONTH}"
        high = f"{LAST_DAY_OF_A_MONTH + 1} à {pool.high}"
        values = [Value("all", "tous", short="")]
        if pool.low + needed <= LAST_DAY_OF_A_MONTH + 1 < pool.high + 1:
            values.append(Value("low", low, short=f"numéros {low}"))
            if pool.high - LAST_DAY_OF_A_MONTH >= needed:
                values.append(Value("high", high, short=f"numéros {high}"))
        return (
            Parameter(
                "numbers",
                "Numéros tirés par le modèle",
                tuple(values),
                ("all",),
                help="Les numéros parmi lesquels le modèle choisit. Ce n'est pas une option "
                "de la FDJ. Beaucoup de joueurs cochent des dates, donc les numéros 1 à 31 : "
                "les autres se partagent parfois entre moins de gagnants.",
            ),
        )

    def _allowed(self, form, parameters):
        """Numbers the model can pick in each pool. The range is only for the first one."""
        allowed = [np.array(pool.numbers) for pool in form.pools]
        if parameters["numbers"] == "low":
            allowed[0] = allowed[0][allowed[0] <= LAST_DAY_OF_A_MONTH]
        elif parameters["numbers"] == "high":
            allowed[0] = allowed[0][allowed[0] > LAST_DAY_OF_A_MONTH]
        return allowed

    def tickets(self, form, parameters, context, count, rng):
        allowed = self._allowed(form, parameters)
        # One row of random numbers per ticket: asking for more keeps the first tickets.
        draws = rng.random((count, sum(map(len, allowed))))
        tickets, start = [], 0
        for numbers, wanted in zip(allowed, form.counts, strict=True):
            order = draws[:, start : start + len(numbers)].argsort(axis=1)
            tickets.append(np.sort(numbers[order[:, :wanted]], axis=1))
            start += len(numbers)
        return np.hstack(tickets)

    def cost_hint(self):
        return 0.0001

    def ticket_law(self, form, parameters, context):
        allowed = self._allowed(form, parameters)
        return TicketLaw(tuple(tuple(numbers.tolist()) for numbers in allowed))
