"""The screen « Comparer »: which settings stand out, and what the data cannot tell."""

import contextlib
import sqlite3
import threading
import time
from functools import lru_cache

import dash_ag_grid as dag
import numpy as np
from dash import (
    ALL,
    ClientsideFunction,
    Dash,
    Input,
    Output,
    State,
    ctx,
    dcc,
    html,
    no_update,
)

from dontstop import french
from dontstop.evaluation.yardstick import yardstick
from dontstop.jobs.store import SavedTest
from dontstop.ranking.board import MOST_ROWS, Board, Standing, why_apart
from dontstop.ranking.explorer import Explorer
from dontstop.ranking.mentions import WITHOUT_RANK
from dontstop.ranking.score import LEAST, Weights, change_weight
from dontstop.storage.database import DatabaseError
from dontstop.ui import parts
from dontstop.ui.results import (
    WEAKNESSES,
    indicator_name,
    known,
    loss_text,
    rank_text,
    setting_names,
    value_text,
)
from dontstop.ui.session import Session

OBJECTIVE_NAMES = {
    "least_loss": "Perdre le moins possible",
    "win": "Finir gagnant",
    "big_win": "Viser un gros gain",
    "jackpot": "Viser le gros lot",
}
FEW_DRAWS = 100
_SHARED = threading.RLock()
PAGE = 100
"""Rows sent to the browser at once."""


def tabs(shown: str) -> html.Nav:
    """The three views of this screen."""
    views = (
        ("/comparer", "Classement"),
        ("/comparer/donnees", "Toutes les données"),
        ("/comparer/completer", "Réglages à compléter"),
    )
    return html.Nav(
        [
            html.A(name, href=address, **{"aria-current": "page"})
            if address == shown
            else dcc.Link(name, href=address)
            for address, name in views
        ],
        className="tabs",
        **{"aria-label": "Vues du jeu"},
    )


def no_results(title: str) -> list:
    return [
        html.H1(title),
        parts.empty(
            "Aucun résultat pour l'instant",
            "Un classement demande au moins un test : choisissez des réglages, puis lancez-le.",
            dcc.Link("Tester des réglages", href="/tester", className="main"),
        ),
    ]


def with_results(session: Session, key: str | None) -> list[SavedTest]:
    if not key:
        return []
    return [test for test in session.tests.all(key) if test.computed and test.kind == "test"]


def layout(session: Session, key: str | None, asked=None, **_) -> list:
    tests = with_results(session, key)
    title = (
        f"Comparer les réglages : {tests[0].names['game']}" if tests else "Comparer les réglages"
    )
    if not tests:
        return [tabs("/comparer"), *no_results(title)]
    wanted = {int(each) for each in (asked or {}).get("tests", "").split(",") if each.isdigit()}
    shown = [test.number for test in tests if test.number in wanted] or [tests[0].number]
    first = next(test for test in tests if test.number in shown)
    every = Explorer(session.database, tests)  # the filters hold for any test of the list
    return [
        tabs("/comparer"),
        html.Div(
            [html.H1(title), html.P(id="context", className="small")],
            className="stack",
        ),
        html.Details(
            [
                html.Summary("Tests comparés"),
                dcc.Checklist(
                    id="tests",
                    options=[{"label": _test_name(test), "value": test.number} for test in tests],
                    value=shown,
                    className="boxes model",
                ),
            ],
            open=bool(wanted),
        ),
        html.P(id="apart", className="problem", role="alert"),
        html.Section(
            [
                html.Div(
                    [
                        html.Strong("Objectif"),
                        *(
                            html.Button(
                                name,
                                id={"type": "objective", "name": key},
                                className="choice",
                            )
                            for key, name in OBJECTIVE_NAMES.items()
                        ),
                    ],
                    className="row",
                    role="group",
                    **{"aria-label": "Objectif"},
                ),
                html.Div(
                    [
                        html.Label(
                            [
                                "Mise demandée",
                                dcc.Dropdown(id="stake", clearable=False, searchable=False),
                            ],
                            className="row",
                            id="stake-line",
                        ),
                        dcc.Checklist(
                            id="hide-beaten",
                            options=[{"label": "Masquer les réglages battus", "value": "hide"}],
                            value=[],
                            className="boxes model",
                        ),
                        html.Span(id="beaten-count", role="status"),
                    ],
                    className="row",
                ),
                html.P(
                    [
                        parts.term("Battu"),
                        " : un autre réglage, à la même mise, fait nettement mieux sur tous les "
                        "indicateurs mesurés. Il reste utilisable partout, même pour prédire.",
                    ],
                    className="small",
                ),
                html.Details(
                    [
                        html.Summary("Filtrer par option ou par paramètre"),
                        *parts.filters("filter", every.options.values(), every.parameters.values()),
                    ]
                ),
            ],
            className="panel",
        ),
        html.P(id="ranking-state", role="status"),
        html.Div(
            [
                html.Div(
                    [_grid(first), html.Div(id="mentions", className="stack")], className="wide"
                ),
                html.Aside(
                    [
                        html.Section(_weights(session, first), className="stack"),
                        html.Section(
                            html.P("Choisissez un réglage dans le tableau pour lire son détail."),
                            id="detail",
                            className="panel",
                            role="status",
                        ),
                    ]
                ),
            ],
            className="columns",
        ),
        dcc.Store(id="stamp"),
        dcc.Store(id="shown"),
        dcc.Store(id="beaten-stamp"),
    ]


def _test_name(test: SavedTest) -> str:
    stakes = [stake // 100 for stake in test.definition.stakes]
    amounts = french.number(stakes[0])
    if len(stakes) > 1:
        amounts += f" à {french.number(stakes[-1])}"
    day = french.long_date(test.created.astimezone().date())
    return (
        f"n° {test.number}, {day} : {test.names['model']}, "
        f"{french.count(test.computed, 'résultat')}, {amounts} €"
    )


def _grid(test: SavedTest) -> dag.AgGrid:
    columns = [
        parts.column("rank", "Rang", width=100, sortable=False),
        parts.column("name", "Réglage", cellRenderer="Name", flex=2, minWidth=220, sortable=False),
        parts.column("score", "Note sur 100", width=120),
        parts.column("return", "Retour par euro joué", cellRenderer="Scale", flex=1, minWidth=190),
        parts.column("win", "Finir gagnant", width=130),
        parts.column("median", "Part récupérée (médiane)", width=130),
        parts.column("big_win", "Gros gain (1 000 € ou plus)", width=150),
        parts.column("jackpot", "Gros lot (1 000 000 € ou plus)", width=150),
    ]
    for name in test.indicators.names:
        if name.startswith("own:"):
            columns.append(parts.column(name, indicator_name(name, test.names), width=140))
    columns.append(parts.column("real_stake", "Mise réelle", width=120))
    return dag.AgGrid(
        id="ranking",
        columnDefs=columns,
        rowModelType="infinite",
        columnSize=None,
        defaultColDef={
            "sortable": True,
            "resizable": True,
            "wrapHeaderText": True,
            "autoHeaderHeight": True,
            "suppressMovable": True,
        },
        dashGridOptions={
            "theme": {"function": parts.TABLE_THEME},
            "rowHeight": 84,
            "cacheBlockSize": PAGE,
            "suppressMultiSort": True,
            "maxBlocksInCache": 10,
            "rowSelection": {
                "mode": "singleRow",
                "checkboxes": False,
                "enableClickSelection": True,
            },
            "localeText": {"loadingOoo": "Chargement…", "noRowsToShow": "Aucun réglage"},
        },
        getRowId="params.data.id",
        className="results",
        rowClassRules={"beaten": "params.data && params.data.beaten"},
        style={"height": "640px"},
    )


def _weights(session: Session, test: SavedTest) -> list:
    names = test.indicators.names
    weights = session.weights(names)
    sliders = []
    for name in names:
        label = indicator_name(name, test.names)
        sliders.append(
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(label),
                            html.Strong(id={"type": "weight-text", "name": name}),
                        ],
                        className="row between",
                    ),
                    parts.slider(
                        dcc.Slider(
                            id={"type": "weight", "name": name},
                            min=round(LEAST * 100),
                            max=round((1 - LEAST * (len(names) - 1)) * 100),
                            step=1,
                            value=round(weights[name] * 100),
                            marks=None,
                            allow_direct_input=False,
                        ),
                        [f"Poids : {label}"],
                    ),
                ]
            )
        )
    return [
        html.H3("Ce qui compte dans la note"),
        html.P(
            [
                "Tous les indicateurs comptent toujours. L'objectif règle leur poids, que vous "
                "pouvez modifier. ",
                parts.term("Note sur 100", "Qu'est-ce que la note ?"),
            ],
            className="small",
        ),
        *sliders,
        html.Button("Revenir aux poids de l'objectif", id="reset-weights", className="second"),
    ]


# The board that the callbacks share


def board_of(
    session: Session, key: str, numbers, stake, filters
) -> tuple[Board | None, str | None]:
    """Gather the chosen tests, or say why they cannot be."""
    tests = [test for test in with_results(session, key) if test.number in set(numbers or [])]
    if not tests:
        return None, "Choisissez au moins un test."
    if reason := why_apart(tests):
        return None, f"{reason} Leurs réglages ne peuvent pas être classés ensemble."
    if len({amount for test in tests for amount in test.definition.stakes}) == 1:
        stake = None  # so that the same ranking is not worked out under two names
    now = session.installed(key)
    stamp = tuple((test.id, test.computed, test.settled, test.state, test.lost) for test in tests)
    models = tuple(sorted(now.models.items()))
    versions = now.history, now.engine, now.game, models, now.loading
    found = _board(session, stamp, versions, stake, None)
    if found.too_many and filters:
        # The ranking then only bears on what is kept.
        found = _board(session, stamp, versions, stake, filters)
    return found, None


def _once(compute):
    """Keep the last answers, and never work the same one out twice at the same time.

    The browser asks for the table and for what surrounds it at once.
    """
    kept = lru_cache(maxsize=8)(compute)

    def answer(*arguments):
        with _SHARED:
            return kept(*arguments)

    answer.forget = kept.cache_clear
    return answer


@_once
def _board(session: Session, stamp: tuple, now: tuple, stake: int | None, filters) -> Board:
    tests = [session.tests.get(each[0]) for each in stamp]
    choices, parameters = _wanted(filters)
    return Board(
        session.database, tests, session.installed(tests[0].game), stake, choices, parameters
    )


def prepare(session: Session) -> None:
    """Rank the latest test as soon as it has finished, before the user looks at it.

    Ranking tens of thousands of settings takes about a second on a small computer.
    """
    key = session.current_game()
    latest = next(iter(with_results(session, key)), None)
    if latest is None or latest.state != "finished" or session.ranked == latest.id:
        return
    session.ranked = latest.id

    def work():
        with contextlib.suppress(DatabaseError, sqlite3.Error):  # said when a page asks
            board, _ = board_of(session, latest.game, [latest.number], None, ())
            if not board.too_many:
                _standing(board, tuple(session.weights(board.names).items()))

    threading.Thread(target=work, daemon=True, name="rank the latest test").start()


def _wanted(filters) -> tuple[dict, dict]:
    """Turn filters into what is asked for, for the options and for the parameters."""
    wanted = {"game": {}, "model": {}}
    for scope, key, values in filters or ():
        wanted[scope][key] = list(values)
    return wanted["game"], wanted["model"]


@_once
def _standing(board: Board, weights: tuple) -> Standing:
    return board.standing(dict(weights))


def standing_of(session: Session, board: Board) -> tuple[Standing, Weights]:
    """Rank a board for the objective of the user."""
    weights = session.weights(board.names)
    return _standing(board, tuple(weights.items())), weights


def count_beaten(board: Board, weights: Weights, filters: tuple) -> int:
    """Count the beaten settings, among those that the filters keep."""
    found = board.beaten(weights)
    return int((found & board.matching(*_wanted(filters))).sum() if filters else found.sum())


def _kept(filters_ids, filters_values) -> tuple:
    return tuple(
        (each["scope"], each["key"], tuple(values))
        for each, values in zip(filters_ids or [], filters_values or [], strict=True)
        if values
    )


def register(app: Dash, session: Session) -> None:
    FILTERS = {"type": "filter", "scope": ALL, "key": ALL}  # noqa: N806

    def current(key, numbers, stake, ids, values):
        filters = _kept(ids, values)
        board, problem = board_of(session, key, numbers, stake or None, filters)
        return board, problem, filters

    @app.callback(
        Output("stamp", "data"),
        Output("apart", "children"),
        Output("context", "children"),
        Output("stake", "options"),
        Output("stake", "value"),
        Output("stake-line", "className"),
        Output("ranking-state", "children"),
        Output({"type": "objective", "name": ALL}, "aria-pressed"),
        Output({"type": "weight-text", "name": ALL}, "children"),
        Output({"type": "weight", "name": ALL}, "value"),
        Output("reset-weights", "className"),
        Input("tests", "value"),
        Input("stake", "value"),
        Input(FILTERS, "value"),
        Input({"type": "objective", "name": ALL}, "n_clicks"),
        Input({"type": "weight", "name": ALL}, "value"),
        Input("reset-weights", "n_clicks"),
        Input("slow-tick", "n_intervals"),
        Input("hide-beaten", "value"),
        State(FILTERS, "id"),
        State({"type": "objective", "name": ALL}, "id"),
        State({"type": "weight", "name": ALL}, "id"),
        State("game", "data"),
        State("stamp", "data"),
    )
    def update(
        numbers,
        stake,
        values,
        objectives,
        sliders,
        _,
        __,
        hide,
        ids,
        objective_ids,
        weight_ids,
        key,
        seen,
    ):
        """Gather, score and rank again when a choice changes."""
        _change_weights(session, ctx.triggered_id, sliders, weight_ids)
        board, problem, filters = current(key, numbers, stake, ids, values)
        names = tuple(each["name"] for each in weight_ids)
        weights = session.weights(names)
        objective, changed = session.objective()
        knobs = (
            ["true" if each["name"] == objective else "false" for each in objective_ids],
            [f"{french.number(weights[name] * 100)} %" for name in names],
            [
                no_update if round(weights[name] * 100) == value else round(weights[name] * 100)
                for name, value in zip(names, sliders, strict=True)
            ],
            "second" if changed else "second hidden",
        )
        if board is None:
            return None, problem, "", [], None, "hidden", "", *knobs
        stakes = sorted({amount for test in board.tests for amount in test.definition.stakes})
        options = [
            {"label": f"{french.number(amount // 100)} €", "value": amount} for amount in stakes
        ]
        if len(stakes) > 1:
            options.insert(0, {"label": "toutes les mises", "value": 0})
        chosen = stake if stake in [option["value"] for option in options] else options[0]["value"]
        line = "row" if len(stakes) > 1 else "hidden"
        if board.too_many:
            text = (
                f"Cette comparaison dépasse {french.number(MOST_ROWS)} réglages. Limitez-la à une "
                "mise, à un modèle ou à une valeur d'option : le classement portera alors sur ces "
                "seuls réglages."
            )
            return None, text, _context(session, board), options, chosen, line, "", *knobs
        standing, _ = standing_of(session, board)
        stamp = _stamp(board, filters, weights, hide)
        return (
            stamp if stamp != seen else no_update,
            "",
            _context(session, board),
            options,
            chosen,
            line,
            _state(board, standing),
            *knobs,
        )

    @app.callback(
        Output("ranking", "getRowsResponse"),
        Output("mentions", "children"),
        Output("shown", "data"),
        Input("ranking", "getRowsRequest"),
        State("tests", "value"),
        State("stake", "value"),
        State(FILTERS, "value"),
        State(FILTERS, "id"),
        State("hide-beaten", "value"),
        State("game", "data"),
    )
    def rows(request, numbers, stake, values, ids, hide, key):
        """Send the lines that are shown, in the chosen order."""
        if request is None:
            return no_update, no_update, no_update
        board, _, filters = current(key, numbers, stake, ids, values)
        if board is None or board.too_many or not len(board):
            return {"rowData": [], "rowCount": 0}, [], ["", True]
        standing, weights = standing_of(session, board)
        # Until they are known, no setting is said to be beaten.
        known = bool(hide) or board.beaten_known
        lost = board.beaten(weights) if known else np.zeros(len(board), dtype=bool)
        order = _sorted(board, standing, request.get("sortModel"))
        if filters:
            order = order[board.matching(*_wanted(filters))[order]]
        if hide:
            order = order[~lost[order]]
        page = order[request["startRow"] : request["endRow"]].tolist()
        return (
            {"rowData": _rows(board, standing, lost, page), "rowCount": len(order)},
            _notes(session, board, page),
            [_stamp(board, filters, weights, hide), known],
        )

    @app.callback(
        Output("beaten-stamp", "data"),
        Output("beaten-count", "children"),
        Input("shown", "data"),
        State("hide-beaten", "value"),
        State("tests", "value"),
        State("stake", "value"),
        State(FILTERS, "value"),
        State(FILTERS, "id"),
        State("game", "data"),
    )
    def find_beaten(shown, hide, numbers, stake, values, ids, key):
        """Look for beaten settings once the table is shown, as it takes longer."""
        board, _, filters = current(key, numbers, stake, ids, values)
        if shown is None or board is None or board.too_many:
            return no_update, ""
        count = count_beaten(board, session.weights(board.names), filters)
        text = french.count(count, "réglage battu", "réglages battus")
        if hide and count:
            text = french.count(count, "réglage masqué", "réglages masqués")
        # The lines are asked for again if they were shown without this mention.
        return no_update if shown[1] else time.monotonic(), text

    @app.callback(
        Output("url", "search", allow_duplicate=True),
        Input("tests", "value"),
        State({"type": "weight", "name": ALL}, "id"),
        State("game", "data"),
        prevent_initial_call=True,
    )
    def choose_tests(numbers, ids, key):
        """Build the page again if the chosen tests have other indicators."""
        return other_page(session, key, numbers, tuple(each["name"] for each in ids)) or no_update

    app.clientside_callback(
        ClientsideFunction("frame", "refresh"),
        Output("ranking", "className"),
        Input("stamp", "data"),
        Input("shown", "data"),
        Input("beaten-stamp", "data"),
        State("ranking", "id"),
    )

    @app.callback(
        Output("detail", "children"),
        Input("ranking", "selectedRows"),
        Input("stamp", "data"),
        State("tests", "value"),
        State("stake", "value"),
        State(FILTERS, "value"),
        State(FILTERS, "id"),
        State("game", "data"),
    )
    def detail(selected, _, numbers, stake, values, ids, key):
        if not selected:
            return no_update
        board, _, _ = current(key, numbers, stake, ids, values)
        if board is None or board.too_many:
            return no_update
        result = bytes.fromhex(selected[0]["id"])
        if result not in board.ids:
            return html.P("Choisissez un réglage dans le tableau pour lire son détail.")
        standing, weights = standing_of(session, board)
        return _detail(session, board, standing, weights, board.ids.index(result))


def _stamp(board: Board, filters: tuple, weights: Weights, hide) -> str:
    """Everything that the lines of the table depend on."""
    progress = [(test.number, test.computed, test.settled, test.state) for test in board.tests]
    return repr((progress, board.stake, filters, sorted(weights.items()), hide, board.installed))


def other_page(session: Session, key: str, numbers: list[int], names: tuple) -> str | None:
    """Return the address that shows these tests, if their indicators are not those shown.

    A new version of a game can have one more: its column and its weight are then needed.
    """
    chosen = [test for test in with_results(session, key) if test.number in set(numbers or [])]
    if not chosen or any(tuple(test.indicators.names) == tuple(names) for test in chosen):
        return None
    return f"?tests={','.join(str(test.number) for test in reversed(chosen))}"


def _change_weights(session: Session, trigger, sliders, ids) -> None:
    """Apply what the user has just done to the weights, if anything."""
    names = tuple(each["name"] for each in ids)
    if trigger == "reset-weights":
        session.set_objective(session.objective()[0])
    elif isinstance(trigger, dict) and trigger["type"] == "objective" and ctx.triggered[0]["value"]:
        session.set_objective(trigger["name"])
    elif isinstance(trigger, dict) and trigger["type"] == "weight":
        weights = session.weights(names)
        wanted = sliders[names.index(trigger["name"])]
        # The other sliders move by themselves, and say so here: it changes nothing.
        if wanted != round(weights[trigger["name"]] * 100):
            weights = change_weight(weights, trigger["name"], wanted / 100)
            session.set_objective(session.objective()[0], weights)


def _sorted(board: Board, standing: Standing, model: list | None) -> np.ndarray:
    """Order the rows by the chosen column, or by score."""
    if not model:
        return standing.order
    column, down = model[0]["colId"], model[0]["sort"] == "desc"
    if column == "score":
        values = standing.scores
    elif column == "real_stake":
        values = board.real_stakes
    elif column in board.names:
        values = board.values[:, board.names.index(column)]
        if column == "median":
            values = values * board.real_stakes
    else:
        return standing.order
    return np.argsort(-values if down else values, kind="stable")


def _context(session: Session, board: Board) -> str:
    """Say what the comparison is about."""
    first = board.tests[0]
    version = session.histories.get(first.history)
    trials = french.number(first.passes * version.count)
    texts = [f"{trials} essais par réglage"]
    if version.seed is None:
        period = f"du {french.long_date(version.first_day)} au {french.long_date(version.last_day)}"
        texts.append(f"historique {period}")
    else:
        texts.append("données générées")
    stakes = sorted({stake for test in board.tests for stake in test.definition.stakes})
    if len(stakes) == 1:
        texts.insert(0, f"Mise : {french.number(stakes[0] // 100)} €")
    missing = []
    game = session.catalog.game(first.game)
    if game is not None:
        missing = session.updater.missing_periods(game, session.clock())
    if missing:
        texts.append(
            f"il manque des tirages du {french.long_date(missing[0].first)} au "
            f"{french.long_date(missing[-1].last)}"
        )
    return ". ".join(text[0].upper() + text[1:] for text in texts) + "."


def _state(board: Board, standing: Standing) -> list:
    """Say if the ranks can still change, and which settings have none."""
    shown: list = []
    if standing.pending:
        count = french.count(standing.pending, "réglage non classé", "réglages non classés")
        shown += [parts.term("Provisoire", "Classement provisoire"), f", {count}. "]
    for cause, count in board.unranked().items():
        sentence = cause[0].upper() + cause[1:].rstrip(".")
        ranked = french.count(count, "réglage sans rang", "réglages sans rang")
        shown.append(f"{ranked} : {sentence}. ")
    return shown


def _scale(board: Board) -> tuple[float, float]:
    """Bounds of the scale of returns, the same for every row."""
    low, high = board.returns
    return max(0.0, min(0.4, low)), max(1.1, min(2.0, high))


def _rows(board: Board, standing: Standing, lost: np.ndarray, page: list[int]) -> list[dict]:
    """Write the cells of a few rows."""
    low, high = _scale(board)
    share = 100 / (high - low)
    found, uncertain = [], standing.uncertain(page)
    several = len({version["version"] for version in board.variants.values()}) > 1
    for row, saved in zip(page, board.rows(page), strict=True):
        names = board.test_of(row).names
        name, about = setting_names(names, board.choices(row), board.variant(row)["parameters"])
        stake = saved["real_stake"]
        cells = {"id": board.ids[row].hex(), "name": name, "beaten": bool(lost[row])}
        mentions = list(board.mentions(row))
        if lost[row]:
            mentions.insert(0, "battu")
        cells["rank"] = ", ".join([rank_text(standing, row, uncertain[row]), *mentions])
        version = f", version {board.variant(row)['version'][:6]}" if several else ""
        asked = french.euros(saved["stake"])
        draws = french.count(saved["draws"], "tirage")
        cells["about"] = f"{asked} demandés, {draws}. {about}{version}"
        margin = standing.margins[row]
        score = french.number(standing.scores[row], 1)
        cells["score"] = f"{score} ± {french.number(margin, 1)}" if np.isfinite(margin) else score
        for place, indicator in enumerate(board.names):
            value, half = saved[f"v{place}"], saved[f"m{place}"]
            cells[indicator] = value_text(indicator, value, half, stake)
            if indicator == "return":
                cells["lost"] = loss_text(value)
        cells["real_stake"] = french.euros(stake, 2 if round(stake) % 100 else 0)
        place = board.names.index("return")
        value, half = saved[f"v{place}"], saved[f"m{place}"]
        standard = yardstick(round(stake))["return"]
        bounds = ""
        if known(half):
            least, most = max(0.0, value - half), value + half
            bounds = f", entre {french.number(least, 3)} et {french.number(most, 3)} €"
        cells["scale"] = {
            "value": (value - low) * share,
            "low": (value - half - low) * share if known(half) else None,
            "high": (value + half - low) * share if known(half) else None,
            "yardstick": (standard - low) * share,
            "one": (1 - low) * share,
            "text": f"{french.number(value, 3)} €{bounds}. Trait pointillé : le repère, "
            f"{french.number(standard, 2)} €. Trait rouge : 1 €, la mise récupérée.",
        }
        found.append(cells)
    return found


def _notes(session: Session, board: Board, page: list[int]) -> list:
    """Mentions of the game about the settings that are shown, and the legend."""
    game = session.catalog.game(board.tests[0].game)
    settings = [board.choices(row)[0] for row in page[:20]]
    legend = html.P(
        [
            "Sur l'échelle, la barre claire est la ",
            parts.term("Marge d'erreur", "marge d'erreur"),
            ", le trait pointillé le ",
            parts.term("Repère", "repère"),
            ", une loterie fictive, et le trait rouge une mise juste récupérée. Le gros lot est "
            "calculé, et non mesuré.",
        ],
        className="note",
    )
    return [legend, *parts.notes(game, "results", settings)]


def _detail(session: Session, board: Board, standing: Standing, weights: Weights, row: int) -> list:
    """Explain a setting in plain sentences."""
    (saved,) = board.rows([row])
    test, choices = board.test_of(row), board.choices(row)
    names, parameters = test.names, board.variant(row)["parameters"]
    name, about = setting_names(names, choices, parameters)
    objective = OBJECTIVE_NAMES[session.objective()[0]]
    value, half = saved["v0"], saved["m0"]
    lines: list = [html.H3(name), html.P(about, className="small")]
    rank = rank_text(standing, row, standing.uncertain([row])[row])
    size = int((standing.ranks[board.stakes == board.stakes[row]] > 0).sum())
    if standing.ranks[row]:
        place = "Sa place est incertaine" if rank == "incertain" else f"Il est {rank}"
        where = f"sur {french.number(size)}, pour l'objectif « {objective} »"
        lines.append(html.P(f"{place} {where}."))
    else:
        reasons = [each for each in board.mentions(row) if each in WITHOUT_RANK]
        lines.append(html.P(f"Il n'a pas de rang : {', '.join(reasons)}."))
    if board.weaknesses[row]:
        lines.append(html.P(WEAKNESSES[board.weaknesses[row]]))
    bounds = ""
    if known(half):
        least, most = max(0.0, value - half), value + half
        bounds = f", entre {french.number(least, 2)} et {french.number(most, 2)} € avec sa marge"
    lines.append(
        html.P(f"Il rend {french.number(value, 2)} € par euro joué{bounds} : {parts.loss(value)}.")
    )
    win = french.percent(saved["v2"])
    half_back = french.euros(saved["v1"] * saved["real_stake"], 0)
    asked = french.euros(saved["real_stake"])
    lines.append(
        html.P(
            f"{win} des essais finissent gagnants. Un joueur « du milieu » récupère {half_back} "
            f"sur {asked}. Gros lot : {parts.chance(saved['v4'])}."
        )
    )
    version = session.histories.get(test.history)
    if version.count < FEW_DRAWS:
        few = french.count(version.count, "tirage")
        lines.append(
            parts.problem(f"L'historique ne compte que {few} : c'est trop peu pour conclure.")
        )
    if board.beaten(weights)[row]:
        lines.append(
            html.P("Un autre réglage, à la même mise, fait nettement mieux partout. Il est battu.")
        )
    play = board.play(row)
    if len(choices) > 1:
        same = [parts.setting_name(names["options"], each, short=True) for each in choices]
        lines.append(
            html.Details(
                [
                    html.Summary("Choix qui jouent exactement pareil"),
                    html.Ul(list(map(html.Li, same))),
                ]
            )
        )
    if play.get("typed"):
        typed = [" ".join(map(str, ticket)) for ticket in play["typed"]]
        lines += [html.H4("Grilles jouées"), html.Ul(list(map(html.Li, typed)))]
    lines += _by_stake(board, row, names)
    actions = []
    game = session.catalog.game(test.game)
    if game is not None and game.data_source == "real":
        address = f"/predire?resultat={board.ids[row].hex()}"
        actions.append(dcc.Link("Prédire avec ce réglage", href=address, className="main"))
    return [*lines, html.Div(actions, className="row")]


def _by_stake(board: Board, row: int, names: dict) -> list:
    """Show how the indicators of a setting change with the stake, for each of its choices."""
    if len({stake for test in board.tests for stake in test.definition.stakes}) < 2:
        return []
    shown = []
    heads = ["Mise", *(indicator_name(name, names) for name in board.names)]
    head = html.Tr([html.Th(each, scope="col") for each in heads])
    for choice, rows in board.across_stakes(row):
        if len(rows) < 2:
            continue
        lines = []
        for saved in rows:
            cells = []
            for n, name in enumerate(board.names):
                text = value_text(name, saved[f"v{n}"], saved[f"m{n}"], saved["real_stake"])
                if name == "return" and saved[f"v{n}"] < 1:
                    text += f" ({loss_text(saved[f'v{n}'])})"
                cells.append(html.Td(text))
            lines.append(html.Tr([html.Th(french.euros(saved["stake"]), scope="row"), *cells]))
        caption = parts.setting_name(names["options"], choice, short=True)
        table = html.Table([html.Caption(caption), html.Thead(head), html.Tbody(lines)])
        shown.append(html.Div(table, className="scroll"))
    return [html.H4("Selon la mise"), *shown] if shown else []
