"""Plays the tickets typed by the user, the same ones at every draw."""

from dontstop.catalog.laws import TicketLaw
from dontstop.catalog.model import Model, typed_name


class FixedModel(Model):
    key = "fixed"
    name = "Grille fixe"
    VERSION = 1
    help = "Joue à chaque tirage les grilles que vous saisissez, et aucune autre."
    typed_tickets = True
    law_depends_on_history = False

    def supports(self, game):
        return None

    def parameters(self, game):
        return ()

    def _typed(self, form, context):
        return context.data.get(context.test, typed_name(form)) or []

    def tickets(self, form, parameters, context, count, rng):
        return self._typed(form, context)[:count]

    def cost_hint(self):
        return 0.0001

    def ticket_law(self, form, parameters, context):
        return tuple(
            TicketLaw(tuple(tuple(ticket[form.columns(pool)]) for pool in range(len(form.pools))))
            for ticket in self._typed(form, context)
        )
