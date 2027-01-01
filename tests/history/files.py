"""Fictional files with the columns of the official Loto history."""

import io
import zipfile
from datetime import date, timedelta

from dontstop.catalog.game import HistoryFile

NUMBERS = [f"boule_{n}" for n in range(1, 6)]
SECOND = [f"boule_{n}_second_tirage" for n in range(1, 6)]


def loto_days(first, count):
    """Return the first Mondays, Wednesdays and Saturdays from a date on."""
    days, day = [], first
    while len(days) < count:
        if day.weekday() in (0, 2, 5):
            days.append(day)
        day += timedelta(days=1)
    return days


def fake_row(day, shift=0, **changes):
    """Return one fictional line. `shift` changes the numbers from one draw to the next."""
    numbers = [(shift + 7 * n) % 49 + 1 for n in range(5)]
    row = {
        "annee_numero_de_tirage": "99999",
        "date_de_tirage": day.strftime("%d/%m/%Y"),
        **{name: str(number) for name, number in zip(NUMBERS, numbers, strict=True)},
        "numero_chance": str(shift % 10 + 1),
    }
    payouts = ["3000000,00", "100000", "1000,50", "500,1", "50", "20", "10,00", "5", "2,20"]
    winners = [0, 1, 30, 300, 1900, 12000, 30000, 190000, 400000]
    for rank, (paid, count) in enumerate(zip(payouts, winners, strict=True), start=1):
        row[f"nombre_de_gagnant_au_rang{rank}"] = str(count)
        row[f"rapport_du_rang{rank}"] = paid
    row |= {"nombre_de_codes_gagnants": "10", "rapport_codes_gagnants": "20000,00"}
    row |= {name: str(number % 49 + 1) for name, number in zip(SECOND, numbers, strict=True)}
    for rank, paid in enumerate(["50000", "400", "20", "3,00"], start=1):
        row[f"rapport_du_rang{rank}_second_tirage"] = paid
    return row | changes


def fake_rows(first=date(2026, 12, 2), count=12):
    return [fake_row(day, shift) for shift, day in enumerate(loto_days(first, count))]


def csv_bytes(rows, without=()):
    """Write the lines like the FDJ: latest first, with an empty last column."""
    names = [name for name in dict.fromkeys(name for row in rows for name in row)]
    names = [name for name in names if name not in without]
    lines = [";".join([*names, ""])]
    lines += [";".join([*(row.get(name, "") for name in names), ""]) for row in reversed(rows)]
    return ("\n".join(lines) + "\n").encode("latin-1")


def zip_bytes(content, name="fake_loto.csv"):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, content)
    return buffer.getvalue()


def fake_file(rows, name="fake_loto.csv"):
    return HistoryFile(name, csv_bytes(rows))


def loto_rows(count):
    """Return fictional lines up to 28 December 2026."""
    last = date(2026, 12, 28)
    days = loto_days(last - timedelta(days=(count // 3 + 2) * 7), count + 9)
    days = [day for day in days if day <= last][-count:]
    return [fake_row(day, shift) for shift, day in enumerate(days)]
