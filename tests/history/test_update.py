"""Merging files into the history, and its versions, on fictional files."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from dontstop.games.loto import Loto
from dontstop.history.reading import HistoryError
from dontstop.history.store import Histories
from dontstop.history.update import Updater
from dontstop.storage.database import Database
from dontstop.storage.folder import DataFolder
from tests.history.files import csv_bytes, fake_file, fake_row, fake_rows, zip_bytes

PARIS = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 12, 31, 12, tzinfo=PARIS)
loto = Loto()


class FileClient:
    """Stands for a download: gives the fictional files to the game."""


class Downloaded(Loto):
    """A Loto whose download gives the files set by the test."""

    files = ()
    logo = None

    def fetch_history(self, client):
        return list(self.files)


@pytest.fixture
def updater(tmp_path):
    folder = DataFolder(tmp_path)
    database = Database(folder.database)
    yield Updater(database, folder)
    database.close()


def download(updater, *rows, now=NOW):
    game = Downloaded()
    game.files = [fake_file(each) for each in rows]
    return updater.download(game, FileClient(), now)


def load(updater, rows, now=NOW):
    return updater.import_file(loto, fake_file(rows), now)


def current(updater):
    return Histories(updater.database).current("loto")


def numbers(updater, day):
    version = current(updater)
    days = [version.draws.day(n) for n in range(len(version.draws))]
    return version.draws["numbers"][days.index(day)].tolist() if day in days else None


def changed(rows, index, shift=30):
    """Return the lines with other numbers for one draw."""
    day = datetime.strptime(rows[index]["date_de_tirage"], "%d/%m/%Y").date()
    return [*rows[:index], fake_row(day, shift), *rows[index + 1 :]], day


ROWS = fake_rows(count=12)  # from 2 to 28 December 2026
LAST = date(2026, 12, 28)


def test_the_first_import_reports_what_it_found(updater):
    report = load(updater, ROWS)

    assert (report.added, report.version.count) == (12, 12)
    assert (report.version.first_day, report.version.last_day) == (date(2026, 12, 2), LAST)


def test_the_same_file_zipped_or_not_downloaded_or_not_gives_the_same_version(updater):
    first = download(updater, ROWS).version
    again = load(updater, ROWS)
    zipped = updater.import_file(loto, fake_file(ROWS)._replace(content=_zip(ROWS)), NOW)

    assert first.id == again.version.id == zipped.version.id
    assert (again.added, zipped.added) == (0, 0)


def _zip(rows):
    return zip_bytes(csv_bytes(rows))


def test_a_refused_file_keeps_the_previous_history(updater):
    before = load(updater, ROWS).version
    wrong = [*ROWS, fake_row(date(2026, 12, 30), boule_1="50")]

    with pytest.raises(HistoryError):
        load(updater, wrong)

    assert current(updater).id == before.id


def test_a_date_that_appears_twice_is_refused(updater):
    with pytest.raises(HistoryError, match="28 décembre 2026"):
        load(updater, [*ROWS, ROWS[-1]])


def test_a_draw_in_the_future_is_refused(updater):
    with pytest.raises(HistoryError, match="2 janvier 2027"):
        load(updater, [*ROWS, fake_row(date(2027, 1, 2))])


def test_new_draws_are_added(updater):
    load(updater, ROWS[:10])

    report = load(updater, ROWS)

    assert (report.added, report.version.number, report.version.count) == (2, 2, 12)


# The table « Tirage connu qui diffère »


def test_a_later_file_corrects_a_known_draw(updater):
    load(updater, ROWS[:10])
    rows, day = changed(ROWS, 3)

    report = load(updater, rows)

    assert report.corrected == [day]
    assert numbers(updater, day) == [31, 38, 45, 3, 10]
    assert report.questions == []


def test_a_download_that_stops_at_the_last_known_draw_corrects_it_too(updater):
    load(updater, ROWS)
    rows, day = changed(ROWS, 3)

    assert download(updater, rows).corrected == [day]


def test_an_import_that_stops_at_the_last_known_draw_asks(updater):
    load(updater, ROWS)
    rows, day = changed(ROWS, 3)
    before = numbers(updater, day)

    report = load(updater, rows)

    assert [question.day for question in report.questions] == [day]
    assert report.corrected == []
    assert numbers(updater, day) == before


def test_an_older_file_changes_nothing_known(updater):
    load(updater, ROWS)
    rows, day = changed(ROWS[:8], 3)
    before = numbers(updater, day)

    for report in (load(updater, rows), download(updater, rows)):
        assert (report.questions, report.corrected) == ([], [])
    assert numbers(updater, day) == before


def test_an_older_file_still_adds_the_draws_that_were_unknown(updater):
    load(updater, ROWS[4:])

    assert load(updater, ROWS[:8]).added == 4


@pytest.mark.parametrize("way", [load, download])
def test_a_draw_that_disappears_is_kept_until_the_user_decides(updater, way):
    load(updater, ROWS)
    day = date(2026, 12, 9)
    rows = [row for row in ROWS if row["date_de_tirage"] != "09/12/2026"]

    report = way(updater, rows)

    assert [(question.day, question.offered) for question in report.questions] == [(day, None)]
    assert numbers(updater, day) is not None

    updater.answer(report.questions[0].id, follow=True, now=NOW)
    assert numbers(updater, day) is None
    assert current(updater).number == 2


def test_a_draw_outside_the_file_has_not_disappeared(updater):
    load(updater, ROWS)

    assert load(updater, ROWS[4:]).questions == []


# Questions


def test_an_unanswered_question_comes_back_with_the_next_file(updater):
    load(updater, ROWS)
    rows, _day = changed(ROWS, 3)

    assert len(load(updater, rows).questions) == 1
    assert len(load(updater, rows).questions) == 1
    assert len(updater.questions("loto")) == 1
    assert load(updater, ROWS).questions == []
    assert updater.questions("loto") == []


def test_new_draws_are_saved_even_without_an_answer(updater):
    load(updater, [*ROWS[:4], *ROWS[5:]])
    day = date(2026, 12, 9)

    report = load(updater, [row for row in ROWS if row["date_de_tirage"] != "09/12/2026"])

    assert report.added == 1
    assert [question.day for question in report.questions] == [day]


def test_an_answer_is_not_asked_again_for_the_same_difference(updater):
    load(updater, ROWS)
    rows, day = changed(ROWS, 3)
    question = load(updater, rows).questions[0]
    before = numbers(updater, day)

    updater.answer(question.id, follow=False, now=NOW)

    assert numbers(updater, day) == before
    assert load(updater, rows).questions == []
    other, _ = changed(ROWS, 3, shift=40)
    assert len(load(updater, other).questions) == 1


def test_following_the_file_changes_the_draw(updater):
    load(updater, ROWS)
    rows, day = changed(ROWS, 3)
    question = load(updater, rows).questions[0]

    updater.answer(question.id, follow=True, now=NOW)

    assert numbers(updater, day) == [31, 38, 45, 3, 10]
    assert updater.questions("loto") == []


@pytest.mark.parametrize("answered", [True, False])
def test_a_later_file_wins_over_a_value_that_was_kept(updater, answered):
    load(updater, ROWS)
    rows, day = changed(ROWS, 3)
    question = load(updater, rows).questions[0]
    if answered:
        updater.answer(question.id, follow=False, now=NOW)

    report = load(updater, [*rows, fake_row(date(2026, 12, 30), 12)])

    assert report.corrected == [day]
    assert report.overridden == [day]
    assert updater.questions("loto") == []


# Periods


def test_a_file_of_the_next_period_is_added_and_the_gap_is_told(updater):
    load(updater, ROWS[:6])

    report = load(updater, ROWS[8:])

    assert report.version.count == 10
    assert report.gaps == [date(2026, 12, 16), date(2026, 12, 19)]


def test_two_files_of_one_download_are_joined_first(updater):
    load(updater, ROWS)

    report = download(updater, ROWS[:6], ROWS[6:])

    assert report.questions == []
    assert current(updater).number == 1


def test_draws_left_out_are_told(updater):
    early = {"date_de_tirage": "02/11/2019"}

    report = load(updater, [early, *ROWS])

    assert (report.before, report.after, report.added) == (1, 0, 12)


def test_a_file_with_only_old_draws_adds_nothing(updater):
    report = load(updater, [{"date_de_tirage": "02/11/2019"}])

    assert (report.before, report.version) == (1, None)


# Versions


def test_every_version_can_be_read_again(updater):
    first = load(updater, ROWS[:10]).version
    rows, _day = changed(ROWS, 3)
    load(updater, rows)

    old = Histories(updater.database).get(first.id)

    assert (old.count, old.last_day) == (10, date(2026, 12, 23))
    assert old.draws["numbers"][3].tolist() == [4, 11, 18, 25, 32]


def test_a_real_draw_keeps_its_uuid_through_versions(updater):
    first = load(updater, ROWS[:10]).version
    rows, _ = changed(ROWS, 3)
    second = load(updater, rows).version

    assert first.draw_ids == second.draw_ids[:10]
    assert len(set(second.draw_ids)) == 12


# Proposal of an update


def at(day, hour=12):
    return datetime(2026, 12, day, hour, tzinfo=PARIS)


def test_an_update_is_proposed_from_the_day_after_a_draw(updater):
    download(updater, ROWS, now=at(29))

    assert updater.proposal(loto, at(30, 23)) is None
    assert updater.proposal(loto, at(31, 8)).draw == date(2026, 12, 30)


def test_an_update_made_before_the_draw_was_published_is_proposed_again(updater):
    download(updater, ROWS, now=at(30, 21))

    assert updater.proposal(loto, at(31)) is not None


def test_an_import_does_not_replace_a_download(updater):
    load(updater, ROWS, now=at(31))

    assert updater.proposal(loto, at(31)) is not None


def test_a_cancelled_draw_is_not_proposed_for_ever(updater):
    download(updater, ROWS, now=at(31))

    assert updater.proposal(loto, at(31, 20)) is None
    assert updater.proposal(loto, datetime(2027, 1, 3, 9, tzinfo=PARIS)).draw == date(2027, 1, 2)


def test_nothing_is_proposed_after_the_known_rules(updater):
    download(updater, ROWS, now=datetime(2027, 10, 5, tzinfo=PARIS))

    assert updater.proposal(loto, datetime(2027, 12, 1, tzinfo=PARIS)) is None


def test_nothing_is_claimed_for_an_irregular_calendar(updater):
    class Irregular(Loto):
        regular_calendar = False

    load(updater, ROWS, now=at(29))

    assert updater.proposal(Irregular(), at(31)) is None
    assert updater.last_update("loto") == at(29)


def test_a_game_without_history_has_no_update_to_propose(updater):
    assert updater.proposal(loto, NOW) is None


def test_the_data_of_a_file_are_kept_under_their_fingerprint(updater):
    load(updater, ROWS)

    (kept,) = updater.folder.files.iterdir()
    assert kept.read_bytes() == fake_file(ROWS).content
    assert len(kept.stem) == 64
