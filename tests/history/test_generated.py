"""Games that make up their own draws."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from dontstop.history.update import Updater
from dontstop.storage.database import Database
from dontstop.storage.folder import DataFolder
from tests.fakes import FakeGeneratedGame

NOW = datetime(2026, 12, 31, 12, tzinfo=ZoneInfo("Europe/Paris"))
game = FakeGeneratedGame()


@pytest.fixture
def updater(tmp_path):
    folder = DataFolder(tmp_path)
    database = Database(folder.database)
    yield Updater(database, folder)
    database.close()


def test_the_draws_come_back_from_the_saved_seed(updater):
    version = updater.generate(game, NOW).version

    again = updater.draws_from_seed(game, version.seed)

    assert (again["balls"] == version.draws["balls"]).all()
    assert (version.count, version.first_day, version.last_day) == (50, 0, 49)


def test_the_same_seed_gives_the_same_uuids(updater, tmp_path):
    first = updater.generate(game, NOW, seed=12)
    folder = DataFolder(tmp_path / "other")
    database = Database(folder.database)
    second = Updater(database, folder).generate(game, NOW, seed=12)

    assert first.version.draw_ids == second.version.draw_ids
    assert len(set(first.version.draw_ids)) == 50
    database.close()


def test_two_seeds_give_other_draws_and_other_uuids(updater):
    first = updater.generate(game, NOW, seed=1).version
    second = updater.generate(game, NOW, seed=2).version

    assert (first.draws["balls"] != second.draws["balls"]).any()
    assert not set(first.draw_ids) & set(second.draw_ids)


def test_no_update_is_ever_proposed(updater):
    updater.generate(game, NOW)

    assert updater.proposal(game, NOW) is None
    assert updater.missing_periods(game, NOW) == []
