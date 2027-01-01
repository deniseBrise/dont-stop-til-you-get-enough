import pytest

from dontstop.catalog.discovery import Folder
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model


@pytest.fixture
def folders(tmp_path, monkeypatch):
    """Two empty packages, importable like those of the app."""
    monkeypatch.syspath_prepend(str(tmp_path))
    games, models = (f"{kind}_{tmp_path.name.replace('-', '_')}" for kind in ("games", "models"))
    for package in (games, models):
        (tmp_path / package).mkdir()
        (tmp_path / package / "__init__.py").touch()
    return Folder(games, tmp_path / games, Game), Folder(models, tmp_path / models, Model)
