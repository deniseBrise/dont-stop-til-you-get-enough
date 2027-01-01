"""Texts kept with a test, to show its results once its game or model is gone."""

from dontstop.catalog.choices import Parameter
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model


def describe_test(game: Game, model: Model) -> dict:
    """Names of the game, of the model, and of everything that can be ticked."""
    return {
        "game": game.name,
        "model": model.name,
        "options": [describe_parameter(each) for each in game.parameters()],
        "parameters": [describe_parameter(each) for each in model.parameters(game)],
        "indicators": {f"own:{each.key}": [each.label, each.help] for each in game.indicators},
    }


def describe_parameter(parameter: Parameter) -> dict:
    return {
        "key": parameter.key,
        "label": parameter.label,
        "help": parameter.help,
        "values": [[value.key, value.label, value.in_a_name] for value in parameter.values],
    }
