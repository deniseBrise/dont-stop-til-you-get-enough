"""Compare the engine with the naive results, for every option of a game."""

from dataclasses import dataclass

import numpy as np

from dontstop.accuracy.loto import Expected, LotoReference
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game
from dontstop.catalog.laws import TicketLaw
from dontstop.evaluation.engine import KnownLaw
from dontstop.evaluation.passes import derived_rng
from dontstop.evaluation.planning import GameTable, Planner
from dontstop.evaluation.tally import Tally
from dontstop.models.random import RandomModel

SIMPLE = {"second_draw": "no", "numero7": "none", "multiple": "no", "tickets": 1}
SETTINGS = {
    "loto": [
        ("grille simple", {}),
        ("10 grilles", {"tickets": 10}),
        ("2nd tirage", {"second_draw": "yes"}),
        ("Numéro7 à 1 €", {"numero7": "1"}),
        ("Numéro7 à 1 € avec +ou–1", {"numero7": "1+"}),
        ("Numéro7 à 2 €, et à 2 € avec +ou–1", {"numero7": "2&2+"}),
        ("7 numéros", {"multiple": "yes", "numbers": 7, "chances": 1}),
        (
            "6 numéros, 3 numéros Chance et 2nd tirage",
            {"multiple": "yes", "numbers": 6, "chances": 3, "second_draw": "yes"},
        ),
    ]
}
"""Settings that cover every option of a game for which a naive version exists."""
REFERENCES = {"loto": LotoReference}


@dataclass(frozen=True)
class Line:
    setting: str
    indicator: str
    found: float
    expected: Expected

    @property
    def ok(self) -> bool:
        return abs(self.found - self.expected.value) <= self.expected.tolerance


def check_accuracy(
    game: Game,
    history: Draws,
    passes: int = 100,
    stake: int = 33_000,
    trials: int = 400,
    only: tuple[str, ...] = (),
) -> list[Line]:
    """Compute each option in both ways, and list the results side by side.

    `only` names a few settings, instead of all those that cover the game.
    """
    table = GameTable(game, history)
    model, lines = RandomModel(), []
    for name, changes in SETTINGS[game.key]:
        if only and name not in only:
            continue
        setting = SIMPLE | changes
        planner = Planner(game, model, history, [setting], [{"numbers": "all"}], None, table)
        (play,) = planner.plays(stake)
        law = TicketLaw(tuple(tuple(pool.numbers) for pool in play.form.pools))
        reference = REFERENCES[game.key](history, setting, stake)
        for codes in (False, True):
            source = KnownLaw(game, play, (law,), history, without=() if codes else ("codes",))
            label = f"{name}, codes {'compris' if codes else 'exclus'}"
            for indicator, expected in reference.expected(codes).items():
                lines.append(Line(label, indicator, source.exact.value(indicator), expected))
        played = Tally.total(source.run(derived_rng(7, number)) for number in range(passes))
        naive = reference.play(trials, np.random.default_rng(11))
        lines.append(Line(label, "win", played.win_share, naive["win"]))
        lines.append(Line(label, "median", played.median, naive["median"]))
    return lines
