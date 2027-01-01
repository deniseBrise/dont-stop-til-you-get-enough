"""What the user wants to predict: a tested setting, played with the installed versions."""

import json
from dataclasses import dataclass
from functools import cached_property
from uuid import UUID

from dontstop.catalog.catalog import Catalog
from dontstop.catalog.choices import Form, Parameter, Setting
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.calls import call_game
from dontstop.evaluation.planning import Play
from dontstop.jobs.store import SavedTest, TestStore
from dontstop.storage.database import Database


class NotPlayableError(Exception):
    """This setting cannot be predicted any more. The message says why, in French."""


@dataclass(frozen=True)
class Wish:
    game: Game
    model: Model
    test: SavedTest
    """Test of the chosen result. It also holds the tickets that the user has typed."""
    result: bytes
    stake: int
    """Stake of that result, in cents."""
    setting: Setting
    parameters: Setting
    form: Form
    combinations: int
    options: dict
    count: int
    """Tickets played at each draw, those of the leftover stake included."""
    extra: int
    """How many of them come from the leftover stake, on average, rounded down."""
    typed: tuple[tuple[int, ...], ...] | None
    version_changed: bool
    """Whether the result comes from another version of the model."""

    @cached_property
    def play(self) -> Play:
        """What is played at one draw. Its UUID is the identity of a prediction."""
        return self.for_draws(1)

    def for_draws(self, draws: int, highest_stake: int = 0) -> Play:
        """What is played over some draws, with the same tickets at each of them."""
        return Play.named(
            game=self.game.key,
            setting=self.setting,
            choices=[self.setting],
            options=self.options,
            form=self.form,
            combinations=self.combinations,
            count=self.count,
            extra=0,
            draws=draws,
            stake=0,
            highest_stake=highest_stake,
            model=self.model.key,
            version=self.model.fingerprint,
            parameters=self.parameters,
            typed=self.typed,
        )

    def cost(self, day) -> int:
        """Price of a draw in cents, with everything that is played."""
        cost = call_game(self.game, self.game.cost, self.setting, day)
        return cost.tickets + cost.side + self._extra_price(day)

    def ticket_cost(self, day) -> int:
        """Price of the predicted tickets alone, without the side games."""
        cost = call_game(self.game, self.game.cost, self.setting, day)
        return cost.tickets + self._extra_price(day)

    def _extra_price(self, day) -> int:
        if not self.extra:
            return 0
        return self.extra * call_game(
            self.game, call_game(self.game, self.game.filler, self.setting), day
        )


def _accepts(lines: tuple[Parameter, ...], choices: Setting) -> bool:
    """Tell if these values can still be chosen, all of them and no other."""
    applied = {
        line.key: line for line in lines if line.applies({k: [v] for k, v in choices.items()})
    }
    if set(applied) != set(choices):
        return False
    return all(
        any(value.key == choices[key] and value.unavailable is None for value in line.values)
        for key, line in applied.items()
    )


def read_wish(database: Database, catalog: Catalog, result: bytes) -> Wish:
    """Get ready to predict with the setting of a result, or say why it is not possible."""
    row = database.one(
        "SELECT test, stake, play FROM results JOIN result_details USING (id) WHERE id = ?",
        (result,),
    )
    if row is None:
        raise NotPlayableError("Ce résultat n'existe pas.")
    test = TestStore(database).get(UUID(bytes=row["test"]))
    game, model = catalog.game(test.game), catalog.model(test.model)
    if game is None:
        raise NotPlayableError(f"Le jeu {test.names['game']} n'est plus proposé.")
    if game.data_source != "real":
        raise NotPlayableError(
            "Les tirages de ce jeu sont créés par l'appli : il n'y a rien à prédire."
        )
    if model is None:
        raise NotPlayableError(f"Le modèle {test.names['model']} n'est plus proposé.")
    refusal = model.supports(game)
    if refusal is not None:
        raise NotPlayableError(f"Le modèle {model.name} n'accepte plus ce jeu. {refusal}")
    play = json.loads(row["play"])
    setting, parameters = play["setting"], play["parameters"]
    if not _accepts(model.parameters(game), parameters):
        raise NotPlayableError(
            f"Le modèle {model.name} n'accepte plus les paramètres de ce réglage."
        )
    if not _accepts(call_game(game, game.parameters), setting) or not call_game(
        game, game.is_allowed, setting
    ):
        raise NotPlayableError(f"Le jeu {game.name} n'accepte plus ce réglage.")
    plan = call_game(game, game.form, setting)
    typed = None if play["typed"] is None else tuple(map(tuple, play["typed"]))
    return Wish(
        game=game,
        model=model,
        test=test,
        result=result,
        stake=row["stake"],
        setting=setting,
        parameters=parameters,
        form=plan.form,
        combinations=plan.combinations,
        options=dict(setting if plan.options is None else plan.options),
        count=play["count"],
        extra=play["count"] - plan.count,
        typed=typed,
        version_changed=test.version != model.fingerprint,
    )
