"""Reading and checking the official file of the Loto, on fictional files."""

from datetime import date

import pytest

from dontstop.catalog.game import HistoryFile
from dontstop.games.loto import Loto
from dontstop.history.reading import HistoryError
from tests.history.files import csv_bytes, fake_file, fake_row, fake_rows, zip_bytes

loto = Loto()


def read(rows, **options):
    return loto.read_history(HistoryFile("fake.csv", csv_bytes(rows, **options)))


def test_the_draws_are_read_in_date_order():
    found = read(fake_rows(count=3))

    assert [found.draws.day(n) for n in range(3)] == [
        date(2026, 12, 2),
        date(2026, 12, 5),
        date(2026, 12, 7),
    ]
    assert found.draws["numbers"][1].tolist() == [2, 9, 16, 23, 30]
    assert found.draws["chance"][1].tolist() == [2]
    assert found.draws["second"][1].tolist() == [3, 10, 17, 24, 31]


def test_amounts_are_whole_cents():
    draws = read(fake_rows(count=1)).draws

    assert draws["ranks"][0].tolist() == [
        300_000_000,
        10_000_000,
        100_050,
        50_010,
        5_000,
        2_000,
        1_000,
        500,
        220,
    ]
    assert draws["second_ranks"][0].tolist() == [5_000_000, 40_000, 2_000, 300]
    assert (draws["codes"][0], draws["code_payout"][0]) == (10, 2_000_000)
    assert draws["winners"][0].tolist() == [12_000, 190_000, 400_000]


def test_a_zip_and_a_csv_give_the_same_draws():
    content = csv_bytes(fake_rows(count=5))
    plain = loto.read_history(HistoryFile("fake.csv", content)).draws
    zipped = loto.read_history(HistoryFile("fake.zip", zip_bytes(content))).draws

    assert all((plain[name] == zipped[name]).all() for name in plain.columns)


@pytest.mark.parametrize(
    ("changes", "anomaly"),
    [
        ({"boule_3": "50"}, "50"),
        ({"boule_3": "0"}, "0"),
        ({"boule_3": ""}, "boule_3"),
        ({"boule_1": "9", "boule_2": "9"}, "double"),
        ({"numero_chance": "11"}, "11"),
        ({"boule_5_second_tirage": "77"}, "77"),
        ({"rapport_du_rang4": ""}, "rapport_du_rang4"),
        ({"rapport_du_rang4": "beaucoup"}, "rapport_du_rang4"),
        ({"rapport_du_rang4": "-5"}, "rapport_du_rang4"),
        ({"rapport_du_rang2_second_tirage": ""}, "rapport_du_rang2_second_tirage"),
        ({"nombre_de_codes_gagnants": ""}, "nombre_de_codes_gagnants"),
        ({"nombre_de_gagnant_au_rang8": ""}, "nombre_de_gagnant_au_rang8"),
        ({f"nombre_de_gagnant_au_rang{rank}": "0" for rank in (6, 8, 9)}, "gagnant"),
    ],
)
def test_a_wrong_line_is_refused_with_its_date(changes, anomaly):
    rows = [*fake_rows(count=3), fake_row(date(2026, 12, 9), 4, **changes)]

    with pytest.raises(HistoryError) as error:
        read(rows)

    assert "9 décembre 2026" in str(error.value)
    assert anomaly in str(error.value)


@pytest.mark.parametrize("text", ["31/02/2026", "2026-12-28", ""])
def test_an_invalid_date_is_refused(text):
    with pytest.raises(HistoryError, match="date"):
        read([*fake_rows(count=3), fake_row(date(2026, 12, 9), date_de_tirage=text)])


@pytest.mark.parametrize("column", ["date_de_tirage", "rapport_du_rang7", "boule_2"])
def test_a_missing_column_is_named(column):
    with pytest.raises(HistoryError, match=column):
        read(fake_rows(count=3), without=(column,))


def test_draws_outside_the_known_rules_are_left_out_whatever_their_columns():
    early = {"date_de_tirage": "02/11/2019", "other_columns": "x"}
    late = {"date_de_tirage": "04/10/2027"}

    found = read([early, *fake_rows(count=3), late])

    assert (len(found.draws), found.before, found.after) == (3, 1, 1)


def test_a_file_of_another_period_needs_no_known_column():
    found = loto.read_history(HistoryFile("x.csv", b"date_de_tirage;autre;\n02/01/2018;1;\n"))

    assert (len(found.draws), found.before, found.after) == (0, 1, 0)


@pytest.mark.parametrize(
    "content",
    [b"", b"<html><body>Access denied</body></html>", b"PK\x03\x04 broken", b"date_de_tirage;\n"],
)
def test_something_else_than_a_history_is_refused(content):
    with pytest.raises(HistoryError):
        loto.read_history(HistoryFile("fake", content))


def test_an_archive_that_grows_too_much_is_refused():
    bomb = zip_bytes(b"0" * (21 * 1024 * 1024))

    with pytest.raises(HistoryError, match="20 Mo"):
        loto.read_history(HistoryFile("fake.zip", bomb))


def test_an_archive_without_a_csv_is_refused():
    with pytest.raises(HistoryError, match="CSV"):
        loto.read_history(HistoryFile("fake.zip", zip_bytes(b"x", name="readme.txt")))


def test_a_game_without_a_second_draw_does_not_need_its_columns():
    class Single(Loto):
        HAS_SECOND_DRAW = False

    rows = [
        {name: value for name, value in row.items() if "second" not in name}
        for row in fake_rows(count=3)
    ]

    assert "second" not in Single().read_history(fake_file(rows)).draws.columns


def test_a_damaged_zip_is_said_to_be_damaged_wherever_the_damage_is():
    content = zip_bytes(csv_bytes(fake_rows()))
    for place in range(40, len(content) - 120, 37):
        damaged = bytearray(content)
        damaged[place] ^= 0xFF
        with pytest.raises(HistoryError, match="abîmé ou illisible"):
            Loto().read_history(HistoryFile("fake.zip", bytes(damaged)))
