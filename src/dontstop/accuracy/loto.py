"""The Loto worked out naively, straight from its rules. It shares no code with the game.

Everything is listed one combination at a time, and trials are played in plain loops: it
is slow, but easy to read again against the rules.
"""

import itertools
import math
from dataclasses import dataclass
from fractions import Fraction

import numpy as np

COMBINATIONS = math.comb(49, 5)
RANK = {(5, 1): 1, (5, 0): 2, (4, 1): 3, (4, 0): 4, (3, 1): 5, (3, 0): 6, (2, 1): 7, (2, 0): 8}
RANK |= {(1, 1): 9, (0, 1): 9}
SECOND_RANK = {5: 1, 4: 2, 3: 3, 2: 4}
MILLION = 100_000_000
THOUSAND = 100_000


@dataclass(frozen=True)
class Expected:
    """What a setting should give, and how far the engine may be from it."""

    value: float
    tolerance: float


def numero7_prizes(game: str) -> dict[int, float]:
    """Prizes in cents of a Numéro7 game and their chances, digit by digit."""
    euros, option = int(game[0]), game.endswith("+")
    alone = (0, 100, 500, 5_000, 50_000, 250_000, 2_500_000, 25_000_000)
    helped = (0, 100, 150, 600, 6_000, 60_000, 300_000, 3_000_000)

    def prize(digits, moved=None):
        right = [digit == 0 or place == moved for place, digit in enumerate(digits)]
        if all(right):
            return (alone if moved is None else helped)[7]
        first, last = right.index(False), right[::-1].index(False)
        start = helped if moved is not None and moved < first else alone
        end = helped if moved is not None and moved >= 7 - last else alone
        return start[first] + end[last]

    law: dict[int, float] = {}
    # A digit is right 1 time in 10, one away 2 times, and further away 7 times.
    for digits in itertools.product((0, 1, 2), repeat=7):
        moves = [place for place in range(7) if option and digits[place] == 1]
        best = max([prize(digits), *(prize(digits, place) for place in moves)]) * euros
        law[best] = law.get(best, 0) + math.prod((0.1, 0.2, 0.7)[digit] for digit in digits)
    return law


class LotoReference:
    """Expected results of a setting for a stake, with tickets picked among all numbers."""

    def __init__(self, history, setting: dict, stake: int):
        self.history = history
        self.days = len(history)
        self.second = setting.get("second_draw") == "yes"
        simple = setting["multiple"] == "no"
        self.numbers = 5 if simple else setting["numbers"]
        self.chances = 1 if simple else setting["chances"]
        self.fives = math.comb(self.numbers, 5)
        self.combinations = self.fives * self.chances
        games = setting["numero7"]
        self.games = [] if games == "none" else games.split("&")
        ticket = self.combinations * 220 + (self.fives * 80 if self.second else 0)
        side = sum(int(game[0]) * (200 if "+" in game else 100) for game in self.games)
        cost = setting["tickets"] * ticket + side
        self.draws = stake // cost
        added = (stake - self.draws * cost) // ticket if simple else 0
        self.cost = self.draws * cost + added * ticket
        self.tickets = [
            setting["tickets"] + added // self.draws + (place < added % self.draws)
            for place in range(self.draws)
        ]
        """Tickets played at each draw of a trial."""
        self._laws: dict[int, dict[int, Fraction]] = {}

    # What one ticket pays

    def _ticket_law(self, day: int) -> dict[int, Fraction]:
        """List what a random ticket pays at one day, and its chances."""
        if day not in self._laws:
            self._laws[day] = self._list_outcomes(day)
        return self._laws[day]

    def _list_outcomes(self, day: int) -> dict[int, Fraction]:
        main = set(self.history["numbers"][day].tolist())
        second = set(self.history["second"][day].tolist())
        groups = [main & second, main - second, second - main, set(range(1, 50)) - main - second]
        if not self.second:
            groups = [main, set(), set(), set(range(1, 50)) - main]
        groups = [sorted(group) for group in groups]
        law: dict[int, Fraction] = {}
        possible = math.comb(49, self.numbers) * 10
        for counts in itertools.product(*(range(len(group) + 1) for group in groups[:3])):
            rest = self.numbers - sum(counts)
            if not 0 <= rest <= len(groups[3]):
                continue
            ways = math.prod(
                math.comb(len(group), count)
                for group, count in zip(groups, (*counts, rest), strict=True)
            )
            ticket = [
                number
                for group, count in zip(groups, (*counts, rest), strict=True)
                for number in group[:count]
            ]
            for lucky, times in ((True, self.chances), (False, 10 - self.chances)):
                paid = self._pay(ticket, lucky, day, main, second)
                law[paid] = law.get(paid, 0) + Fraction(ways * times, possible)
        return law

    def _pay(self, ticket, lucky, day, main, second) -> int:
        ranks, second_ranks = self.history["ranks"][day], self.history["second_ranks"][day]
        total = 0
        for five in itertools.combinations(ticket, 5):
            good = len(main.intersection(five))
            for chance in range(self.chances):
                rank = RANK.get((good, int(lucky and chance == 0)))
                total += int(ranks[rank - 1]) if rank else 0
            if self.second:
                rank = SECOND_RANK.get(len(second.intersection(five)))
                total += int(second_ranks[rank - 1]) if rank else 0
        return total

    def _code(self, day: int) -> float:
        """Chance that one code wins."""
        six = Fraction(math.comb(5, 3) * math.comb(44, 2), COMBINATIONS) * Fraction(9, 10)
        eight = Fraction(math.comb(5, 2) * math.comb(44, 3), COMBINATIONS) * Fraction(9, 10)
        nine = Fraction(5 * math.comb(44, 4) + math.comb(44, 5), COMBINATIONS) / 10
        played = int(self.history["winners"][day].sum()) / float(six + eight + nine)
        return int(self.history["codes"][day]) / played

    # Expected results

    def expected(self, codes: bool) -> dict[str, Expected]:
        """Return, big wins and chance of jackpot, with or without the Loto codes."""
        won = 0.0
        quiet, unlucky = [], []  # chances of no big win, and of no jackpot, per ticket
        for day in range(self.days):
            law = self._ticket_law(day)
            won_per_ticket = float(sum(paid * chance for paid, chance in law.items()))
            big = float(sum(chance for paid, chance in law.items() if paid >= THOUSAND))
            code = self._code(day) if codes else 0.0
            payout = int(self.history["code_payout"][day])
            won += sum(self.tickets) * (won_per_ticket + self.combinations * code * payout)
            quiet.append((1 - big) * (1 - code * (payout >= THOUSAND)) ** self.combinations)
            top = self.combinations / (COMBINATIONS * 10)
            top *= int(self.history["ranks"][day][0]) >= MILLION
            other = self.fives / COMBINATIONS * self.second
            other *= int(self.history["second_ranks"][day][0]) >= MILLION
            unlucky.append((top, other))
        side_laws = [numero7_prizes(game) for game in self.games]
        side = sum(paid * chance for law in side_laws for paid, chance in law.items())
        won += self.days * self.draws * side
        side_quiet = math.prod(
            1 - sum(chance for paid, chance in law.items() if paid >= THOUSAND) for law in side_laws
        )
        big_win = jackpot = 0.0
        for start in range(self.days):
            none = no_jackpot = 1.0
            for place, tickets in enumerate(self.tickets):
                day = (start + place) % self.days
                none *= quiet[day] ** tickets * side_quiet
                top, other = unlucky[day]
                no_jackpot *= 1 - self._reached(tickets, self.combinations, COMBINATIONS * 10, top)
                no_jackpot *= 1 - self._reached(tickets, self.fives, COMBINATIONS, other)
            big_win += (1 - none) / self.days
            jackpot += (1 - no_jackpot) / self.days
        # The rules of Numéro7 round their chances: the table the engine uses does too.
        rounding = 2e-3 if self.games else 1e-9
        return {
            "return": Expected(won / (self.days * self.cost), rounding),
            "big_win": Expected(big_win, max(big_win * 5e-3 if self.games else 0, 1e-9)),
            "jackpot": Expected(jackpot, 1e-12),
        }

    @staticmethod
    def _reached(tickets: int, each: int, possible: int, chance: float) -> float:
        """Chance that one of the different combinations of the tickets comes out."""
        if not chance:
            return 0.0
        different = possible * (1 - (1 - each / possible) ** tickets)
        return different / possible

    def play(self, trials: int, rng: np.random.Generator) -> dict[str, Expected]:
        """Play trials with real random tickets, and count how they end."""
        ratios = np.empty(trials)
        side_laws = [numero7_prizes(game) for game in self.games]
        for trial in range(trials):
            start = int(rng.integers(self.days))
            won = 0
            days = [
                (start + place) % self.days
                for place, tickets in enumerate(self.tickets)
                for _ in range(tickets)
            ]
            order = rng.random((len(days), 49)).argsort(axis=1)[:, : self.numbers] + 1
            lucky = rng.random((len(days), 10)).argsort(axis=1)[:, : self.chances] + 1
            good = self._good(order, self.history["numbers"][days])
            chance = self._good(lucky, self.history["chance"][days])
            also = self._good(order, self.history["second"][days])
            for day, main, hit, second in zip(
                days, good.tolist(), chance.tolist(), also.tolist(), strict=True
            ):
                if main >= 2 or hit or (self.second and second >= 2):
                    won += self._pay_counts(day, main, hit, second)
            for place in range(self.draws):
                day = (start + place) % self.days
                codes = self.tickets[place] * self.combinations
                won += rng.binomial(codes, self._code(day)) * int(self.history["code_payout"][day])
                for law in side_laws:
                    won += int(rng.choice(list(law), p=np.array(list(law.values()))))
            ratios[trial] = won / self.cost
        wins = float((ratios > 1).mean())
        error = 5 * math.sqrt(max(wins * (1 - wins), 1 / trials) / trials)
        spread = np.quantile(ratios, [0.5 - 2.5 / math.sqrt(trials), 0.5 + 2.5 / math.sqrt(trials)])
        return {
            "win": Expected(wins, error),
            "median": Expected(float(spread.mean()), float(np.ptp(spread)) / 2 + 2e-3),
        }

    @staticmethod
    def _good(tickets: np.ndarray, drawn: np.ndarray) -> np.ndarray:
        return (tickets[:, :, None] == drawn[:, None, :]).any(axis=2).sum(axis=1)

    def _pay_counts(self, day: int, main: int, lucky: int, second: int) -> int:
        """Pay a ticket from its counts of good numbers, one combination at a time."""
        total = 0
        for five in itertools.combinations(range(self.numbers), 5):
            good = sum(number < main for number in five)
            for chance in range(self.chances):
                rank = RANK.get((good, int(bool(lucky) and chance == 0)))
                total += int(self.history["ranks"][day][rank - 1]) if rank else 0
            if self.second:
                rank = SECOND_RANK.get(sum(number < second for number in five))
                total += int(self.history["second_ranks"][day][rank - 1]) if rank else 0
        return total
