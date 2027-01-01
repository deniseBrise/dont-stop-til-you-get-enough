import importlib
import pkgutil

import dontstop


def test_every_module_of_the_package_can_be_imported():
    names = [module.name for module in pkgutil.walk_packages(dontstop.__path__, "dontstop.")]

    assert "dontstop.games" in names
    for name in names:
        importlib.import_module(name)
