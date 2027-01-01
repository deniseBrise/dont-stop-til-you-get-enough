from dontstop.catalog.choices import Pool
from tests.fakes import FakeGame


class Wide(FakeGame):
    """The same game with more numbers."""

    key = "fake-wide"
    name = "Large fictif"
    BALLS = Pool("balls", "Boules", 1, 9)
