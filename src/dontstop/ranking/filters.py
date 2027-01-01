"""Find results by the options and the parameters that lead to them.

Many results share the same choices, or the same parameters. These few sets are searched
instead of the results themselves.
"""

import json
from collections.abc import Mapping, Sequence

from dontstop.catalog.choices import Choice
from dontstop.storage.database import Database

type Wanted = Mapping[str, Sequence[Choice]]
"""For some keys, the values that are kept. The others do not matter."""


def choice_sets(database: Database, game: str) -> dict[bytes, list[dict]]:
    """Every set of choices of a game: all those that play the same thing."""
    rows = database.read("SELECT id, content FROM choice_sets WHERE game = ?", (game,))
    return {row["id"]: json.loads(row["content"]) for row in rows}


def variants(database: Database) -> dict[bytes, dict]:
    """Every version of a model, with its parameters."""
    rows = database.read("SELECT * FROM variants")
    return {
        row["id"]: {
            "model": row["model"],
            "version": row["version"],
            "number": row["number"],
            "parameters": json.loads(row["parameters"]),
        }
        for row in rows
    }


def fits(choices: Mapping[str, Choice], wanted: Wanted) -> bool:
    return all(choices.get(key) in values for key, values in wanted.items())


def matching_sets(sets: Mapping[bytes, list[dict]], wanted: Wanted) -> set[bytes]:
    """Keep the sets where a same choice has all the values that are asked for."""
    wanted = {key: set(values) for key, values in wanted.items() if values}
    return {key for key, choices in sets.items() if any(fits(each, wanted) for each in choices)}


def matching_variants(known: Mapping[bytes, dict], wanted: Wanted) -> set[bytes]:
    wanted = {key: set(values) for key, values in wanted.items() if values}
    return {key for key, variant in known.items() if fits(variant["parameters"], wanted)}
