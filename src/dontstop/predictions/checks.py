"""What the predictions have really won, once their draw is known."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game, Match
from dontstop.evaluation.calls import CallError, call_game
from dontstop.evaluation.engine import TICKETS
from dontstop.evaluation.tally import Tally
from dontstop.history.store import HistoryVersion
from dontstop.predictions.store import Prediction, PredictionStore
from dontstop.storage.database import Database


@dataclass(frozen=True, eq=False)
class Checked:
    """A prediction whose draw is known. Amounts in cents, side games left out."""

    prediction: Prediction
    draws: Draws
    """The draw of that day alone."""
    gains: np.ndarray
    """What each ticket wins."""
    cost: int
    replaced: bool
    """Whether a later prediction counts instead, for the same setting and draw."""
    corrected_from: int | None
    """What it had won before the draw, or the game, was corrected."""

    @property
    def gain(self) -> int:
        return int(self.gains.sum())

    @property
    def winners(self) -> int:
        return int((self.gains > 0).sum())

    @cached_property
    def order(self) -> list[int]:
        """Places of the tickets, from the one that wins the most."""
        return np.argsort(-self.gains, kind="stable").tolist()

    def matches(self, game: Game, place: int) -> tuple[Match, ...]:
        """Good numbers of a ticket."""
        ticket = self.prediction.tickets[place]
        setting = self.prediction.play["setting"]
        return call_game(game, game.matches, setting, ticket, self.draws, 0)


@dataclass(frozen=True)
class Totals:
    count: int
    stakes: int
    gains: int
    expected: float
    """What these tickets pay on average, in cents, worked out on the same basis."""


class Verifier:
    def __init__(self, database: Database, game: Game, history: HistoryVersion):
        self.database = database
        self.game = game
        self.history = history
        self.every = PredictionStore(database).all(game.key)
        self._days = {day: index for index, day in enumerate(history.draws.days.tolist())}

    @cached_property
    def counted(self) -> dict[tuple, Prediction]:
        """The prediction that counts for each setting and each draw: the latest one.

        Every prediction was made before the deadline, otherwise it was not saved.
        """
        return {(each.setting, each.day): each for each in self.every}

    def is_replaced(self, prediction: Prediction) -> bool:
        return self.counted[prediction.setting, prediction.day].id != prediction.id

    def waiting(self) -> list[Prediction]:
        """Predictions whose draw is not in the history."""
        return [each for each in self.every if each.day not in self._days]

    def check(self) -> list[Checked]:
        """Check every prediction whose draw is known, latest first.

        Raises a `CallError` that names the game if it cannot work the winnings out.
        """
        known = {row["id"]: row for row in self.database.read("SELECT * FROM prediction_checks")}
        found, changes = [], []
        for prediction in self.every:
            index = self._days.get(prediction.day)
            if index is None:
                continue
            draw = self.history.draws.take(np.array([index]))
            gains, cost = self._play(prediction, draw)
            gain, digest = int(gains.sum()), _digest(draw)
            before = known.get(prediction.id.bytes)
            corrected = before and before["corrected_from"]
            now = digest, self.game.version, gain
            if before is None or (before["digest"], before["game_version"], before["gain"]) != now:
                if before is not None and before["gain"] != gain:
                    corrected = before["gain"]
                changes.append((prediction.id.bytes, *now, corrected))
            replaced = self.is_replaced(prediction)
            found.append(Checked(prediction, draw, gains, cost, replaced, corrected))
        if changes:
            with self.database.write() as connection:
                connection.executemany(
                    "INSERT OR REPLACE INTO prediction_checks VALUES (?, ?, ?, ?, ?)", changes
                )
        return sorted(found, key=lambda each: each.prediction.day, reverse=True)

    def _play(self, prediction: Prediction, draw: Draws) -> tuple[np.ndarray, int]:
        """Work out what each ticket wins, and what they cost."""
        game, setting = self.game, prediction.play["setting"]
        tickets = prediction.tickets[None].astype(np.int64)
        gains, _ = call_game(game, game.payout, setting, tickets, draw)
        gains = np.asarray(gains)
        if gains.shape != (1, len(prediction.tickets)) or (gains < 0).any():
            raise CallError("game", game.name, "a donné un gain impossible")
        cost = call_game(game, game.cost, setting, prediction.day).tickets
        if prediction.extra:
            filler = call_game(game, game.filler, setting)
            cost += prediction.extra * call_game(game, filler, prediction.day)
        return gains[0], int(cost)

    def totals(self, checked: Sequence[Checked]) -> Totals:
        """Add up what was staked and won, losses included. Each draw counts once."""
        kept = [each for each in checked if not each.replaced]
        returns = self._ticket_returns([each.prediction for each in kept])
        return Totals(
            len(kept),
            sum(each.cost for each in kept),
            sum(each.gain for each in kept),
            sum(each.cost * returns.get(each.prediction.id, 0.0) for each in kept),
        )

    def _ticket_returns(self, predictions: Sequence[Prediction]) -> dict:
        """Average return of the tickets alone, from the chance of each prediction if it was
        worked out, otherwise from the result it was made with."""
        found, by_source = {}, {}
        for prediction in predictions:
            row = self.database.one(
                "SELECT id FROM results WHERE game = ? AND setting = ? AND stake = 0"
                " AND state != 'failed' ORDER BY rowid DESC LIMIT 1",
                (prediction.game, prediction.setting.bytes),
            )
            source = prediction.result if row is None else row["id"]
            if source not in by_source:
                by_source[source] = self._ticket_return(source)
            found[prediction.id] = by_source[source]
        return found

    def _ticket_return(self, result: bytes) -> float:
        query = "SELECT yardstick, tally FROM result_details WHERE id = ?"
        row = self.database.one(query, (result,))
        exact = json.loads(row["yardstick"])["exact"]
        if exact is not None:
            return exact["gains"][TICKETS] / exact["stakes"][TICKETS]
        tally = Tally.from_bytes(row["tally"])
        return tally.gains[TICKETS] / tally.stakes[TICKETS]


def _digest(draw: Draws) -> bytes:
    """Fingerprint of a draw: it changes if the FDJ corrects it."""
    content = hashlib.blake2b(digest_size=16)
    for name in sorted(draw.columns):
        content.update(name.encode() + np.ascontiguousarray(draw[name]).tobytes())
    return content.digest()
