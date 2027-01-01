"""Dates of the draws that should have taken place, from the calendar of a game."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from dontstop.catalog.game import Game

PARIS = ZoneInfo("Europe/Paris")


def draw_days(game: Game, first: date, last: date) -> list[date]:
    """Dates of the draws from `first` to `last`, both included."""
    if not game.regular_calendar or first > last:
        return []
    days: list[date] = []
    after = datetime.combine(first, time.min, PARIS)
    while found := game.next_draws(after, 200):
        days += [draw.day for draw in found if draw.day <= last]
        if found[-1].day >= last:
            break
        after = datetime.combine(found[-1].day + timedelta(days=1), time.min, PARIS)
    return days


def today(now: datetime) -> date:
    return now.astimezone(PARIS).date()
