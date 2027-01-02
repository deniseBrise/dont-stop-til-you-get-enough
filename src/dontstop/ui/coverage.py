"""The view « Réglages à compléter »: what was tested, value by value, and what is missing."""

import json
from functools import lru_cache
from uuid import UUID

from dash import ALL, Dash, Input, Output, State, ctx, dcc, html, no_update

from dontstop import french
from dontstop.catalog.game import Game
from dontstop.jobs.coverage import (
    FAILED,
    MISSING,
    OUTDATED,
    PLANNED,
    TESTED,
    Coverage,
    ValueCount,
    coverage,
)
from dontstop.jobs.definition import Definition
from dontstop.ui import parts
from dontstop.ui.compare import tabs
from dontstop.ui.preparation import NOTCHES, PASSES, prepare
from dontstop.ui.session import Session

FIRST_ROWS = 12
USUAL_STAKE, USUAL_PASSES = 33_000, 100


def layout(session: Session, key: str | None, **_) -> list:
    here = tabs("/comparer/completer")
    game = session.catalog.game(key) if key else None
    title = html.H1("Réglages à compléter" + (f" : {game.name}" if game else ""))
    if session.loading:
        return [here, title, html.P("Chargement des jeux et des modèles…", role="status")]
    if game is None:
        text = "Son fichier a été retiré, ou ne se charge plus. Ses résultats restent consultables."
        return [here, title, parts.empty("Ce jeu ne peut plus être testé", text)]
    if session.history(key) is None:
        text = "L'historique de ce jeu est nécessaire pour tester des réglages."
        return [here, title, html.P(text)]
    models = [
        model
        for model in session.models()
        if model.supports(game) is None and not model.typed_tickets
    ]
    if not models:
        return [here, title, html.P("Aucun modèle ne joue ce jeu sans grilles saisies.")]
    latest = next((t for t in session.tests.all(key) if t.model in [m.key for m in models]), None)
    stake = latest.definition.stakes[-1] if latest else USUAL_STAKE
    passes = latest.passes if latest else USUAL_PASSES
    stakes = [{"label": french.euros(each * 100), "value": each * 100} for each in NOTCHES]
    return [
        here,
        html.Div(
            [
                title,
                html.P(
                    "Le classement ne porte que sur les réglages testés. Cette vue montre ceux qui "
                    "manquent, en commençant par les valeurs les moins représentées.",
                    className="small",
                ),
            ],
            className="stack",
        ),
        html.Section(
            [
                html.Div(
                    [
                        _choice("cover-model", "Modèle", _models(models), latest and latest.model),
                        _choice("cover-stake", "Mise", stakes, stake),
                        _choice(
                            "cover-passes",
                            "Passages",
                            [{"label": french.number(each), "value": each} for each in PASSES],
                            passes,
                        ),
                    ],
                    className="row",
                ),
                html.Div(id="cover-summary", className="stack", role="status"),
            ],
            className="panel",
        ),
        html.Div(id="cover-ask", role="status"),
        html.Section(
            id="cover-rows", **{"aria-label": "Valeurs, des moins testées aux plus testées"}
        ),
        html.Button("Afficher toutes les valeurs", id="cover-more", className="second hidden"),
        html.P(
            "Deux choix qui jouent exactement la même chose comptent pour un seul réglage. Les "
            "combinaisons interdites ou trop chères pour la mise ne comptent pas. Un modèle qui "
            "joue vos propres grilles, comme la grille fixe, n'a pas de liste à compléter.",
            className="note",
        ),
        dcc.Store(id="cover-asked"),
    ]


def _models(models: list) -> list[dict]:
    return [{"label": model.name, "value": model.key} for model in models]


def _choice(name: str, label: str, options: list[dict], value) -> html.Label:
    known = [option["value"] for option in options]
    return html.Label(
        [
            label,
            dcc.Dropdown(
                id=name,
                options=options,
                value=value if value in known else known[0],
                clearable=False,
                searchable=False,
            ),
        ],
        className="row",
    )


@lru_cache(maxsize=4)
def _coverage(session: Session, game: str, model: str, stake: int, passes: int, _) -> Coverage:
    found = session.catalog.game(game)
    version = session.history(game)
    return coverage(
        session.database,
        found,
        session.catalog.model(model),
        version,
        session.table(found, version),
        stake,
        passes,
    )


def _look(session: Session, key: str, model: str, stake: int, passes: int) -> tuple[Coverage, str]:
    """Return the coverage, and what it depends on."""
    tests = session.tests.all(key)
    progress = [
        (test.number, test.state, test.computed, test.settled, test.failed, test.lost)
        for test in tests
    ]
    state = repr((str(session.history(key).id), progress))
    return _coverage(session, key, model, stake, passes, state), state


def _summary(found: Coverage) -> list:
    """Say how many settings are in each state, and what can be done about them."""
    counts = {
        TESTED: ("testé", "testés"),
        PLANNED: ("déjà prévu", "déjà prévus"),
        FAILED: ("en échec", "en échec"),
        OUTDATED: ("à actualiser", "à actualiser"),
        MISSING: ("manquant", "manquants"),
    }
    texts = [
        french.count(found.count(state), *names)
        for state, names in counts.items()
        if found.count(state) or state == TESTED
    ]
    total = french.count(len(found.plays), "réglage jouable", "réglages jouables")
    shown: list = [html.P([html.Strong(f"{total} : "), ", ".join(texts), "."])]
    left = found.count(OUTDATED, MISSING)
    actions = []
    if left:
        actions.append(
            html.Button(
                f"Calculer tous les manquants ({french.number(left)})",
                id={"type": "cover", "what": "left", "scope": "", "key": "", "choice": ""},
                className="main",
            )
        )
    else:
        shown.append(html.P("Il n'y a rien à calculer : aucun réglage jouable ne manque."))
    if found.count(FAILED):
        if found.refused is not None:
            shown.append(parts.problem(f"Le contrôle a refusé ce modèle. {found.refused}"))
        else:
            failed = french.count(found.count(FAILED), "réglage en échec", "réglages en échec")
            actions.append(
                html.Button(
                    f"Réessayer {failed}",
                    id={"type": "cover", "what": "failed", "scope": "", "key": "", "choice": ""},
                    className="second",
                )
            )
    shown.append(html.Div(actions, className="row"))
    for test in found.resumable:
        text = f"Le test n° {test.number} a été arrêté avant la fin de ses marges. "
        shown.append(
            html.P(
                [
                    text,
                    html.Button(
                        "Le reprendre",
                        id={"type": "cover-resume", "test": str(test.id)},
                        className="quiet",
                        **{"aria-label": f"Reprendre le test n° {test.number}"},
                    ),
                    " ne rejoue rien de ce qui est déjà calculé.",
                ]
            )
        )
    return shown


def _row(each: ValueCount) -> html.Div:
    """A value with the settings that use it, tested or not."""
    share = each.tested / each.total
    identity = {"type": "cover", "what": "value", "scope": each.scope, "key": each.key}
    action = html.Span("Rien ne manque", className="small")
    if each.left:
        action = html.Button(
            "Calculer les manquants",
            id={**identity, "choice": json.dumps(each.choice)},
            className="quiet",
            **{"aria-label": f"Calculer les manquants : {each.parameter}, {each.value}"},
        )
    count = f"{french.number(each.tested)} sur {french.number(each.total)}"
    return html.Div(
        [
            html.Div([html.Strong(each.value), html.Br(), html.Small(each.parameter)]),
            html.Div(
                [
                    html.Span(count, className="small"),
                    html.Div(html.Div(style={"width": f"{share:.1%}"}), className="bar"),
                ]
            ),
            action,
        ],
        className="count",
    )


def _ask(session: Session, game: Game, found: Coverage, asked: dict, stake: int, passes: int):
    """Announce what a test would compute, and prepare its exact list."""
    value, what = None, asked["what"]
    if what == "value":
        choice = json.loads(asked["choice"])
        value = next(
            (
                each
                for each in found.values()
                if (each.scope, each.key, each.choice) == (asked["scope"], asked["key"], choice)
            ),
            None,
        )
        if value is None:
            return [], None
    pairs = found.to_compute(value, failed=what == "failed")
    if not pairs:
        return [], None
    version = session.history(game.key)
    definition = Definition((stake,), pairs=tuple(pairs))
    table = session.table(game, version)
    ready = prepare(
        session.database, game, found.model, version, table, definition, passes, session.cores
    )
    old = found.count(OUTDATED)
    if value is not None:
        keys = {json.dumps(pair) for pair in pairs}
        old = sum(
            state == OUTDATED
            and any(json.dumps((dict(c), dict(play.parameters))) in keys for c in play.choices)
            for play, state in zip(found.plays, found.states, strict=True)
        )
    title = french.count(len(pairs), "réglage à calculer", "réglages à calculer")
    lines = []
    if value is not None:
        lines.append(f"Ils utilisent tous la valeur « {value.value} » : {value.parameter}.")
    if old and what != "failed":
        lines.append(f"Dont {french.number(old)} à actualiser, testés sur un ancien historique.")
    lines.append(
        f"Mise : {french.euros(stake)}. {french.count(passes, 'passage')}, sur la dernière version "
        "de l'historique."
    )
    if ready.estimate is not None:
        rough = ", durée approximative" if ready.estimate.approximate else ""
        lines.append(f"Environ {parts.duration(ready.estimate.total)} sur cette machine{rough}.")
    token = session.keep_list(
        game=game.key, model=found.model.key, pairs=pairs, stake=stake, passes=passes
    )
    panel = html.Section(
        [
            html.H3(title),
            *map(html.P, lines),
            html.Div(
                [
                    html.Button("Préparer ce test", id="cover-confirm", className="main"),
                    html.Button("Annuler", id="cover-cancel", className="second"),
                ],
                className="row",
            ),
            html.P(
                "L'écran Tester montrera la liste. Le calcul ne démarre que si vous l'y lancez.",
                className="small",
            ),
        ],
        className="panel ask",
    )
    return panel, token


def register(app: Dash, session: Session) -> None:
    @app.callback(
        Output("cover-summary", "children"),
        Output("cover-rows", "children"),
        Output("cover-more", "className"),
        Output("cover-rows", "data-seen"),
        Input("cover-model", "value"),
        Input("cover-stake", "value"),
        Input("cover-passes", "value"),
        Input("cover-more", "n_clicks"),
        Input("slow-tick", "n_intervals"),
        State("cover-rows", "data-seen"),
        State("game", "data"),
    )
    def show(model, stake, passes, more, _, seen, key):
        """Show the counts again when a test has moved."""
        found, state = _look(session, key, model, stake, passes)
        state = repr((state, model, stake, passes, bool(more)))
        if state == seen:
            return (no_update,) * 4
        values = found.values()
        shown = values if more else values[:FIRST_ROWS]
        hidden = len(shown) == len(values)
        return (
            _summary(found),
            [_row(each) for each in shown],
            "second hidden" if hidden else "second",
            state,
        )

    @app.callback(
        Output("cover-ask", "children"),
        Output("cover-asked", "data"),
        Input({"type": "cover", "what": ALL, "scope": ALL, "key": ALL, "choice": ALL}, "n_clicks"),
        Input("cover-model", "value"),
        Input("cover-stake", "value"),
        Input("cover-passes", "value"),
        State("game", "data"),
        prevent_initial_call=True,
    )
    def ask(_, model, stake, passes, key):
        asked = ctx.triggered_id
        if not isinstance(asked, dict):
            return [], None  # what was announced no longer holds
        if not ctx.triggered[0]["value"]:
            return no_update, no_update
        game = session.catalog.game(key)
        found, _ = _look(session, key, model, stake, passes)
        return _ask(session, game, found, asked, stake, passes)

    @app.callback(
        Output("prepared", "data", allow_duplicate=True),
        Output("url", "pathname", allow_duplicate=True),
        Input("cover-confirm", "n_clicks"),
        State("cover-asked", "data"),
        prevent_initial_call=True,
    )
    def confirm(clicks, token):
        return (token, "/tester") if clicks else (no_update, no_update)

    @app.callback(
        Output("cover-ask", "children", allow_duplicate=True),
        Input("cover-cancel", "n_clicks"),
        prevent_initial_call=True,
    )
    def cancel(clicks):
        return [] if clicks else no_update

    @app.callback(
        Output("url", "pathname", allow_duplicate=True),
        Output("url", "hash"),
        Input({"type": "cover-resume", "test": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def resume(clicks):
        """Go on with a stopped test, and show it in the list of tests."""
        if not any(clicks):
            return no_update, no_update
        session.supervisor.resume(UUID(ctx.triggered_id["test"]))
        return "/tester", f"#{parts.JOBS_LIST}"
