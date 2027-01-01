"""The Loto of the FDJ. Amounts are in cents; `docs/sources-loto.md` gives the sources."""

import itertools
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import cache
from html.parser import HTMLParser
from typing import ClassVar
from zoneinfo import ZoneInfo

import numpy as np

from dontstop.catalog.choices import Form, Parameter, Pool, Setting, Value
from dontstop.catalog.draws import Draws, made_up_days
from dontstop.catalog.game import (
    Cost,
    EntryLimits,
    Game,
    HistoryFile,
    Match,
    NextDraw,
    Note,
    Plan,
    SettingsList,
)
from dontstop.catalog.laws import OutcomeLaw, SideLaw, TicketLaw
from dontstop.catalog.rules import Schedule
from dontstop.history.client import Client, DownloadError, RefusedError
from dontstop.history.reading import (
    ReadHistory,
    RowReader,
    need_columns,
    no_draws,
    official_rows,
    parse_day,
)

PARIS = ZoneInfo("Europe/Paris")
JACKPOT = 100_000_000
PICKED = 5
"""Numbers drawn, and numbers of a simple combination."""

# Ranks 1 to 9 by count of good numbers, without then with the Chance number. 0: nothing.
RANKS = ((0, 9), (0, 9), (8, 7), (6, 5), (4, 3), (2, 1))
# Ranks 1 to 4 of the second draw by count of good numbers.
SECOND_RANKS = (0, 0, 4, 3, 2, 1)

# Numéro7, article 8.3 of its rules (ANJ decision 2026-PR-021), for a game at 1 €. For each
# prize in euros, the "one chance in" of every line that pays it, without then with the
# « +ou–1 » option. A game at 2 € doubles the prizes.
NUMERO7_TABLE: dict[float, list[float]] = {
    250_000: [10_000_000],
    25_000: [1_111_111] * 2,
    2_501: [1_111_111] * 2,
    2_500: [123_457] * 2,
    505: [1_111_111] * 2,
    501: [123_457] * 2,
    500: [12_346] * 2,
    100: [1_111_111],
    55: [123_457] * 2,
    51: [12_346] * 2,
    50: [1_235] * 2,
    10: [12_346],
    6: [1_235] * 2,
    5: [123] * 2,
    2: [123],
    1: [12.3] * 2,
}
NUMERO7_TABLE_WITH_OPTION: dict[float, list[float]] = {
    250_000: [10_000_000],
    30_000: [714_286],
    25_000: [1_428_572] * 2,
    3_000: [94_340] * 2,
    2_501: [1_428_572, 714_286] * 2,
    2_500: [204_082] * 2,
    601: [119_048] * 2,
    600: [12_346] * 2,
    505: [1_428_572] * 2,
    501.5: [357_143] * 2,
    501: [204_082, 79_366] * 2,
    500: [20_409] * 2,
    100: [1_428_572],
    65: [161_291] * 2,
    61: [15_433] * 2,
    60: [1_544] * 2,
    56: [238_096] * 2,
    55: [204_082] * 2,
    51.5: [39_683] * 2,
    51: [20_409, 7_937] * 2,
    50: [2_041] * 2,
    11: [21_368] * 2,
    10: [20_409],
    7: [2_081] * 2,
    6.5: [3_517] * 2,
    6: [208, 208, 2_041, 794, 2_041, 794],
    5: [205] * 2,
    2.5: [333] * 2,
    2: [205, 63.14, 63.14],
    1.5: [34.97] * 2,
    1: [20.41, 7.04] * 2,
}
NUMERO7_GAMES = ("1", "1+", "2", "2+")


@dataclass(frozen=True)
class Prices:
    """Prices of a simple combination and of its part in the second draw."""

    ticket: int
    second_draw: int


@cache
def numero7_law(formula: str) -> OutcomeLaw:
    """Law of one Numéro7 game: « 1 » or « 2 » euros, followed by « + » for « +ou–1 »."""
    table = NUMERO7_TABLE_WITH_OPTION if formula.endswith("+") else NUMERO7_TABLE
    euros = int(formula[0])
    amounts = np.array([[round(prize * 100) * euros for prize in table]], dtype=np.int64)
    probabilities = np.array([[sum(1 / one_in for one_in in lines) for lines in table.values()]])
    return OutcomeLaw(probabilities, amounts, np.zeros_like(amounts))


@cache
def _splits(size: int) -> np.ndarray:
    """Combinations of a ticket of `size` numbers that hold r good ones, for m good in all."""
    return np.array(
        [
            [
                math.comb(good, right) * math.comb(size - good, PICKED - right)
                if good <= size
                else 0
                for right in range(PICKED + 1)
            ]
            for good in range(PICKED + 1)
        ],
        dtype=np.int64,
    )


@cache
def _binomials() -> np.ndarray:
    size = 64
    return np.array([[float(math.comb(n, k)) for k in range(size)] for n in range(size)])


class _LinkReader(HTMLParser):
    """Collects the download links of a page: name of the file and address."""

    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "a" and values.get("download") and values.get("href"):
            self.links.append((values["download"], values["href"]))


class Loto(Game):
    key = "loto"
    name = "Loto"
    order = 10
    VERSION = 1
    logo = "https://cdn-media.fdj.fr/static/contrib/images/2025-02/Sous_Menu_Logo_loto.svg"
    first_date = date(2019, 11, 6)
    source_page = "https://www.fdj.fr/jeux-de-tirage/loto/historique"
    source_hosts = ("fdj.fr",)
    source_size = 190_000
    entry_limits = EntryLimits(tickets=6, cents=400_000)

    # What a game derived from the Loto can redefine.
    NUMBERS: ClassVar = Pool("numbers", "Numéros", 1, 49)
    CHANCES: ClassVar = Pool("chance", "Numéro Chance", 1, 10)
    HISTORY_NAME: ClassVar = "loto_"
    """Start of the names of its files on the official page, followed by a year and a month."""
    HISTORY_URL: ClassVar = (
        "https://www.sto.api.fdj.fr/anonymous/service-draw-info/v3/documentations/"
        "1a2b3c4d-9876-4562-b3fc-2c963f66afp6"
    )
    """Last known address of the current file, if the page cannot be read."""
    HAS_SECOND_DRAW: ClassVar = True
    RULES: ClassVar = Schedule((date(2019, 11, 6), Prices(220, 80)), end=date(2027, 10, 3))
    DRAW_WEEKDAYS: ClassVar = (0, 2, 5)
    DEADLINE: ClassVar = time(20, 15)
    MULTIPLE_CHANCES: ClassVar = {5: 10, 6: 10, 7: 8, 8: 3, 9: 1}
    """Most Chance numbers allowed for each count of numbers."""

    # Options and settings

    def parameters(self) -> tuple[Parameter, ...]:
        second_draw = Parameter(
            "second_draw",
            "2nd tirage",
            (Value("no", "sans", short=""), Value("yes", "avec", short="2nd tirage")),
            ("no", "yes"),
            help="Un second tirage de 5 numéros le même soir, pour 0,80 € de plus par "
            "combinaison de 5 numéros. Le numéro Chance n'y compte pas.",
        )
        multiple = {"multiple": ("yes",)}
        return (
            *((second_draw,) if self.HAS_SECOND_DRAW else ()),
            Parameter(
                "numero7",
                "Numéro7",
                self._numero7_values(),
                ("none", "1+"),
                help="Un ou deux numéros à 7 chiffres, attribués au hasard par la FDJ et "
                "comparés à celui du jour. L'option « +ou–1 » double la mise et permet de "
                "décaler un chiffre de 1. Ce jeu s'appelait Joker+ avant le 30 mars 2026.",
            ),
            Parameter(
                "multiple",
                "Grilles multiples",
                (
                    Value("no", "non", short=""),
                    Value("yes", "oui", short="grilles multiples"),
                ),
                ("no",),
                help="« Non » joue des grilles simples, et l'argent qui reste sur la mise en "
                "achète d'autres. « Oui » ne joue que des grilles multiples, et l'argent qui "
                "reste n'est pas joué. Une grille de 7 numéros et 1 numéro Chance équivaut à "
                "21 grilles simples, qui ont toujours au moins 3 numéros en commun. Elles "
                "gagnent ou perdent donc souvent ensemble : le retour moyen est le même, mais "
                "les résultats sont plus extrêmes.",
            ),
            Parameter(
                "numbers",
                "Numéros cochés",
                tuple(Value(count, f"{count} numéros") for count in self.MULTIPLE_CHANCES),
                (7,),
                help="Nombre de numéros cochés sur chaque grille multiple.",
                applies_with=multiple,
            ),
            Parameter(
                "chances",
                "Numéros Chance",
                tuple(
                    Value(count, f"{count} numéro{'s' if count > 1 else ''} Chance")
                    for count in range(1, max(self.MULTIPLE_CHANCES.values()) + 1)
                ),
                (1,),
                help="Nombre de numéros Chance cochés sur chaque grille multiple.",
                applies_with=multiple,
            ),
            Parameter(
                "tickets",
                "Grilles par tirage",
                tuple(
                    Value(count, f"{count} grille{'s' if count > 1 else ''}")
                    for count in (1, 2, 5, 10, 30, 100)
                ),
                (1, 10),
                help="Nombre de grilles jouées à chaque tirage, toutes de la même forme.",
            ),
        )

    @staticmethod
    def _numero7_values() -> tuple[Value, ...]:
        def label(game: str) -> str:
            return f"{game[0]}\N{NO-BREAK SPACE}€" + (" avec +ou–1" if "+" in game else "")

        texts = {game: label(game) for game in NUMERO7_GAMES}
        for pair in itertools.combinations_with_replacement(NUMERO7_GAMES, 2):
            texts["&".join(pair)] = " et ".join(map(label, pair))
        return (
            Value("none", "aucun jeu", short=""),
            *(Value(key, text, short=f"Numéro7 {text}") for key, text in texts.items()),
        )

    def settings(self, choices) -> SettingsList:
        found = super().settings(choices)
        reason = (
            f"Une grille de {PICKED} numéros et 1 numéro Chance est une grille simple : elle se "
            "teste avec la valeur « non » des grilles multiples."
        )
        simple = lambda item: (item.get("numbers"), item.get("chances")) == (PICKED, 1)  # noqa: E731
        return SettingsList(
            [item for item in found.settings if not simple(item)],
            [(item, reason) for item in found.settings if simple(item)],
        )

    def is_allowed(self, setting: Setting) -> bool:
        if setting["multiple"] == "no":
            return True
        return setting["chances"] <= self.MULTIPLE_CHANCES[setting["numbers"]]

    @property
    def largest_form(self) -> Form:
        most = self.MULTIPLE_CHANCES
        return Form((self.NUMBERS, self.CHANCES), (max(most), max(most.values())))

    def form(self, setting: Setting) -> Plan:
        numbers, chances = self._counts(setting)
        return Plan(
            Form((self.NUMBERS, self.CHANCES), (numbers, chances)),
            setting["tickets"],
            math.comb(numbers, PICKED) * chances,
            {key: setting[key] for key in ("second_draw", "numero7") if key in setting},
        )

    @staticmethod
    def _counts(setting: Setting) -> tuple[int, int]:
        """Numbers and Chance numbers ticked on each ticket."""
        if setting["multiple"] == "no":
            return PICKED, 1
        return setting["numbers"], setting["chances"]

    def is_valid(self, tickets: np.ndarray, form: Form) -> bool:
        numbers, chances = form.counts
        most = self.MULTIPLE_CHANCES.get(numbers, 0)
        return chances <= most and self.well_formed(tickets, form)

    def _second_draw(self, setting: Setting) -> bool:
        return setting.get("second_draw") == "yes"

    # Prices

    @property
    def price_dates(self) -> tuple[date, ...]:
        return self.RULES.starts

    @property
    def rules_end(self) -> date | None:
        return self.RULES.end

    def cost(self, setting: Setting, day: date) -> Cost:
        numbers, chances = self._counts(setting)
        prices = self.RULES.at(day)
        combinations = math.comb(numbers, PICKED)
        ticket = combinations * chances * prices.ticket
        if self._second_draw(setting):
            ticket += combinations * prices.second_draw
        games = self._numero7_games(setting)
        side = sum(int(game[0]) * (200 if "+" in game else 100) for game in games)
        return Cost(ticket * setting["tickets"], side)

    def filler(self, setting: Setting):
        if setting["multiple"] == "yes":
            return None
        with_second_draw = self._second_draw(setting)

        def price(day: date) -> int:
            prices = self.RULES.at(day)
            return prices.ticket + (prices.second_draw if with_second_draw else 0)

        return price

    # Winnings

    def _ticket_amounts(self, setting: Setting, draws: Draws):
        """Cents paid by a ticket for each count of good numbers.

        Returns the main draw, shape (draws, 6 counts, without or with the Chance number),
        its part from the first rank, and the second draw, shape (draws, 6 counts).
        """
        numbers, chances = self._counts(setting)
        splits = _splits(numbers)
        paid = np.pad(draws["ranks"], ((0, 0), (1, 0)))[:, np.array(RANKS)]
        per_combination = np.einsum("mr,drc->dmc", splits, paid)
        main = chances * per_combination[:, :, :1] + np.stack(
            [
                np.zeros_like(per_combination[:, :, 0]),
                per_combination[:, :, 1] - per_combination[:, :, 0],
            ],
            axis=2,
        )
        first_rank = np.zeros_like(main)
        first_rank[:, :, 1] = splits[:, PICKED] * draws["ranks"][:, :1]
        if not self._second_draw(setting):
            return main, first_rank, None
        second = np.pad(draws["second_ranks"], ((0, 0), (1, 0)))[:, np.array(SECOND_RANKS)]
        return main, first_rank, np.einsum("mr,dr->dm", splits, second)

    def outcome_law(self, setting: Setting, ticket_law: TicketLaw, draws: Draws) -> OutcomeLaw:
        numbers, chances = self._counts(setting)
        main, first_rank, second = self._ticket_amounts(setting, draws)
        allowed, allowed_chances = map(np.array, ticket_law.allowed)
        reachable = np.isin(draws["chance"][:, 0], allowed_chances)
        with_chance = reachable * chances / len(allowed_chances)
        chance = np.stack([1 - with_chance, with_chance], axis=1)
        if second is None:
            good = self._good_law(allowed, numbers, draws)
            probabilities = good[:, :, None] * chance[:, None, :]
            kept = np.array(RANKS) > 0
        else:
            good = self._joint_law(allowed, numbers, draws)
            probabilities = good[:, :, :, None] * chance[:, None, None, :]
            main = main[:, :, None, :] + second[:, None, :, None]
            first_rank = np.broadcast_to(first_rank[:, :, None, :], main.shape)
            kept = (np.array(RANKS) > 0)[:, None, :] | (np.array(SECOND_RANKS) > 0)[None, :, None]
        return OutcomeLaw(probabilities[:, kept], main[:, kept], first_rank[:, kept])

    def _good_law(self, allowed: np.ndarray, numbers: int, draws: Draws) -> np.ndarray:
        """Chance of each count of good numbers at the main draw, shape (draws, 6)."""
        binomials = _binomials()
        reachable = np.isin(draws["numbers"], allowed).sum(axis=1)
        good = np.arange(PICKED + 1)
        rest = numbers - good
        ways = np.where(rest >= 0, binomials[reachable[:, None], good], 0)
        ways = ways * binomials[(len(allowed) - reachable)[:, None], np.maximum(rest, 0)]
        return ways / binomials[len(allowed), numbers]

    def _joint_law(self, allowed: np.ndarray, numbers: int, draws: Draws) -> np.ndarray:
        """Chance of each pair of counts, main and second draw, shape (draws, 6, 6).

        The two draws of a day are not independent for a given ticket: it depends on how
        many numbers they have in common.
        """
        binomials = _binomials()
        in_main = np.isin(draws["numbers"], allowed)
        common = (draws["numbers"][:, :, None] == draws["second"][:, None, :]).any(axis=2)
        both = (in_main & common).sum(axis=1)
        main_only = in_main.sum(axis=1) - both
        second_only = np.isin(draws["second"], allowed).sum(axis=1) - both
        cases, which = np.unique(
            np.stack([both, main_only, second_only], axis=1), axis=0, return_inverse=True
        )
        law = np.zeros((len(cases), PICKED + 1, PICKED + 1))
        for row, (shared, main, second) in enumerate(cases.tolist()):
            others = len(allowed) - shared - main - second
            for i, j, k in itertools.product(range(shared + 1), range(main + 1), range(second + 1)):
                rest = numbers - i - j - k
                if 0 <= rest <= others:
                    law[row, i + j, i + k] += (
                        binomials[shared, i]
                        * binomials[main, j]
                        * binomials[second, k]
                        * binomials[others, rest]
                    )
        return (law / binomials[len(allowed), numbers])[which.ravel()]

    def payout(self, setting: Setting, tickets: np.ndarray, draws: Draws):
        numbers, _ = self._counts(setting)
        main, first_rank, second = self._ticket_amounts(setting, draws)
        rows = np.arange(len(draws))[:, None]
        good = self._count_good(tickets[:, :, :numbers], draws["numbers"])
        chance = self._count_good(tickets[:, :, numbers:], draws["chance"])
        gains = main[rows, good, chance]
        if second is not None:
            gains = gains + second[rows, self._count_good(tickets[:, :, :numbers], draws["second"])]
        return gains, first_rank[rows, good, chance]

    def _count_good(self, tickets: np.ndarray, drawn: np.ndarray) -> np.ndarray:
        """Count the good numbers of each ticket, shape (draws, tickets)."""
        mask = np.zeros((len(drawn), self.NUMBERS.high + self.CHANCES.high + 1), dtype=bool)
        np.put_along_axis(mask, drawn.astype(np.intp), True, axis=1)
        return mask[np.arange(len(drawn))[:, None, None], tickets].sum(axis=2)

    def jackpot_probability(self, setting: Setting, tickets, draws: Draws) -> np.ndarray:
        numbers, chances = self._counts(setting)
        all_numbers = math.comb(self.NUMBERS.size, PICKED)
        if isinstance(tickets, tuple):
            law, count = tickets
            fives = math.comb(len(law.allowed[0]), PICKED)
            distinct = self._expected_distinct(
                fives * len(law.allowed[1]), math.comb(numbers, PICKED) * chances, count
            )
            distinct_fives = self._expected_distinct(fives, math.comb(numbers, PICKED), count)
        else:
            distinct = self._distinct(tickets[:, :, :numbers], tickets[:, :, numbers:])
            distinct_fives = 0
            if self._second_draw(setting):
                distinct_fives = self._distinct(tickets[:, :, :numbers], None)
        main = distinct / (all_numbers * self.CHANCES.size) * (draws["ranks"][:, 0] >= JACKPOT)
        if not self._second_draw(setting):
            return main
        second = distinct_fives / all_numbers * (draws["second_ranks"][:, 0] >= JACKPOT)
        return 1 - (1 - main) * (1 - second)

    @staticmethod
    def _expected_distinct(possible: int, per_ticket: int, count: int) -> float:
        """Average count of different combinations in `count` random tickets."""
        if count == 1:
            return per_ticket
        return possible * (1 - (1 - per_ticket / possible) ** count)

    @staticmethod
    def _distinct(numbers: np.ndarray, chances: np.ndarray | None) -> np.ndarray:
        """Count the different simple combinations of the tickets of each draw."""
        draws, tickets, size = numbers.shape
        per_ticket = math.comb(size, PICKED) * (1 if chances is None else chances.shape[2])
        if tickets == 1:
            return np.full(draws, per_ticket)
        fives = np.array(list(itertools.combinations(range(size), PICKED)))
        weights = 64 ** np.arange(PICKED)
        counts = []
        # A few draws at a time, to keep the arrays small.
        step = max(1, 1_000_000 // (tickets * per_ticket))
        for start in range(0, draws, step):
            part = np.sort(numbers[start : start + step], axis=2).astype(np.int64)
            codes = part[:, :, fives] @ weights
            if chances is not None:
                ticked = chances[start : start + step].astype(np.int64)
                codes = codes[:, :, :, None] * 64 + ticked[:, :, None, :]
            codes = np.sort(codes.reshape(len(part), -1), axis=1)
            counts.append(1 + (codes[:, 1:] != codes[:, :-1]).sum(axis=1))
        return np.concatenate(counts)

    def side_law(self, setting: Setting, combinations: int, draws: Draws) -> tuple[SideLaw, ...]:
        games = self._numero7_games(setting)
        laws = [
            SideLaw("numero7", "Numéro7", numero7_law(game), games.count(game))
            for game in dict.fromkeys(games)
        ]
        chance = draws["codes"] / self._combinations_played(draws)
        amounts = draws["code_payout"][:, None]
        law = OutcomeLaw(chance[:, None], amounts, np.zeros_like(amounts))
        return (*laws, SideLaw("codes", "Codes Loto", law, combinations))

    @staticmethod
    def _numero7_games(setting: Setting) -> list[str]:
        return [] if setting["numero7"] == "none" else setting["numero7"].split("&")

    def _combinations_played(self, draws: Draws) -> np.ndarray:
        """Estimate how many combinations were played, from the winners of ranks 6, 8 and 9."""
        size, chances = self.NUMBERS.size, self.CHANCES.size
        ways = [
            math.comb(PICKED, good) * math.comb(size - PICKED, PICKED - good)
            for good in range(PICKED + 1)
        ]
        without = (ways[3] + ways[2]) * (chances - 1) / chances
        odds = (without + (ways[0] + ways[1]) / chances) / math.comb(size, PICKED)
        return draws["winners"].sum(axis=1) / odds

    def matches(self, setting: Setting, ticket: np.ndarray, draws: Draws, index: int):
        numbers, _ = self._counts(setting)
        played = set(ticket[:numbers].tolist()), set(ticket[numbers:].tolist())
        drawn = {
            "numbers": sorted(draws["numbers"][index].tolist()),
            "chance": draws["chance"][index].tolist(),
        }
        good = {
            "numbers": [number for number in drawn["numbers"] if number in played[0]],
            "chance": [number for number in drawn["chance"] if number in played[1]],
        }
        main = Match("Tirage principal", drawn, good)
        if not self._second_draw(setting):
            return (main,)
        second = sorted(draws["second"][index].tolist())
        found = [number for number in second if number in played[0]]
        return main, Match("2nd tirage", {"numbers": second}, {"numbers": found})

    def unpredictable(self, setting: Setting) -> str | None:
        if setting["numero7"] == "none":
            return None
        return (
            "Le numéro de Numéro7 est attribué par la FDJ au moment de jouer : il ne peut pas "
            "être prédit."
        )

    def notes(self) -> tuple[Note, ...]:
        notes = [
            Note(
                "Gains des codes estimés",
                "La FDJ ne publie pas le nombre de codes en jeu. Il est estimé à partir du "
                "nombre de gagnants de chaque tirage, et la chance de gagner un code aussi.",
            ),
            Note(
                "Jeu en groupe et Packs MultiChances",
                "« Jeu en groupe » et « Packs MultiChances » ne sont pas proposés : ils "
                "partagent entre joueurs des combinaisons déjà couvertes par les grilles "
                "simples et multiples.",
                place="help",
            ),
            Note(
                "Grilles différentes sur un même tirage",
                "Les grilles d'un réglage ont toutes la même forme et les mêmes options. Le "
                "mélange de grilles simples et multiples, de grilles multiples de formes "
                "différentes, ou le 2nd tirage sur une partie seulement des grilles ne sont "
                "donc pas proposés : chaque choix peut être testé séparément.",
                place="help",
            ),
        ]
        if self.HAS_SECOND_DRAW:
            notes.insert(
                1,
                Note(
                    "Promotions passées du 2nd tirage",
                    "Des promotions ont doublé ou triplé les gains du 2nd tirage à certaines "
                    "dates. Elles comptent dans les résultats, mais ne se reproduiront pas "
                    "forcément.",
                    applies_with={"second_draw": ("yes",)},
                ),
            )
        return tuple(notes)

    # Draws

    def fetch_history(self, client: Client) -> list[HistoryFile]:
        try:
            files = self._files_on(client.get(self.source_page).decode("utf-8", "replace"))
        except RefusedError:
            raise
        except DownloadError:
            files = []
        if not files:
            return [HistoryFile(self.HISTORY_NAME, client.get(self.HISTORY_URL))]
        found = []
        for name, url, first, last in files:
            try:
                found.append(HistoryFile(name, client.get(url), first, last))
            except DownloadError as error:
                found.append(HistoryFile(name, b"", first, last, error))
        return found

    def _files_on(self, page: str) -> list[tuple[str, str, date, date | None]]:
        """List the files of the official page that cover the kept period, oldest first."""
        reader = _LinkReader()
        reader.feed(page)
        pattern = re.compile(re.escape(self.HISTORY_NAME) + r"(\d{4})(0[1-9]|1[0-2])")
        found = {}
        for name, url in reader.links:
            if match := pattern.fullmatch(name):
                found[date(int(match[1]), int(match[2]), 1)] = name, url
        starts = sorted(found)
        files = []
        for start, following in itertools.zip_longest(starts, starts[1:]):
            end = following - timedelta(days=1) if following else None
            if end is None or end >= self.first_date:
                files.append((*found[start], start, end))
        return files

    def read_history(self, file: HistoryFile) -> ReadHistory:
        rows = official_rows(file)
        need_columns(rows[0], ["date_de_tirage"])
        dated = sorted(
            ((parse_day(row["date_de_tirage"]), row) for row in rows), key=lambda pair: pair[0]
        )
        # The columns of another period can be different: the dates are checked first.
        end = self.rules_end or date.max
        kept = [(day, row) for day, row in dated if self.first_date <= day <= end]
        before = sum(day < self.first_date for day, _ in dated)
        after = len(dated) - len(kept) - before
        if not kept:
            return ReadHistory(no_draws(), before, after)
        numbers = [f"boule_{n}" for n in range(1, PICKED + 1)]
        ranks = [f"rapport_du_rang{n}" for n in range(1, 10)]
        winners = [f"nombre_de_gagnant_au_rang{n}" for n in (6, 8, 9)]
        codes = ["nombre_de_codes_gagnants", "rapport_codes_gagnants"]
        second = [f"boule_{n}_second_tirage" for n in range(1, PICKED + 1)]
        second_ranks = [f"rapport_du_rang{n}_second_tirage" for n in range(1, 5)]
        needed = [*numbers, "numero_chance", *ranks, *winners, *codes]
        if self.HAS_SECOND_DRAW:
            needed += [*second, *second_ranks]
        need_columns(rows[0], needed)
        columns: dict[str, list] = {}

        def add(name: str, value) -> None:
            columns.setdefault(name, []).append(value)

        for day, row in kept:
            cells = RowReader(day, row)
            add("numbers", cells.numbers(numbers, self.NUMBERS.low, self.NUMBERS.high))
            add("chance", cells.numbers(["numero_chance"], self.CHANCES.low, self.CHANCES.high))
            add("ranks", [cells.cents(name) for name in ranks])
            add("winners", [cells.whole(name) for name in winners])
            if not sum(columns["winners"][-1]):
                raise cells.refuse("aucun gagnant aux rangs 6, 8 et 9")
            add("codes", cells.whole(codes[0]))
            add("code_payout", cells.cents(codes[1]))
            if self.HAS_SECOND_DRAW:
                add("second", cells.numbers(second, self.NUMBERS.low, self.NUMBERS.high))
                add("second_ranks", [cells.cents(name) for name in second_ranks])
        small = {"numbers", "chance", "second"}
        return ReadHistory(
            Draws(
                np.array([day for day, _ in kept], dtype="datetime64[D]"),
                {
                    name: np.array(values, dtype=np.uint8 if name in small else np.int64)
                    for name, values in columns.items()
                },
            ),
            before,
            after,
        )

    def redraw(self, history: Draws, count: int, rng: np.random.Generator) -> Draws:
        def pick(pool: Pool, size: int) -> np.ndarray:
            """Draw different numbers one by one, each among those that are left."""
            picked = np.empty((count, 0), dtype=np.int64)
            for taken in range(size):
                number = rng.integers(0, pool.size - taken, count)
                for earlier in range(taken):
                    number += number >= picked[:, earlier]
                picked = np.sort(np.column_stack([picked, number]), axis=1)
            return (picked + pool.low).astype(np.uint8)

        source = rng.integers(0, len(history), count)
        columns = {name: column[source] for name, column in history.columns.items()}
        columns["numbers"] = pick(self.NUMBERS, PICKED)
        columns["chance"] = pick(self.CHANCES, 1)
        if self.HAS_SECOND_DRAW:
            columns["second"] = pick(self.NUMBERS, PICKED)
        return Draws(made_up_days(history.days, count), columns)

    def next_draws(self, after: datetime, count: int) -> tuple[NextDraw, ...]:
        found: list[NextDraw] = []
        day = max(after.astimezone(PARIS).date(), self.first_date)
        while len(found) < count and (self.rules_end is None or day <= self.rules_end):
            deadline = datetime.combine(day, self.DEADLINE, PARIS)
            if day.weekday() in self.DRAW_WEEKDAYS and deadline > after:
                found.append(NextDraw(day, deadline))
            day += timedelta(days=1)
        return tuple(found)
