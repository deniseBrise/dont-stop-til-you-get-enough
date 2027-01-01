"""Which settings were tested for a model, a stake and a number of passes."""

from collections.abc import Sequence
from dataclasses import dataclass

from dontstop.catalog.choices import Choice, Parameter, Setting, canonical
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.planning import GameTable, Planner, Play
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.history.store import HistoryVersion
from dontstop.jobs.ledger import check_name, checked_grains
from dontstop.jobs.store import SavedTest, TestStore, variant_id
from dontstop.ranking.filters import choice_sets
from dontstop.storage.database import Database

TESTED = "tested"
PLANNED = "planned"
FAILED = "failed"
OUTDATED = "outdated"
MISSING = "missing"
LEFT = (OUTDATED, MISSING)
"""What « Calculer les manquants » takes."""
IN_QUEUE = ("running", "paused", "waiting")
WITH_RESULT = ("computed", "done", "margin_failed")


@dataclass(frozen=True)
class ValueCount:
    """How many of the settings that use a value were tested."""

    scope: str
    """« game » for an option of the game, « model » for a parameter of the model."""
    key: str
    choice: Choice
    parameter: str
    value: str
    tested: int
    left: int
    total: int


@dataclass(frozen=True)
class Coverage:
    game: Game
    model: Model
    plays: list[Play]
    """Every different setting that can be played at this stake."""
    states: list[str]
    resumable: list[SavedTest]
    """Stopped tests that still have margins to work out, and can go on."""
    refused: str | None
    """Why the check has refused the model, if it did: nothing is worth trying again then."""

    def count(self, *states: str) -> int:
        return sum(state in states for state in self.states)

    def values(self) -> list[ValueCount]:
        """Count by value, from the least tested to the most."""
        found = []
        for scope, parameters in (
            ("game", self.game.parameters()),
            ("model", self.model.parameters(self.game)),
        ):
            for parameter in parameters:
                found += self._count(scope, parameter)
        return sorted(found, key=lambda each: each.tested / each.total)

    def _count(self, scope: str, parameter: Parameter) -> list[ValueCount]:
        by_choice: dict[Choice, list[str]] = {}
        for play, state in zip(self.plays, self.states, strict=True):
            settings = play.choices if scope == "game" else [play.parameters]
            # A setting counts once for each of its values, however many choices lead to it.
            for choice in {setting.get(parameter.key) for setting in settings}:
                by_choice.setdefault(choice, []).append(state)
        return [
            ValueCount(
                scope,
                parameter.key,
                value.key,
                parameter.label,
                value.label,
                some.count(TESTED),
                sum(state in LEFT for state in some),
                len(some),
            )
            for value in parameter.values
            if (some := by_choice.get(value.key))
        ]

    def to_compute(
        self, value: ValueCount | None = None, failed: bool = False
    ) -> list[tuple[Setting, Setting]]:
        """List the settings to put in a test, each with the parameters of its model."""
        wanted = (FAILED,) if failed else LEFT
        found = []
        for play, state in zip(self.plays, self.states, strict=True):
            if state not in wanted:
                continue
            settings = play.choices
            if value is not None:
                if value.scope == "model" and play.parameters.get(value.key) != value.choice:
                    continue
                if value.scope == "game":
                    settings = [each for each in settings if each.get(value.key) == value.choice]
            if settings:
                found.append((dict(settings[0]), dict(play.parameters)))
        return found


def coverage(
    database: Database,
    game: Game,
    model: Model,
    version: HistoryVersion,
    table: GameTable,
    stake: int,
    passes: int,
) -> Coverage:
    """Give a state to every setting that can be played. Nothing is computed."""
    crossed = model.crossed_parameters(
        game, {line.key: [value.key for value in line.values] for line in model.parameters(game)}
    )
    planner = Planner(game, model, version.draws, list(table.settings), crossed, table=table)
    plays = planner.plays(stake)
    now = version.id, ENGINE_VERSION, game.version
    tests = [
        test
        for test in TestStore(database).all(game.key)
        if test.kind == "test" and test.model == model.key and test.passes == passes
    ]
    same_model = {test.id.bytes: test for test in tests if test.version == model.fingerprint}
    known = _results(database, game.key, same_model, stake)
    planned = _planned(tests, game, model, version, table, stake)
    states, resumable = [], {}
    for play in plays:
        variant = variant_id(model.key, model.fingerprint, dict(play.parameters)).bytes
        names = [(variant, canonical(dict(choice))) for choice in play.choices]
        results = [each for name in names for each in known.get(name, ())]
        # A test never plays again what has failed in it.
        ended = {test for test, state in results if state in ("failed", "margin_failed")}
        coming = any(planned.get(name, set()) - ended for name in names)
        fresh = [
            (same_model[test], state)
            for test, state in results
            if (same_model[test].history, same_model[test].engine, same_model[test].game_version)
            == now
        ]
        state = _state(results, fresh, coming)
        states.append(state)
        if state == MISSING:
            for test, result in fresh:
                if result == "computed" and test.can_resume and test.state == "stopped":
                    resumable[test.id] = test
    return Coverage(
        game, model, plays, states, list(resumable.values()), _refused(database, planner, stake)
    )


def _state(results: list, fresh: list[tuple[SavedTest, str]], planned: bool) -> str:
    """Return the first state that fits, in the order of the table of the specs."""
    if any(state == "done" for _, state in fresh):
        return TESTED
    if planned or any(state == "computed" and test.state in IN_QUEUE for test, state in fresh):
        return PLANNED
    if any(state in ("failed", "margin_failed") for _, state in fresh):
        return FAILED
    if sum(state in WITH_RESULT for _, state in results) > sum(
        state in WITH_RESULT for _, state in fresh
    ):
        return OUTDATED
    return MISSING


def _results(
    database: Database, game: str, tests: dict[bytes, SavedTest], stake: int
) -> dict[tuple[bytes, str], list[tuple[bytes, str]]]:
    """Find the results at this stake, by version of the model and by choice."""
    if not tests:
        return {}
    marks = ", ".join("?" * len(tests))
    query = f"SELECT test, variant, choices, state FROM results WHERE test IN ({marks})"
    rows = database.read(f"{query} AND stake = ?", [*tests, stake])
    if not rows:
        return {}
    names = {
        key: [canonical(choice) for choice in choices]
        for key, choices in choice_sets(database, game).items()
    }
    found: dict[tuple[bytes, str], list[tuple[bytes, str]]] = {}
    for row in rows:
        for name in names[row["choices"]]:
            found.setdefault((row["variant"], name), []).append((row["test"], row["state"]))
    return found


def _planned(
    tests: Sequence[SavedTest],
    game: Game,
    model: Model,
    version: HistoryVersion,
    table: GameTable,
    stake: int,
) -> dict[tuple[bytes, str], set[bytes]]:
    """Find what the queue has to play and that will be up to date, with its tests."""
    now = version.id, ENGINE_VERSION, game.version, model.fingerprint
    found: dict[tuple[bytes, str], set[bytes]] = {}
    for test in tests:
        if test.state not in IN_QUEUE or stake not in test.definition.stakes:
            continue
        # A test that has not begun takes the latest versions, except the history of a replay.
        fixed = test.begun or test.replay_of is not None
        if fixed and test.history != version.id:
            continue
        if test.begun and (test.history, test.engine, test.game_version, test.version) != now:
            continue
        for planner in test.definition.planners(game, model, version.draws, table):
            for play in planner.plays(stake):
                variant = variant_id(model.key, model.fingerprint, dict(play.parameters)).bytes
                for choice in play.choices:
                    found.setdefault((variant, canonical(dict(choice))), set()).add(test.id.bytes)
    return found


def _refused(database: Database, planner: Planner, stake: int) -> str | None:
    """Tell why the check has refused this version of the model, if it did."""
    game, model = planner.game, planner.model
    versions = game.key, game.version, model.key, model.fingerprint
    for form in planner.needed_tickets((stake,)):
        for parameters in planner.parameters:
            _, problem = checked_grains(database, check_name(versions, form, parameters))
            if problem is not None:
                return problem
    return None
