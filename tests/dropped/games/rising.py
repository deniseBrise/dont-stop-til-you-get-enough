from datetime import date

from dontstop.catalog.rules import Schedule
from tests.fakes import FakeGame


class Rising(FakeGame):
    """A ticket costs twice as much from 20 January 2020 on."""

    key = "fake-rising"
    name = "Renchéri fictif"
    prices = Schedule((date(2020, 1, 1), 300), (date(2020, 1, 20), 600))
