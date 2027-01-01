"""What is counted over the trials, in a form that adds up without loss in any order."""

import json
import struct
import zlib
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np

BRACKETS = 3001
"""Gains are counted by bracket of 0.1 % of the real stake up to 300 %, plus the rest."""
CHANCE_UNIT = 10**12
"""Chances of jackpot are added as whole numbers of 10⁻¹²."""
OWN_UNIT = 10**6

PRECISION = 12
REGISTERS = 2**PRECISION


def _empty_brackets() -> np.ndarray:
    return np.zeros(BRACKETS, dtype=np.int64)


@dataclass(eq=False)
class Tally:
    trials: int = 0
    wins: int = 0
    """Trials that win more than they cost."""
    brackets: np.ndarray = field(default_factory=_empty_brackets)
    gains: Counter = field(default_factory=Counter)
    """Cents won, apart for the tickets and each side game."""
    stakes: Counter = field(default_factory=Counter)
    # Below: only when the law of the tickets is unknown, as the rest is then exact.
    big_trials: int = 0
    """Trials with at least one win of 1,000 € or more."""
    big_wins: int = 0
    jackpot: int = 0
    """Sum of the chances of jackpot of the trials, in units of 10⁻¹²."""
    tickets_played: int = 0
    couples: int = 0
    """Couples of a ticket and a draw given by the model, repeated or not."""
    registers: np.ndarray | None = None
    """HyperLogLog of these couples, to estimate how many are different."""
    own: np.ndarray | None = None
    """Sums for the indicators of the game, in units of 10⁻⁶."""

    @staticmethod
    def total(parts: Iterable["Tally"]) -> "Tally":
        whole = Tally()
        for part in parts:
            for name in Tally._COUNTS:
                setattr(whole, name, getattr(whole, name) + getattr(part, name))
            whole.brackets = whole.brackets + part.brackets
            whole.gains.update(part.gains)
            whole.stakes.update(part.stakes)
            if part.registers is not None:
                known = part.registers if whole.registers is None else whole.registers
                whole.registers = np.maximum(known, part.registers)
            if part.own is not None:
                whole.own = part.own + (0 if whole.own is None else whole.own)
        return whole

    # Results

    @property
    def median(self) -> float:
        """Share of its stake that the middle trial gets back, to 0.1 % of the stake."""
        return self.quantile(0.5)

    def quantile(self, share: float) -> float:
        """Share of its stake that a trial gets back, for its place from worst to best."""
        place = min(max(int(np.ceil(share * self.trials)), 1), self.trials)
        return int(np.searchsorted(np.cumsum(self.brackets), place)) / 1000

    def share_around(self, bracket: int) -> float:
        """Share of the trials below a bracket, half of those of this bracket included."""
        below = int(self.brackets[:bracket].sum())
        return (below + int(self.brackets[bracket]) / 2) / self.trials

    @property
    def win_share(self) -> float:
        return self.wins / self.trials

    @property
    def big_win_share(self) -> float:
        return self.big_trials / self.trials

    @property
    def jackpot_chance(self) -> float:
        return self.jackpot / CHANCE_UNIT / self.trials

    @property
    def returned(self) -> float:
        return sum(self.gains.values()) / sum(self.stakes.values())

    @property
    def own_values(self) -> list[float]:
        return [] if self.own is None else (self.own / OWN_UNIT / self.tickets_played).tolist()

    @property
    def distinct_tickets(self) -> float:
        """Estimate how many different couples of a ticket and a draw were played."""
        if self.registers is None:
            return 0.0
        share = (2.0 ** -self.registers.astype(float)).sum()
        estimate = 0.7213 / (1 + 1.079 / REGISTERS) * REGISTERS**2 / share
        empty = int((self.registers == 0).sum())
        if estimate <= 2.5 * REGISTERS and empty:
            return REGISTERS * float(np.log(REGISTERS / empty))
        return float(estimate)

    # Storage

    _COUNTS = ("trials", "wins", "big_trials", "big_wins", "jackpot", "tickets_played", "couples")

    def to_bytes(self) -> bytes:
        header = {name: getattr(self, name) for name in self._COUNTS}
        header["gains"] = {name: int(value) for name, value in sorted(self.gains.items())}
        header["stakes"] = {name: int(value) for name, value in sorted(self.stakes.items())}
        header["own"] = None if self.own is None else [int(value) for value in self.own]
        header["registers"] = self.registers is not None
        text = json.dumps(header, sort_keys=True).encode()
        arrays = self.brackets.astype("<i8").tobytes()
        if self.registers is not None:
            arrays += self.registers.tobytes()
        return zlib.compress(struct.pack("<I", len(text)) + text + arrays, 6)

    @classmethod
    def from_bytes(cls, data: bytes) -> "Tally":
        content = zlib.decompress(data)
        (size,) = struct.unpack_from("<I", content)
        header = json.loads(content[4 : 4 + size])
        start = 4 + size
        end = start + 8 * BRACKETS
        tally = cls(**{name: header[name] for name in cls._COUNTS})
        tally.brackets = np.frombuffer(content[start:end], dtype="<i8").astype(np.int64)
        tally.gains = Counter(header["gains"])
        tally.stakes = Counter(header["stakes"])
        if header["own"] is not None:
            tally.own = np.array(header["own"], dtype=np.int64)
        if header["registers"]:
            tally.registers = np.frombuffer(content[end:], dtype=np.uint8).copy()
        return tally


def count_brackets(gains: np.ndarray, costs: np.ndarray) -> np.ndarray:
    """Count the trials by bracket of what they win compared with what they cost."""
    places = np.minimum(gains * 1000 // costs, BRACKETS - 1)
    return np.bincount(places, minlength=BRACKETS).astype(np.int64)


def register_couples(tickets: np.ndarray, registers: np.ndarray) -> None:
    """Add couples of a ticket and a draw to the registers, from tickets by draw."""
    draws, count, width = tickets.shape
    codes = np.repeat(np.arange(1, draws + 1, dtype=np.uint64), count)
    for column in range(width):
        codes = _mix(codes ^ tickets[:, :, column].ravel().astype(np.uint64))
    places = (codes >> np.uint64(64 - PRECISION)).astype(np.intp)
    rest = (codes << np.uint64(PRECISION)) | np.uint64(1 << (PRECISION - 1))
    # Rank of the first bit at 1, from the left. The highest bits are enough: 1 in 2^52.
    ranks = (64 - np.frexp(rest.astype(float))[1] + 1).astype(np.uint8)
    np.maximum.at(registers, places, ranks)


def _mix(values: np.ndarray) -> np.ndarray:
    """Spread the bits of 64-bit numbers (SplitMix64)."""
    values = values + np.uint64(0x9E3779B97F4A7C15)
    values = (values ^ (values >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    values = (values ^ (values >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    return values ^ (values >> np.uint64(31))
