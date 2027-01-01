"""How results are written, in every screen that shows some."""

from collections.abc import Sequence

import numpy as np

from dontstop import french
from dontstop.ranking.board import Standing
from dontstop.ui import parts

SHARES = ("win", "big_win")


def digits(half: float | None, scale: float = 1.0) -> int:
    """Digits worth writing: one more than what the margin allows to trust."""
    if half is None or not np.isfinite(half) or half <= 0:
        return 2
    return int(min(4, max(1, 1 - np.floor(np.log10(half * scale)))))


def with_margin(text: str, half: str | None) -> str:
    return text if half is None else f"{text} ± {half}"


def known(half: float | None) -> bool:
    return half is not None and bool(np.isfinite(half))


def jackpot_half(value: float, half: float | None) -> float | None:
    """Turn the margin of a chance into a margin of N, for a chance written « 1 sur N »."""
    return half / value**2 if value and known(half) else None


def value_text(name: str, value: float, half: float | None, stake: float) -> str:
    """Write an indicator with its margin, in the unit that suits it. The stake is in cents."""
    if name == "return":
        size = max(2, min(3, digits(half)))
        margin = french.number(half, size) if known(half) else None
        return f"{with_margin(french.number(value, size), margin)} €"
    if name == "median":
        amount = half * stake / 100 if known(half) else None
        # Cents only matter when the margin is that small.
        size = min(2, digits(amount)) if amount is not None and 0 < amount < 1 else 0
        margin = french.number(amount, size) if known(half) else None
        return f"{with_margin(french.number(value * stake / 100, size), margin)} €"
    if name in SHARES:
        size = digits(half, 100)
        margin = french.number(half * 100, size) if known(half) else None
        return f"{with_margin(french.number(value * 100, size), margin)} %"
    if name == "jackpot":
        text = parts.chance(value).replace("1 chance sur", "1 sur")
        half = jackpot_half(value, half)
        return with_margin(text, None if half is None else french.number(half))
    size = digits(half)
    return with_margin(
        french.number(value, size), french.number(half, size) if known(half) else None
    )


WEAKNESSES = {
    "variety": "Les grilles manquent de variété : les mêmes reviennent trop souvent pour que le "
    "retour et les gros gains, qui tiennent à de rares tirages, puissent être mesurés.",
    "passes": "Les passages sont trop peu nombreux pour mesurer le retour et les gros gains. Un "
    "test avec plus de passages peut y suffire.",
}
"""Why a margin is not reliable, for the user to know what to do about it."""


def loss_text(value: float) -> str:
    """Write the average loss that comes with a return, or nothing if it loses nothing."""
    return f"{french.number(1 - value, 2)} € perdu" if value < 1 else ""


def indicator_name(name: str, names: dict) -> str:
    """Name an indicator, from the names kept with a test for those of its game."""
    return parts.INDICATORS.get(name) or names["indicators"].get(name, [name])[0]


def setting_names(names: dict, choices: Sequence[dict], parameters: dict) -> tuple[str, str]:
    """Name a setting: its options, then the model and its parameters."""
    first = parts.setting_name(names["options"], choices[0], short=True)
    others = len(choices) - 1
    if others:
        same = french.count(others, "autre choix qui joue", "autres choix qui jouent")
        first += f" (et {same} pareil)"
    model = names["model"]
    chosen = parts.setting_name(names["parameters"], parameters, short=True)
    return first, f"{model}, {chosen}" if chosen else model


def rank_text(standing: Standing, row: int, uncertain: bool) -> str:
    """Write a rank, or what replaces it."""
    rank = int(standing.ranks[row])
    if rank == 0:
        return "sans rang"
    if uncertain:
        return "incertain"
    return french.ordinal(rank) + (" ex æquo" if standing.tied[row] else "")
