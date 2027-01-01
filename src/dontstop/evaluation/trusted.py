"""Versions of the models that come with the app, which its own tests check."""

TRUSTED = {
    "random": "4134544bac74e703426cebcf1c171082ef8b365055e7c5eafa56f2ffc8a7c814",
    "fixed": "923e116e0790297eb130417ab03bdd98508a09519cca8f86904f19fca5efdd16",
}
"""Fingerprint of the file of each model. Only these versions skip the check of a model
before its first test. After a change, run the tests of the check, then note the new one."""


def is_trusted(key: str, fingerprint: str) -> bool:
    return TRUSTED.get(key) == fingerprint
