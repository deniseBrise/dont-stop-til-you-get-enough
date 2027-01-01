"""Bring the draws of official files and the known history together."""

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Difference:
    """A known draw that the files change, or leave out when `offered` is None."""

    day: date
    known: str
    offered: str | None


@dataclass
class Merge:
    contents: dict[date, str]
    added: list[date] = field(default_factory=list)
    corrected: list[Difference] = field(default_factory=list)
    doubts: list[Difference] = field(default_factory=list)
    """Differences the user has to settle. The known value is kept meanwhile."""


def merge(known: dict[date, str], files: list[dict[date, str]], downloaded: bool) -> Merge:
    """Complete the known draws with those of the files, joined first.

    A file that goes further than the known history is the better source. One that stops
    at the same draw is too if it was downloaded; if it was imported, nobody knows which
    of the two is the latest. An older file changes nothing.
    """
    offered = {day: content for file in sorted(files, key=min) for day, content in file.items()}
    result = Merge(dict(known))
    last_known, last_offered = max(known, default=date.min), max(offered)
    newer = last_offered > last_known or (last_offered == last_known and downloaded)
    for day, content in offered.items():
        if day not in known:
            result.contents[day] = content
            result.added.append(day)
        elif known[day] != content:
            difference = Difference(day, known[day], content)
            if newer:
                result.contents[day] = content
                result.corrected.append(difference)
            elif last_offered == last_known:
                result.doubts.append(difference)
    for day, content in known.items():
        if day not in offered and any(min(file) <= day <= max(file) for file in files):
            result.doubts.append(Difference(day, content, None))
    return result
