"""How dates, amounts and numbers are written in French."""

from datetime import date, datetime

MONTHS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
NARROW_SPACE = "\u202f"
NO_BREAK_SPACE = "\u00a0"


def long_date(day: date, weekday: bool = False) -> str:
    """Write « 28 décembre 2026 », or « lundi 28 décembre 2026 »."""
    first = "1er" if day.day == 1 else str(day.day)
    text = f"{first} {MONTHS[day.month - 1]} {day.year}"
    return f"{WEEKDAYS[day.weekday()]} {text}" if weekday else text


def moment(at: datetime) -> str:
    """Write « 28 décembre 2026 à 14 h 05 »."""
    return f"{long_date(at.date())} à {at.hour} h {at.minute:02d}"


def number(value: float, digits: int = 0) -> str:
    """Write a number with a decimal comma and a thin space every three digits."""
    text = f"{value:,.{digits}f}"
    return text.replace(",", NARROW_SPACE).replace(".", ",")


def euros(cents: float, digits: int | None = None) -> str:
    """Write an amount in euros, without cents when it is a whole number of euros."""
    if digits is None:
        digits = 0 if round(cents) % 100 == 0 else 2
    return f"{number(cents / 100, digits)}{NO_BREAK_SPACE}€"


def percent(share: float, digits: int = 1) -> str:
    return f"{number(share * 100, digits)}{NO_BREAK_SPACE}%"


def count(value: int, singular: str, plural: str | None = None) -> str:
    """Write « 1 tirage » or « 3 tirages »."""
    word = singular if abs(value) < 2 else plural or f"{singular}s"
    return f"{number(value)} {word}"


def listing(items: list[str]) -> str:
    """Write « a, b et c »."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} et {items[-1]}"


def ordinal(rank: int) -> str:
    """Write « 1er » or « 2e »."""
    return "1er" if rank == 1 else f"{number(rank)}e"


def typeset(text: str) -> str:
    """Keep the marks that French sets apart from starting, or ending, a line."""
    for mark in "?!;":
        text = text.replace(f" {mark}", f"{NARROW_SPACE}{mark}")
    for loose, tight in ((" :", ":"), (" »", "»"), ("« ", "«")):
        space = f"{NO_BREAK_SPACE}{tight}" if loose[0] == " " else f"{tight}{NO_BREAK_SPACE}"
        text = text.replace(loose, space)
    return text
