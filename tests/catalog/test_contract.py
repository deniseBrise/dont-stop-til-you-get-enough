import numpy as np
import pytest

from dontstop.catalog.choices import Form, Parameter, Pool, Value, cross
from dontstop.catalog.game import ContractError, Indicator, Note, check_game
from tests.fakes import BALLS, FakeGame


def variant(**attributes):
    return type("Variant", (FakeGame,), attributes)()


def test_a_complete_game_passes_the_check():
    check_game(FakeGame())


@pytest.mark.parametrize(
    ("attributes", "missing"),
    [
        ({"key": ""}, "key"),
        ({"name": None}, "name"),
        ({"order": None}, "order"),
        ({"VERSION": "one"}, "VERSION"),
        ({"data_source": "guess"}, "data_source"),
        ({"first_date": None}, "first_date"),
        ({"source_page": None}, "source_page"),
        ({"source_size": None}, "source_size"),
        ({"parameters": lambda self: ()}, "parameters"),
        ({"data_source": "generated"}, "generate"),
    ],
)
def test_the_check_names_the_missing_element(attributes, missing):
    with pytest.raises(ContractError, match=missing):
        check_game(variant(**attributes))


@pytest.mark.parametrize(
    ("parameter", "problem"),
    [
        (Parameter("bonus", "Bonus", (), ()), "bonus"),
        (Parameter("bonus", "Bonus", (Value("a", "A"), Value("a", "B")), ("a",)), "bonus"),
        (Parameter("bonus", "Bonus", (Value("a", "A"),), ("z",)), "bonus"),
        (Parameter("bonus", "Bonus", (Value("a", "A"),), ("a",), applies_with={"x": (1,)}), "x"),
        (Parameter("bonus", "Bonus", (Value("a", "A", "inconnu"),), ("a",)), "bonus"),
    ],
)
def test_a_badly_formed_parameter_is_named(parameter, problem):
    with pytest.raises(ContractError, match=problem):
        check_game(variant(parameters=lambda self: (parameter,)))


@pytest.mark.parametrize("reference", [None, lambda stake: 0.0, lambda stake: -1.0])
def test_an_indicator_without_a_positive_reference_is_named(reference):
    indicator = Indicator(
        "winners", "Grilles gagnantes", "", lambda amounts: amounts > 0, reference
    )

    with pytest.raises(ContractError, match="winners"):
        check_game(variant(indicators=(indicator,)))


def test_a_game_has_at_most_five_indicators_of_its_own():
    many = tuple(Indicator(f"i{n}", "I", "", lambda a: a > 0, lambda stake: 1.0) for n in range(6))

    with pytest.raises(ContractError, match="indicators"):
        check_game(variant(indicators=many))


def test_notes_come_with_an_explanation():
    with pytest.raises(ContractError, match="notes"):
        check_game(variant(notes=lambda self: (Note("Gain estimé", ""),)))


def test_a_parameter_that_depends_on_an_option_is_crossed_only_with_it():
    choices = {"bonus": ("no", "yes"), "level": (1, 2, 3), "tickets": (1,)}

    settings = FakeGame().settings(choices).settings

    assert settings == [
        {"bonus": "no", "tickets": 1},
        {"bonus": "yes", "level": 1, "tickets": 1},
        {"bonus": "yes", "level": 2, "tickets": 1},
        {"bonus": "yes", "level": 3, "tickets": 1},
    ]


def test_an_unticked_line_that_applies_gives_no_setting():
    choices = {"bonus": ("yes",), "level": (), "tickets": (1,)}

    assert cross(FakeGame().parameters(), choices) == []


def test_an_unticked_line_that_does_not_apply_changes_nothing():
    choices = {"bonus": ("no",), "level": (), "tickets": (1,)}

    assert cross(FakeGame().parameters(), choices) == [{"bonus": "no", "tickets": 1}]


def test_the_version_of_a_derived_game_includes_its_parent():
    class Child(FakeGame):
        VERSION = 4

    class Heir(Child):
        pass

    assert FakeGame().version == "1"
    assert Child().version == "1.4"
    assert Heir().version == "1.4"


def test_a_form_describes_the_columns_of_a_ticket():
    form = Form((BALLS, Pool("star", "Étoile", 1, 3)), (2, 1))

    assert form.width == 3
    assert form.key == "2+1"
    assert [form.columns(pool) for pool in range(2)] == [slice(0, 2), slice(2, 3)]


@pytest.mark.parametrize(
    ("tickets", "valid"),
    [
        ([[1, 2], [3, 6]], True),
        ([[1, 1], [3, 6]], False),
        ([[1, 7], [3, 6]], False),
        ([[0, 2], [3, 6]], False),
        ([[1, 2, 3], [3, 4, 6]], False),
        ([[1.5, 2], [3, 6]], False),
    ],
)
def test_a_ticket_must_match_its_form(tickets, valid):
    form = Form((BALLS,), (2,))

    assert FakeGame().is_valid(np.array(tickets), form) is valid
