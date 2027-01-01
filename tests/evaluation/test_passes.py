import pytest

from dontstop.evaluation.passes import Passes
from dontstop.storage.database import Database


@pytest.fixture
def database(tmp_path):
    database = Database(tmp_path / "fake.sqlite3")
    yield database
    database.close()


def test_a_pass_keeps_its_seed_for_ever(database, tmp_path):
    first = Passes(database).first(10)
    again = Passes(Database(tmp_path / "fake.sqlite3")).first(100)

    assert again[:10] == first
    assert [passage.number for passage in again] == list(range(1, 101))
    assert len({passage.seed for passage in again}) == 100
    assert len({passage.id for passage in again}) == 100


def test_two_installations_have_other_seeds(database, tmp_path):
    other = Database(tmp_path / "other.sqlite3")

    assert Passes(database).first(1)[0].seed != Passes(other).first(1)[0].seed
    other.close()
