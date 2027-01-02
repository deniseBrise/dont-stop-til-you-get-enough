"""The state of the app while it runs, shared by every screen."""

import logging
import sqlite3
import threading
from collections import OrderedDict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from functools import lru_cache
from uuid import UUID

from dontstop.catalog.catalog import Catalog
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.planning import GameTable
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.history.client import Client, DownloadError
from dontstop.history.reading import HistoryError
from dontstop.history.store import Histories, HistoryVersion
from dontstop.history.update import Report, Updater
from dontstop.jobs.lane import is_full
from dontstop.jobs.store import SavedTest, TestStore
from dontstop.jobs.supervisor import Supervisor
from dontstop.ranking.board import Installed
from dontstop.ranking.score import Weights, default_weights
from dontstop.storage import ids
from dontstop.storage.database import Database, DatabaseError
from dontstop.storage.folder import DataFolder

log = logging.getLogger(__name__)

KEPT_LISTS = 5
UNSAVED = {
    True: "Le disque est plein : rien n'a été enregistré. Libérez de la place, puis recommencez.",
    False: "L'historique n'a pas pu être enregistré. Vérifiez le disque et le dossier de données, "
    "puis recommencez.",
}
"""What to say when an update cannot be saved, whether the disk is full or not."""
UNREADABLE = (
    "Vos données ne peuvent pas être ouvertes : leur fichier est abîmé, ou leur dossier est "
    "protégé ou plein. Elles sont dans {folder.path}. Vérifiez ce dossier, puis relancez l'appli. "
    "Le détail est dans le journal : {folder.log}"
)


class Errand:
    """A single action of the user that takes time, such as a download."""

    def __init__(self, game: str, label: str):
        self.game = game
        self.label = label
        self.running = True
        self.report: Report | None = None
        self.problem: str | None = None


class Session:
    """Opens the data in the background, so that the interface appears at once."""

    def __init__(
        self,
        folder: DataFolder,
        catalog: Catalog | None = None,
        cores: int = 1,
        fingerprint: str | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.folder = folder
        self.catalog = catalog or Catalog()
        self.cores = cores
        self.fingerprint = fingerprint
        self.clock = clock
        self.ready = threading.Event()
        """Set once the data can be read, whatever files are still loading."""
        self.conversion = (0, 0)
        """Steps done and to do, while the data are brought to this version."""
        self.problem: str | None = None
        """Why the data cannot be opened."""
        self.database: Database | None = None
        self.supervisor: Supervisor | None = None
        self.errand: Errand | None = None
        self.ranked: UUID | None = None
        """The latest test that was ranked before the user asked for it."""
        self.typed: dict[str, dict] = {}
        """Tickets typed for each game since its last test, kept while the app is open."""
        self._lists: OrderedDict[str, dict] = OrderedDict()
        self.quit_requested = threading.Event()

    def open(self) -> None:
        """Open the data, then load the games and the models."""
        try:
            self.database = Database(self.folder.database, progress=self._converted)
        except (DatabaseError, OSError, sqlite3.Error) as error:
            log.exception("the data cannot be opened")
            known = isinstance(error, DatabaseError)
            self.problem = str(error) if known else UNREADABLE.format(folder=self.folder)
            return
        self.histories = Histories(self.database)
        self.updater = Updater(self.database, self.folder)
        self.tests = TestStore(self.database)
        supervisor = Supervisor(
            self.database, self.catalog, self.cores, self.fingerprint, clock=self.clock
        )

        def loaded():
            # Until then, a test whose model is still loading would seem to have lost it.
            supervisor.start()
            self.supervisor = supervisor

        if self.catalog.loaded:
            loaded()
        else:
            self.catalog.load_in_background(loaded)
        self.ready.set()

    def open_in_background(self) -> None:
        threading.Thread(target=self.open, daemon=True, name="open the data").start()

    def _converted(self, done: int, total: int) -> None:
        self.conversion = done, total

    def close(self) -> None:
        """Pause the current test, and end every process."""
        if self.supervisor is not None:
            self.supervisor.quit()
        if self.database is not None:
            self.database.close()

    # What the screens ask for

    @property
    def loading(self) -> bool:
        """Whether games and models are still being loaded."""
        return self.supervisor is None

    def games(self) -> list[Game]:
        return self.catalog.found.games if self.catalog.loaded else []

    def models(self) -> list[Model]:
        return self.catalog.found.models if self.catalog.loaded else []

    def current_game(self) -> str | None:
        """Key of the chosen game, kept from one session to the next."""
        chosen = self.database.preference("game")
        known = [game.key for game in self.games()]
        if chosen in known or (chosen and chosen in self.gone_games()):
            return chosen
        if known:
            return known[0]
        # While the files are loading, the results that are saved can already be read.
        latest = next(iter(self.tests.all()), None) if chosen is None else None
        return latest.game if latest else chosen

    def choose_game(self, key: str) -> None:
        self.database.set_preference("game", key)

    def gone_games(self) -> dict[str, str]:
        """Games that were tested but have no file any more, with their names."""
        if not self.catalog.loaded:
            return {}
        here = {game.key for game in self.games()}
        tests = self.tests.all()
        return {test.game: test.names["game"] for test in tests if test.game not in here}

    def history(self, game: str) -> HistoryVersion | None:
        return self.histories.current(game)

    def table(self, game: Game, history: HistoryVersion) -> GameTable:
        """Prices and tickets of every setting, worked out once for each history."""
        return _table(game, history.id, self)

    def every_test(self) -> list[SavedTest]:
        """Every test, latest first, as it really is even if the disk is full."""
        tests = self.tests.all()
        return tests if self.supervisor is None else list(map(self.supervisor.seen, tests))

    def installed(self, game: str) -> Installed:
        """What is up to date now for a game."""
        version, found = self.history(game), self.catalog.game(game)
        return Installed(
            version.id if version else None,
            ENGINE_VERSION,
            found.version if found else None,
            {model.key: model.fingerprint for model in self.models()},
            self.loading,
        )

    def objective(self) -> tuple[str, dict]:
        """The chosen objective, and the weights that the user has changed."""
        saved = self.database.preference("objective", {"name": "least_loss", "weights": {}})
        return saved["name"], saved["weights"]

    def weights(self, names: Sequence[str]) -> Weights:
        """Weights of these indicators: those of the objective, or those of the user."""
        name, changed = self.objective()
        return dict(changed) if set(changed) == set(names) else default_weights(name, names)

    def set_objective(self, name: str, weights: Weights | None = None) -> None:
        self.database.set_preference("objective", {"name": name, "weights": weights or {}})

    # Lists of settings, from the coverage to the screen « Tester »

    def keep_list(self, **content) -> str:
        """Keep an exact list of settings, too long to go through the browser."""
        token = str(ids.new())
        self._lists[token] = content
        while len(self._lists) > KEPT_LISTS:
            self._lists.popitem(last=False)
        return token

    def kept_list(self, token: str | None, game: str | None) -> dict | None:
        """Return a list for this game, or None if the app was closed in the meantime."""
        found = self._lists.get(token) if token else None
        return found if found is not None and found["game"] == game else None

    # Errands

    def run_errand(self, game: Game, label: str, action: Callable[[], Report]) -> None:
        """Run an action of the user in the background, unless another one is running."""
        if self.errand is not None and self.errand.running:
            return
        errand = self.errand = Errand(game.key, label)

        def run():
            try:
                errand.report = action()
            except (DownloadError, HistoryError) as error:
                errand.problem = str(error)
            except (sqlite3.Error, OSError) as error:
                log.exception("the history could not be saved")
                errand.problem = UNSAVED[is_full(error)]
            except Exception:
                log.exception("an errand failed")
                errand.problem = (
                    f"Le jeu {game.name} a provoqué une erreur. L'historique déjà présent n'a "
                    f"pas changé. Le détail est dans {self.folder.log}."
                )
            finally:
                errand.running = False

        threading.Thread(target=run, daemon=True, name=label).start()

    def download(self, game: Game) -> None:
        """Update the history of one game. Only called by an action of the user."""

        def action() -> Report:
            with Client(game.source_hosts) as client:
                return self.updater.download(game, client, self.clock())

        self.run_errand(game, "Téléchargement en cours…", action)

    def generate(self, game: Game) -> None:
        self.run_errand(
            game, "Création des tirages…", lambda: self.updater.generate(game, self.clock())
        )


@lru_cache(maxsize=4)
def _table(game: Game, history, session: Session) -> GameTable:
    return GameTable(game, session.histories.get(history).draws)
