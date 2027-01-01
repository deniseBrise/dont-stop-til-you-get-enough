"""Code of fictional files that a developer could drop."""

GAME = """
    from tests.fakes import FakeGame

    class Dropped(FakeGame):
        key = "{key}"
        name = "Jeu déposé"
"""
MODEL = """
    from tests.fakes import FakeModel

    class Dropped(FakeModel):
        key = "{key}"
"""
