"""The command that starts the app."""

import argparse
import hashlib
import logging
import os
import signal
import sys
import threading
import time
import webbrowser
from collections.abc import Sequence

from dontstop.catalog.discovery import app_folders, read_source
from dontstop.jobs.process import app_fingerprint
from dontstop.storage.folder import VARIABLE, DataFolder
from dontstop.storage.lock import AppLock
from dontstop.ui.app import create_app, serve
from dontstop.ui.session import Session

DEFAULT_PORT = 7777
"""Always the same, so that the address can be kept or forwarded."""


def default_cores() -> int:
    """Every core but one, so that the computer stays pleasant to use."""
    return max(1, (os.cpu_count() or 1) - 1)


def parse(arguments: Sequence[str]) -> argparse.Namespace:
    most = os.cpu_count() or 1

    def number(lowest: int, highest: int):
        def read(text: str) -> int:
            if not text.isdecimal() or not lowest <= int(text) <= highest:
                raise argparse.ArgumentTypeError(f"un nombre de {lowest} à {highest} est attendu")
            return int(text)

        return read

    parser = argparse.ArgumentParser(
        prog="dontstop",
        description="Compare les réglages d'un jeu de hasard sur ses vrais tirages.",
    )
    parser.add_argument(
        "--cores",
        type=number(1, most),
        default=None,
        metavar="N",
        help=f"nombre de cœurs pour les calculs, de 1 à {most} (par défaut : {default_cores()})",
    )
    parser.add_argument(
        "--port",
        type=number(0, 65_535),
        default=DEFAULT_PORT,
        metavar="N",
        help=f"port local (par défaut : {DEFAULT_PORT} ; 0 : un port libre)",
    )
    parser.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    return parser.parse_args(arguments)


def files_fingerprint() -> str:
    """Fingerprint of every file of the app, models included."""
    found = hashlib.sha256(app_fingerprint().encode())
    for folder in app_folders():
        for file in sorted(folder.path.glob("*.py")):
            found.update(file.name.encode() + read_source(file).encode())
    return found.hexdigest()


def main(arguments: Sequence[str] | None = None) -> int:
    """Start the app, or open the one that is already running."""
    options = parse(sys.argv[1:] if arguments is None else arguments)
    try:
        folder = DataFolder.default()
        lock = AppLock(folder)
        alone = lock.take()
    except OSError as error:
        print(f"Le dossier de données ne peut pas être utilisé : {error.filename}")
        print(f"Vérifiez vos droits sur ce dossier, ou choisissez-en un autre avec {VARIABLE}.")
        return 1
    if not alone:
        return _open_the_other(lock, options)
    try:
        return _run(folder, lock, options)
    finally:
        lock.release()


def _open_the_other(lock: AppLock, options: argparse.Namespace) -> int:
    """A single app computes at a time: show the interface of the first one."""
    other = lock.running()
    if other is None:
        print("L'appli est déjà lancée, mais elle ne répond pas encore. Réessayez.")
        return 1
    print(f"L'appli est déjà lancée : {other['url']}")
    other_cores = options.cores is not None and options.cores != other["cores"]
    if other_cores or other["files"] != files_fingerprint():
        what = "prendre en compte les fichiers modifiés"
        if other_cores:
            what = "changer le nombre de cœurs"
        print(f"Pour {what}, quittez-la d'abord, puis relancez cette commande.")
    if not options.no_browser:
        webbrowser.open(other["url"])
    return 0


def _run(folder: DataFolder, lock: AppLock, options: argparse.Namespace) -> int:
    logging.basicConfig(
        filename=folder.log,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cores = options.cores or default_cores()
    session = Session(folder, cores=cores, fingerprint=app_fingerprint())
    # Ctrl+C, or a request of the system to stop, pauses the current test as « Quitter » does.
    for asked in (signal.SIGINT, signal.SIGTERM):
        signal.signal(asked, lambda *_: session.quit_requested.set())
    app, port = create_app(session), options.port
    try:
        server = serve(app, port)
    except OSError:
        print(f"Le port {port} n'est pas disponible : un autre programme l'utilise sans doute.")
        print("Fermez ce programme, ou choisissez un autre port avec --port.")
        return 1
    url = f"http://127.0.0.1:{server.port}"
    threading.Thread(target=server.serve_forever, daemon=True, name="web server").start()
    session.open_in_background()
    lock.publish(url=url, cores=cores, files=files_fingerprint())
    print(f"L'appli est ouverte : {url}", flush=True)
    print("Fermez-la avec le bouton « Quitter », ou ici avec Ctrl+C.", flush=True)
    if not options.no_browser:
        webbrowser.open(url)
    try:
        # Not a single long wait, which Ctrl+C could not interrupt on Windows.
        while not session.quit_requested.wait(0.5):
            pass
        print("Fermeture : le calcul en cours est mis en pause.", flush=True)
        # Leave the browser the time to receive the last page.
        time.sleep(0.5)
    finally:
        session.close()
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
