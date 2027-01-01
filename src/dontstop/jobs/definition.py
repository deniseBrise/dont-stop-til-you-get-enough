"""What a test has to play: ticked values, or an exact list of settings."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from dontstop.catalog.choices import Choice, Setting, canonical
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.calls import call_game
from dontstop.evaluation.planning import GameTable, Planner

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

    def to_json(self) -> dict:
        return {
            "stakes": list(self.stakes),
            "choices": self.choices and {key: list(each) for key, each in self.choices.items()},
            "parameters": self.parameters
            and {key: list(each) for key, each in self.parameters.items()},
            "pairs": self.pairs and [list(pair) for pair in self.pairs],
            "typed": {form: [list(ticket) for ticket in each] for form, each in self.typed.items()},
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
        )

    def planners(
        self, game: Game, model: Model, history: Draws, table: GameTable | None = None
    ) -> list[Planner]:
        """Return what plays the settings: one planner, or one per setting of the model."""
        table = table or GameTable(game, history)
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
