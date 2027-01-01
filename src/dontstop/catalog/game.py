"""The contract of a game, and the check of its structure."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal, NamedTuple

import numpy as np

from dontstop.catalog.choices import Choice, Form, Parameter, Setting, cross
from dontstop.catalog.draws import Draws
from dontstop.catalog.laws import OutcomeLaw, SideLaw, TicketLaw
from dontstop.catalog.rules import Day

MAX_OWN_INDICATORS = 5
HIGHEST_STAKE = 1_000_000
LOWEST_STAKE = 1_000


class ContractError(Exception):
    """A game or a model does not respect its contract. The message names the element."""


class Cost(NamedTuple):
    """Price of one draw in cents, apart for the tickets and for the side games."""

    tickets: int
    side: int


@dataclass(frozen=True)
class Plan:
    """The tickets that a setting plays at each draw, not counting the leftover stake."""

    form: Form
    count: int
    combinations: int
    """How many simple combinations one ticket is worth."""
    options: Mapping[str, Choice] | None = None
    """What else is played, apart from the tickets. None stands for every choice of the
    setting. Two settings with the same tickets and options play the same thing."""


@dataclass(frozen=True)
class SettingsList:
    settings: list[Setting]
    removed: list[tuple[Setting, str]] = field(default_factory=list)
    """Crossings that are not settings of the game, with the reason."""


@dataclass(frozen=True)
class EntryLimits:
    """Limits that the rules set on one slip."""

    tickets: int
    cents: int


@dataclass(frozen=True)
class Note:
    """Something the user must know about the game, with its explanation."""

    title: str
    text: str
    place: Literal["results", "help"] = "results"
    applies_with: Mapping[str, tuple[Choice, ...]] = field(default_factory=dict)
    """Options it is about. Empty: every setting of the game."""

    def concerns(self, setting: Mapping[str, Choice]) -> bool:
        return all(setting.get(key) in values for key, values in self.applies_with.items())


@dataclass(frozen=True)
class Indicator:
    """An indicator of the game's own: the average, per ticket played, of what it counts."""

    key: str
    label: str
    help: str
    count: Callable[[np.ndarray], np.ndarray]
    """What to count for a ticket, from what it pays in cents. Never negative."""
    reference: Callable[[int], float]
    """Value of the yardstick for a stake in cents. Always above 0."""


@dataclass(frozen=True)
class NextDraw:
    day: date
    deadline: datetime
    """Last moment to play, in Paris time."""


@dataclass(frozen=True)
class Match:
    """One draw of the day, with the numbers that a ticket got right."""

    label: str
    drawn: Mapping[str, list[int]]
    """Numbers drawn, by pool key."""
    good: Mapping[str, list[int]]


class HistoryFile(NamedTuple):
    """An official file, or the reason why it could not be downloaded."""

    name: str
    content: bytes = b""
    first: date | None = None
    """First and last dates of the period it covers, when the site tells them."""
    last: date | None = None
    error: Exception | None = None


class Game(ABC):
    """A game of chance. Drop a file that holds a subclass in `dontstop/games` to add one."""

    key: str
    name: str
    order: int
    """Place in the list of games."""
    VERSION: int
    """To increase when a correction changes results, or the list of indicators."""
    logo: str | None = None
    data_source: Literal["real", "generated"] = "real"
    regular_calendar: bool = True
    """False when the dates of the draws cannot be worked out in advance."""
    indicators: tuple[Indicator, ...] = ()
    entry_limits: EntryLimits | None = None
    first_date: date | None = None
    source_page: str | None = None
    source_hosts: tuple[str, ...] = ()
    """Sites, with their subdomains, where the history and the logo can be read."""
    source_size: int | None = None
    """Rough size of the download, in bytes."""

    @property
    def version(self) -> str:
        """Version numbers of the game and of the games it derives from, oldest first."""
        own = [cls.__dict__["VERSION"] for cls in type(self).__mro__ if "VERSION" in cls.__dict__]
        return ".".join(map(str, reversed(own)))

    # Options and settings

    @abstractmethod
    def parameters(self) -> tuple[Parameter, ...]:
        """Options of the game, in display order."""

    def every_setting(self) -> list[Setting]:
        """Settings that all the values that can be evaluated give."""
        return self.settings(
            {
                parameter.key: [value.key for value in parameter.values if not value.unavailable]
                for parameter in self.parameters()
            }
        ).settings

    def settings(self, choices: Mapping[str, Iterable[Choice]]) -> SettingsList:
        """Settings that the ticked values give."""
        return SettingsList(cross(self.parameters(), choices))

    @abstractmethod
    def is_allowed(self, setting: Setting) -> bool:
        """Tell if the rules of the game allow this setting."""

    @property
    @abstractmethod
    def largest_form(self) -> Form:
        """The pools of numbers, with the most numbers a ticket can pick in each."""

    @abstractmethod
    def form(self, setting: Setting) -> Plan:
        """Tickets that the setting plays at each draw."""

    @abstractmethod
    def is_valid(self, tickets: np.ndarray, form: Form) -> bool:
        """Tell if every ticket respects the rules and has the requested form."""

    @staticmethod
    def well_formed(tickets: np.ndarray, form: Form) -> bool:
        """Tell if the tickets hold the right count of different numbers, within bounds."""
        if tickets.ndim != 2 or tickets.shape[1] != form.width or tickets.dtype.kind not in "iu":
            return False
        for index, pool in enumerate(form.pools):
            numbers = np.sort(tickets[:, form.columns(index)], axis=1)
            if (numbers < pool.low).any() or (numbers > pool.high).any():
                return False
            if (numbers[:, 1:] == numbers[:, :-1]).any():
                return False
        return True

    # Prices

    @property
    @abstractmethod
    def price_dates(self) -> tuple[Day, ...]:
        """First day of each period during which no price changes."""

    @abstractmethod
    def cost(self, setting: Setting, day: Day) -> Cost:
        """Price of one draw for this setting, leftover stake not included."""

    @abstractmethod
    def filler(self, setting: Setting) -> Callable[[Day], int] | None:
        """Price of a ticket bought with the leftover stake, or None if there is none."""

    # Winnings

    @abstractmethod
    def outcome_law(self, setting: Setting, ticket_law: TicketLaw, draws: Draws) -> OutcomeLaw:
        """Law of what one ticket pays at each draw."""

    @abstractmethod
    def payout(
        self, setting: Setting, tickets: np.ndarray, draws: Draws
    ) -> tuple[np.ndarray, np.ndarray]:
        """Cents paid by each ticket, and the part of them that comes from the top prize.

        `tickets` has the shape (draws, tickets, numbers); the results, (draws, tickets).
        """

    def win_probability(
        self, setting: Setting, ticket_law: TicketLaw, draws: Draws, amount: int
    ) -> np.ndarray:
        """Chance, at each draw, that one ticket pays at least `amount` cents."""
        law = self.outcome_law(setting, ticket_law, draws)
        return np.where(law.amounts >= amount, law.probabilities, 0).sum(axis=1)

    @abstractmethod
    def jackpot_probability(
        self, setting: Setting, tickets: np.ndarray | tuple[TicketLaw, int], draws: Draws
    ) -> np.ndarray:
        """Chance, before the numbers are known, that a combination pays a million euros.

        `tickets` holds the tickets of each draw, or their law and their count. A
        combination played twice at the same draw counts once.
        """

    @abstractmethod
    def side_law(self, setting: Setting, combinations: int, draws: Draws) -> tuple[SideLaw, ...]:
        """Laws of the winnings that do not depend on the numbers played.

        `combinations` is how many simple combinations are bought at each draw.
        """

    @abstractmethod
    def matches(
        self, setting: Setting, ticket: np.ndarray, draws: Draws, index: int
    ) -> tuple[Match, ...]:
        """Good numbers of a ticket, apart for each draw of that day."""

    def unpredictable(self, setting: Setting) -> str | None:
        """What to say of an option whose numbers are handed out when playing, if any."""
        return None

    def notes(self) -> tuple[Note, ...]:
        """What the user must know: estimates, past promotions, ways to play left out."""
        return ()

    # Draws

    @abstractmethod
    def redraw(self, history: Draws, count: int, rng: np.random.Generator) -> Draws:
        """Make up `count` draws that follow the law of the game, with real payouts."""

    def generate(self, rng: np.random.Generator) -> Draws:
        """Create the history of a game with generated data."""
        raise NotImplementedError

    @property
    def rules_end(self) -> date | None:
        """Last day of the rules the game knows, when a new formula is announced."""
        return None

    def next_draws(self, after: datetime, count: int) -> tuple[NextDraw, ...]:
        """Next draws whose deadline comes after `after`, as long as the rules are known."""
        raise NotImplementedError

    def fetch_history(self, client) -> list[HistoryFile]:
        """Find and download the official files with a `dontstop.history.client.Client`."""
        raise NotImplementedError

    def read_history(self, file: HistoryFile):
        """Read and check an official file, downloaded or imported.

        Returns a `dontstop.history.reading.ReadHistory`, or raises a `HistoryError`.
        """
        raise NotImplementedError


def check_parameters(parameters: tuple[Parameter, ...]) -> None:
    """Raise `ContractError` if a parameter of a game or a model is badly formed."""
    seen: dict[str, set[Choice]] = {}
    for parameter in parameters:
        if not parameter.key or not parameter.label or parameter.key in seen:
            raise ContractError(f"parameters: « {parameter.key} » est vide ou en double")
        keys = [value.key for value in parameter.values]
        if not keys or len(set(keys)) != len(keys):
            raise ContractError(f"parameters: les valeurs de « {parameter.key} » manquent")
        usable = {value.key for value in parameter.values if value.unavailable is None}
        if not parameter.checked or not set(parameter.checked) <= usable:
            raise ContractError(f"parameters: valeur cochée inconnue pour « {parameter.key} »")
        for other, wanted in parameter.applies_with.items():
            if not wanted or not set(wanted) <= seen.get(other, set()):
                raise ContractError(f"parameters: « {parameter.key} » dépend de « {other} »")
        seen[parameter.key] = set(keys)


def _overrides(game: Game, method: str) -> bool:
    return getattr(type(game), method) is not getattr(Game, method)


def check_game(game: Game) -> None:
    """Raise `ContractError` if the structure of the game is wrong. Nothing is played."""
    for name, kind in (("key", str), ("name", str), ("order", int)):
        if not isinstance(getattr(game, name, None), kind) or getattr(game, name) == "":
            raise ContractError(f"{name}: absent ou invalide")
    for cls in type(game).__mro__:
        if "VERSION" in cls.__dict__ and not isinstance(cls.__dict__["VERSION"], int):
            raise ContractError("VERSION: un nombre entier est attendu")
    if not isinstance(getattr(game, "VERSION", None), int):
        raise ContractError("VERSION: absent")
    if game.data_source == "real":
        for name in ("first_date", "source_page", "source_hosts", "source_size"):
            if not getattr(game, name):
                raise ContractError(f"{name}: absent")
        methods = ("next_draws", "fetch_history", "read_history")
    elif game.data_source == "generated":
        methods = ("generate",)
    else:
        raise ContractError("data_source: « real » ou « generated » est attendu")
    for method in methods:
        if not _overrides(game, method):
            raise ContractError(f"{method}: absent")
    if not game.price_dates:
        raise ContractError("price_dates: absent")
    parameters = game.parameters()
    if not parameters:
        raise ContractError("parameters: absent")
    check_parameters(parameters)
    if len(game.indicators) > MAX_OWN_INDICATORS:
        raise ContractError(f"indicators: {MAX_OWN_INDICATORS} au plus")
    for indicator in game.indicators:
        reference = indicator.reference
        if not callable(reference) or not all(
            reference(stake) > 0 for stake in (LOWEST_STAKE, HIGHEST_STAKE)
        ):
            raise ContractError(f"indicators: « {indicator.key} » n'a pas de référence positive")
    for note in game.notes():
        if not note.title or not note.text:
            raise ContractError("notes: une mention n'a pas d'explication")
