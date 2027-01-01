"""A lock on the data folder, so that two apps never work on it at the same time."""

import contextlib
import json
import os
import time
from typing import IO

from dontstop.storage.folder import DataFolder


class AppLock:
    """The system frees the lock if the app crashes.

    The address is in a second file, as Windows forbids reading one that is locked.
    """

    def __init__(self, folder: DataFolder):
        self.lock_path = folder.path / "dontstop.lock"
        self.address_path = folder.path / "address.json"
        self._file: IO | None = None

    def take(self) -> bool:
        """Lock the folder, or return False if another app already did."""
        file = open(self.lock_path, "a+")  # noqa: SIM115 - kept open as long as the lock
        try:
            _lock(file)
        except OSError:
            file.close()
            return False
        self._file = file
        # The address of the last session means nothing any more.
        self.address_path.write_text("", encoding="utf-8")
        return True

    def publish(self, **about) -> None:
        """Tell the other commands where the app is, once it answers."""
        temporary = self.address_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(about), encoding="utf-8")
        os.replace(temporary, self.address_path)

    def running(self, delay: float = 20.0) -> dict | None:
        """Wait for the address of the app that holds the lock."""
        end = time.monotonic() + delay
        while True:
            with contextlib.suppress(OSError, ValueError):
                return json.loads(self.address_path.read_text(encoding="utf-8"))
            if time.monotonic() > end:
                return None
            time.sleep(0.05)

    def release(self) -> None:
        if self._file is not None:
            with contextlib.suppress(OSError):
                self.address_path.write_text("", encoding="utf-8")
            self._file.close()
            self._file = None


def _lock(file: IO) -> None:
    """Lock a file without waiting, or raise an `OSError`."""
    if os.name == "nt":
        import msvcrt

        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
