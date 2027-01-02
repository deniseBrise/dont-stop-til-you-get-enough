"""Pieces that several screens use."""

import json
from collections.abc import Iterable, Mapping

from dash import dcc, html

from dontstop import french
from dontstop.catalog.choices import Choice
from dontstop.catalog.game import Game, Note
from dontstop.ui.glossary import find

INDICATORS = {
    "return": "Retour par euro joué",
    "median": "Part récupérée (médiane)",
    "win": "Finir gagnant",
    "big_win": "Gros gain",
    "jackpot": "Gros lot",
}

JOBS_LIST = "jobs-list"
"""Place of the list of tests in the Tester screen, for the links that lead to it."""


TABLE_THEME = (
    "themeQuartz.withParams({fontFamily: 'Schibsted Grotesk, Arial, sans-serif', fontSize: 15,"
    " foregroundColor: '#1d1a22', headerBackgroundColor: '#ffffff', borderColor: '#e3dfe6',"
    " rowHoverColor: '#f4f2f6', selectedRowBackgroundColor: '#e9edfb', accentColor: '#2547c9',"
    " wrapperBorderRadius: 0, cellHorizontalPadding: 12})"
)
"""Look of the large tables, the same as in the style sheet."""


def term(word: str, shown: str | None = None) -> html.Details:
    """Show a word of the help with its definition, without leaving the screen."""
    entry = find(word)
    return html.Details(
        [
            html.Summary(shown or word),
            html.Span(
                [
                    html.Span(entry.text),
                    dcc.Link("Toute l'aide", href=f"/aide#{entry.key}", className="more"),
                ],
                className="definition",
            ),
        ],
        className="term",
    )


def pressed(on: bool) -> dict:
    """Attributes of a button that stays down."""
    return {"aria-pressed": "true" if on else "false"}


def empty(title: str, text, *actions) -> html.Section:
    """A screen without data says what to do next."""
    return html.Section(
        [html.H2(title), html.P(text), html.Div(list(actions), className="row")],
        className="panel",
    )


def problem(text: str) -> html.P:
    return html.P(text, className="problem", role="alert")


def ticks(identity: dict, values: Iterable[tuple[Choice, str, str | None]], ticked, model=False):
    """A line of boxes, drawn like those of a slip.

    A value that cannot be evaluated stays visible, with its reason, but cannot be ticked.
    """
    options = []
    for key, label, reason in values:
        text = label
        if reason:
            text = html.Span(
                [label, html.Small(f" non évaluable pour l'instant : {reason}")],
            )
        options.append({"label": text, "value": key, "disabled": bool(reason)})
    return dcc.Checklist(
        id=identity,
        options=options,
        value=list(ticked),
        className="boxes model" if model else "boxes",
    )


def filters(kind: str, options: Iterable[dict], parameters: Iterable[dict]) -> list:
    """Boxes to only show some values, for the options of a game and those of its models."""
    return [
        html.Fieldset(
            [
                html.Legend(html.H4(line["label"])),
                dcc.Checklist(
                    id={"type": kind, "scope": scope, "key": line["key"]},
                    options=[
                        {"label": label, "value": value} for value, label, _ in line["values"]
                    ],
                    value=[],
                    className="boxes model",
                ),
            ],
            className="stack",
        )
        for scope, lines in (("game", options), ("model", parameters))
        for line in lines
    ]


def column(field: str, name: str, **options) -> dict:
    """A column of a large table."""
    return {"field": field, "headerName": name, **options}


def loss(value: float) -> str:
    """Say what a return means: a loss most of the time, and sometimes a gain."""
    if value < 1:
        return f"{french.number(1 - value, 2)} € perdu en moyenne par euro joué"
    return f"{french.number(value - 1, 2)} € gagné en moyenne par euro joué, sur cet historique"


def chance(value: float) -> str:
    """Write a chance of jackpot: it is always worked out, and never measured."""
    if value <= 0:
        return "aucune"
    return f"1 chance sur {french.number(round(1 / value))}"


def slider(control, names: list[str], notches: list[str] | None = None) -> html.Div:
    """Wrap a slider so that a screen reader says what it changes, and amounts, not ranks."""
    data = {"data-notches": json.dumps(notches or []), "data-names": json.dumps(names)}
    return html.Div(control, className="slider", **data)


def setting_name(options: list[dict], setting: Mapping[str, Choice], short: bool = False) -> str:
    """Name a setting from the labels of its options, as they are kept with its test."""
    parts = []
    for line in options:
        if line["key"] in setting:
            value = setting[line["key"]]
            known = {key: (label, name) for key, label, name in line["values"]}
            label, name = known.get(value, (str(value), str(value)))
            parts.append(name if short else f"{line['label']} : {label}")
    return ", ".join(part for part in parts if part)


def notes(game: Game | None, place: str, settings: Iterable[Mapping]) -> list:
    """Mentions that the game declares about these settings."""
    if game is None:
        return []
    settings = list(settings)
    kept: list[Note] = [
        note
        for note in game.notes()
        if note.place == place and (not settings or any(note.concerns(each) for each in settings))
    ]
    return [html.P([html.Strong(f"{note.title}. "), note.text], className="note") for note in kept]


def duration(seconds: float) -> str:
    """Write a duration with the precision it deserves."""
    seconds = max(1, round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{round(seconds / 60)} min"
    if seconds < 48 * 3600:
        hours, minutes = divmod(round(seconds / 60), 60)
        return f"{hours} h {minutes:02d}" if hours < 10 and minutes else f"{hours} h"
    return french.count(round(seconds / 86400), "jour")


def size(octets: float) -> str:
    """Write a size in the units that the French use."""
    for unit, step in (("Go", 10**9), ("Mo", 10**6)):
        if octets >= step or unit == "Mo":
            value = octets / step
            digits = 1 if value < 10 and round(value, 1) % 1 else 0
            return f"{french.number(value, digits)} {unit}"
    raise AssertionError("unreachable")
