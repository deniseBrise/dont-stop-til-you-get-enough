"""Fictional games and models for the tests. Nothing here comes from a real game."""

import textwrap
from datetime import date

import numpy as np

from dontstop.catalog.choices import Form, Parameter, Pool, Value
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Cost, Game, Match, Plan
from dontstop.catalog.laws import OutcomeLaw
from dontstop.catalog.model import Model
from dontstop.catalog.rules import Schedule
from dontstop.evaluation.model_data import DataView, Kept

BALLS = Pool("balls", "Boules", 1, 6)


class FakeGame(Game):
    """Pick 2 balls out of 6. Two good balls pay the amount published for the draw."""

    key = "fake"
    name = "Jeu fictif"
    order = 900
    VERSION = 1
    data_source = "real"
    first_date = date(2020, 1, 1)
    source_page = "https://example.invalid/fake"
    source_hosts = ("example.invalid",)
    source_size = 1000
    prices = Schedule((date(2020, 1, 1), 300))
    BALLS = BALLS

    def parameters(self):
        return (
            Parameter("bonus", "Bonus", (Value("no", "sans"), Value("yes", "avec")), ("no",)),
            Parameter(
                "level",
                "Niveau",
                (Value(1, "1"), Value(2, "2"), Value(3, "3")),
                (1,),
                applies_with={"bonus": ("yes",)},
            ),
            Parameter("tickets", "Grilles", (Value(1, "1"), Value(2, "2")), (1,)),
        )

    @property
    def largest_form(self):
        return Form((self.BALLS,), (2,))

    @property
    def price_dates(self):
        return self.prices.starts

    @property
    def rules_end(self):
        return self.prices.end

    def is_allowed(self, setting):
        return True

    def is_valid(self, tickets, form):
        return self.well_formed(tickets, form)

    def form(self, setting):
        return Plan(Form((self.BALLS,), (2,)), setting["tickets"], 1)

    def cost(self, setting, day):
        return Cost(self.prices.at(day) * setting["tickets"], 0)

    def filler(self, setting):
        return self.prices.at

    def outcome_law(self, setting, ticket_law, draws):
        allowed = np.array(ticket_law.allowed[0])
        good = np.isin(draws["balls"], allowed).sum(axis=1)
        size = len(allowed)
        chance = good * (good - 1) / (size * (size - 1))
        amounts = draws["payout"][:, None]
        return OutcomeLaw(chance[:, None], amounts, amounts)

    def payout(self, setting, tickets, draws):
        good = (tickets[..., :, None] == draws["balls"][:, None, None, :]).any(-1).sum(-1)
        gains = np.where(good == 2, draws["payout"][:, None], 0)
        return gains, gains

    def jackpot_probability(self, setting, tickets, draws):
        return np.zeros(len(draws))

    def side_law(self, setting, combinations, draws):
        return ()

    def matches(self, setting, ticket, draws, index):
        drawn = draws["balls"][index].tolist()
        good = [ball for ball in drawn if ball in ticket]
        return (Match("Tirage", {"balls": drawn}, {"balls": good}),)

    def redraw(self, history, count, rng):
        picked = [rng.permutation(self.BALLS.numbers)[:2] for _ in range(count)]
        balls = np.array(picked, dtype=np.uint8)
        source = rng.integers(0, len(history), count)
        days = np.datetime64("2020-01-01") + np.arange(count).astype("timedelta64[D]")
        return Draws(days, {"balls": balls, "payout": history["payout"][source]})

    def next_draws(self, after, count):
        return ()

    def fetch_history(self, client):
        raise NotImplementedError

    def read_history(self, file):
        raise NotImplementedError


class FakeGeneratedGame(FakeGame):
    """A game that makes up its own draws, as a video poker would."""

    key = "fake-generated"
    name = "Jeu généré fictif"
    data_source = "generated"
    prices = Schedule((0, 300))

    def generate(self, rng):
        balls = np.array([rng.permutation(6)[:2] + 1 for _ in range(50)], dtype=np.uint8)
        return Draws(np.arange(50), {"balls": balls, "payout": np.full(50, 2000, dtype=np.int64)})


def fake_history(count=30, payout=2000, seed=1):
    """Return `count` fictional daily draws of `FakeGame`."""
    rng = np.random.default_rng(seed)
    balls = np.array([rng.permutation(6)[:2] + 1 for _ in range(count)], dtype=np.uint8)
    days = np.datetime64("2020-01-01") + np.arange(count).astype("timedelta64[D]")
    return Draws(days, {"balls": balls, "payout": np.full(count, payout, dtype=np.int64)})


def write_module(folder, name, code):
    """Write a fictional game or model file, as a developer would drop it."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.py"
    path.write_text(textwrap.dedent(code), encoding="utf-8")
    return path


class FakeModel(Model):
    """Pick tickets at random, without declaring their law."""

    key = "fake-model"
    name = "Modèle fictif"
    VERSION = 1

    def supports(self, game):
        return None

    def parameters(self, game):
        return ()

    def tickets(self, form, parameters, context, count, rng):
        picked = [
            np.sort(rng.permuted(np.tile(pool.numbers, (count, 1)), axis=1)[:, :wanted], axis=1)
            for pool, wanted in zip(form.pools, form.counts, strict=True)
        ]
        return np.hstack(picked)

    def cost_hint(self):
        return 0.0001


class MemoryData:
    """Model data kept in memory, to call a model without a database."""

    def __init__(self):
        self.typed = {}
        self.rows = []

    def view(self, model, timeline, index):
        return DataView(model, timeline, index, self._find)

    def _find(self, model, element, name):
        if (element, name) in self.typed:
            return [Kept.typed(self.typed[element, name])]
        return [row for row in self.rows if (row.element, row.name) == (element, name)]
