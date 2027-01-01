from dontstop.catalog.choices import Parameter, Value
from tests.fakes import FakeGeneratedGame


class Modest(FakeGeneratedGame):
    """Makes up its own draws, and has a value that it cannot evaluate yet."""

    key = "fake-modest"
    name = "Modeste fictif"

    def parameters(self):
        later = Value("gold", "en or", unavailable="Ses gains fictifs ne sont pas publiés.")
        return (
            Parameter("bonus", "Bonus", (Value("no", "sans"), later), ("no",)),
            Parameter("tickets", "Grilles", (Value(1, "1"), Value(2, "2")), (1,)),
        )
