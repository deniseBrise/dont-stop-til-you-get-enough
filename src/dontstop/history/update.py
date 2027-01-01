"""Update the history of one game, always at the request of the user."""

import contextlib
import hashlib
import itertools
import re
import secrets
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import UUID

import numpy as np

from dontstop import french
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game, HistoryFile
from dontstop.history.calendar import draw_days, today
from dontstop.history.client import Client, DownloadError
from dontstop.history.merge import Difference, merge
from dontstop.history.reading import HistoryError, ReadHistory
from dontstop.history.store import (
    Histories,
    HistoryVersion,
    from_contents,
    layout_of,
    to_contents,
)
from dontstop.storage import ids
from dontstop.storage.database import Database
from dontstop.storage.folder import DataFolder

LOGO_KINDS = ((b"\x89PNG\r\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"RIFF", "webp"))


@dataclass(frozen=True)
class Refused:
    """One of the files of a download that could not be used."""

    file: str
    reason: str


@dataclass(frozen=True)
class Question:
    """A known draw that an imported file changes, or leaves out."""

    id: UUID
    day: date
    known: str
    offered: str | None
    """What the file says, or None when the draw is not in it any more."""


@dataclass(frozen=True)
class MissingPeriod:
    file: str
    first: date
    last: date


@dataclass(frozen=True)
class Proposal:
    draw: date | None
    """Latest draw that took place since the last update, if there is one."""
    missing: list[MissingPeriod]


@dataclass
class Report:
    """What an update did."""

    version: HistoryVersion | None = None
    added: int = 0
    corrected: list[date] = field(default_factory=list)
    overridden: list[date] = field(default_factory=list)
    """Corrected draws whose value had been kept before, answered or not."""
    questions: list[Question] = field(default_factory=list)
    gaps: list[date] = field(default_factory=list)
    """Draws that are missing between the known history and the new file."""
    before: int = 0
    after: int = 0
    refused: list[Refused] = field(default_factory=list)


class Updater:
    def __init__(self, database: Database, folder: DataFolder):
        self.database = database
        self.folder = folder
        self.histories = Histories(database)

    # Actions of the user

    def download(self, game: Game, client: Client, now: datetime) -> Report:
        """Download the official files, then the logo if it is missing."""
        try:
            files = game.fetch_history(client)
        except DownloadError as error:
            raise type(error)(self._by_hand(game, error)) from error
        read, refused, errors = [], [], []
        for file in files:
            try:
                if file.error is not None:
                    raise file.error
                read.append(self._read(game, file, now))
            except (DownloadError, HistoryError) as error:
                refused.append(Refused(file.name, str(error)))
                errors.append((file, error))
        if not read:
            _, error = errors[0]
            raise type(error)(self._by_hand(game, error)) from error
        report = self._save(game, read, downloaded=True)
        report.refused = refused
        state = self._state(game.key)
        state["updated"] = now.isoformat()
        if not errors:
            state["downloaded"] = now.isoformat()
        state["refused"] = [
            [file.name, *(day.isoformat() if day else None for day in (file.first, file.last))]
            for file, _ in errors
        ]
        self.database.set_preference(f"update:{game.key}", state)
        self._fetch_logo(game, client)
        return report

    def import_file(self, game: Game, file: HistoryFile, now: datetime) -> Report:
        """Use an official file chosen by the user."""
        report = self._save(game, [self._read(game, file, now)], downloaded=False)
        state = self._state(game.key) | {"updated": now.isoformat()}
        self.database.set_preference(f"update:{game.key}", state)
        return report

    def generate(self, game: Game, now: datetime, seed: int | None = None) -> Report:
        """Create the draws of a game with generated data, from a seed kept with them."""
        seed = secrets.randbits(128) if seed is None else seed
        version = self.histories.save(game.key, self.draws_from_seed(game, seed), seed)
        self.database.set_preference(f"update:{game.key}", {"updated": now.isoformat()})
        return Report(version=version, added=version.count)

    @staticmethod
    def draws_from_seed(game: Game, seed: int) -> Draws:
        return game.generate(np.random.default_rng(np.random.SeedSequence(seed)))

    def answer(self, question: UUID, follow: bool, now: datetime) -> HistoryVersion | None:
        """Keep the known draw, or follow the file, as the user decides."""
        row = self.database.one("SELECT * FROM draw_answers WHERE id = ?", (question.bytes,))
        if row is None or row["follow"] is not None:
            return None
        current = self.histories.current(row["game"])
        contents = dict(current.contents)
        day = next(
            day
            for day, draw in zip(contents, current.draw_ids, strict=True)
            if draw.bytes == row["draw"]
        )
        if follow:
            if row["content"] is None:
                del contents[day]
            else:
                contents[day] = row["content"]
            current = self.histories.save(
                row["game"], from_contents(contents, layout_of(current.draws))
            )
        with self.database.write() as connection:
            connection.execute(
                "UPDATE draw_answers SET follow = ?, asked = ? WHERE id = ?",
                (int(follow), now.isoformat(), row["id"]),
            )
        return current

    # What the screens show, without any request

    def questions(self, game: str) -> list[Question]:
        """Questions of the last file that the user has not answered."""
        current = self.histories.current(game)
        if current is None:
            return []
        days = dict(zip((draw.bytes for draw in current.draw_ids), current.contents, strict=True))
        rows = self.database.read(
            "SELECT * FROM draw_answers WHERE game = ? AND follow IS NULL", (game,)
        )
        found = [
            Question(
                UUID(bytes=row["id"]),
                days[row["draw"]],
                current.contents[days[row["draw"]]],
                row["content"],
            )
            for row in rows
            if row["draw"] in days
        ]
        return sorted(found, key=lambda question: question.day)

    def last_update(self, game: str) -> datetime | None:
        text = self._state(game).get("updated")
        return None if text is None else datetime.fromisoformat(text)

    def proposal(self, game: Game, now: datetime) -> Proposal | None:
        """Tell if an update is worth proposing, from the calendar of the game alone."""
        current = self.histories.current(game.key) if game.data_source == "real" else None
        if current is None:
            return None
        yesterday = today(now) - timedelta(days=1)
        draws = draw_days(game, current.last_day + timedelta(days=1), yesterday)
        last = draws[-1] if draws else None
        downloaded = self._state(game.key).get("downloaded")
        if last and downloaded and today(datetime.fromisoformat(downloaded)) > last:
            last = None
        missing = self.missing_periods(game, now)
        return Proposal(last, missing) if last or missing else None

    def missing_periods(self, game: Game, now: datetime) -> list[MissingPeriod]:
        """Periods of the files refused by the last download that are still missing."""
        current = self.histories.current(game.key)
        found = []
        for name, start, end in self._state(game.key).get("refused", []):
            first = max(date.fromisoformat(start) if start else date.min, game.first_date)
            last = today(now) - timedelta(days=1)
            last = min(date.fromisoformat(end), last) if end else last
            known = set(current.contents) if current else set()
            if game.regular_calendar:
                days = [day for day in draw_days(game, first, last) if day not in known]
            else:
                days = [] if any(first <= day <= last for day in known) else [first, last]
            if days:
                found.append(MissingPeriod(name, days[0], days[-1]))
        return found

    def logo(self, game: Game) -> Path | None:
        name = re.sub(r"[^\w-]", "_", game.key)
        return next(iter(sorted(self.folder.logos.glob(f"{name}.*"))), None)

    # Steps

    def _state(self, game: str) -> dict:
        return self.database.preference(f"update:{game}", {})

    @staticmethod
    def _by_hand(game: Game, error: Exception) -> str:
        return (
            f"{error} Vous pouvez télécharger le fichier vous-même sur {game.source_page}, puis "
            "l'importer ici. L'historique déjà présent n'a pas changé."
        )

    def _read(self, game: Game, file: HistoryFile, now: datetime) -> ReadHistory:
        """Read a file, and check what holds for every game."""
        found = game.read_history(file)
        days = [found.draws.day(index) for index in range(len(found.draws))]
        for day, next_day in itertools.pairwise(days):
            if day == next_day:
                raise HistoryError(f"Le tirage du {french.long_date(day)} figure deux fois.")
        if days and days[-1] > today(now):
            raise HistoryError(f"Le tirage du {french.long_date(days[-1])} est dans le futur.")
        kept = self.folder.files / f"{hashlib.sha256(file.content).hexdigest()}.bin"
        if not kept.exists():
            kept.write_bytes(file.content)
        return found

    def _save(self, game: Game, files: list[ReadHistory], downloaded: bool) -> Report:
        current = self.histories.current(game.key)
        report = Report(
            version=current,
            before=sum(file.before for file in files),
            after=sum(file.after for file in files),
        )
        filled = [file.draws for file in files if len(file.draws)]
        if not filled:
            return report
        known = dict(current.contents) if current else {}
        merged = merge(known, [to_contents(draws) for draws in filled], downloaded)
        report.added = len(merged.added)
        report.corrected = [difference.day for difference in merged.corrected]
        report.overridden = [
            difference.day
            for difference in merged.corrected
            if self._was_kept(game.key, difference)
        ]
        if known and merged.added and min(merged.added) > max(known):
            days = draw_days(game, max(known), min(merged.added))
            report.gaps = [day for day in days if day not in merged.contents]
        report.version = self.histories.save(
            game.key, from_contents(merged.contents, layout_of(filled[0]))
        )
        self._ask(game.key, merged.doubts)
        report.questions = self.questions(game.key)
        return report

    def _was_kept(self, game: str, difference: Difference) -> bool:
        row = self.database.one(
            "SELECT 1 FROM draw_answers WHERE draw = ? AND known = ?",
            (ids.real_draw(game, difference.day).bytes, _digest(difference.known)),
        )
        return row is not None

    def _ask(self, game: str, doubts: list[Difference]) -> None:
        """Replace the questions left without an answer, except those already settled."""
        with self.database.write() as connection:
            connection.execute(
                "DELETE FROM draw_answers WHERE game = ? AND follow IS NULL", (game,)
            )
            for doubt in doubts:
                connection.execute(
                    "INSERT OR IGNORE INTO draw_answers VALUES (?, ?, ?, ?, ?, ?, NULL, ?)",
                    (
                        ids.new().bytes,
                        game,
                        ids.real_draw(game, doubt.day).bytes,
                        _digest(doubt.known),
                        _digest(doubt.offered),
                        doubt.offered,
                        datetime.now().isoformat(),
                    ),
                )

    def _fetch_logo(self, game: Game, client: Client) -> None:
        if game.logo is None or self.logo(game) is not None:
            return
        with contextlib.suppress(DownloadError, OSError):
            content = client.get(game.logo)
            kinds = [name for start, name in LOGO_KINDS if content.startswith(start)]
            kind = "svg" if b"<svg" in content[:1000] else next(iter(kinds), None)
            if kind:
                name = re.sub(r"[^\w-]", "_", game.key)
                (self.folder.logos / f"{name}.{kind}").write_bytes(content)


def _digest(content: str | None) -> str:
    """Name one state of a draw. An empty text stands for a draw that is gone."""
    return "" if content is None else hashlib.sha256(content.encode()).hexdigest()
