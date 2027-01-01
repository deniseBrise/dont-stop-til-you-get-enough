"""What a player or a model can choose: parameters, settings and ticket forms."""

import itertools
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

type Choice = str | int
type Setting = dict[str, Choice]
"""One chosen value per parameter that applies."""


@dataclass(frozen=True)
class Value:
    key: Choice
    label: str
    unavailable: str | None = None
    """Why this value cannot be evaluated for now, when it is the case."""
    short: str | None = None
    """What it adds to the short name of a setting. Empty if it plays nothing more."""

    @property
    def in_a_name(self) -> str:
        return self.label if self.short is None else self.short


@dataclass(frozen=True)
class Parameter:
    key: str
    label: str
    values: tuple[Value, ...]
    checked: tuple[Choice, ...]
    """Values ticked when the screen opens for the first time."""
    help: str = ""
    applies_with: Mapping[str, tuple[Choice, ...]] = field(default_factory=dict)
    """Values of the other parameters this one depends on. Empty: it always applies."""

    def applies(self, choices: Mapping[str, Iterable[Choice]]) -> bool:
        """Tell if the parameter applies to at least one of the ticked values."""
        return all(
            set(wanted) & set(choices.get(other, ())) for other, wanted in self.applies_with.items()
        )

    def label_of(self, key: Choice) -> str:
        return next((value.label for value in self.values if value.key == key), str(key))


def cross(
    parameters: Iterable[Parameter], choices: Mapping[str, Iterable[Choice]]
) -> list[Setting]:
    """Cross the ticked values, leaving out the parameters that do not apply."""
    settings: list[Setting] = [{}]
    for parameter in parameters:
        ticked = set(choices.get(parameter.key, ()))
        values = [value.key for value in parameter.values if value.key in ticked]
        crossed = []
        for setting in settings:
            if parameter.applies({key: (value,) for key, value in setting.items()}):
                crossed += [{**setting, parameter.key: value} for value in values]
            else:
                crossed.append(setting)
        settings = crossed
    return settings


def canonical(value: object) -> str:
    """Write a value as text, always the same way, to compare it or derive an identity."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True)
class Pool:
    """A group of consecutive numbers from which a ticket picks some."""

    key: str
    label: str
    low: int
    high: int

    @property
    def size(self) -> int:
        return self.high - self.low + 1

    @property
    def numbers(self) -> range:
        return range(self.low, self.high + 1)


@dataclass(frozen=True)
class Form:
    """How many numbers a ticket picks in each pool."""

    pools: tuple[Pool, ...]
    counts: tuple[int, ...]

    @property
    def width(self) -> int:
        return sum(self.counts)

    @property
    def key(self) -> str:
        return "+".join(map(str, self.counts))

    def columns(self, pool: int) -> slice:
        """Columns of a ticket that hold the numbers of this pool."""
        start = sum(itertools.islice(self.counts, pool))
        return slice(start, start + self.counts[pool])
