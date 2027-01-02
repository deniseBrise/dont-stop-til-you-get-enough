"""A worker plays thousands of settings without filling the memory of the computer."""

from uuid import uuid4

import pytest

from dontstop.evaluation.answers import Answers
from dontstop.evaluation.indicators import IndicatorList
from dontstop.evaluation.passes import Passes
from dontstop.evaluation.planning import GameTable, Planner
from dontstop.history.store import Histories
from dontstop.jobs.supervisor import game_file, model_file
from dontstop.jobs.units import MOST_LAWS, Bench, ChainUnit, PlayUnit, Scene, law_chain
from dontstop.storage.database import Database
from tests.evaluation.plays import loto, loto_history
from tests.jobs.office import model_of


@pytest.fixture
def fake_work(tmp_path):
    """A worker, and the settings of a large test on a fictional history."""
    database = Database(tmp_path / "fake.sqlite3")
    model, test = model_of("random"), uuid4()
    version = Histories(database).save("loto", loto_history(30))
    ranges = [{"numbers": each} for each in ("all", "low", "high")]
    table = GameTable(loto, version.draws)
    plays = Planner(loto, model, version.draws, loto.every_setting(), ranges, None, table).plays(
        33_000
    )[:150]
    passes = tuple(Passes(database).first(1))
    files = game_file(loto), model_file(model)
    bench = Bench(Scene(database.path, *files, test, version.id, passes, IndicatorList.of(loto)))
    chains = {}
    for play in plays:
        chain = law_chain(model, play, test)
        chains.setdefault(chain.key, ChainUnit(chain, play.parameters, None, None, (0,)))
    for unit in chains.values():
        for _, answer in bench.chain(unit):
            with database.write() as connection:
                Answers.save(connection, unit.chain, False, [answer.moment], [answer.answer])
    yield bench, plays
    bench.database.close()
    database.close()


class Counted(dict):
    """Counts what is added to it."""

    added = 0

    def __setitem__(self, key, value):
        self.added += 1
        super().__setitem__(key, value)


def test_a_worker_only_keeps_the_laws_it_used_last(fake_work):
    bench, plays = fake_work
    kept = bench._known = Counted()

    for play in plays:
        assert list(bench.play(PlayUnit(play, (1,))))
        assert len(kept) <= MOST_LAWS

    # Each is still worked out only once: the settings that share one follow each other.
    different = {(str(play.options), play.form, str(play.parameters)) for play in plays}
    assert MOST_LAWS < kept.added == len(different) < len(plays)
