"""Every saved result of a game, whatever its test: there can be more than a million."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC
from functools import cached_property

import numpy as np

from dontstop.evaluation.indicators import COMMON
from dontstop.jobs.store import SavedTest
from dontstop.ranking.filters import (
    Wanted,
    choice_sets,
    matching_sets,
    matching_variants,
    variants,
)
from dontstop.ranking.score import Weights
from dontstop.storage.database import Database

PLAIN = {
    "median": "v1 * real_stake",
    "margin:median": "m1 * real_stake",
    "stake": "stake",
    "real_stake": "real_stake",
    "trials": "trials",
}
"""Columns that are read or worked out in the same way for every test."""


@dataclass(frozen=True)
class Range:
    """Bounds of a filter, both included."""

    low: float | str | None = None
    high: float | str | None = None


@dataclass(frozen=True)
class Query:
    weights: Mapping[tuple[str, ...], Weights]
    """Weights of the score, for each list of indicators."""
    choices: Wanted = field(default_factory=dict)
    parameters: Wanted = field(default_factory=dict)
    models: Sequence[str] | None = None
    ranges: Mapping[str, Range] = field(default_factory=dict)
    sort: str | None = None
    """A column, or the latest results first."""
    down: bool = False


class Explorer:
    def __init__(self, database: Database, tests: Sequence[SavedTest]):
        """`tests` holds every test of one game, latest first."""
        self.database = database
        self.tests = tests
        self.game = tests[0].game
        self._tests = {test.id.bytes: test for test in tests}

    # What the columns are

    @cached_property
    def own(self) -> list[str]:
        """Indicators of the game's own, in any of the tests."""
        names = [name for test in self.tests for name in test.indicators.names]
        return [name for name in dict.fromkeys(names) if name not in COMMON]

    @cached_property
    def options(self) -> dict[str, dict]:
        """Options of the game, with the texts of the latest tests."""
        return self._lines(self.tests, "options")

    @cached_property
    def parameters(self) -> dict[str, dict]:
        """Parameters of every model that was tested."""
        return self._lines(self.tests, "parameters")

    @staticmethod
    def _lines(tests: Iterable[SavedTest], kind: str) -> dict[str, dict]:
        """Gather the lines that can be ticked, with every value they ever had."""
        found: dict[str, dict] = {}
        for test in tests:
            for line in test.names[kind]:
                kept = found.setdefault(line["key"], {**line, "values": []})
                known = {value[0] for value in kept["values"]}
                kept["values"] = kept["values"] + [
                    value for value in line["values"] if value[0] not in known
                ]
        return found

    @cached_property
    def sets(self) -> dict[bytes, list[dict]]:
        return choice_sets(self.database, self.game)

    @cached_property
    def variants(self) -> dict[bytes, dict]:
        return variants(self.database)

    # Finding results

    def find(self, query: Query) -> np.ndarray:
        """Return the rows that match, in order. Only their numbers are sorted and kept."""
        connection = self.database.connection
        joined, conditions, values = "", ["game = ?", "state != 'failed'", "stake > 0"], [self.game]
        if query.choices:
            self._pick("kept_choices", matching_sets(self.sets, query.choices))
            conditions.append("choices IN (SELECT id FROM temp.kept_choices)")
        if query.parameters or query.models is not None:
            kept = matching_variants(self.variants, query.parameters)
            if query.models is not None:
                kept = {key for key in kept if self.variants[key]["model"] in query.models}
            self._pick("kept_variants", kept)
            conditions.append("variant IN (SELECT id FROM temp.kept_variants)")
        for name, bounds in query.ranges.items():
            expression = self._expression(name, query)
            if name == "created":  # the day that is shown, on this computer
                days = {
                    key: f"'{test.created.astimezone().date().isoformat()}'"
                    for key, test in self._tests.items()
                }
                expression = self._by_test(days)
            for sign, bound in ((">=", bounds.low), ("<=", bounds.high)):
                if bound is not None:
                    conditions.append(f"{expression} {sign} ?")
                    values.append(bound)
        order = "results.rowid DESC"
        if query.sort is not None:
            kind, _, key = query.sort.partition(":")
            if kind in ("option", "parameter"):
                joined, expression = self._ranked(kind, key)
            else:
                expression = self._expression(query.sort, query)
            direction = "DESC" if query.down else "ASC"
            order = f"{expression} {direction} NULLS LAST, {order}"
        cursor = connection.cursor()
        cursor.row_factory = None
        # Almost every row is read: going through an index would take much longer.
        text = (
            f"SELECT results.rowid FROM results NOT INDEXED {joined}"
            f" WHERE {' AND '.join(conditions)} ORDER BY {order}"
        )
        return np.fromiter((row for (row,) in cursor.execute(text, values)), dtype=np.int64)

    def _pick(self, table: str, keys: Iterable[bytes]) -> None:
        """Keep a list of keys in a temporary table, which only this connection sees."""
        connection = self.database.connection
        connection.execute(f"DROP TABLE IF EXISTS temp.{table}")
        connection.execute(f"CREATE TEMP TABLE {table} (id BLOB PRIMARY KEY) WITHOUT ROWID")
        connection.executemany(f"INSERT INTO temp.{table} VALUES (?)", ((key,) for key in keys))

    def _ranked(self, kind: str, key: str) -> tuple[str, str]:
        """Join the place of each value in the list of its option or parameter."""
        line = (self.options if kind == "option" else self.parameters).get(key, {"values": []})
        places = {value[0]: place for place, value in enumerate(line["values"])}
        if kind == "option":
            column, found = "choices", {each: some[0].get(key) for each, some in self.sets.items()}
        else:
            column = "variant"
            found = {each: some["parameters"].get(key) for each, some in self.variants.items()}
        connection = self.database.connection
        connection.execute("DROP TABLE IF EXISTS temp.places")
        connection.execute("CREATE TEMP TABLE places (id BLOB PRIMARY KEY, place) WITHOUT ROWID")
        rows = ((each, places.get(value)) for each, value in found.items())
        connection.executemany("INSERT INTO temp.places VALUES (?, ?)", rows)
        return f"LEFT JOIN temp.places ON places.id = results.{column}", "places.place"

    def _expression(self, name: str, query: Query) -> str:
        """Write a column as SQL. Only names that are known here ever reach the query."""
        if name in PLAIN:
            return PLAIN[name]
        if name == "test":
            numbers = {test: str(self._tests[test].number) for test in self._tests}
            return self._by_test(numbers)
        if name == "created":
            moments = {
                key: f"'{test.created.astimezone(UTC).isoformat()}'"
                for key, test in self._tests.items()
            }
            return self._by_test(moments)
        if name == "score":
            return self._by_test(
                {key: self._score(test, query) for key, test in self._tests.items()}
            )
        indicator = name.removeprefix("margin:")
        letter = "m" if name.startswith("margin:") else "v"
        places = {}
        for key, test in self._tests.items():
            names = test.indicators.names
            place = f"{letter}{names.index(indicator)}" if indicator in names else "NULL"
            if name == "margin:jackpot":  # shown as « 1 sur N »: this is the margin of N
                place += f" / (v{names.index(indicator)} * v{names.index(indicator)})"
            places[key] = place
        return self._by_test(places)

    @staticmethod
    def _score(test: SavedTest, query: Query) -> str:
        weights = query.weights.get(tuple(test.indicators.names))
        if weights is None:
            return "NULL"
        names = enumerate(test.indicators.names)
        return " + ".join(f"{float(weights[name])!r} * p{place}" for place, name in names)

    def _by_test(self, expressions: Mapping[bytes, str]) -> str:
        """Write an expression that can change from one test to another."""
        groups: dict[str, list[bytes]] = {}
        for test, expression in expressions.items():
            groups.setdefault(expression, []).append(test)
        if len(groups) == 1:
            return f"({next(iter(groups))})"
        cases = []
        for expression, tests in groups.items():
            keys = ", ".join(f"x'{test.hex()}'" for test in tests)
            cases.append(f"WHEN test IN ({keys}) THEN {expression}")
        return f"(CASE {' '.join(cases)} END)"

    # Reading a page

    def rows(self, order: np.ndarray, start: int, end: int) -> list[dict]:
        """Read the rows that are shown, in their order."""
        wanted = order[start:end].tolist()
        marks = ", ".join("?" * len(wanted))
        query = f"SELECT rowid AS row, * FROM results WHERE rowid IN ({marks})"
        found = {row["row"]: dict(row) for row in self.database.read(query, wanted)}
        return [found[row] for row in wanted if row in found]

    def with_scores(
        self, rows: list[dict], weights: Mapping[tuple[str, ...], Weights]
    ) -> list[dict]:
        """Add the score of each row."""
        for row in rows:
            names = self.test_of(row).indicators.names
            shares = weights.get(tuple(names))
            if shares is None:
                row["score"] = None
                continue
            row["score"] = sum(shares[name] * row[f"p{n}"] for n, name in enumerate(names))
        return rows

    def value(self, row: dict, indicator: str) -> tuple[float | None, float | None]:
        """Return an indicator of a row, with the half width of its margin."""
        names = self.test_of(row).indicators.names
        if indicator not in names:
            return None, None
        place = names.index(indicator)
        return row[f"v{place}"], row[f"m{place}"]

    def test_of(self, row: dict) -> SavedTest:
        return self._tests[row["test"]]

    def choices(self, row: dict) -> list[dict]:
        return self.sets[row["choices"]]

    def variant(self, row: dict) -> dict:
        return self.variants[row["variant"]]
