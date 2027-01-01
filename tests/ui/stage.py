"""The real app, on fictional data, as its own web server."""

import threading
from datetime import UTC, datetime

from dontstop.catalog.discovery import load_game
from dontstop.storage.folder import DataFolder
from dontstop.ui.app import create_app, serve
from dontstop.ui.session import Session
from tests.fakes import fake_history
from tests.history.files import fake_file, loto_rows
from tests.jobs.office import catalog_of

NOON = datetime(2026, 12, 29, 12, tzinfo=UTC)
"""The day after the last draw of the fictional Loto history."""


class Stage:
    def __init__(
        self, path, games=("quick",), models=("random", "fixed"), cores=1, clock=NOON, opened=True
    ):
        """`games` holds the names of files in `tests/dropped/games`, or games themselves."""
        self.now = clock
        self.session = Session(
            DataFolder(path), catalog_of((), models), cores, clock=lambda: self.now
        )
        self.session.catalog.found.games.extend(self._load(game) for game in games)
        self.app = create_app(self.session)
        self.server = serve(self.app)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        if opened:
            self.open()

    @staticmethod
    def _load(game):
        """Load a game of the tests, or of the app."""
        if not isinstance(game, str):
            return game
        package = "dontstop.games" if game == "loto" else "tests.dropped.games"
        return load_game(package, game)

    def open(self):
        self.session.open()

    def close(self):
        self.session.close()
        self.server.shutdown()
        self.server.server_close()

    def add_history(self, game="fake-quick", draws=12):
        """Give fictional draws to a fictional game."""
        return self.session.histories.save(game, fake_history(draws))

    def add_loto(self, count=12):
        """Import a fictional official file for the Loto. Its last draw is on 28 December 2026."""
        game = self.session.catalog.game("loto")
        rows = loto_rows(count)
        return self.session.updater.import_file(game, fake_file(rows), self.now)
