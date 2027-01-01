"""The only folder where the app keeps the user's data."""

import os
import shutil
from pathlib import Path

import platformdirs

VARIABLE = "DONTSTOP_DATA_DIR"


class DataFolder:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.files.mkdir(parents=True, exist_ok=True)
        self.logos.mkdir(exist_ok=True)

    @classmethod
    def default(cls) -> "DataFolder":
        """Use the folder chosen with the environment variable, or the usual one."""
        chosen = os.environ.get(VARIABLE)
        return cls(Path(chosen) if chosen else platformdirs.user_data_path("dontstop", False))

    @property
    def database(self) -> Path:
        return self.path / "dontstop.sqlite3"

    @property
    def files(self) -> Path:
        """Official files, named after their SHA-256 fingerprint."""
        return self.path / "files"

    @property
    def logos(self) -> Path:
        return self.path / "logos"

    @property
    def log(self) -> Path:
        return self.path / "dontstop.log"

    def size(self) -> int:
        """Bytes used by the data."""
        total = 0
        for root, _, names in os.walk(self.path):
            for name in names:
                try:
                    total += os.lstat(os.path.join(root, name)).st_size
                except OSError:  # deleted in the meantime
                    continue
        return total

    def free(self) -> int:
        """Bytes left on the disk."""
        return shutil.disk_usage(self.path).free
