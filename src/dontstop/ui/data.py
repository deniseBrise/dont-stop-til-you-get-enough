"""The view « Toutes les données »: every saved result of a game, in a single table."""

import json
import threading
from collections import OrderedDict
from math import inf

import dash_ag_grid as dag
import numpy as np
from dash import ALL, ClientsideFunction, Dash, Input, Output, State, dcc, html, no_update

from dontstop import french
from dontstop.evaluation.tally import Tally
from dontstop.ranking.explorer import Explorer, Query, Range
from dontstop.ranking.mentions import mentions
from dontstop.ui import histogram, parts
from dontstop.ui.compare import OBJECTIVE_NAMES, no_results, tabs, with_results
from dontstop.ui.results import (
    WEAKNESSES,
    digits,
    indicator_name,
    jackpot_half,
    known,
)
from dontstop.ui.session import Session

PAGE = 100
ORDERS = 4
"""Orders of the rows that are kept, to scroll without sorting again."""
UNITS = {"win": 100, "big_win": 100, "median": 1 / 100, "stake": 1 / 100, "real_stake": 1 / 100}
"""From what is saved to what is shown: shares in percent, and cents in euros."""
WORDS = {
    "loadingOoo": "Chargement…",
    "noRowsToShow": "Aucun résultat ne remplit toutes ces conditions.",
    "greaterThanOrEqual": "Au moins",
    "lessThanOrEqual": "Au plus",
    "inRange": "Entre",
    "greaterThan": "Après le",
    "lessThan": "Avant le",
    "inRangeStart": "De",
    "inRangeEnd": "À",
    "filterOoo": "Filtrer…",
    "resetFilter": "Effacer",
    "ariaFilterInput": "Filtrer",
    "ariaFilterMenuOpen": "Ouvrir le filtre",
    "ariaFilteringOperator": "Condition",
    "ariaFilterValue": "Valeur",
    "ariaFilterFromValue": "Valeur la plus basse",
    "ariaFilterToValue": "Valeur la plus haute",
}


def explorer_of(session: Session, key: str) -> Explorer | None:
    tests = with_results(session, key)
    return Explorer(session.database, tests) if tests else None


def layout(session: Session, key: str | None, **_) -> list:
    explorer = explorer_of(session, key)
    here = tabs("/comparer/donnees")
    if explorer is None:
        return [here, *no_results("Toutes les données")]
    columns = _columns(explorer)
    saved = session.database.preference(f"columns {key}", {"order": [], "hidden": []})
    hidden = [each["field"] for each in columns if each["field"] in saved["hidden"]]
    title = f"Toutes les données : {explorer.tests[0].names['game']}"
    gone = not session.loading and session.catalog.game(key) is None
    return [
        here,
        html.Div(
            [
                html.H1(title),
                html.P(
                    "Une ligne par réglage et par mise. Cliquez sur un titre de colonne pour "
                    "trier. Les filtres se combinent.",
                    className="small",
                ),
                html.P(
                    "Le fichier de ce jeu a été retiré, ou ne se charge plus. Ses résultats "
                    "restent consultables."
                )
                if gone
                else None,
            ],
            className="stack",
        ),
        html.Section(
            [
                html.Div(
                    [
                        html.Strong(id="data-count", role="status"),
                        html.Span("Tri en cours…", id="data-busy", className="busy", role="status"),
                        html.Button(
                            "Retirer tous les filtres", id="data-clear", className="second hidden"
                        ),
                        html.Span(
                            [
                                "Note pour l'objectif « ",
                                dcc.Link(OBJECTIVE_NAMES[session.objective()[0]], href="/comparer"),
                                " ».",
                            ],
                            className="small",
                        ),
                    ],
                    className="row",
                ),
                html.Details(
                    [
                        html.Summary("Filtrer par option ou par paramètre"),
                        *_models(explorer),
                        *parts.filters(
                            "data-filter", explorer.options.values(), explorer.parameters.values()
                        ),
                    ]
                ),
                html.Details(
                    [
                        html.Summary("Choisir les colonnes"),
                        dcc.Checklist(
                            id="data-columns",
                            options=[
                                {"label": each["headerName"], "value": each["field"]}
                                for each in columns
                            ],
                            value=[
                                each["field"] for each in columns if each["field"] not in hidden
                            ],
                            className="boxes model",
                        ),
                        html.P(
                            "Pour déplacer une colonne, faites glisser son titre, ou appuyez sur "
                            "Maj et une flèche.",
                            className="note",
                        ),
                    ]
                ),
            ],
            className="panel",
        ),
        _grid(columns, saved),
        html.Section(
            html.P(
                "L'appli ne garde pas le résultat de chaque essai : elle les regroupe par tranche "
                "de gain. Choisissez une ligne pour voir cette répartition."
            ),
            id="data-detail",
            className="panel",
            role="status",
        ),
        dcc.Store(id="data-order"),
        dcc.Store(id="data-saved"),
        dcc.Store(id="data-shown"),
    ]


def _models(explorer: Explorer) -> list:
    """Boxes for the models, when there are several."""
    names = {test.model: test.names["model"] for test in explorer.tests}
    line = {"key": "model", "label": "Modèle", "values": [[k, v, v] for k, v in names.items()]}
    return parts.filters("data-filter-model", [line], []) if len(names) > 1 else []


def _columns(explorer: Explorer) -> list[dict]:
    """Every column: parameters, indicators, margins, and where the result comes from."""
    options = [
        parts.column(f"option:{key}", line["label"], width=150, filter=False)
        for key, line in explorer.options.items()
    ]
    parameters = [
        parts.column(f"parameter:{key}", line["label"], width=150, filter=False)
        for key, line in explorer.parameters.items()
    ]
    measured = [parts.column("score", "Note sur 100", width=130)]
    units = {"return": "€", "median": "€", "win": "%", "big_win": "%", "jackpot": "1 sur…"}
    for name in (*parts.INDICATORS, *explorer.own):
        label = indicator_name(name, next(t.names for t in explorer.tests if _has(t, name)))
        unit = f" ({units[name]})" if name in units else ""
        measured.append(parts.column(name, f"{label}{unit}", width=150))
        measured.append(parts.column(f"margin:{name}", f"± {label}{unit}", width=140))
        if name == "return":
            plain = {"filter": False, "sortable": False}
            measured.append(parts.column("loss", "Perte par euro joué (€)", width=150, **plain))
    return [
        parts.column("mentions", "Mentions", width=150, filter=False, sortable=False),
        *options,
        parts.column("model", "Modèle", width=130, filter=False, sortable=False),
        *parameters,
        parts.column("stake", "Mise demandée (€)", width=130),
        *measured,
        parts.column("real_stake", "Mise réelle (€)", width=130),
        parts.column("trials", "Essais", width=120),
        parts.column("test", "Test n°", width=110),
        parts.column("created", "Date", width=150, filter="agDateColumnFilter"),
        parts.column("version", "Version du modèle", width=140, filter=False, sortable=False),
        parts.column("history", "Historique", width=170, filter=False, sortable=False),
    ]


def _has(test, name: str) -> bool:
    return name in test.indicators.names


def _grid(columns: list[dict], saved: dict) -> dag.AgGrid:
    place = {field: n for n, field in enumerate(saved["order"])}
    ordered = sorted(columns, key=lambda each: place.get(each["field"], len(place)))
    numbers = {
        "filter": "agNumberColumnFilter",
        "filterParams": {
            "filterOptions": ["greaterThanOrEqual", "lessThanOrEqual", "inRange"],
            "inRangeInclusive": True,
            "maxNumConditions": 1,
            "buttons": ["reset"],
            "debounceMs": 500,
        },
    }
    days = {
        "filterOptions": ["greaterThan", "lessThan", "inRange"],
        "inRangeInclusive": True,
        "maxNumConditions": 1,
        "buttons": ["reset"],
        "debounceMs": 500,
    }
    for each in ordered:
        each["hide"] = each["field"] in saved["hidden"]
        if each.get("filter") == "agDateColumnFilter":
            each["filterParams"] = days
    return dag.AgGrid(
        id="data-table",
        columnDefs=ordered,
        rowModelType="infinite",
        columnSize=None,
        defaultColDef={
            "sortable": True,
            "resizable": True,
            "floatingFilter": True,
            "suppressHeaderMenuButton": True,
            "wrapHeaderText": True,
            "autoHeaderHeight": True,
            **numbers,
        },
        dashGridOptions={
            "theme": {"function": parts.TABLE_THEME},
            "rowHeight": 56,
            "cacheBlockSize": PAGE,
            "suppressMultiSort": True,
            "maxBlocksInCache": 10,
            "rowSelection": {
                "mode": "singleRow",
                "checkboxes": False,
                "enableClickSelection": True,
            },
            "localeText": WORDS,
        },
        getRowId="params.data.id",
        className="results data",
        style={"height": "640px"},
    )


class Orders:
    """Keeps the last orders, so that only the first page of each waits for a sort."""

    def __init__(self):
        self._kept: OrderedDict[str, tuple[str, Explorer, np.ndarray]] = OrderedDict()
        self._lock = threading.Lock()

    def get(
        self, session: Session, key: str, query: Query, first: bool
    ) -> tuple[Explorer, np.ndarray]:
        """Return the rows in order. New results only appear when the first page is asked."""
        name = json.dumps([key, repr(query)])
        with self._lock:  # two pages asked at once wait for the same sort
            tests = with_results(session, key)
            progress = repr([(test.number, test.computed, test.settled) for test in tests])
            kept = self._kept.get(name)
            if kept is None or (first and kept[0] != progress):
                explorer = Explorer(session.database, tests)
                kept = progress, explorer, explorer.find(query)
            self._kept[name] = kept
            self._kept.move_to_end(name)
            while len(self._kept) > ORDERS:
                self._kept.popitem(last=False)
            return kept[1], kept[2]


def _asked_for(request: dict, values: list, models: list) -> list:
    """What the first lines answer, for the browser to know if it has asked for others since."""
    sort = [[each["colId"], each["sort"]] for each in request.get("sortModel") or []]
    return [sort, request.get("filterModel") or {}, values, models]


def query_of(session: Session, explorer: Explorer, request: dict, ticked: dict) -> Query:
    """Turn what the table and the boxes ask for into a query."""
    lists = {tuple(test.indicators.names) for test in explorer.tests}
    sort = (request.get("sortModel") or [{}])[0]
    column, down = sort.get("colId"), sort.get("sort") == "desc"
    if column == "jackpot":
        down = not down  # shown as « 1 sur N »: a small N is a large chance
    return Query(
        weights={names: session.weights(names) for names in sorted(lists)},
        choices=ticked["game"],
        parameters=ticked["model"],
        models=ticked["models"] or None,
        ranges={
            name: _range(name, asked) for name, asked in (request.get("filterModel") or {}).items()
        },
        sort=column,
        down=down,
    )


def _range(name: str, asked: dict) -> Range:
    """Read a filter of the table, in the units that it shows."""
    if asked["filterType"] == "date":
        low, high = (asked.get(key) and asked[key][:10] for key in ("dateFrom", "dateTo"))
    else:
        low, high = asked.get("filter"), asked.get("filterTo")
        unit = UNITS.get(name.removeprefix("margin:"), 1)
        low, high = (None if bound is None else bound / unit for bound in (low, high))
    if asked["type"] in ("lessThanOrEqual", "lessThan"):
        low, high = None, low
    elif asked["type"] != "inRange":
        high = None
    if name == "jackpot":
        # Shown as « 1 sur N », which is always above 0: a small N is a large chance.
        most = 1 / low if low is not None and low > 0 else None
        least = None if high is None else 1 / high if high > 0 else inf
        low, high = least, most
    return Range(low, high)


def _cells(session: Session, explorer: Explorer, rows: list[dict], weights, installed) -> list:
    """Write the lines that are shown."""
    found = []
    versions = {}
    for row in explorer.with_scores(rows, weights):
        test, variant = explorer.test_of(row), explorer.variant(row)
        cells = {"id": row["id"].hex(), "test": test.number, "model": test.names["model"]}
        said = mentions(test, variant, row["state"], row["weakness"], installed)
        cells["mentions"] = ", ".join(said)
        for key, line in explorer.options.items():
            cells[f"option:{key}"] = _labels(
                line, [each.get(key) for each in explorer.choices(row)]
            )
        for key, line in explorer.parameters.items():
            cells[f"parameter:{key}"] = _labels(line, [variant["parameters"].get(key)])
        cells["score"] = french.number(row["score"], 1) if row["score"] is not None else ""
        for name in (*parts.INDICATORS, *explorer.own):
            value, half = explorer.value(row, name)
            cells[name], cells[f"margin:{name}"] = _written(name, value, half, row["real_stake"])
        value, half = explorer.value(row, "return")
        cells["loss"] = french.number(max(0.0, 1 - value), max(2, digits(half)))
        cells["stake"] = french.number(row["stake"] / 100)
        cells["real_stake"] = french.number(row["real_stake"] / 100, 2)
        cells["trials"] = french.number(row["trials"])
        cells["created"] = french.moment(test.created.astimezone())
        cells["version"] = variant["version"][:8]
        if test.history not in versions:
            version = session.histories.get(test.history)
            until = "" if version.seed else f", jusqu'au {version.last_day:%d/%m/%Y}"
            versions[test.history] = f"n° {version.number}{until}"
        cells["history"] = versions[test.history]
        found.append(cells)
    return found


def _labels(line: dict, values: list) -> str:
    """Name the values of a line that lead to a result: several can play the same."""
    names = {value: label for value, label, _ in line["values"]}
    return ", ".join(
        names.get(value, str(value)) for value in dict.fromkeys(values) if value is not None
    )


def _written(name: str, value, half, stake: float) -> tuple[str, str]:
    """Write an indicator and its margin apart, in the unit of their columns."""
    if value is None:
        return "", ""
    if name == "jackpot":
        half = jackpot_half(value, half)
        margin = "" if half is None else french.number(half)
        return french.number(1 / value) if value else "aucune", margin
    scale = UNITS.get(name, 1) * (stake if name == "median" else 1)
    size = digits(half, scale)
    margin = french.number(half * scale, size) if known(half) else ""
    return french.number(value * scale, size), margin


def register(app: Dash, session: Session) -> None:
    orders = Orders()
    BOXES = {"type": "data-filter", "scope": ALL, "key": ALL}  # noqa: N806
    MODELS = {"type": "data-filter-model", "scope": ALL, "key": ALL}  # noqa: N806

    @app.callback(
        Output("data-table", "getRowsResponse"),
        Output("data-count", "children"),
        Output("data-clear", "className"),
        Output("data-shown", "data"),
        Input("data-table", "getRowsRequest"),
        State(BOXES, "value"),
        State(BOXES, "id"),
        State(MODELS, "value"),
        State("game", "data"),
    )
    def rows(request, values, ids, models, key):
        """Send the lines that are shown. Sorting only keeps their numbers."""
        explorer = explorer_of(session, key) if request else None
        if explorer is None:
            return (no_update,) * 4
        ticked = {"game": {}, "model": {}, "models": [each for some in models for each in some]}
        for value, identity in zip(values, ids, strict=True):
            if value:
                ticked[identity["scope"]][identity["key"]] = value
        query = query_of(session, explorer, request, ticked)
        start = request["startRow"]
        explorer, order = orders.get(session, key, query, first=start == 0)
        page = explorer.rows(order, start, request["endRow"])
        lines = _cells(session, explorer, page, query.weights, session.installed(key))
        every = sum(test.computed for test in explorer.tests)
        filtered = query.choices or query.parameters or query.models or query.ranges
        count = french.count(len(order), "résultat")
        if filtered:
            count += f" sur {french.number(every)}"
        return (
            {"rowData": lines, "rowCount": len(order)},
            count,
            "second" if filtered else "second hidden",
            # The browser says that it is sorting until the lines it waits for are there.
            _asked_for(request, values, models) if start == 0 else no_update,
        )

    app.clientside_callback(
        ClientsideFunction("frame", "settle"),
        Output("data-busy", "className"),
        Input("data-shown", "data"),
        State(BOXES, "value"),
        State(MODELS, "value"),
        State("data-table", "id"),
    )
    app.clientside_callback(
        ClientsideFunction("frame", "restart"),
        Output("data-order", "data"),
        Input(BOXES, "value"),
        Input(MODELS, "value"),
        State("data-table", "id"),
        prevent_initial_call=True,
    )

    @app.callback(
        Output(BOXES, "value"),
        Output(MODELS, "value"),
        Output("data-table", "filterModel"),
        Input("data-clear", "n_clicks"),
        State(BOXES, "value"),
        State(MODELS, "value"),
        prevent_initial_call=True,
    )
    def clear(clicks, values, models):
        if not clicks:
            return [no_update] * len(values), [no_update] * len(models), no_update
        return [[] for _ in values], [[] for _ in models], {}

    app.clientside_callback(
        ClientsideFunction("frame", "columns"),
        Output("data-table", "className"),
        Input("data-columns", "value"),
        State("data-table", "id"),
    )

    @app.callback(
        Output("data-saved", "data"),
        Input("data-order", "modified_timestamp"),
        Input("data-columns", "value"),
        State("data-order", "data"),
        State("data-columns", "options"),
        State("game", "data"),
        prevent_initial_call=True,
    )
    def save_columns(_, shown, order, options, key):
        """Keep the chosen columns for the next time."""
        hidden = [each["value"] for each in options if each["value"] not in shown]
        name = f"columns {key}"
        saved = session.database.preference(name, {"order": [], "hidden": []})
        chosen = {"order": order or saved["order"], "hidden": hidden}
        if chosen != saved:
            session.database.set_preference(name, chosen)
        return no_update

    @app.callback(
        Output("data-detail", "children"),
        Input("data-table", "selectedRows"),
        State("game", "data"),
        prevent_initial_call=True,
    )
    def detail(selected, key):
        """Show how the trials of a result are spread."""
        if not selected:
            return no_update
        result = bytes.fromhex(selected[0]["id"])
        query = "SELECT tally, weakness FROM results JOIN result_details USING (id) WHERE id = ?"
        row = session.database.one(query, (result,))
        if row is None or row["tally"] is None:
            return html.P("La répartition de ce résultat n'est pas enregistrée.")
        drawn = histogram.draw(Tally.from_bytes(row["tally"]))
        why = html.P(WEAKNESSES[row["weakness"]]) if row["weakness"] else None
        return [html.H3("Répartition des essais"), drawn, why]
