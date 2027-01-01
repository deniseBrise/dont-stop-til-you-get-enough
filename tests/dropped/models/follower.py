"""Plays the numbers of the last draw it knows, without describing its law."""

import numpy as np

from dontstop.catalog.model import Model


class Follower(Model):
    key = "fake-follower"
    name = "Suiveur fictif"
    VERSION = 1

    def supports(self, game):
        return None

    def parameters(self, game):
        return ()

    def tickets(self, form, parameters, context, count, rng):
        last = [1, 2]
        if len(context.history):
            last = sorted(context.history["balls"][-1].tolist())
        return np.tile(np.array(last), (count, 1))

    def cost_hint(self):
        return 0.0001
