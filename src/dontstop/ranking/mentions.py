"""What has to be said of a result: it is out of date, or its margin is missing."""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from dontstop.jobs.store import SavedTest

GAME_GONE = "jeu retiré"
MODEL_GONE = "modèle retiré"
OUTDATED = "à actualiser"
OLD_MODEL = "ancienne version du modèle"
WAITING = "marge en attente"
NEVER = "marge non calculée"
IMPOSSIBLE = "marge impossible à calculer"
UNRELIABLE = "marge non fiable"
WITHOUT_RANK = frozenset({WAITING, NEVER, IMPOSSIBLE, UNRELIABLE})
"""Mentions of the results that take no rank."""


@dataclass(frozen=True)
class Installed:
    """What is up to date now, to tell which results are not."""

    history: UUID | None
    engine: int
    game: str | None
    """Version of the game, or None if its file is gone."""
    models: Mapping[str, str]
    """Fingerprint of each model."""


def mentions(
    test: SavedTest, variant: Mapping, state: str, weakness: str | None, installed: Installed
) -> list[str]:
    """List the mentions of a result, whether it is ranked or not."""
    found = []
    if installed.game is None:
        found.append(GAME_GONE)
    elif (test.history, test.engine, test.game_version) != (
        installed.history,
        installed.engine,
        installed.game,
    ):
        found.append(OUTDATED)
    version = installed.models.get(variant["model"])
    if version is None:
        found.append(MODEL_GONE)
    elif version != variant["version"]:
        found.append(OLD_MODEL)
    if state == "computed":
        found.append(NEVER if test.lost else WAITING)
    elif state == "margin_failed":
        found.append(IMPOSSIBLE)
    if weakness:
        found.append(UNRELIABLE)
    return found
