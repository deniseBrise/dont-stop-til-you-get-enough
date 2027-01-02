"""Plays the tickets typed by the user, as the fixed model does, without describing its law."""

import numpy as np

from dontstop.catalog.model import Model, typed_name


class Copied(Model):
    key = "fake-copied"
    name = "Recopieur fictif"
    VERSION = 1
    typed_tickets = True

    def supports(self, game):
        return None

    def parameters(self, game):
        return ()

    def tickets(self, form, parameters, context, count, rng):
        return np.array(context.data.get(context.test, typed_name(form))[:count])

    def cost_hint(self):
        return 0.0001
