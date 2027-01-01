"""Where the results of a test are saved."""

import json
import sqlite3
from collections.abc import Iterator, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import canonical
from dontstop.evaluation.engine import Exact
from dontstop.evaluation.indicators import MEASURED_BY_BIG_WINS
from dontstop.evaluation.margins import big_win_floor, half_width, weakness_of
from dontstop.evaluation.planning import Planner, Play
from dontstop.evaluation.tally import Tally
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.jobs.flow import Partial, Write
from dontstop.jobs.store import SavedTest, TestStore, choices_id, play_to_json, variant_id
from dontstop.jobs.units import CheckUnit, Facts
from dontstop.ranking.score import (
    OBJECTIVES,
    Spread,
    default_weights,
    partial_scores,
    score_margins,
    summarize,
)
from dontstop.storage import ids
from dontstop.storage.database import Database


def facts_to_json(facts: Facts) -> str:
    return canonical(asdict(facts))


def facts_from_json(text: str) -> Facts:
    values = json.loads(text)
    exact = values["exact"]
    return Facts(**(values | {"exact": exact and Exact(**exact)}))


class TestLedger:
    __test__ = False  # not a test for pytest

    def __init__(self, database: Database, test: SavedTest, planners: Sequence[Planner]):
        self.database = database
        self.test = test
        self.planners = planners
        query = "SELECT DISTINCT key FROM work_units WHERE test = ?"
        self._partials = {row["key"] for row in database.read(query, (test.id.bytes,))}
        self._described: set[bytes] = set()
        """Settings, choices and variants that are already saved."""
        self._describing: set[bytes] = set()
        """Those of the current transaction, which can still be undone."""

    # What is left

    def _every_play(self, stake: int) -> Iterator[Play]:
        for planner in self.planners:
            yield from planner.plays(stake)

    def plays(self) -> Iterator[Play]:
        query = "SELECT setting FROM results WHERE test = ? AND stake = ?"
        for stake in self.test.definition.stakes:
            done = {row["setting"] for row in self._read(query, stake)}
            yield from (play for play in self._every_play(stake) if play.id.bytes not in done)

    def plays_without_margin(self) -> Iterator[tuple[Play, Tally]]:
        query = (
            "SELECT setting, results.id FROM results"
            " WHERE test = ? AND stake = ? AND state = 'computed'"
        )
        for stake in self.test.definition.stakes:
            waiting = {row["setting"]: row["id"] for row in self._read(query, stake)}
            if not waiting:
                continue
            for play in self._every_play(stake):
                if play.id.bytes in waiting:
                    yield play, self._tally(waiting[play.id.bytes])

    def _read(self, query: str, stake: int) -> list[sqlite3.Row]:
        return self.database.read(query, (self.test.id.bytes, stake))

    def _tally(self, result: bytes) -> Tally:
        row = self.database.one("SELECT tally FROM result_details WHERE id = ?", (result,))
        return Tally.from_bytes(row["tally"])

    # Unfinished results

    def _key(self, play: Play, margins: bool) -> str:
        return f"{self.test.id} {play.id} {play.stake} {'margins' if margins else 'play'}"

    def partial(self, play: Play, margins: bool) -> Partial:
        found, key = Partial(), self._key(play, margins)
        if key not in self._partials:
            return found
        query = "SELECT grains, content FROM work_units WHERE kind = 'part' AND key = ?"
        for row in self.database.read(query, (key,)):
            grains, size = json.loads(row["grains"]), 0
            if margins:
                samples = np.frombuffer(row["content"], dtype="<f8")
                size = len(samples) // len(grains)
                for place, grain in enumerate(grains):
                    each = samples[place * size : (place + 1) * size]
                    found.add((grain,), each.reshape(-1, len(self.test.indicators.names)))
            else:
                start = int.from_bytes(row["content"][:4], "little") + 4
                facts = facts_from_json(row["content"][4:start].decode())
                found.add(grains, (Tally.from_bytes(row["content"][start:]), facts))
        return found

    def save_partial(self, play: Play, margins: bool, part: Partial) -> Write:
        key, grains = self._key(play, margins), sorted(part.grains)
        if margins:
            content = np.stack([part.samples[grain] for grain in grains]).astype("<f8").tobytes()
        else:
            facts = facts_to_json(part.facts).encode()
            content = len(facts).to_bytes(4, "little") + facts + part.tally.to_bytes()
        self._partials.add(key)

        def write(connection) -> None:
            row = (ids.new().bytes, self.test.id.bytes, "part", key, json.dumps(grains), content)
            connection.execute("INSERT INTO work_units VALUES (?, ?, ?, ?, ?, ?)", row)
            self._begin(connection, margins)

        return write

    def _begin(self, connection, margins: bool) -> None:
        if not self.test.begun and not margins:
            TestStore.update_in(connection, self.test.id, begun=1)

    def _forget_partial(self, connection, play: Play, margins: bool) -> None:
        key = self._key(play, margins)
        if key in self._partials:
            connection.execute("DELETE FROM work_units WHERE kind = 'part' AND key = ?", (key,))

    # Transactions

    def begin(self) -> None:
        """Forget what the last transaction has written, if it was undone."""
        self._describing.clear()

    def committed(self) -> None:
        """Remember what the transaction has written."""
        self._described |= self._describing
        self._describing.clear()

    # Finished results

    def _describe(self, connection, play: Play) -> dict:
        """Save what a result refers to, and return its first columns."""
        test = self.test
        choices = choices_id(play.game, play.choices)
        variant = variant_id(play.model, play.version, play.parameters)
        rows = (
            ("settings", play.id, (play.game, play_to_json(play))),
            ("choice_sets", choices, (play.game, canonical(play.choices))),
            (
                "variants",
                variant,
                (play.model, play.version, test.model_number, canonical(play.parameters)),
            ),
        )
        for table, key, values in rows:
            if key.bytes not in self._described and key.bytes not in self._describing:
                marks = ", ".join("?" * (len(values) + 1))
                query = f"INSERT OR IGNORE INTO {table} VALUES ({marks})"
                connection.execute(query, (key.bytes, *values))
                self._describing.add(key.bytes)
        return {
            "id": ids.new().bytes,
            "test": test.id.bytes,
            "game": play.game,
            "setting": play.id.bytes,
            "choices": choices.bytes,
            "variant": variant.bytes,
            "stake": play.stake,
            "highest_stake": play.highest_stake,
            "draws": play.draws,
            "passes": test.passes,
            "created": datetime.now(UTC).isoformat(),
        }

    @staticmethod
    def _insert(connection, table: str, row: dict) -> None:
        names, marks = ", ".join(row), ", ".join("?" * len(row))
        connection.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", [*row.values()])

    def _count(self, connection, **changes: int) -> None:
        sets = ", ".join(f"{name} = {name} + ?" for name in changes)
        values = [*changes.values(), self.test.id.bytes]
        connection.execute(f"UPDATE tests SET {sets} WHERE id = ?", values)

    def save_result(self, play: Play, whole: Partial) -> Write:
        names, facts, tally = self.test.indicators, whole.facts, whole.tally
        values = names.values(facts.exact, tally)
        partials = partial_scores(values, np.array(facts.references))
        drawn = tally.couples if facts.couples is None else None
        couples = tally.distinct_tickets if facts.couples is None else facts.couples
        weakness = weakness_of(facts.rare_chance, couples, drawn)

        def write(connection) -> None:
            row = self._describe(connection, play) | {
                "real_stake": facts.real_stake,
                "trials": tally.trials,
                "state": "computed",
                "weakness": weakness,
            }
            for place, (value, partial) in enumerate(zip(values, partials, strict=True)):
                row |= {f"v{place}": float(value), f"p{place}": float(partial)}
            self._insert(connection, "results", row)
            details = {
                "id": row["id"],
                "play": play_to_json(play),
                "yardstick": facts_to_json(facts),
                "tally": tally.to_bytes(),
            }
            self._insert(connection, "result_details", details)
            self._forget_partial(connection, play, False)
            self._begin(connection, False)
            self._count(connection, computed=1)

        return write

    def save_margins(self, play: Play, samples: np.ndarray) -> Write:
        test = self.test
        row = self._result(play)
        tally = Tally.from_bytes(row["tally"])
        facts = facts_from_json(row["yardstick"])
        medians = test.indicators.with_medians(samples, tally, test.passes)
        halves = half_width(np.moveaxis(medians, 2, 0), test.passes)
        names = list(test.indicators.names)
        if facts.exact is None:
            place = names.index("big_win")
            floor = big_win_floor(tally.big_wins, play.draws, tally.trials)
            halves[place] = max(halves[place], floor)
        references = np.array(facts.references)
        spread = summarize(partial_scores(np.maximum(medians, 0), references))
        measured = {
            f"m{place}": None
            if row["weakness"] and name in MEASURED_BY_BIG_WINS
            else float(halves[place])
            for place, name in enumerate(names)
        }

        if not row["weakness"]:
            values = np.array([row[f"v{place}"] for place in range(len(names))])
            measured |= objective_margins(names, spread, test.passes, values, halves, references)

        def write(connection) -> None:
            self._change(connection, row["id"], state="done", **measured)
            connection.execute(
                "UPDATE result_details SET samples = ? WHERE id = ?",
                (spread.to_bytes(), row["id"]),
            )
            self._forget_partial(connection, play, True)
            self._count(connection, settled=1)

        return write

    def _result(self, play: Play) -> sqlite3.Row:
        query = (
            "SELECT * FROM results JOIN result_details USING (id)"
            " WHERE test = ? AND stake = ? AND setting = ?"
        )
        return self.database.one(query, (self.test.id.bytes, play.stake, play.id.bytes))

    @staticmethod
    def _change(connection, result: bytes, **values) -> None:
        changes = ", ".join(f"{name} = ?" for name in values)
        query = f"UPDATE results SET {changes} WHERE id = ?"
        connection.execute(query, [*values.values(), result])

    def save_failure(self, play: Play, margins: bool, cause: str) -> Write:
        def write(connection) -> None:
            if margins:
                result = self._result(play)["id"]
                self._change(connection, result, state="margin_failed", cause=cause)
            else:
                row = self._describe(connection, play)
                row |= {"trials": 0, "state": "failed", "cause": cause}
                self._insert(connection, "results", row)
                details = {"id": row["id"], "play": play_to_json(play)}
                self._insert(connection, "result_details", details)
            self._forget_partial(connection, play, margins)
            self._count(connection, settled=1, failed=1)

        return write

    # Checks of the model

    def save_check(self, unit: CheckUnit, grain: int, problem: str | None) -> Write:
        def write(connection) -> None:
            key = check_key(self.test, unit)
            row = (ids.new().bytes, None, "check", key, json.dumps([grain]), problem or "")
            connection.execute("INSERT INTO work_units VALUES (?, ?, ?, ?, ?, ?)", row)

        return write


def objective_margins(
    names: Sequence[str],
    spread: Spread,
    passes: int,
    values: np.ndarray,
    halves: np.ndarray,
    references: np.ndarray,
) -> dict[str, float]:
    """Margin of the score for each objective, as its columns in the results."""
    place = list(names).index("big_win")
    big = [each[place : place + 1] for each in (values, halves, references)]
    return {
        f"o{number}": float(
            score_margins(Spread.stack([spread]), default_weights(name, names), passes, *big)[0]
        )
        for number, name in enumerate(OBJECTIVES)
    }


def check_key(test: SavedTest, unit: CheckUnit) -> str:
    """Name a check: it holds for a version of the engine, of the game and of the model."""
    versions = test.game, test.game_version, test.model, test.version
    return check_name(versions, unit.form.key, unit.parameters)


def check_name(versions: tuple[str, str, str, str], form: str, parameters: dict) -> str:
    return canonical([ENGINE_VERSION, *versions, form, parameters])


def checked_grains(database: Database, key: str) -> tuple[set[int], str | None]:
    """Return the steps of a check that are done, and what was wrong if it failed."""
    done: set[int] = set()
    query = "SELECT grains, content FROM work_units WHERE kind = 'check' AND key = ?"
    for row in database.read(query, (key,)):
        done.update(json.loads(row["grains"]))
        if row["content"]:
            return done, row["content"]
    return done, None


def result_ids(database: Database, test: UUID) -> list[UUID]:
    rows = database.read("SELECT id FROM results WHERE test = ?", (test.bytes,))
    return [UUID(bytes=row["id"]) for row in rows]
