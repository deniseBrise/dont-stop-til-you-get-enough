"""Find the games and the models at startup, without letting one file harm the others."""

import contextlib
import hashlib
import importlib
import inspect
import multiprocessing
import pkgutil
import sys
import threading
import time
import types
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from dontstop.catalog.game import ContractError, Game, check_game
from dontstop.catalog.model import Model, check_model, check_model_with

LOADING_DELAY = 60.0
"""Seconds left to all the files together. Those still loading are then left out."""


@dataclass(frozen=True)
class Folder:
    """A package where files can be dropped."""

    package: str
    path: Path
    base: type[Game] | type[Model]


@dataclass(frozen=True)
class Problem:
    """Why some files are left out."""

    files: tuple[str, ...]
    message: str


@dataclass
class Found:
    games: list[Game] = field(default_factory=list)
    models: list[Model] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)


def app_folders() -> list[Folder]:
    """Return the folders of the app where games and models are dropped."""
    folders = []
    for package, base in (("dontstop.games", Game), ("dontstop.models", Model)):
        module = importlib.import_module(package)
        folders.append(Folder(package, Path(module.__file__).parent, base))
    return folders


def read_source(path: Path) -> str:
    """Read a source file with uniform line endings."""
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")


def fingerprint(source: str) -> str:
    return hashlib.sha256(source.encode()).hexdigest()


def load_model(package: str, name: str, file: str, source: str) -> Model:
    """Load a model from its text, so that every process runs the version read at startup."""
    module = types.ModuleType(f"{package}.{name}")
    module.__file__ = file
    sys.modules[module.__name__] = module
    try:
        exec(compile(source, file, "exec"), module.__dict__)
        model = _only_class(module, Model)()
    except BaseException:
        sys.modules.pop(module.__name__, None)
        raise
    model.file = Path(file).name
    model.source = source
    model.fingerprint = fingerprint(source)
    check_model(model)
    return model


def load_game(package: str, name: str) -> Game:
    """Import a game. Derived games import their parent, so the usual import is needed."""
    game = _only_class(importlib.import_module(f"{package}.{name}"), Game)()
    check_game(game)
    return game


def _only_class(module: types.ModuleType, base: type) -> type:
    own = [
        item
        for item in vars(module).values()
        if isinstance(item, type) and issubclass(item, base) and item.__module__ == module.__name__
    ]
    kind = "jeu" if base is Game else "modèle"
    # A file can also hold an abstract class, that its game or model derives from.
    complete = [item for item in own if not inspect.isabstract(item)]
    if len(complete) == 1:
        return complete[0]
    if complete or not own:
        raise ContractError(f"{'plus d’un' if complete else 'aucun'} {kind} dans ce fichier")
    raise ContractError(f"éléments absents : {', '.join(sorted(own[-1].__abstractmethods__))}")


def _load(folder: Folder, name: str, file: str, source: str) -> Game | Model:
    if folder.base is Game:
        return load_game(folder.package, name)
    return load_model(folder.package, name, file, source)


def describe(error: BaseException) -> str:
    """Say in one line what went wrong in a file."""
    if isinstance(error, ContractError):
        return str(error)
    return f"{type(error).__name__} : {error}"


def _probe(connection, folder: Folder, name: str, file: str, source: str) -> None:
    """Load one file in a process of its own, and report the error if there is one."""
    try:
        _load(folder, name, file, source)
        connection.send(None)
    except BaseException as error:
        connection.send(describe(error))


class _Entry(threading.Thread):
    """Loads one file: first in a separate process, then here if all went well."""

    def __init__(self, folder: Folder, name: str):
        super().__init__(daemon=True, name=f"load {name}")
        self.folder = folder
        self.module = name
        self.path = folder.path / f"{name}.py"
        self.process = None
        self.loaded: Game | Model | None = None
        self.error: str | None = None

    def run(self) -> None:
        try:
            source = read_source(self.path)
            arguments = (self.folder, self.module, str(self.path), source)
            context = multiprocessing.get_context("spawn")
            receiver, sender = context.Pipe(duplex=False)
            self.process = context.Process(target=_probe, args=(sender, *arguments), daemon=True)
            self.process.start()
            sender.close()
            try:
                self.error = receiver.recv()
            except EOFError:
                self.error = "le programme s'est arrêté brutalement en lisant ce fichier"
            self.process.join()
            if self.error is None:
                self.loaded = _load(*arguments)
        except BaseException as error:
            self.error = describe(error)

    def give_up(self, delay: float) -> None:
        self.error = f"le fichier n'a pas fini de se charger en {delay:.0f} secondes"
        self.loaded = None
        if self.process is not None:
            with contextlib.suppress(Exception):
                self.process.kill()


def discover(folders: list[Folder], delay: float = LOADING_DELAY) -> Found:
    """Load every file of the folders. A wrong file is reported and left out."""
    deadline = time.monotonic() + delay
    entries = [
        _Entry(folder, module.name)
        for folder in folders
        for module in pkgutil.iter_modules([str(folder.path)])
        if not module.ispkg and not module.name.startswith("_")
    ]
    for entry in entries:
        entry.start()
    for entry in entries:
        entry.join(max(0.0, deadline - time.monotonic()))
    late = [entry for entry in entries if entry.is_alive()]
    for entry in late:
        entry.give_up(delay)

    found = Found()
    by_key = defaultdict(list)
    for entry in entries:
        if entry.loaded is None or entry in late:
            found.problems.append(Problem((entry.path.name,), entry.error))
        else:
            by_key[entry.folder.base, entry.loaded.key].append(entry)
    for (base, key), twins in by_key.items():
        if len(twins) > 1:
            files = tuple(entry.path.name for entry in twins)
            kind = "jeu" if base is Game else "modèle"
            found.problems.append(Problem(files, f"ces fichiers déclarent le même {kind} : {key}"))
        else:
            (found.games if base is Game else found.models).append(twins[0].loaded)
    found.games.sort(key=lambda game: (game.order, game.name))
    found.models.sort(key=lambda model: model.name)
    _check_pairs(found)
    return found


def _check_pairs(found: Found) -> None:
    """Leave out a model whose parameters are wrong for one of the games."""
    for model in list(found.models):
        for game in found.games:
            try:
                check_model_with(model, game)
            except Exception as error:
                message = f"avec le jeu {game.name}, {describe(error)}"
                found.problems.append(Problem((model.file,), message))
                found.models.remove(model)
                break
