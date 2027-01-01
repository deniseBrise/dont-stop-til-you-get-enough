"""UUID of every element: random, or worked out from what defines the element."""

from collections.abc import Mapping
from uuid import UUID, uuid4, uuid5

from dontstop.catalog.choices import canonical
from dontstop.catalog.rules import Day

NAMESPACE = UUID("6f1d2c1e-3a53-4f0b-9a5e-0c8f8f0b7a11")
"""Never change it: every UUID that is worked out would change."""


def new() -> UUID:
    """UUID of a test, a result, a pass or a prediction."""
    return uuid4()


def _from(*definition: object) -> UUID:
    return uuid5(NAMESPACE, canonical(definition))


def named(kind: str, *definition: object) -> UUID:
    """UUID of something that is known by its content."""
    return _from(kind, *definition)


def real_draw(game: str, day: Day) -> UUID:
    """UUID of a real draw, known before its date and kept after a correction."""
    return _from("draw", game, str(day))


def made_up_draw(game: str, seed: int, number: int | None, rank: int) -> UUID:
    """UUID of a draw made at random: generated, fictional, or from a made-up history.

    `number` is the number of the made-up history, or None for generated data.
    """
    return _from("made-up draw", game, str(seed), number, rank)


def setting(definition: Mapping) -> UUID:
    """UUID of a setting, from everything it plays."""
    return _from("setting", definition)


def trial(passage: UUID, setting: UUID, kind: str, amount: int, first: UUID, last: UUID) -> UUID:
    """UUID of a trial, which is never stored.

    `amount` is the stake in cents when `kind` is "stake", or the number of draws of a
    prediction when it is "draws".
    """
    return _from("trial", str(passage), str(setting), kind, amount, str(first), str(last))


def draw_row(draw: UUID, digest: str) -> UUID:
    """Key of the row that holds one state of a draw: a correction adds another row."""
    return _from("draw row", str(draw), digest)
