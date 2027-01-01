"""How results are written."""

import pytest

from dontstop.games.loto import Loto
from dontstop.jobs.names import describe_parameter
from dontstop.ui.results import setting_names, value_text

PLAIN = {"second_draw": "no", "numero7": "none", "multiple": "no", "tickets": 1}


@pytest.fixture(scope="module")
def names():
    options = [describe_parameter(each) for each in Loto().parameters()]
    return {"options": options, "parameters": [], "model": "Modèle fictif", "indicators": {}}


@pytest.mark.parametrize(
    ("changes", "name"),
    [
        ({}, "1 grille"),
        ({"second_draw": "yes", "tickets": 10}, "2nd tirage, 10 grilles"),
        ({"numero7": "1+"}, "Numéro7 1 € avec +ou–1, 1 grille"),
        ({"second_draw": "yes", "numero7": "1&2"}, "2nd tirage, Numéro7 1 € et 2 €, 1 grille"),
        (
            {"multiple": "yes", "numbers": 7, "chances": 2},
            "grilles multiples, 7 numéros, 2 numéros Chance, 1 grille",
        ),
    ],
)
def test_a_setting_is_named_by_what_it_plays(names, changes, name):
    found = setting_names(names, [PLAIN | changes], {})[0]

    assert " ".join(found.split()) == name


def test_other_choices_that_play_the_same_are_counted(names):
    same = [PLAIN | {"tickets": count} for count in (30, 100, 10)]

    assert setting_names(names, same[:2], {})[0].endswith(
        "30 grilles (et 1 autre choix qui joue pareil)"
    )
    assert setting_names(names, same, {})[0].endswith("(et 2 autres choix qui jouent pareil)")


@pytest.mark.parametrize(
    ("name", "value", "half", "text"),
    [
        ("return", 0.59364, 0.0038, "0,594 ± 0,004 €"),
        ("return", 0.5232, 0.0241, "0,523 ± 0,024 €"),
        ("return", 0.5232, None, "0,52 €"),
        ("median", 0.5, 0.02, "165 ± 7 €"),
        ("median", 0.1068, 0.0008, "35,24 ± 0,26 €"),
        ("win", 0.0282, 0.0011, "2,82 ± 0,11 %"),
        ("big_win", 0.001216, None, "0,12 %"),
        ("jackpot", 1 / 172123, None, "1 sur 172 123"),
        ("jackpot", 1 / 382060, 5.345e-9, "1 sur 382 060 ± 780"),
        ("jackpot", 0.0, 0.0, "aucune"),
        ("own:fake", 12.345, 0.2, "12,35 ± 0,20"),
    ],
)
def test_an_indicator_is_written_with_its_margin(name, value, half, text):
    found = value_text(name, value, half, 33_000)

    assert " ".join(found.split()) == text
