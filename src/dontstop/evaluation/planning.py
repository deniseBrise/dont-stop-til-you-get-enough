"""Turn ticked values and a stake into what is really played."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import Choice, Form, Setting, canonical
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import HIGHEST_STAKE, LOWEST_STAKE, Game
from dontstop.catalog.model import Model
from dontstop.catalog.rules import Day
from dontstop.evaluation.calls import call_game
from dontstop.evaluation.circle import sliding_sum
from dontstop.storage import ids

type Ticket = tuple[int, ...]


@dataclass(frozen=True, eq=False)
class Play:
    """A setting at a stake: what the engine has to play and measure. Amounts in cents."""

    id: UUID
    """UUID of the setting. It stays the same at another stake if the tickets do."""
    game: str
    setting: Setting
    """One of the choices below, to question the game."""
    choices: list[Setting]
    """Every choice of the game's options that plays this, ticked or not."""
    options: Mapping[str, Choice]
    form: Form
    combinations: int
    """Simple combinations in one ticket."""
    count: int
    """Tickets played at each draw."""
    extra: int
    """How many draws, the first ones of a trial, get one more ticket."""
    draws: int
    """Draws in a trial."""
    stake: int
    """Stake asked for."""
    highest_stake: int
    """What a trial costs at the highest price of the history."""
    model: str
    version: str
    parameters: Setting
    typed: tuple[Ticket, ...] | None = None
    """Tickets typed by the user that are played, or None if the model picks them."""

    def count_at(self, offset: int) -> int:
        """Tickets played at one draw of a trial, from its first draw on."""
        return self.count + (offset < self.extra)

    @property
    def tickets_per_trial(self) -> int:
        return self.count * self.draws + self.extra

    @classmethod
    def named(cls, **values) -> "Play":
        """Create a play with the UUID of everything that is played.

        The choices that lead to it do not count: several can play the same thing.
        """
        typed, extra = values["typed"], values["extra"]
        definition = {
            "game": values["game"],
            "options": dict(values["options"]),
            "form": values["form"].key,
            "count": values["count"],
            "extra": [extra, values["draws"]] if extra else None,
            "model": values["model"],
            "version": values["version"],
            "parameters": dict(values["parameters"]),
            "typed": None if typed is None else sorted(typed),
        }
        return cls(id=ids.setting(definition), **values)


@dataclass(frozen=True)
class DrawCosts:
    """Price in cents of each draw of the history, at the price of its date."""

    base: np.ndarray
    """The tickets that every draw gets, and the side games."""
    more: np.ndarray
    """One more ticket, for the first draws of a trial."""
    side: np.ndarray

    def trial(self, play: Play) -> np.ndarray:
        """What the trial that starts at each draw costs."""
        return sliding_sum(self.base, play.draws) + sliding_sum(self.more, play.extra)


def price_periods(game: Game, draws: Draws) -> tuple[np.ndarray, list[Day]]:
    """Return the price period of each draw, and the first day of each period used."""
    starts = call_game(game, lambda: game.price_dates)
    places = np.searchsorted(np.array(starts, dtype=draws.days.dtype), draws.days, side="right")
    used, which = np.unique(places - 1, return_inverse=True)
    return which, [starts[place] for place in used.tolist()]


def draw_costs(game: Game, play: Play, draws: Draws) -> DrawCosts:
    which, starts = price_periods(game, draws)
    base, more, side = [], [], []
    filler = call_game(game, game.filler, play.setting)
    planned = call_game(game, game.form, play.setting).count
    for day in starts:
        cost = call_game(game, game.cost, play.setting, day)
        added = 0 if filler is None or play.typed is not None else call_game(game, filler, day)
        base.append(cost.tickets + cost.side + (play.count - planned) * added)
        more.append(added)
        side.append(cost.side)
    return DrawCosts(*(np.array(prices, dtype=np.int64)[which] for prices in (base, more, side)))


class GameTable:
    """Tickets and highest prices of every setting of a game over one history.

    The game is asked once for each setting; any stake is then a few array operations.
    """

    def __init__(self, game: Game, history: Draws):
        self.game = game
        self.length = len(history)
        self.settings = call_game(game, game.every_setting)
        self.rows = {canonical(setting): row for row, setting in enumerate(self.settings)}
        _, starts = price_periods(game, history)
        self.allowed = np.array(
            [call_game(game, game.is_allowed, setting) for setting in self.settings], dtype=bool
        )
        self.plans = [
            call_game(game, game.form, setting) if allowed else None
            for setting, allowed in zip(self.settings, self.allowed, strict=True)
        ]
        size = len(self.settings)
        self.cost = np.ones(size, dtype=np.int64)
        self.filler = np.zeros(size, dtype=np.int64)
        self.tickets = np.zeros(size, dtype=np.int64)
        self.kind = np.zeros(size, dtype=np.int64)
        """Settings of the same kind only differ by the number of tickets."""
        kinds: dict[str, int] = {}
        for row, (setting, plan) in enumerate(zip(self.settings, self.plans, strict=True)):
            if plan is None:
                continue
            costs = [call_game(game, game.cost, setting, day) for day in starts]
            self.cost[row] = max(cost.tickets + cost.side for cost in costs)
            filler = call_game(game, game.filler, setting)
            if filler is not None:
                self.filler[row] = max(call_game(game, filler, day) for day in starts)
            self.tickets[row] = plan.count
            options = setting if plan.options is None else plan.options
            key = canonical([dict(options), plan.form.key])
            self.kind[row] = kinds.setdefault(key, len(kinds))


@dataclass(frozen=True)
class _Stage:
    """Every setting of the game at one stake."""

    playable: np.ndarray
    draws: np.ndarray
    count: np.ndarray
    extra: np.ndarray
    group: np.ndarray
    """The same number for settings that play the same thing, or -1 if it cannot be played."""


@dataclass
class Planner:
    """What the ticked values play at each stake."""

    game: Game
    model: Model
    history: Draws
    settings: list[Setting]
    """Ticked settings of the game."""
    parameters: list[Setting]
    """Ticked settings of the model."""
    typed: Mapping[str, Sequence[Sequence[int]]] | None = None
    """Tickets typed by the user, by form, for a model that plays them."""
    table: GameTable | None = None
    _stages: dict[int, _Stage] = field(default_factory=dict)

    def __post_init__(self):
        self.table = self.table or GameTable(self.game, self.history)
        rows = [self.table.rows.get(canonical(setting)) for setting in self.settings]
        self._ticked = np.zeros(len(self.table.settings), dtype=bool)
        self._ticked[[row for row in rows if row is not None]] = True

    def _stage(self, stake: int) -> _Stage:
        if stake % 100 or not LOWEST_STAKE <= stake <= HIGHEST_STAKE:
            raise ValueError("Une mise est un nombre entier d'euros, de 10 à 10 000 €")
        if stake not in self._stages:
            table = self.table
            draws = stake // table.cost
            playable = table.allowed & (draws >= 1) & (draws <= table.length)
            draws = np.where(playable, draws, 1)
            filler = np.zeros_like(table.filler) if self.model.typed_tickets else table.filler
            rest = stake - draws * table.cost
            added = np.where(playable & (filler > 0), rest // np.maximum(filler, 1), 0)
            more, extra = np.divmod(added, draws)
            count = table.tickets + more
            # One number for the kind, the draws, the tickets and the draws with one more.
            bounds = table.length + 1, int(count.max()) + 1, table.length + 1
            group = np.ravel_multi_index(
                (table.kind, draws, count, extra), (int(table.kind.max()) + 1, *bounds)
            )
            group = np.where(playable, group, -1)
            self._stages[stake] = _Stage(playable, draws, count, extra, group)
        return self._stages[stake]

    def count(self, stakes: Sequence[int]) -> tuple[int, int]:
        """Count the different settings, and the results over all the stakes."""
        groups = np.stack([self._stage(stake).group[self._ticked] for stake in stakes], axis=1)
        played = groups[(groups >= 0).any(axis=1)]
        results = sum(len(np.unique(column[column >= 0])) for column in played.T)
        settings = len(np.unique(played, axis=0)) if len(played) else 0
        return settings * len(self.parameters), results * len(self.parameters)

    def removed(self, stakes: Sequence[int]) -> dict[str, int]:
        """Count the ticked combinations that no stake can play, by reason."""
        allowed = self.table.allowed[self._ticked]
        never = allowed & ~self._playable(stakes).any(axis=1)
        expensive = self.table.cost[self._ticked] > max(stakes)
        counts = {
            "forbidden": ~allowed,
            "expensive": never & expensive,
            "long": never & ~expensive,
        }
        return {name: int(mask.sum()) * len(self.parameters) for name, mask in counts.items()}

    def partly(self, stakes: Sequence[int]) -> int:
        """Count the ticked combinations that only some of the stakes can play."""
        playable = self._playable(stakes)
        some = playable.any(axis=1) & ~playable.all(axis=1)
        return int(some.sum()) * len(self.parameters)

    def _playable(self, stakes: Sequence[int]) -> np.ndarray:
        return np.stack([self._stage(stake).playable[self._ticked] for stake in stakes], axis=1)

    def loads(self, stake: int) -> tuple[list[int], np.ndarray, np.ndarray, np.ndarray]:
        """Describe the work at a stake: one different setting per place of the answers.

        Returns a row of the table for each, its tickets per draw, how many draws get one
        more, and its tickets per trial. The parameters of the model are not counted.
        """
        stage = self._stage(stake)
        rows = np.flatnonzero(self._ticked & stage.playable)
        rows = rows[np.unique(stage.group[rows], return_index=True)[1]]
        count, extra = stage.count[rows], stage.extra[rows]
        return rows.tolist(), count, extra, count * stage.draws[rows] + extra

    def needed_tickets(self, stakes: Sequence[int]) -> dict[str, tuple[Form, int]]:
        """For each form, the most tickets that a playable setting plays at a draw."""
        needed: dict[str, tuple[Form, int]] = {}
        playable = self._ticked.copy()
        playable[self._ticked] = self._playable(stakes).any(axis=1)
        for row in np.flatnonzero(playable).tolist():
            plan = self.table.plans[row]
            _, most = needed.get(plan.form.key, (None, 0))
            needed[plan.form.key] = plan.form, max(most, plan.count)
        return needed

    def plays(self, stake: int) -> list[Play]:
        """List what has to be computed at a stake, each different play once."""
        stage = self._stage(stake)
        members: dict[int, list[int]] = {}
        for row in np.flatnonzero(stage.playable).tolist():
            members.setdefault(int(stage.group[row]), []).append(row)
        ticked = stage.group[self._ticked]
        found = []
        for group in dict.fromkeys(ticked[ticked >= 0].tolist()):
            found += [self._play(stake, members[group], stage, each) for each in self.parameters]
        return found

    def _play(self, stake: int, rows: list[int], stage: _Stage, parameters: Setting) -> Play:
        table, row = self.table, rows[0]
        plan = table.plans[row]
        setting = table.settings[row]
        draws, count, extra = (int(each[row]) for each in (stage.draws, stage.count, stage.extra))
        added = (count - plan.count) * draws + extra
        typed = None
        if self.model.typed_tickets:
            tickets = (self.typed or {}).get(plan.form.key, ())
            typed = tuple(tuple(map(int, ticket)) for ticket in tickets[:count])
        return Play.named(
            game=self.game.key,
            setting=setting,
            choices=[table.settings[each] for each in rows],
            options=setting if plan.options is None else plan.options,
            form=plan.form,
            combinations=plan.combinations,
            count=count,
            extra=extra,
            draws=draws,
            stake=stake,
            highest_stake=int(draws * table.cost[row] + added * table.filler[row]),
            model=self.model.key,
            version=self.model.fingerprint,
            parameters=parameters,
            typed=typed,
        )


class DrawsPlanner(Planner):
    """A single setting, played for a number of draws and not for a stake.

    It answers as a planner does, for the chance of a prediction. Its stake is always 0.
    """

    def __init__(self, play: Play, model: Model, history: Draws, table: GameTable):
        typed = None if play.typed is None else {play.form.key: play.typed}
        super().__init__(
            table.game, model, history, [play.setting], [play.parameters], typed, table
        )
        self.row = table.rows[canonical(play.setting)]
        more = play.count - table.plans[self.row].count
        price = int(table.cost[self.row]) + more * int(table.filler[self.row])
        self.play = replace(play, highest_stake=play.draws * price)

    def count(self, stakes: Sequence[int]) -> tuple[int, int]:
        playable = int(self.play.draws <= self.table.length and bool(self.table.allowed[self.row]))
        return playable, playable

    def plays(self, stake: int) -> list[Play]:
        return [self.play] * self.count((stake,))[0]

    def loads(self, stake: int) -> tuple[list[int], np.ndarray, np.ndarray, np.ndarray]:
        count = np.array([self.play.count])
        return [self.row], count, np.zeros(1, dtype=np.int64), count * self.play.draws

    def needed_tickets(self, stakes: Sequence[int]) -> dict[str, tuple[Form, int]]:
        return {self.play.form.key: (self.play.form, self.play.count)}


@dataclass(frozen=True)
class TrialIds:
    """UUID of the trials of a play, worked out when they are needed."""

    play: Play
    draw_ids: tuple[UUID, ...]

    @cached_property
    def _size(self) -> int:
        return len(self.draw_ids)

    def of(self, passage: UUID, start: int) -> UUID:
        last = self.draw_ids[(start + self.play.draws - 1) % self._size]
        return ids.trial(
            passage, self.play.id, "stake", self.play.stake, self.draw_ids[start], last
        )
