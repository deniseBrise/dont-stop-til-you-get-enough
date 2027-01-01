"""The results of one or several tests, gathered to be compared."""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property

import numpy as np

from dontstop.evaluation.yardstick import yardstick
from dontstop.jobs.store import SavedTest
from dontstop.ranking.filters import (
    Wanted,
    choice_sets,
    matching_sets,
    matching_variants,
    variants,
)
from dontstop.ranking.mentions import WAITING, WITHOUT_RANK, Installed, mentions
from dontstop.ranking.ranks import Ranking, beaten, rank
from dontstop.ranking.score import (
    LEAST,
    OBJECTIVES,
    Spread,
    default_weights,
    score_margins,
    scores,
)
from dontstop.storage.database import Database

MOST_ROWS = 35_000
"""More settings than that have to be narrowed down first."""


@dataclass(frozen=True)
class Standing:
    """Scores and ranks for some weights. Ranks start at 1, and 0 means none."""

    scores: np.ndarray
    margins: np.ndarray
    ranks: np.ndarray
    tied: np.ndarray
    order: np.ndarray
    """Rows by decreasing score."""
    pending: int
    """Settings that will be ranked once their margin is known."""
    rankings: list[tuple[np.ndarray, Ranking]]
    """The ranked rows of each stake, and how they compare."""

    def uncertain(self, rows: Sequence[int]) -> dict[int, bool]:
        """Tell which settings could be almost anywhere in the ranking of their stake."""
        found = dict.fromkeys(rows, False)
        asked = np.array(rows, dtype=np.int64)
        for members, ranking in self.rankings:
            places = np.searchsorted(members, asked)
            places[places == len(members)] = 0
            here = members[places] == asked if len(members) else np.zeros(len(asked), dtype=bool)
            answers = ranking.uncertain_at(places[here])
            found |= dict(zip(asked[here].tolist(), answers.tolist(), strict=True))
        return found


def why_apart(tests: Sequence[SavedTest]) -> str | None:
    """Say why some tests cannot be compared together, or None if they can."""
    first = tests[0]
    differences = {
        "ne portent pas sur le même jeu": lambda test: test.game,
        "n'ont pas le même nombre de passages": lambda test: test.passes,
        "n'utilisent pas la même version de l'historique": lambda test: test.history,
        "viennent de deux versions du moteur de calcul": lambda test: test.engine,
        "viennent de deux versions du jeu": lambda test: test.game_version,
        "n'ont pas les mêmes indicateurs": lambda test: test.indicators,
    }
    for reason, read in differences.items():
        other = next((test for test in tests if read(test) != read(first)), None)
        if other is not None:
            return f"Les tests n° {first.number} et {other.number} {reason}."
    return None


@dataclass(eq=False)
class Board:
    database: Database
    tests: Sequence[SavedTest]
    installed: Installed
    stake: int | None = None
    """Only compare the settings of this stake."""
    only_choices: Wanted = field(default_factory=dict)
    only_parameters: Wanted = field(default_factory=dict)

    def __post_init__(self):
        self.names = self.tests[0].indicators.names
        self.passes = self.tests[0].passes
        self._tests = {test.id.bytes: test for test in self.tests}
        known = sum(test.computed for test in self.tests)
        self.too_many = known > MOST_ROWS and self._count() > MOST_ROWS
        """Whether the comparison has to be narrowed down. It then holds no row."""
        self._load()

    def _condition(self) -> tuple[str, list]:
        marks = ", ".join("?" * len(self.tests))
        condition, values = f"test IN ({marks})", list(self._tests)
        if self.stake is not None:
            condition, values = f"{condition} AND stake = ?", [*values, self.stake]
        narrowed = {}
        if self.only_choices:
            narrowed["choices"] = matching_sets(self.sets, self.only_choices)
        if self.only_parameters:
            narrowed["variant"] = matching_variants(self.variants, self.only_parameters)
        for column, keys in narrowed.items():
            condition += f" AND hex({column}) IN (SELECT value FROM json_each(?))"
            values.append(json.dumps([key.hex().upper() for key in keys]))
        return condition, values

    def _count(self) -> int:
        condition, values = self._condition()
        query = f"SELECT COUNT(*) FROM results WHERE {condition} AND state != 'failed'"
        return self.database.one(query, values)[0]

    def _load(self) -> None:
        condition, values = self._condition()
        query = f"SELECT cause, COUNT(*) AS size FROM results WHERE {condition}"
        rows = self.database.read(f"{query} AND state = 'failed' GROUP BY cause", values)
        self.failures = {row["cause"]: row["size"] for row in rows}
        numbers = [f"p{n}" for n in range(len(self.names))]
        numbers += [f"o{n}" for n in range(len(OBJECTIVES))]
        numbers += ["v0", "ifnull(m0, 0)"]
        # Only what every row needs to be ranked: the rest is read when it is used.
        names = ["id", "test", "choices", "variant", "state", "weakness", "stake"]
        if len(self.tests) > 1:
            names.append("setting")
        rows = [] if self.too_many else self._select(", ".join(names + numbers))
        self._kept = self._keep(rows)
        """Places of the rows that are compared, among all those of the tests."""
        if len(self._kept) < len(rows):
            rows = [rows[place] for place in self._kept]
        columns = list(zip(*rows, strict=True)) or [()] * len(names + numbers)
        self.ids, self._test, self._choices, self._variant = columns[:4]
        self.states, self.weaknesses = columns[4:6]
        self.stakes = np.array(columns[6], dtype=np.int64)
        found = np.array(columns[len(names) :], dtype=float).reshape(len(numbers), -1)
        self.partials = found[: len(self.names)].T
        self._objective_margins = dict(zip(OBJECTIVES, found[len(self.names) : -2], strict=True))
        value, half = found[-2:]
        self.returns = (float((value - half).min()), float((value + half).max())) if rows else None
        """Lowest and highest returns, margins included."""

    def _select(self, columns: str) -> list[tuple]:
        """Read some columns of every result, always in the same order."""
        condition, values = self._condition()
        cursor = self.database.connection.cursor()
        # Plain tuples: reading tens of thousands of rows by name would take much longer.
        cursor.row_factory = None
        query = f"SELECT {columns} FROM results WHERE {condition} AND state != 'failed'"
        return cursor.execute(f"{query} ORDER BY rowid", values).fetchall()

    def _keep(self, rows: list[tuple]) -> list[int]:
        """Choose the rows to compare: one for each setting at a stake.

        A result with its margin is better than another, then the latest one is.
        """
        places = list(range(len(rows)))
        if len(self.tests) > 1:
            kept: dict[tuple, tuple] = {}
            for place, row in enumerate(rows):
                strength = row[4] == "done", self._tests[row[1]].number, place
                key = row[7], row[6]
                if key not in kept or strength > kept[key]:
                    kept[key] = strength
            places = [strength[2] for strength in kept.values()]
        return places

    @cached_property
    def _measures(self) -> tuple[np.ndarray, np.ndarray]:
        size = len(self.names)
        columns = ", ".join(f"{kind}{n}" for kind in "vm" for n in range(size))
        found = np.array(self._select(columns), dtype=float).reshape(-1, 2 * size)[self._kept]
        return found[:, :size], found[:, size:]

    @cached_property
    def _played(self) -> np.ndarray:
        """Real average stake, then the highest one, of every row."""
        found = np.array(self._select("real_stake, highest_stake"), dtype=float).reshape(-1, 2)
        return found[self._kept]

    @property
    def real_stakes(self) -> np.ndarray:
        return self._played[:, 0]

    @property
    def highest_stakes(self) -> np.ndarray:
        return self._played[:, 1]

    @property
    def values(self) -> np.ndarray:
        """Indicators of every row, in the order of the names."""
        return self._measures[0]

    @property
    def halves(self) -> np.ndarray:
        """Half width of their margins, or NaN where there is none."""
        return self._measures[1]

    def rows(self, rows: list[int]) -> list[dict]:
        """Read everything about a few rows, without reading all the others."""
        marks = ", ".join("?" * len(rows))
        ids = [self.ids[row] for row in rows]
        found = self.database.read(f"SELECT * FROM results WHERE id IN ({marks})", ids)
        by_id = {row["id"]: dict(row) for row in found}
        return [by_id[key] for key in ids]

    @cached_property
    def variants(self) -> dict[bytes, dict]:
        """Versions of the models, with their parameters."""
        return variants(self.database)

    @cached_property
    def sets(self) -> dict[bytes, list[dict]]:
        """Choices that lead to each setting. They are only read to filter."""
        return choice_sets(self.database, self.tests[0].game)

    def __len__(self) -> int:
        return len(self.ids)

    # Each row

    def test_of(self, row: int) -> SavedTest:
        return self._tests[self._test[row]]

    def choices(self, row: int) -> list[dict]:
        query = "SELECT content FROM choice_sets WHERE id = ?"
        return json.loads(self.database.one(query, (self._choices[row],))["content"])

    def variant(self, row: int) -> dict:
        return self.variants[self._variant[row]]

    def mentions(self, row: int) -> list[str]:
        """What has to be said of a result, whether it is ranked or not."""
        return mentions(
            self.test_of(row),
            self.variant(row),
            self.states[row],
            self.weaknesses[row],
            self.installed,
        )

    @cached_property
    def ranked(self) -> np.ndarray:
        """Settings whose margins are known and reliable."""
        pairs = zip(self.states, self.weaknesses, strict=True)
        return np.array([state == "done" and not weakness for state, weakness in pairs], dtype=bool)

    @cached_property
    def _groups(self) -> np.ndarray:
        """The same number for settings of the same version of a model and parameters."""
        kinds = {key: place for place, key in enumerate(dict.fromkeys(self._variant))}
        return np.array([kinds[key] for key in self._variant], dtype=np.int64)

    # Scores and ranks

    @cached_property
    def _spread(self) -> Spread:
        """How the partial scores of the settings with margins vary, all together.

        It takes time to read, and is only needed for weights that the user has changed.
        """
        condition, values = self._condition()
        query = (
            "SELECT id, samples FROM result_details WHERE samples IS NOT NULL"
            f" AND id IN (SELECT id FROM results WHERE {condition})"
        )
        cursor = self.database.connection.cursor()
        cursor.row_factory = None
        found = dict(cursor.execute(query, values).fetchall())
        kept = [found[self.ids[row]] for row in np.flatnonzero(self._measured).tolist()]
        if not kept:
            size = len(self.names)
            return Spread(np.zeros((0, 2, size)), np.zeros((0, size, size)), np.zeros(0))
        if len({len(samples) for samples in kept}) > 1:
            return Spread.stack([Spread.from_bytes(samples) for samples in kept])
        header = np.frombuffer(kept[0][:12], dtype="<i4")
        histories, size, _ = header.tolist()
        whole = np.frombuffer(b"".join(kept), dtype="<f4").reshape(len(kept), -1)
        played = whole[:, 2].copy().view("<i4")
        split = 3 + histories * size
        return Spread(
            whole[:, 3:split].reshape(-1, histories, size),
            whole[:, split:].reshape(-1, size, size),
            played.ravel(),
        )

    @cached_property
    def _big_win_references(self) -> np.ndarray:
        stakes, which = np.unique(np.round(self.real_stakes), return_inverse=True)
        found = np.array([yardstick(int(stake))["big_win"] for stake in stakes])
        return found[which] if len(found) else np.zeros(0)

    @cached_property
    def _measured(self) -> np.ndarray:
        """Results that have their margins, reliable or not."""
        return np.array([state == "done" for state in self.states], dtype=bool)

    def _margins(self, weights: Mapping[str, float], details: bool) -> np.ndarray:
        """Margin of each score, as it was saved if the weights are those of an objective."""
        for objective, saved in self._objective_margins.items():
            usual = default_weights(objective, self.names)
            if not details and all(abs(usual[key] - weights[key]) < 1e-9 for key in usual):
                return saved
        found, rows = np.full(len(self), np.nan), self._measured
        if rows.any():
            place = self.names.index("big_win")
            halves = np.nan_to_num(self.halves[rows, place])
            references = self._big_win_references[rows]
            values = self.values[rows, place]
            found[rows] = score_margins(
                self._spread, weights, self.passes, values, halves, references
            )
        return np.where(self.ranked, found, np.nan)

    def standing(self, weights: Mapping[str, float], details: bool = False) -> Standing:
        """Score and rank every setting. Those without a rank have a 0 instead.

        `details` works the margins out again, even those that were saved.
        """
        size = len(self)
        points = scores(self.partials, weights)
        margins = self._margins(weights, details)
        ranks = np.zeros(size, dtype=np.int64)
        tied = np.zeros(size, dtype=bool)
        rankings = []
        for stake in np.unique(self.stakes):
            rows = np.flatnonzero(self.ranked & (self.stakes == stake))
            found = rank(points[rows], margins[rows], self._groups[rows])
            ranks[rows], tied[rows] = found.ranks, found.tied
            rankings.append((rows, found))
        waiting = sum(
            state == "computed" and not self.test_of(row).lost
            for row, state in enumerate(self.states)
        )
        order = np.argsort(-points, kind="stable")
        return Standing(points, margins, ranks, tied, order, waiting, rankings)

    @cached_property
    def _beaten(self) -> tuple[np.ndarray, np.ndarray]:
        """Beaten settings, without then with the jackpot. Weights do not change them."""
        found = np.zeros((2, len(self)), dtype=bool)
        for stake in np.unique(self.stakes):
            rows = np.flatnonzero(self.ranked & (self.stakes == stake))
            found[:, rows] = beaten(
                self.values[rows],
                self.halves[rows],
                self._groups[rows],
                self.highest_stakes[rows],
                self.names.index("jackpot"),
            )
        return found[0], found[1]

    @property
    def beaten_known(self) -> bool:
        """Whether beaten settings were already looked for."""
        return "_beaten" in self.__dict__

    def beaten(self, weights: Mapping[str, float]) -> np.ndarray:
        """Settings that another one clearly beats. The jackpot only counts if it matters."""
        return self._beaten[1 if weights["jackpot"] > LEAST + 1e-9 else 0]

    def unranked(self) -> Counter:
        """Count the settings that will never be ranked, by cause."""
        found = Counter(self.failures)
        for row in np.flatnonzero(~self.ranked).tolist():
            found.update([each for each in self.mentions(row) if each in WITHOUT_RANK][-1:])
        found.pop(WAITING, None)  # these are only late
        return found

    # Filters, which never change a rank

    def matching(self, wanted: Wanted, parameters: Wanted) -> np.ndarray:
        """Tell which rows have the chosen options and parameters."""
        sets = matching_sets(self.sets, wanted)
        kinds = matching_variants(self.variants, parameters)
        pairs = zip(self._choices, self._variant, strict=True)
        return np.array([choices in sets and kind in kinds for choices, kind in pairs], dtype=bool)

    def across_stakes(self, row: int) -> list[tuple[dict, list[dict]]]:
        """Follow each choice of a setting from one stake to the next, whatever is shown.

        What a setting plays changes with the stake, but not the choices that lead to it.
        """
        marks = ", ".join("?" * len(self.tests))
        # A result with its margins is better than another, then the latest one is.
        query = (
            f"SELECT results.* FROM results JOIN tests ON tests.id = test WHERE test IN ({marks})"
            " AND variant = ? AND results.state != 'failed'"
            " ORDER BY results.state = 'done', tests.number"
        )
        values = [*self._tests, self._variant[row]]
        every = [dict(each) for each in self.database.read(query, values)]
        found = []
        for choice in self.choices(row):
            holding = {key for key, choices in self.sets.items() if choice in choices}
            by_stake = {each["stake"]: each for each in every if each["choices"] in holding}
            found.append((choice, [by_stake[stake] for stake in sorted(by_stake)]))
        return found

    def play(self, row: int) -> dict:
        """What a setting plays, as it was saved with its result."""
        query = "SELECT play FROM result_details WHERE id = ?"
        return json.loads(self.database.one(query, (self.ids[row],))["play"])
