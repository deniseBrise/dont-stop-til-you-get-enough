"""Only one app at a time works on a data folder."""

import subprocess
import sys

from dontstop.storage.folder import DataFolder
from dontstop.storage.lock import AppLock


def test_a_second_app_finds_the_address_of_the_first(tmp_path):
    folder = DataFolder(tmp_path)
    first, second = AppLock(folder), AppLock(folder)

    assert first.take()
    assert not second.take()
    first.publish(url="http://127.0.0.1:1234", cores=2)

    assert second.running(delay=1) == {"url": "http://127.0.0.1:1234", "cores": 2}
    first.release()
    assert second.take()
    second.release()


def test_the_address_of_a_previous_session_is_never_used(tmp_path):
    folder = DataFolder(tmp_path)
    old = AppLock(folder)
    old.take()
    old.publish(url="http://127.0.0.1:1", cores=1)
    old.release()

    new, other = AppLock(folder), AppLock(folder)
    assert new.take()

    # The new app is still starting: there is no address to give yet.
    assert other.running(delay=0.2) is None
    new.release()


def test_a_crash_frees_the_lock(tmp_path):
    code = f"""
import os
from dontstop.storage.folder import DataFolder
from dontstop.storage.lock import AppLock
lock = AppLock(DataFolder({str(tmp_path)!r}))
assert lock.take()
os._exit(9)
"""
    subprocess.run([sys.executable, "-c", code], check=False)

    lock = AppLock(DataFolder(tmp_path))
    assert lock.take()
    lock.release()
