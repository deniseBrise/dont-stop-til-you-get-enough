"""Does not describe its law. A test can change what it does, even while it runs."""

import json
import os
import time
from pathlib import Path

import numpy as np

from dontstop.catalog.choices import Parameter, Value
from dontstop.catalog.model import Model


class Asked(Model):
    key = "fake-asked"
    name = "Interrogé fictif"
    VERSION = 1

    def supports(self, game):
        return None

    def parameters(self, game):
        kinds = ("calm", "wrong", "stuck", "dies")
        return (
            Parameter("kind", "Genre", tuple(Value(kind, kind) for kind in kinds), ("calm",)),
            Parameter("taste", "Goût", tuple(Value(n, str(n)) for n in range(5)), (0,)),
        )

    def tickets(self, form, parameters, context, count, rng):
        folder = Path(os.environ.get("FAKE_FOLDER", "/nowhere"))
        orders = folder / "orders.json"
        orders = json.loads(orders.read_text()) if orders.exists() else {}
        if orders.get("log"):
            with (folder / "calls.log").open("a") as file:
                file.write(f"{context.passage} {context.draw} {count}\n")
        time.sleep(orders.get("delay", 0))
        if len(context.history) >= orders.get("from", 0):
            if parameters["kind"] == "wrong":
                return np.ones((count, form.width), dtype=int)
            if parameters["kind"] == "stuck":
                while True:
                    time.sleep(0.01)
            if parameters["kind"] == "dies":
                os._exit(3)
        numbers = list(form.pools[0].numbers)
        rows = [np.sort(rng.permutation(numbers)[: form.counts[0]]) for _ in range(count)]
        return np.array(rows)

    def cost_hint(self):
        return 0.001
