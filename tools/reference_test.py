"""Time the reference test of the specs, and measure what the ranking relies on.

The test runs as in the app, with its queue, its processes and its database, in a folder
that is deleted afterwards. The specs ask for 60 seconds at most on a computer with 2
cores, with the default number of cores, margins included.

usage: python tools/reference_test.py [cores]
"""

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from dontstop.catalog.catalog import Catalog
from dontstop.catalog.game import HistoryFile
from dontstop.catalog.laws import TicketLaw
from dontstop.evaluation.passes import derived_rng
from dontstop.games.loto import Loto
from dontstop.history.store import Histories
from dontstop.jobs.definition import Definition
from dontstop.jobs.supervisor import Supervisor
from dontstop.ranking.ranks import beaten
from dontstop.storage.database import Database

FILE = Path(__file__).parents[1] / "data" / "loto_201911.zip"
SIMPLE = {"second_draw": "no", "numero7": "none", "multiple": "no", "tickets": 1}
ALL, LOW, HIGH = ({"numbers": numbers} for numbers in ("all", "low", "high"))
SETTINGS = [
    ("1 grille simple", {}, ALL),
    ("10 grilles simples", {"tickets": 10}, ALL),
    ("6 numéros", {"multiple": "yes", "numbers": 6, "chances": 1}, ALL),
    ("7 numéros", {"multiple": "yes", "numbers": 7, "chances": 1}, ALL),
    ("numéros 1 à 31", {}, LOW),
    ("numéros 32 à 49", {}, HIGH),
    ("2nd tirage", {"second_draw": "yes"}, ALL),
    ("2nd tirage, 10 grilles", {"second_draw": "yes", "tickets": 10}, ALL),
    ("Numéro7", {"numero7": "1"}, ALL),
    ("Numéro7 +ou–1", {"numero7": "1+"}, ALL),
    ("Numéro7 et 2nd tirage", {"numero7": "1", "second_draw": "yes"}, ALL),
    ("Numéro7 +ou–1 et 2nd tirage", {"numero7": "1+", "second_draw": "yes"}, ALL),
    ("deux jeux Numéro7", {"numero7": "1&1"}, ALL),
]


def run(folder, cores):
    """Run the reference test, and return its results."""
    database = Database(Path(folder) / "test.sqlite3")
    catalog = Catalog().load()
    game, model = catalog.game("loto"), catalog.model("random")
    draws = game.read_history(HistoryFile("history", FILE.read_bytes())).draws
    version = Histories(database).save(game.key, draws)
    supervisor = Supervisor(database, catalog, cores)
    supervisor.start()
    pairs = tuple((SIMPLE | changes, parameters) for _, changes, parameters in SETTINGS)
    began = time.monotonic()
    test = supervisor.launch(game, model, Definition((33_000,), pairs=pairs), 100, version)
    first = None
    while (saved := supervisor.store.get(test)).state != "finished":
        if first is None and saved.computed == saved.results:
            first = time.monotonic() - began
        time.sleep(0.05)
    total = time.monotonic() - began
    rows = database.read("SELECT * FROM results WHERE test = ? ORDER BY rowid", (test.bytes,))
    supervisor.quit()
    database.close()
    print(f"{saved.settled} réglages, {cores} cœur(s)")
    print(f"résultats sans marge : {first or total:.1f} s, test complet : {total:.1f} s")
    return rows


def count_beaten(rows):
    """Count the settings beaten by another one, with and without the jackpot."""
    values = np.array([[row[f"v{n}"] for n in range(5)] for row in rows])
    margins = np.array([[row[f"m{n}"] for n in range(5)] for row in rows], dtype=float)
    groups = np.unique([row["variant"] for row in rows], return_inverse=True)[1]
    stakes = np.array([row["highest_stake"] for row in rows])
    without, with_jackpot = beaten(values, margins, groups, stakes, jackpot=4)
    print(f"battus : {without.sum()} sans le gros lot, {with_jackpot.sum()} avec lui")


def correlation(histories=400):
    """Measure how the results of two ranges of numbers move over made-up histories."""
    loto = Loto()
    draws = loto.read_history(HistoryFile("history", FILE.read_bytes())).draws
    chances = tuple(range(1, 11))
    laws = [TicketLaw((tuple(range(*bounds)), chances)) for bounds in ((1, 32), (32, 50))]
    found = []
    for number in range(histories):
        made_up = loto.redraw(draws, len(draws), derived_rng(3, number))
        made_up["ranks"][:, :2] = 0  # without the two ranks with 5 good numbers
        outcomes = [loto.outcome_law(SIMPLE, law, made_up) for law in laws]
        found.append(
            [(each.amounts * each.probabilities).sum() for each in outcomes]
            + [each.probabilities.sum() for each in outcomes]
        )
    table = np.corrcoef(np.array(found).T)
    print(f"corrélation entre 1 à 31 et 32 à 49, sur {histories} historiques refaits :")
    print(f"  retour hors 5 bons numéros {table[0, 1]:.2f}, grilles gagnantes {table[2, 3]:.2f}")


if __name__ == "__main__":
    usual = max(1, (os.cpu_count() or 2) - 1)
    with tempfile.TemporaryDirectory() as folder:
        count_beaten(run(folder, int(sys.argv[1]) if len(sys.argv) > 1 else usual))
    correlation()
