"""What a test has to play: ticked values, or an exact list of settings."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from dontstop.catalog.choices import Choice, Setting, canonical
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.calls import call_game
from dontstop.evaluation.planning import DrawsPlanner, GameTable, Planner, Play

type Ticked = Mapping[str, Sequence[Choice]]


@dataclass(frozen=True)
class Definition:
    stakes: tuple[int, ...]
    """In cents."""
    choices: Ticked | None = None
    """Ticked values of the options of the game."""
    parameters: Ticked | None = None
    """Ticked values of the parameters of the model."""
    pairs: tuple[tuple[Setting, Setting], ...] | None = None
    """Instead of ticked values: each setting of the game, with one of the model."""
    typed: Mapping[str, Sequence[Sequence[int]]] = field(default_factory=dict)
    """Tickets typed by the user, by form."""
    chance: tuple[int, int] | None = None
    """For the chance of a prediction: its draws, and its tickets at each of them. The single
    pair says what is played, and the only stake is 0."""

    def to_json(self) -> dict:
        return {
            "stakes": list(self.stakes),
            "choices": self.choices and {key: list(each) for key, each in self.choices.items()},
            "parameters": self.parameters
            and {key: list(each) for key, each in self.parameters.items()},
            "pairs": self.pairs and [list(pair) for pair in self.pairs],
            "typed": {form: [list(ticket) for ticket in each] for form, each in self.typed.items()},
            "chance": self.chance and list(self.chance),
        }

    @classmethod
    def from_json(cls, content: dict) -> "Definition":
        pairs = content["pairs"]
        return cls(
            stakes=tuple(content["stakes"]),
            choices=content["choices"],
            parameters=content["parameters"],
            pairs=pairs and tuple((setting, parameters) for setting, parameters in pairs),
            typed=content["typed"],
            chance=content.get("chance") and tuple(content["chance"]),
        )

    def planners(
        self, game: Game, model: Model, history: Draws, table: GameTable | None = None
    ) -> list[Planner]:
        """Return what plays the settings: one planner, or one per setting of the model."""
        table = table or GameTable(game, history)
        if self.chance is not None:
            return self._for_draws(game, model, history, table)
        if self.pairs is None:
            settings = call_game(game, game.settings, self.choices).settings
            crossed = model.crossed_parameters(game, self.parameters or {})
            return [Planner(game, model, history, settings, crossed, self.typed, table)]
        groups: dict[str, tuple[Setting, list[Setting]]] = {}
        for setting, parameters in self.pairs:
            groups.setdefault(canonical(parameters), (parameters, []))[1].append(setting)
        return [
            Planner(game, model, history, settings, [parameters], self.typed, table)
            for parameters, settings in groups.values()
        ]

    def _for_draws(
        self, game: Game, model: Model, history: Draws, table: GameTable
    ) -> list[Planner]:
        """Return what plays the single setting of a prediction, if it still can be."""
        ((setting, parameters),) = self.pairs
        draws, count = self.chance
        if canonical(setting) not in table.rows:
            return []
        plan = call_game(game, game.form, setting)
        typed = self.typed.get(plan.form.key)
        play = Play.named(
            game=game.key,
            setting=setting,
            choices=[setting],
            options=dict(setting if plan.options is None else plan.options),
            form=plan.form,
            combinations=plan.combinations,
            count=count,
            extra=0,
            draws=draws,
            stake=0,
            highest_stake=0,
            model=model.key,
            version=model.fingerprint,
            parameters=parameters,
            typed=None if typed is None else tuple(map(tuple, typed)),
        )
        return [DrawsPlanner(play, model, history, table)]
