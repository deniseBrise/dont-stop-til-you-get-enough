"""The games and models found at startup, for the whole life of the app."""

import threading
from collections.abc import Callable

from dontstop.catalog.discovery import Folder, Found, app_folders, discover
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model


class Catalog:
    """Games and models. They are loaded in the background, as a file can be slow."""

    def __init__(self, folders: list[Folder] | None = None):
        self.folders = app_folders() if folders is None else folders
        self.found = Found()
        self._loaded = threading.Event()

    def load(self) -> "Catalog":
        """Load every file, and wait for the result."""
        try:
            self.found = discover(self.folders)
        finally:
            self._loaded.set()
        return self

    def load_in_background(self, then: Callable[[], None] = lambda: None) -> None:
        def run():
            self.load()
            then()

        threading.Thread(target=run, daemon=True, name="load the catalog").start()

    @property
    def loaded(self) -> bool:
        """Until then, a file that is still loading would look like a file that is gone."""
        return self._loaded.is_set()

    def wait(self, delay: float | None = None) -> bool:
        return self._loaded.wait(delay)

    def game(self, key: str) -> Game | None:
        return next((game for game in self.found.games if game.key == key), None)

    def model(self, key: str) -> Model | None:
        return next((model for model in self.found.models if model.key == key), None)
