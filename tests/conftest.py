import os

# One thread per process, as in the workers of the app: the tests run side by side too.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from datetime import date
from pathlib import Path

import numpy as np
import pytest

REAL_FILE = Path(__file__).parents[1] / "data" / "loto_201911.zip"
"""The official file, downloaded by hand from the FDJ site. It is never committed."""


@pytest.fixture(scope="session")
def real_read():
    """Everything the Loto reads in the official file."""
    from dontstop.catalog.game import HistoryFile
    from dontstop.games.loto import Loto

    if not REAL_FILE.exists():
        pytest.skip(f"the official file is not in {REAL_FILE}")
    return Loto().read_history(HistoryFile(REAL_FILE.name, REAL_FILE.read_bytes()))


@pytest.fixture(scope="session")
def real_history(real_read):
    """The real draws from 6 November 2019 to 28 December 2026, the period of the specs."""
    last = np.datetime64(date(2026, 12, 28))
    return real_read.draws.take(real_read.draws.days <= last)
