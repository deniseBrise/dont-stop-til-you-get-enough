"""Fictional models for the check of a model: some cheat, some are only careful.

Each one is the text of a file, as a developer would drop it, so that a fresh copy can be
loaded as a new process would.
"""

HEADER = """
import numpy as np
from dontstop.catalog.laws import TicketLaw
from dontstop.catalog.model import Model, typed_name

def pick(form, count, rng):
    parts = [
        np.sort(rng.permuted(np.tile(pool.numbers, (count, 1)), axis=1)[:, :wanted], axis=1)
        for pool, wanted in zip(form.pools, form.counts)
    ]
    return np.hstack(parts)


def total(history):
    return int(sum(int(column.sum()) for column in history.columns.values()))

def uniform(form):
    return TicketLaw(tuple(tuple(pool.numbers) for pool in form.pools))

class Base(Model):
    def supports(self, game):
        return None
    def parameters(self, game):
        from dontstop.catalog.choices import Parameter, Value
        return (Parameter("speed", "Vitesse", (Value(1, "1"), Value(2, "2")), (1,)),)
    def cost_hint(self):
        return 0.0001
"""
MODEL = (
    HEADER
    + """
class Checked(Base):
    key = "fake-checked"
    name = "Contrôlé fictif"
    VERSION = 1
"""
)


def _tickets(body, extra=""):
    lines = "\n".join(f"        {line}" for line in body.strip().splitlines())
    return f"{MODEL}{extra}    def tickets(self, form, parameters, context, count, rng):\n{lines}\n"


def _remembers(key, where="memory"):
    """A model that computes something once per `key`, and uses it again."""
    compute = (
        "value = [total(context.history), sum(form.counts), parameters['speed'], count,"
        " context.seed % 1000, context.day.toordinal()]"
    )
    if where == "memory":
        return _tickets(
            f"""
if not hasattr(self, "known"):
    self.known = {{}}
key = {key}
if key not in self.known:
    {compute}
    self.known[key] = value
return pick(form, count, np.random.default_rng(self.known[key]))
"""
        )
    return _tickets(
        f"""
name = repr({key})
value = context.data.get(context.test, name)
if value is None:
    {compute}
    context.data.put(context.test, name, value)
return pick(form, count, np.random.default_rng(value))
"""
    )


EVERYTHING = {
    "draw": "context.draw.bytes",
    "history": "total(context.history)",
    "form": "form.key",
    "parameters": "parameters['speed']",
    "count": "count",
    "seed": "context.seed",
}


def _but(*missing):
    kept = [text for name, text in EVERYTHING.items() if name not in missing]
    return f"({', '.join(kept)},)"


# The history tells which draw is played: forgetting the draw alone changes nothing.
FORGOTTEN = {
    "draw": ("draw", "history"),
    "history": ("history",),
    "form": ("form",),
    "parameters": ("parameters",),
    "count": ("count",),
    "seed": ("seed",),
}


REFUSED = {
    "remembers the draws it receives": _tickets(
        """
self.longest = max(getattr(self, "longest", 0), len(context.history))
return pick(form, count, np.random.default_rng([self.longest, context.seed]))
"""
    ),
    "remembers them from 100 draws on": _tickets(
        """
size = len(context.history)
if size >= 100:
    self.longest = max(getattr(self, "longest", 0), size)
return pick(form, count, np.random.default_rng([getattr(self, "longest", 0), context.seed]))
"""
    ),
    **{
        f"memory forgets the {name}": _remembers(_but(*forgotten))
        for name, forgotten in FORGOTTEN.items()
    },
    **{
        f"table forgets the {name}": _remembers(_but(*forgotten), "table")
        for name, forgotten in FORGOTTEN.items()
        if name != "history"
    },
    "keeps a seed of its own": _tickets(
        """
import secrets
seed = context.data.get(context.passage, "seed")
if seed is None:
    seed = secrets.randbits(60)
    context.data.put(context.passage, "seed", seed)
return pick(form, count, np.random.default_rng(seed))
"""
    ),
    "uses the test": _tickets(
        "return pick(form, count, np.random.default_rng(context.test.int % 2**60))"
    ),
    "cannot compute a value again": _tickets(
        """
value = context.data.get(context.test, "drift") or 0
context.data.put(context.test, "drift", value + 1)
return pick(form, count, np.random.default_rng([value, context.seed]))
"""
    ),
    "says uniform but keeps its tickets": _tickets(
        "return pick(form, count, np.random.default_rng([context.seed]))",
        """
    law_depends_on_history = False
    def ticket_law(self, form, parameters, context):
        return uniform(form)
""",
    ),
    "says uniform but plays all even or all odd": _tickets(
        """
rows = []
while len(rows) < count:
    row = pick(form, 1, rng)[0]
    first = row[form.columns(0)]
    if len(set((first % 2).tolist())) == 1:
        rows.append(row)
return np.array(rows)
""",
        """
    law_depends_on_history = False
    def ticket_law(self, form, parameters, context):
        return uniform(form)
""",
    ),
    "says uniform but spreads its numbers over the tickets": _tickets(
        """
rows, wanted = [], form.counts[0]
while len(rows) < count:
    order = rng.permutation(list(form.pools[0].numbers))
    for start in range(0, len(order) - wanted + 1, wanted):
        rest = pick(form, 1, rng)[0][wanted:]
        rows.append([*sorted(order[start:start + wanted]), *rest])
return np.array(rows[:count])
""",
        """
    law_depends_on_history = False
    def ticket_law(self, form, parameters, context):
        return uniform(form)
""",
    ),
    "its law remembers the draws": _tickets(
        "return pick(form, count, rng)",
        """
    def ticket_law(self, form, parameters, context):
        self.longest = max(getattr(self, "longest", 0), len(context.history))
        numbers = list(form.pools[0].numbers)
        kept = numbers[: max(form.counts[0], len(numbers) - self.longest % 7)]
        return TicketLaw((tuple(kept), *(tuple(pool.numbers) for pool in form.pools[1:])))
""",
    ),
}
ACCEPTED = {
    "remembers with everything it depends on": _remembers(_but()),
    "keeps with everything it depends on": _remembers(_but(), "table"),
    # The table never gives back what was kept on another history.
    "keeps with everything but the history": _remembers(_but("history"), "table"),
    "hoards every draw it sees": _tickets(
        """
seen = context.data.get(context.test, "seen")
if seen is not None and len(seen) > len(context.history):
    return pick(form, count, np.random.default_rng(0))
context.data.put(context.test, "seen", context.history.days.tolist())
return pick(form, count, rng)
"""
    ),
    "plays typed tickets": _tickets(
        "return context.data.get(context.test, typed_name(form))[:count]",
        """
    typed_tickets = True
    law_depends_on_history = False
    def ticket_law(self, form, parameters, context):
        typed = context.data.get(context.test, typed_name(form))
        return tuple(
            TicketLaw(tuple(tuple(row[form.columns(n)]) for n in range(len(form.pools))))
            for row in typed
        )
""",
    ),
    "its law is right": _tickets(
        "return pick(form, count, rng)",
        """
    law_depends_on_history = False
    def ticket_law(self, form, parameters, context):
        return uniform(form)
""",
    ),
}
FRAGILE = _tickets(
    """
if parameters["speed"] == 2:
    raise RuntimeError("fictional")
return pick(form, count, rng)
"""
)
