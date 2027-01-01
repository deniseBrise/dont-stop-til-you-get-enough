"""Fictional results, written in the database as a test would."""

import json
from datetime import UTC, datetime, timedelta

import numpy as np

from dontstop.catalog.choices import canonical
from dontstop.evaluation.indicators import COMMON
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.evaluation.yardstick import yardstick
from dontstop.ranking.score import (
    OBJECTIVES,
    Spread,
    default_weights,
    partial_scores,
    score_margins,
    summarize,
)
from dontstop.storage import ids

BONUS = [["no", "sans", ""], ["yes", "avec", "bonus"]]
NUMBERS = [["all", "tous", "tous"], ["low", "1 à 31", "1 à 31"]]
NAMES = {
    "game": "Jeu fictif",
    "model": "Modèle fictif",
    "options": [
        {
            "key": "bonus",
            "label": "Bonus",
            "values": BONUS,
        },
        {
            "key": "tickets",
            "label": "Grilles par tirage",
            "values": [[count, f"{count} grilles", f"{count} grilles"] for count in range(1, 400)],
        },
    ],
    "parameters": [
        {
            "key": "numbers",
            "label": "Numéros",
            "values": NUMBERS,
        }
    ],
    "indicators": {},
}
VERSION = "a" * 64
GAME = "fake"


def insert(connection, table, row):
    names, marks = ", ".join(row), ", ".join("?" * len(row))
    connection.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", [*row.values()])


def add_test(connection, number, history, **changes):
    """Add a fictional test, finished by default, and return its UUID."""
    test = ids.new()
    row = {
        "id": test.bytes,
        "number": number,
        "kind": "test",
        "game": GAME,
        "game_version": "1",
        "model": "fake-model",
        "model_number": 1,
        "version": VERSION,
        "engine": ENGINE_VERSION,
        "app": "0",
        "history": history.bytes,
        "definition": canonical(
            {"stakes": [33_000], "choices": {}, "parameters": {}, "pairs": None, "typed": {}}
        ),
        "names": json.dumps(NAMES),
        "indicators": json.dumps(COMMON),
        "passes": 100,
        "state": "finished",
        "created": (datetime.now(UTC) + timedelta(seconds=number)).isoformat(),
    }
    insert(connection, "tests", row | changes)
    return test


def add_results(connection, test, count, seed=1, stakes=(33_000,), state="done", **changes):
    """Add fictional results close to the yardstick, each for another setting."""
    rng = np.random.default_rng(seed)
    variants = []
    for numbers in ("all", "low"):
        parameters = {"numbers": numbers}
        key = ids.named("variant", "fake-model", VERSION, parameters)
        row = (key.bytes, "fake-model", VERSION, 1, canonical(parameters))
        connection.execute("INSERT OR IGNORE INTO variants VALUES (?, ?, ?, ?, ?)", row)
        variants.append(key)
    results, details, choice_sets, settings = [], [], [], []
    per_stake = count // len(stakes)
    for stake in stakes:
        references = np.array([yardstick(stake)[name] for name in COMMON])
        level = rng.normal(1, 0.08, (per_stake, 1))
        values = references * level * rng.normal(1, 0.04, (per_stake, 5))
        halves = references * rng.uniform(0.01, 0.12, (per_stake, 5))
        noise = rng.normal(0, 1, (per_stake, 60, 5)) * halves[:, None] / 2
        made = partial_scores(np.maximum(values[:, None] + noise, 0), references)
        spreads = [summarize(np.repeat(each[:, None], 2, axis=1)) for each in made]
        big = [each[:, 3] for each in (values, halves, np.tile(references, (per_stake, 1)))]
        saved = [
            score_margins(Spread.stack(spreads), default_weights(name, COMMON), 100, *big)
            for name in OBJECTIVES
        ]
        for place in range(per_stake):
            choices = [
                {"bonus": ("no", "yes")[place % 2], "tickets": place // 4 % 398 + 1, "n": place}
            ]
            if place % 7 == 0:
                choices.append(choices[0] | {"tickets": 399})
            game = changes.get("game", GAME)
            choice_set = ids.named("choices", game, choices)
            choice_sets.append((choice_set.bytes, game, canonical(choices)))
            setting = ids.named("fake setting", place, seed)
            settings.append((setting.bytes, game, "{}"))
            partials = partial_scores(values[place], references)
            row = {
                "id": ids.new().bytes,
                "test": test.bytes,
                "game": GAME,
                "setting": setting.bytes,
                "choices": choice_set.bytes,
                "variant": variants[place // 2 % 2].bytes,
                "stake": stake,
                "real_stake": float(stake),
                "highest_stake": stake,
                "draws": 150,
                "passes": 100,
                "trials": 111_900,
                "state": state,
                "created": datetime.now(UTC).isoformat(),
            }
            for n in range(5):
                row |= {
                    f"v{n}": float(values[place, n]),
                    f"p{n}": float(partials[n]),
                    f"m{n}": float(halves[place, n]) if state == "done" else None,
                }
            for n in range(4):
                row[f"o{n}"] = float(saved[n][place]) if state == "done" else None
            row |= changes
            results.append(tuple(row.values()))
            samples = spreads[place].to_bytes() if state == "done" else None
            details.append(
                (row["id"], "{}", samples, canonical({"references": references.tolist()}))
            )
    names = ", ".join(row)
    marks = ", ".join("?" * len(row))
    connection.executemany(f"INSERT INTO results ({names}) VALUES ({marks})", results)
    connection.executemany(
        "INSERT INTO result_details (id, play, samples, yardstick) VALUES (?, ?, ?, ?)", details
    )
    connection.executemany("INSERT OR IGNORE INTO choice_sets VALUES (?, ?, ?)", choice_sets)
    connection.executemany("INSERT OR IGNORE INTO settings VALUES (?, ?, ?)", settings)
    counted = {"computed": count, "results": count, "settled": count if state == "done" else 0}
    if state == "failed":
        counted = {"failed": count, "results": count}
    changed = ", ".join(f"{name} = {name} + {value}" for name, value in counted.items())
    connection.execute(f"UPDATE tests SET {changed} WHERE id = ?", (test.bytes,))


def multiply_results(connection, test, count):
    """Copy the results of a test until there are `count`, each with values of its own."""
    columns = [row["name"] for row in connection.execute("PRAGMA table_info(results)")]
    moved = {
        name: f"{name} * (0.9 + 0.2 * abs(random() % 1000) / 1000.0)"
        for name in columns
        if name[0] in "vmpo" and name[1:].isdigit()
    }
    moved["id"] = "randomblob(16)"
    picked = ", ".join(moved.get(name, name) for name in columns)
    there = connection.execute("SELECT count(*) FROM results").fetchone()[0]
    while there < count:
        more = min(there, count - there)
        connection.execute(
            f"INSERT INTO results SELECT {picked} FROM results WHERE test = ? LIMIT ?",
            (test.bytes, more),
        )
        there += more
