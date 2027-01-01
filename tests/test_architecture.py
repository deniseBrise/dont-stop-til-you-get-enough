"""The engine must stay usable, and testable, without the interface."""

import ast
from pathlib import Path

import pytest

import dontstop

PACKAGE = Path(dontstop.__file__).parent
ENGINE = [
    "accuracy",
    "catalog",
    "games",
    "models",
    "history",
    "evaluation",
    "ranking",
    "jobs",
    "predictions",
    "storage",
]


def ui_imports(source: str, module: str) -> list[int]:
    """Return the lines of `source`, the code of `module`, that import `dontstop.ui`."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            targets = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            # `module` names a file, so one dot means its parent package.
            parents = module.split(".")[: -node.level] if node.level else []
            base = ".".join([*parents, *([node.module] if node.module else [])])
            targets = [base, *(f"{base}.{alias.name}" for alias in node.names)]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            targets = [node.value]  # importlib.import_module("dontstop.ui")
        else:
            continue
        if any(name == "dontstop.ui" or name.startswith("dontstop.ui.") for name in targets):
            lines.append(node.lineno)
    return lines


def test_engine_never_imports_the_interface():
    offenders = []
    for folder in ENGINE:
        files = sorted((PACKAGE / folder).rglob("*.py"))
        assert files, f"{folder} is missing"
        for file in files:
            parts = file.relative_to(PACKAGE.parent).with_suffix("").parts
            found = ui_imports(file.read_text(encoding="utf-8"), ".".join(parts))
            offenders += [f"{file}:{line}" for line in found]

    assert offenders == []


@pytest.mark.parametrize(
    "source",
    [
        "import dontstop.ui",
        "import dontstop.ui.pages as pages",
        "from dontstop import ui",
        "from dontstop.ui import app",
        "from ..ui import app",
        "from .. import ui",
        "def late():\n    from dontstop.ui.app import create",
        "import importlib\nimportlib.import_module('dontstop.ui')",
    ],
)
def test_an_import_of_the_interface_is_noticed(source):
    assert ui_imports(source, "dontstop.games.fake") != []


@pytest.mark.parametrize(
    "source", ["import dontstop.games", "from . import ui", "import uiautomation"]
)
def test_other_imports_are_accepted(source):
    assert ui_imports(source, "dontstop.games.fake") == []
