"""What the ticked values would play, and how long it would take. Nothing is played."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from dontstop.catalog.choices import Form, Parameter
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.margins import rare_win_chance, weakness_of
from dontstop.evaluation.planning import GameTable, Planner
from dontstop.history.store import HistoryVersion
from dontstop.jobs.definition import Definition
from dontstop.jobs.estimate import Estimate, estimate
from dontstop.jobs.speeds import Speeds
from dontstop.jobs.supervisor import count_checks, count_plays
from dontstop.storage.database import Database

NOTCHES = (*range(10, 1001, 10), *range(1500, 10_001, 500))
"""Stakes in euros that the sliders can take."""
MOST_STAKES = 50
PASSES = (1, 10, 100, 1000)
MOST_KINDS = 40
"""Different kinds of tickets that are looked at, to warn about settings without a rank."""


def stakes_between(lowest: int, highest: int, step: int) -> tuple[tuple[int, ...], int]:
    """List the stakes of a range, and the step that was really used.

    A step that would give more than 50 stakes is raised to the smallest one that does not.
    """
    if lowest == highest:
        return (lowest,), step
    fits = next(each for each in NOTCHES if (highest - lowest) // each + 1 <= MOST_STAKES)
    step = max(step, fits)
    return tuple(range(lowest, highest + 1, step)), step


@dataclass
class Preparation:
    """Everything that the screen says before a test is launched."""

    definition: Definition
    passes: int
    draws: int
    blank: Parameter | None = None
    """A line without any ticked value."""
    settings: int = 0
    results: int = 0
    removed: dict[str, int] = field(default_factory=dict)
    partly: int = 0
    explained: str | None = None
    """Why the ticked values give no setting at all."""
    needed: dict[str, tuple[Form, int]] = field(default_factory=dict)
    """Tickets to type, by form, for a model that plays them."""
    estimate: Estimate | None = None
    unranked: bool = False
    """Whether settings are already known to have no reliable margin."""

    def missing(self, typed: Mapping[str, Sequence]) -> dict[str, int]:
        """Count the tickets that are still to be typed, by form."""
        return {
            key: max(0, count - len(typed.get(key, ()))) for key, (_, count) in self.needed.items()
        }

    @property
    def can_start(self) -> bool:
        left = self.missing(self.definition.typed)
        return self.blank is None and self.results > 0 and not any(left.values())


def blank_line(parameters: Sequence[Parameter], ticked: Mapping[str, Sequence]) -> Parameter | None:
    """Return the first line that applies but has no ticked value."""
    return next(
        (line for line in parameters if line.applies(ticked) and not ticked.get(line.key)), None
    )


def prepare(
    database: Database,
    game: Game,
    model: Model,
    version: HistoryVersion,
    table: GameTable,
    definition: Definition,
    passes: int,
    cores: int,
) -> Preparation:
    """Count what a test would compute, and estimate its duration."""
    found = Preparation(definition, passes, version.count)
    if definition.pairs is None:
        found.blank = blank_line(game.parameters(), definition.choices) or blank_line(
            model.parameters(game), definition.parameters or {}
        )
        if found.blank is not None:
            return found
    planners = definition.planners(game, model, version.draws, table)
    found.settings, found.results = count_plays(planners, definition.stakes)
    removed = [planner.removed(definition.stakes) for planner in planners]
    found.removed = {key: sum(each[key] for each in removed) for key in removed[0]}
    found.partly = sum(planner.partly(definition.stakes) for planner in planners)
    if not found.results and definition.pairs is None:
        reasons = [reason for _, reason in game.settings(definition.choices).removed]
        found.explained = reasons[0] if reasons else None
    if model.typed_tickets:
        for planner in planners:
            found.needed |= planner.needed_tickets(definition.stakes)
    if found.results:
        speeds = Speeds(database, model, version.count)
        checks = count_checks(database, game, model, planners, definition.stakes)
        found.estimate = estimate(planners, definition.stakes, passes, speeds, cores, checks)
        found.unranked = _unranked(game, model, version, planners, definition.stakes, passes)
    return found


def _unranked(
    game: Game,
    model: Model,
    version: HistoryVersion,
    planners: Sequence[Planner],
    stakes: Sequence[int],
    passes: int,
) -> bool:
    """Tell if big wins are too rare in this test to rank some of its settings.

    With tickets that the model picks by a known law, it never happens; otherwise, it takes
    enough different couples of a ticket and a draw.
    """
    if model.declares_law and not model.typed_tickets:
        return False
    seen = set()
    for planner in planners:
        for play in planner.plays(max(stakes)) or planner.plays(min(stakes)):
            kind = play.form.key, play.count, repr(sorted(play.options.items()))
            if kind in seen:
                continue
            seen.add(kind)
            players = 1 if model.typed_tickets else passes
            couples = players * version.count * play.count
            if weakness_of(rare_win_chance(game, play, version.draws), couples):
                return True
            if len(seen) >= MOST_KINDS:
                return False
    return False
