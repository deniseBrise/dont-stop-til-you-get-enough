"""Ranks that only tell apart what the margins allow, for settings at the same stake."""

from dataclasses import dataclass

import numpy as np

UNCERTAIN_SHARE = 0.4
UNCERTAIN_PLACES = 5
EQUAL_STAKE = 0.05
BINS = 48
"""Groups of close margins, to compare most of the pairs at once."""
CELLS = 8192
"""Small ranges of scores: two scores of different ranges are compared at once."""
MARKS = 256
"""Steps at which the sets of stronger settings are kept."""


def combined_margin(one, other, same):
    """Margin of the difference between two results.

    With the same model and parameters, the payouts of the draws move both the same way:
    the usual formula is then careful enough. Otherwise they can move in opposite ways.
    """
    return np.where(same, np.hypot(one, other), np.add(one, other))[()]


@dataclass(frozen=True, eq=False)
class Ranking:
    ranks: np.ndarray
    tied: np.ndarray
    """Settings that share their rank."""
    _scores: np.ndarray
    _margins: np.ndarray
    _groups: np.ndarray

    def uncertain_at(self, rows: np.ndarray) -> np.ndarray:
        """Tell which of these settings could be almost anywhere.

        It is only needed for the settings that are shown: each is compared with them all.
        """
        size = len(self.ranks)
        found = np.zeros(len(rows), dtype=bool)
        highest, squares = self._scores + self._margins, self._margins**2
        for place, row in enumerate(np.asarray(rows).tolist()):
            score, margin = self._scores[row], self._margins[row]
            # Both conditions of `combined_margin`, without a root. The second one holds for
            # every setting that the first one finds.
            gap = score - self._scores
            close = (gap > 0) & (gap * gap > squares + margin * margin)
            worse = np.where(self._groups == self._groups[row], close, highest < score - margin)
            places = size - int(np.count_nonzero(worse)) - int(self.ranks[row]) + 1
            found[place] = places > UNCERTAIN_SHARE * size and places >= UNCERTAIN_PLACES
        return found


def rank(scores: np.ndarray, margins: np.ndarray, groups: np.ndarray) -> Ranking:
    """Rank settings: 1 plus the number of those that are clearly better.

    `groups` is the same number for settings of the same model and parameters.
    """
    if len(scores) == 0:
        ranks = np.zeros(0, dtype=np.int64)
        return Ranking(ranks, ranks.astype(bool), scores, margins, groups)
    groups = np.unique(groups, return_inverse=True)[1]
    better = _count_better(scores, margins, groups)
    # A setting never ranks before another with a better score.
    order = np.argsort(-scores, kind="stable")
    ordered = np.maximum.accumulate(better[order])
    # Settings with exactly the same score come after the same ones.
    _, first, which = np.unique(-scores[order], return_index=True, return_inverse=True)
    above = np.concatenate([[0], ordered])[first]
    ranks = np.empty(len(scores), dtype=np.int64)
    ranks[order] = np.maximum(above[which], better[order]) + 1
    return Ranking(ranks, np.bincount(ranks)[ranks] > 1, scores, margins, groups)


def _count_better(scores: np.ndarray, margins: np.ndarray, groups: np.ndarray) -> np.ndarray:
    """Count, for each setting, those whose score is above by more than the combined margin.

    Between two models, the sum of the margins lets one sort settle every pair. Within a
    model, settings are gathered by close margins, which settles nearly all of them.
    """
    low, high = scores - margins, scores + margins
    count = len(scores) - np.searchsorted(np.sort(low), high, side="right")
    for group in range(groups.max() + 1):
        members = np.flatnonzero(groups == group)
        # In the order of the scores, each search starts close to the previous one.
        members = members[np.argsort(scores[members], kind="stable")]
        s, m = scores[members], margins[members]
        count[members] -= len(members) - np.searchsorted(np.sort(low[members]), s + m, "right")
        by_margin = np.argsort(m, kind="stable")
        squares, lowest = m * m, s[0]
        scale = CELLS / max(s[-1] - lowest, 1e-12)

        for part in np.array_split(by_margin, min(BINS, len(members))):
            part = np.sort(part)
            theirs, spread = s[part], m[part]
            # Scores in the ranges before each range, and in the ranges up to it.
            held = np.bincount(_cells(theirs, lowest, scale), minlength=CELLS + 1)
            before = np.concatenate([[0], np.cumsum(held)])
            nearest = s + np.sqrt(squares + spread.min() ** 2)
            furthest = s + np.sqrt(squares + spread.max() ** 2)
            least = before[_cells(nearest, lowest, scale)]
            most = before[_cells(furthest, lowest, scale) + 1]
            count[members] += len(part) - most
            # Between both bounds, the pairs are compared one by one.
            unsure = most - least
            one = np.repeat(np.arange(len(members)), unsure)
            offset = np.arange(len(one)) - np.repeat(np.cumsum(unsure) - unsure, unsure)
            other = least[one] + offset
            gap = theirs[other] - s[one]
            above = gap * gap > squares[one] + (spread * spread)[other]
            count[members] += np.bincount(one[above], minlength=len(members))
    return count


def _cells(values: np.ndarray, lowest: float, scale: float) -> np.ndarray:
    """Range of each score. The last one also holds everything above."""
    return np.minimum((values - lowest) * scale, CELLS).astype(np.int32)


def beaten(
    values: np.ndarray,
    margins: np.ndarray,
    groups: np.ndarray,
    stakes: np.ndarray,
    jackpot: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Find the settings that another one clearly beats on every indicator but the jackpot.

    The second answer also asks the other one not to be clearly worse for the jackpot.
    `values` and `margins` have one column per indicator, `jackpot` being one of them, and
    `stakes` are the real stakes, which must be equal to 5 %.
    """
    size = len(values)
    measured = [column for column in range(values.shape[1]) if column != jackpot]
    found = np.zeros((2, size), dtype=bool)
    if size < 2:
        return found[0], found[1]
    groups = np.unique(groups, return_inverse=True)[1]
    # Whoever beats a setting has each value above it by more than each of both margins.
    sets = []
    for column in measured:
        value, margin = values[:, column], margins[:, column]
        sets.append(_Above(value - margin, value))
        sets.append(_Above(value, value + margin))
    sets.append(_Above(stakes, stakes * (1 - EQUAL_STAKE) - 1))
    sets.append(_Above(-stakes, -(stakes / (1 - EQUAL_STAKE)) - 1))
    for start in range(0, size, 2048):
        rows = np.arange(start, min(start + 2048, size))
        possible = sets[0].of(rows)
        for each in sets[1:]:
            possible &= each.of(rows)
        _settle(rows, possible, values, margins, groups, stakes, measured, jackpot, found)
    return found[0], found[1]


class _Above:
    """Sets of the settings whose strength is above a threshold, as bits."""

    def __init__(self, strength: np.ndarray, threshold: np.ndarray):
        size = len(strength)
        order = np.argsort(-strength, kind="stable")
        count = np.searchsorted(np.sort(-strength), -threshold, side="left")
        step = max(1, -(-size // MARKS))
        marks = -(-size // step) + 1
        words = -(-size // 64)
        bits = np.zeros((marks, words), dtype=np.uint64)
        mark = np.arange(size) // step + 1
        flags = np.uint64(1) << (order % 64).astype(np.uint64)
        np.bitwise_or.at(bits, (mark, order // 64), flags)
        self.bits = np.bitwise_or.accumulate(bits, axis=0)
        # Rounded up: a few settings too many, that are then compared one by one.
        self.mark = -(-count // step)

    def of(self, rows: np.ndarray) -> np.ndarray:
        return self.bits[self.mark[rows]]


def _settle(rows, possible, values, margins, groups, stakes, measured, jackpot, found) -> None:
    """Compare the settings that are left with each row, until one beats it both ways."""
    left = np.arange(len(rows))
    while len(left):
        words = possible[left]
        filled = words != 0
        some = filled.any(axis=1)
        left, words, filled = left[some], words[some], filled[some]
        if not len(left):
            return
        # Take one candidate of each row at a time.
        word = filled.argmax(axis=1)
        value = words[np.arange(len(left)), word]
        lowest = value & (~value + np.uint64(1))
        possible[left, word] ^= lowest
        other = word * 64 + np.bitwise_count(lowest - np.uint64(1)).astype(np.int64)
        one = rows[left]
        same = (groups[one] == groups[other])[:, None]
        gap = values[other] - values[one]
        both = combined_margin(margins[one], margins[other], same)
        equal = np.abs(stakes[one] - stakes[other]) <= EQUAL_STAKE * np.maximum(
            stakes[one], stakes[other]
        )
        beats = equal & (gap[:, measured] > both[:, measured]).all(axis=1)
        keeps = beats & (gap[:, jackpot] >= -both[:, jackpot])
        found[0, one[beats]] = True
        found[1, one[keeps]] = True
        left = left[~keeps]
