from datetime import date, datetime

import pytest

from dontstop.catalog.rules import Schedule, UnknownRulesError

RISING = Schedule((date(2020, 1, 1), 300), (date(2020, 2, 1), 350))
FALLING = Schedule((date(2020, 1, 1), 300), (date(2020, 2, 1), 250))
ENDING = Schedule((date(2020, 1, 1), 300), end=date(2020, 1, 31))


@pytest.mark.parametrize(
    ("schedule", "day", "price"),
    [
        (RISING, date(2020, 1, 31), 300),
        (RISING, date(2020, 2, 1), 350),
        (RISING, date(2030, 1, 1), 350),
        (FALLING, date(2020, 1, 31), 300),
        (FALLING, date(2020, 2, 1), 250),
        (ENDING, date(2020, 1, 31), 300),
    ],
)
def test_each_day_gets_the_value_in_force(schedule, day, price):
    assert schedule.at(day) == price


@pytest.mark.parametrize(
    ("schedule", "day"), [(RISING, date(2019, 12, 31)), (ENDING, date(2020, 2, 1))]
)
def test_a_day_outside_the_known_rules_has_no_value(schedule, day):
    with pytest.raises(UnknownRulesError):
        schedule.at(day)


def test_periods_start_at_each_change():
    assert RISING.starts == (date(2020, 1, 1), date(2020, 2, 1))


def test_entries_must_follow_each_other():
    with pytest.raises(ValueError, match="order"):
        Schedule((date(2020, 2, 1), 1), (date(2020, 1, 1), 2))


def test_generated_draws_use_their_rank_as_a_date():
    assert Schedule((0, 100), (50, 120)).at(50) == 120


def test_a_datetime_is_refused_because_its_day_depends_on_the_time_zone():
    with pytest.raises(TypeError):
        RISING.at(datetime(2020, 1, 31, 23))
