"""A small app without an interface, to run tests in the background for real."""

import json
import os
import threading
import time
from pathlib import Path

from dontstop.catalog.catalog import Catalog
from dontstop.catalog.discovery import Found, load_game, load_model, read_source
from dontstop.evaluation.trusted import is_trusted
from dontstop.history.store import Histories
from dontstop.jobs.definition import Definition
from dontstop.jobs.supervisor import Supervisor
from dontstop.storage.database import Database
from tests.fakes import fake_history

DROPPED = Path(__file__).parents[1] / "dropped"
MODELS = Path(__file__).parents[2] / "src" / "dontstop" / "models"


class Stopwatch:
    """Measures a time without what the computer spent frozen, as a virtual machine can be."""

    def __init__(self):
        self.seconds = 0.0
        self._over = threading.Event()
        threading.Thread(target=self._count, daemon=True).start()

    def _count(self):
        last = time.monotonic()
        while not self._over.wait(0.05):
            now = time.monotonic()
            self.seconds += min(now - last, 0.15)
            last = now

    def stop(self):
        self._over.set()
        return self.seconds


def model_of(name, source=None):
    """Load a model of the tests, or of the app, maybe with another text."""
    own = (DROPPED / "models" / f"{name}.py").exists()
    package = "tests.dropped.models" if own else "dontstop.models"
    file = (DROPPED / "models" if own else MODELS) / f"{name}.py"
    return load_model(package, name, str(file), source or read_source(file))


def catalog_of(games=("quick",), models=("random", "fixed", "asked")):
    catalog = Catalog([])
    catalog.found = Found(
        games=[load_game("tests.dropped.games", name) for name in games],
        models=[model if not isinstance(model, str) else model_of(model) for model in models],
    )
    catalog._loaded.set()
    return catalog


class Office:
    def __init__(self, path, cores=1, catalog=None, draws=12, checks=False):
        """`checks` tells if models are checked before their first test, as in the app."""
        self.path = Path(path)
        os.environ["FAKE_FOLDER"] = str(self.path)
        self.database = Database(self.path / "fake.sqlite3")
        self.catalog = catalog or catalog_of()
        self.histories = Histories(self.database)
        for game in self.catalog.found.games:
            if self.histories.current(game.key) is None:
                self.histories.save(game.key, fake_history(draws))
        trusted = is_trusted if checks else lambda key, fingerprint: True
        self.supervisor = Supervisor(self.database, self.catalog, cores, trusted=trusted)
        self.supervisor.start()

    def close(self):
        self.supervisor.quit()
        self.database.close()

    def launch(self, model="random", game="fake-quick", stakes=(30,), passes=2, **options):
        """Launch a test. `options` gives the ticked values, one setting by default."""
        kinds, tastes = options.pop("kinds", ["calm"]), options.pop("tastes", [0])
        typed = options.pop("typed", {})
        choices = {"bonus": ["no"], "level": [1], "tickets": [1]} | options
        game, model = self.catalog.game(game), self.catalog.model(model)
        first = {line.key: line.checked for line in model.parameters(game)}
        definition = Definition(
            tuple(stake * 100 for stake in stakes),
            choices,
            {"kind": kinds, "taste": tastes} if model.key == "fake-asked" else first,
            typed=typed,
        )
        history = self.histories.current(game.key)
        return self.supervisor.launch(game, model, definition, passes, history)

    def order(self, **orders):
        """Change what the model « asked » does: its delay, its log, when it misbehaves."""
        file = self.path / "orders.tmp"
        file.write_text(json.dumps(orders))
        file.replace(self.path / "orders.json")

    @property
    def calls(self):
        """Answers given by the model « asked » since it was told to log them."""
        log = self.path / "calls.log"
        return log.read_text().splitlines() if log.exists() else []

    def test(self, test):
        return self.supervisor.store.get(test)

    def until(self, condition, delay=40):
        """Wait for something to happen, and return it."""
        end = time.monotonic() + delay
        while not (found := condition()):
            if time.monotonic() > end:
                states = [(each.state, each.cause) for each in self.supervisor.store.all()]
                raise AssertionError(f"nothing happened: {states}")
            time.sleep(0.02)
        return found

    def finish(self, test, delay=40):
        """Wait for a test to end, as long as it goes on: a busy computer can be slow."""
        seen, end = None, time.monotonic() + delay
        while not (found := self.in_state(test, "finished")):
            reached = [
                (each.state, self.supervisor.progress(each)) for each in self.supervisor.store.all()
            ]
            reached.append(self.database.one("SELECT COUNT(*) FROM model_tickets")[0])
            if reached != seen:
                seen, end = reached, time.monotonic() + delay
            if time.monotonic() > end:
                causes = [each.cause for each in self.supervisor.store.all()]
                raise AssertionError(f"nothing moves any more: {seen} {causes}")
            time.sleep(0.05)
        return found

    def in_state(self, test, *states):
        found = self.test(test)
        return found if found.state in states else None

    def rows(self, test, *columns):
        """Return some columns of the results, in an order that never changes."""
        names = ", ".join(columns)
        query = f"SELECT {names} FROM results WHERE test = ? ORDER BY stake, setting"
        return [tuple(row) for row in self.database.read(query, (test.bytes,))]

    def results(self, test):
        """Return everything that is computed for each result of a test."""
        columns = [f"{kind}{n}" for n in range(5) for kind in "vmp"]
        names = ", ".join(columns)
        query = (
            f"SELECT stake, setting, state, weakness, {names}, tally, samples"
            " FROM results LEFT JOIN result_details USING (id) WHERE test = ?"
            " ORDER BY stake, setting"
        )
        return [tuple(row) for row in self.database.read(query, (test.bytes,))]
