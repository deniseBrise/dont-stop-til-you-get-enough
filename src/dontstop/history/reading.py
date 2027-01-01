"""Open an official file, zipped or not, and read its lines."""

import csv
import io
import zipfile
import zlib
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import numpy as np

from dontstop import french
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import HistoryFile

LARGEST = 20 * 1024 * 1024
"""Most bytes accepted for a file, once unzipped."""


class HistoryError(Exception):
    """A file is refused as a whole. The message names the draw and what is wrong."""


@dataclass(frozen=True)
class ReadHistory:
    draws: Draws
    before: int = 0
    """Draws left out because they come before the first date the game keeps."""
    after: int = 0
    """Draws left out because they come after the last rules the game knows."""


def no_draws() -> Draws:
    return Draws(np.array([], dtype="datetime64[D]"), {})


def official_rows(file: HistoryFile) -> list[dict[str, str]]:
    """Return the lines of a CSV with `;` between its columns, zipped or not."""
    content = file.content
    if content[:2] == b"PK":
        content = _unzip(content)
    if len(content) > LARGEST:
        raise HistoryError("Ce fichier dépasse 20 Mo : ce n'est pas un historique de tirages.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")
    try:
        rows = list(csv.DictReader(io.StringIO(text, newline=""), delimiter=";"))
    except csv.Error as error:
        raise HistoryError("Ce fichier n'est ni un CSV ni un ZIP lisible.") from error
    if not rows:
        raise HistoryError("Ce fichier ne contient aucun tirage.")
    return [{name: value or "" for name, value in row.items() if name} for row in rows]


DAMAGED = (
    zipfile.BadZipFile,
    zlib.error,
    NotImplementedError,
    RuntimeError,
    OSError,
    EOFError,
)
"""Everything that reading a damaged ZIP can raise."""


def _unzip(content: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
            if not names:
                raise HistoryError("Ce fichier ZIP ne contient aucun fichier CSV.")
            with archive.open(names[0]) as member:
                return member.read(LARGEST + 1)
    except DAMAGED as error:
        raise HistoryError("Ce fichier ZIP est abîmé ou illisible.") from error


def need_columns(row: dict[str, str], names: list[str]) -> None:
    """Refuse a file that lacks a column."""
    missing = [name for name in names if name not in row]
    if missing:
        raise HistoryError(f"Il manque la colonne {french.listing(missing)} dans ce fichier.")


def parse_day(text: str) -> date:
    try:
        return datetime.strptime(text.strip(), "%d/%m/%Y").date()
    except ValueError as error:
        raise HistoryError(f"Un tirage a une date invalide : « {text} ».") from error


class RowReader:
    """Reads the cells of one draw, and names its date when a cell is wrong."""

    def __init__(self, day: date, row: dict[str, str]):
        self.day = day
        self.row = row

    def refuse(self, problem: str) -> HistoryError:
        return HistoryError(f"Tirage du {french.long_date(self.day)} : {problem}.")

    def whole(self, name: str) -> int:
        """Read a whole number, never negative."""
        text = self.row[name].strip()
        if not text.isascii() or not text.isdigit():
            raise self.refuse(f"la colonne {name} contient « {text} » au lieu d'un nombre")
        return int(text)

    def cents(self, name: str) -> int:
        """Read an amount in euros with a decimal comma."""
        text = self.row[name].strip().replace(" ", "").replace("\u00a0", "")
        try:
            cents = Decimal(text.replace(",", ".")) * 100
            valid = cents.is_finite() and cents >= 0 and cents == cents.to_integral_value()
        except InvalidOperation:
            valid = False
        if not valid:
            raise self.refuse(f"la colonne {name} contient « {text} » au lieu d'un gain")
        return int(cents)

    def numbers(self, names: list[str], low: int, high: int) -> list[int]:
        """Read different numbers within bounds."""
        numbers = [self.whole(name) for name in names]
        for number in numbers:
            if not low <= number <= high:
                raise self.refuse(f"le numéro {number} n'est pas entre {low} et {high}")
        if len(set(numbers)) != len(numbers):
            raise self.refuse("un numéro figure en double")
        return numbers
