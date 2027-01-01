"""How long a test will take, without playing anything."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from dontstop.catalog.model import Model
from dontstop.evaluation.answers import Answers, parameters_key
from dontstop.evaluation.margins import HISTORIES, margin_passes
from dontstop.evaluation.modelcheck import COMPARED, SAMPLED
from dontstop.evaluation.planning import Planner
from dontstop.jobs.speeds import HISTORY, PASS, TICKET, Speeds

CHANGES = 8
"""Calls to the model to compare it with a new one at a draw, the new one left out."""


@dataclass(frozen=True)
class Estimate:
    first: float
    """Seconds before every setting has its results, without their margins."""
    total: float
    """Seconds for the whole test."""
    approximate: bool
    """Whether it relies on the orders of magnitude that are declared, not on measures."""

    def __add__(self, other: "Estimate") -> "Estimate":
        return Estimate(
            self.first + other.first,
            self.total + other.total,
            self.approximate or other.approximate,
        )


def estimate(
    planners: Sequence[Planner],
    stakes: Sequence[int],
    passes: int,
    speeds: Speeds,
    cores: int,
    checks: int = 0,
) -> Estimate:
    """Estimate a test. `checks` counts the checks of the model that are left to do."""
    model, draws = speeds.model, speeds.draws
    again = margin_passes(model.declares_law)
    engine = margins = 0.0
    questions: set[tuple] = set()
    for planner in planners:
        for stake in stakes:
            rows, count, extra, tickets = planner.loads(stake)
            one = (PASS + TICKET * draws * tickets).sum() * len(planner.parameters)
            engine += passes * one
            margins += HISTORIES * (HISTORY * len(rows) * len(planner.parameters) + again * one)
            if model.declares_law:
                forms = {planner.table.plans[row].form.key for row in rows}
                asked = {(form, 0) for form in forms}
            else:
                forms = [planner.table.plans[row].form.key for row in rows]
                asked = set(zip(forms, count.tolist(), strict=True))
                longer = np.flatnonzero(extra).tolist()
                asked |= {(forms[place], int(count[place]) + 1) for place in longer}
            for parameters in map(parameters_key, planner.parameters):
                questions |= {(form, parameters, tickets) for form, tickets in asked}
    answers, later = _answers(speeds, passes, questions)
    answer = speeds.per_answer
    # A pass is only played by one process at a time.
    players = cores if model.declares_law else min(cores, passes)
    check = checks * _check_seconds(model, speeds)
    first = check / cores + answers * answer / players + engine * speeds.ratio(False) / cores
    rest = (later * answer + margins * speeds.ratio(True)) / cores
    return Estimate(float(first), float(first + rest), speeds.approximate)


def _answers(speeds: Speeds, passes: int, questions: set[tuple]) -> tuple[int, int]:
    """Count the answers that the model still has to give, for the test and its margins."""
    model, draws = speeds.model, speeds.draws
    if model.declares_law and not model.law_depends_on_history:
        return len(questions), 0
    players, again = (1, 1) if model.declares_law else (passes, margin_passes(False))
    wanted = {False: players * draws, True: again * HISTORIES * draws}
    kept = Answers(speeds.database).kept(model.fingerprint)
    left = {
        made_up: sum(max(0, count - kept.get((each, made_up), 0)) for each in questions)
        for made_up, count in wanted.items()
    }
    return left[False], left[True]


def _check_seconds(model: Model, speeds: Speeds) -> float:
    """Seconds to check the model for one form of ticket and one set of parameters."""
    both = 2 if model.declares_law else 1
    calls = COMPARED * (CHANGES + 1) * both
    if model.declares_law:
        calls += SAMPLED * (2 if model.law_depends_on_history else 1)
    return calls * speeds.per_answer + COMPARED * speeds.new_process
