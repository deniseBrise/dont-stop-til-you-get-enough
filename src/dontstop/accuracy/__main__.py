"""Run the accuracy check on the history of the app: `python -m dontstop.accuracy`."""

import sys

from dontstop.accuracy.check import check_accuracy
from dontstop.games.loto import Loto
from dontstop.history.store import Histories
from dontstop.storage.database import Database
from dontstop.storage.folder import DataFolder


def main() -> int:
    """Print both results of each option. The exit code is 1 if one of them differs."""
    game = Loto()
    version = Histories(Database(DataFolder.default().database)).current(game.key)
    if version is None:
        print(f"Téléchargez d'abord l'historique du jeu {game.name} dans l'appli.")
        return 2
    lines = check_accuracy(game, version.draws)
    for line in lines:
        print(
            f"{'  ' if line.ok else '✗ '}{line.setting:55} {line.indicator:8}"
            f" {line.found:.8f}  attendu {line.expected.value:.8f}"
        )
    wrong = sum(not line.ok for line in lines)
    print(f"{len(lines)} contrôles, {wrong} écart(s).")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
