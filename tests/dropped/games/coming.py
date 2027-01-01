from datetime import UTC, date, datetime, time, timedelta

import numpy as np

from dontstop.catalog.game import Cost, NextDraw
from dontstop.catalog.laws import OutcomeLaw, SideLaw
from dontstop.history.calendar import PARIS
from tests.fakes import FakeGame


class Coming(FakeGame):
    """A draw every day at 8 pm, up to 1 March 2020, and a side game at 1 € with the bonus."""

    key = "fake-coming"
    name = "À venir fictif"
    CLOSING = time(20, 0)

    @property
    def rules_end(self):
        return date(2020, 3, 1)

    def next_draws(self, after, count):
        day, found = after.astimezone(PARIS).date(), []
        while len(found) < count and day <= self.rules_end:
            deadline = datetime.combine(day, self.CLOSING, PARIS).astimezone(UTC)
            if deadline > after:
                found.append(NextDraw(day, deadline))
            day += timedelta(days=1)
        return tuple(found)

    def cost(self, setting, day):
        return super().cost(setting, day)._replace(side=100 if setting["bonus"] == "yes" else 0)

    def side_law(self, setting, combinations, draws):
        if setting["bonus"] == "no":
            return ()
        law = OutcomeLaw(np.array([[0.5]]), np.array([[150]]), np.array([[0]]))
        return (SideLaw("fake-side", "Jeu annexe fictif", law, 1),)

    def unpredictable(self, setting):
        if setting["bonus"] == "no":
            return None
        return "Le numéro du jeu annexe fictif est attribué au moment de jouer."


assert Cost
