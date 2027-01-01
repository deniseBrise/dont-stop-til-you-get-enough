"""How long each kind of work takes on this machine, from what was measured before."""

from dontstop.catalog.model import Model
from dontstop.evaluation.answers import Chain
from dontstop.evaluation.margins import margin_passes
from dontstop.evaluation.planning import Play
from dontstop.storage import ids
from dontstop.storage.database import Database

PASS = 0.0004
"""Seconds for a pass, whatever it plays, before anything was measured."""
TICKET = 1.3e-8
"""Seconds for each ticket played during a pass."""
HISTORY = 0.006
"""Seconds to make up a history and the laws of its draws."""
NEW_PROCESS = 1.0
KEPT = 2000.0
"""Older measures count less and less beyond this many seconds."""


class Speeds:
    def __init__(self, database: Database, model: Model, draws: int):
        self.database = database
        self.model = model
        self.draws = draws
        rows = database.read("SELECT key, seconds, grains FROM timings")
        self._known = {row["key"]: (row["seconds"], row["grains"]) for row in rows}
        self._changed: set[str] = set()

    @property
    def approximate(self) -> bool:
        """Whether nothing has been measured on this machine yet."""
        asked = not self.model.declares_law and self._answer_key(0) not in self._known
        return asked or "play" not in self._known

    def _average(self, key: str, default: float) -> float:
        seconds, grains = self._known.get(key, (0.0, 0.0))
        return seconds / grains if grains else default

    def _answer_key(self, count: int) -> str:
        kind = "law" if count == 0 and self.model.declares_law else "tickets"
        return f"{kind} {self.model.key} {self.model.fingerprint}"

    def answer(self, chain: Chain) -> float:
        """Seconds for one answer of the model."""
        return self._average(self._answer_key(chain.count), self.model.cost_hint())

    @property
    def per_answer(self) -> float:
        """Seconds for an answer of the model, tickets or law."""
        known = self._known.get(self._answer_key(1)) or self._known.get(self._answer_key(0))
        return known[0] / known[1] if known and known[1] else self.model.cost_hint()

    def ratio(self, margins: bool) -> float:
        """How this machine compares with the speed that is assumed at first."""
        return self._average("margins" if margins else "play", 1.0)

    def _expected(self, play: Play, margins: bool) -> float:
        one = PASS + TICKET * self.draws * play.tickets_per_trial
        if not margins:
            return one
        return HISTORY + margin_passes(self.model.declares_law) * one

    def play(self, play: Play, margins: bool) -> float:
        """Seconds for a pass, or for a made-up history."""
        return self.ratio(margins) * self._expected(play, margins)

    @property
    def new_process(self) -> float:
        return self._average("new process", NEW_PROCESS)

    def learn_play(self, play: Play, margins: bool, grains: int, seconds: float) -> None:
        self._learn(
            "margins" if margins else "play", seconds, grains * self._expected(play, margins)
        )

    def learn_answers(self, chain: Chain, grains: int, seconds: float) -> None:
        self._learn(self._answer_key(chain.count), seconds, grains)

    def learn_new_process(self, seconds: float) -> None:
        self._learn("new process", seconds, 1)

    def _learn(self, key: str, seconds: float, grains: float) -> None:
        known, done = self._known.get(key, (0.0, 0.0))
        known, done = known + seconds, done + grains
        if known > KEPT:
            known, done = known / 2, done / 2
        self._known[key] = known, done
        self._changed.add(key)

    def save(self, connection) -> None:
        for key in self._changed:
            seconds, grains = self._known[key]
            connection.execute(
                "INSERT OR REPLACE INTO timings VALUES (?, ?, ?, ?)",
                (ids.named("timing", key).bytes, key, seconds, grains),
            )
        self._changed.clear()
