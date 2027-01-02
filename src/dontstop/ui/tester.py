"""The screen « Tester »: choose settings, launch tests and follow them."""

from uuid import UUID

from dash import ALL, Dash, Input, Output, State, ctx, dcc, html, no_update

from dontstop import french
from dontstop.catalog.choices import Form, Parameter
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.version import ENGINE_VERSION
from dontstop.jobs.definition import Definition
from dontstop.jobs.store import SavedTest
from dontstop.ui import parts
from dontstop.ui.preparation import NOTCHES, PASSES, Preparation, prepare, stakes_between
from dontstop.ui.session import Session

STATES = {
    "waiting": "En attente",
    "running": "En cours",
    "paused": "En pause",
    "stopped": "Arrêté",
    "finished": "Terminé",
}
PRECISION = {
    1: "un premier aperçu, avec de larges marges",
    10: "une idée générale",
    100: "une précision adaptée à la comparaison",
    1000: "la meilleure précision, mais dix fois plus longue",
}
LONG = 600
"""Seconds beyond which a test is said to be long."""
SHOWN_TESTS = 25
"""Tests that are over, in the list « Calculs ». The user can ask for as many older ones."""
FOLLOWED_TESTS = 200
"""Latest tests that are watched each second. An older one only moves from the queue."""
FIRST_STAKES = (110, 330, 110)


def layout(session: Session, key: str | None, prepared=None, **_) -> list:
    """Build the screen for a game."""
    game = session.catalog.game(key) if key else None
    title = "Tester des réglages" + (f" : {game.name}" if game else "")
    jobs = html.Section(
        [
            html.Div(id="replay"),
            html.H3("Calculs"),
            html.Div(id="jobs", className="stack"),
            dcc.Store(id="replayed"),
            dcc.Store(id="jobs-shown", data=SHOWN_TESTS),
        ],
        id=parts.JOBS_LIST,
        className="stack",
    )
    if session.loading:
        loading = html.P("Chargement des jeux et des modèles…", role="status")
        return [html.H1("Tester des réglages"), loading, jobs]
    if game is None:
        text = "Le fichier de ce jeu a été retiré, ou ne se charge plus. Ses résultats restent "
        return [
            html.H1("Tester des réglages"),
            parts.empty(
                "Ce jeu ne peut plus être testé",
                f"{text} consultables.",
                dcc.Link("Voir ses résultats", href="/comparer", className="main"),
            ),
            jobs,
        ]
    version = session.history(game.key)
    if version is None:
        text = "L'historique de ce jeu est nécessaire pour tester des réglages."
        return [html.H1(title), html.P(text), jobs]
    listed = session.kept_list(prepared, game.key)
    chosen = _prepared_list(session, game, listed) if listed else _choices(session, game)
    return [
        html.Div(
            [
                html.H1(title),
                html.P(
                    [
                        "Cochez toutes les valeurs à essayer. L'appli teste chaque ",
                        parts.term("Réglage", "réglage"),
                        " de la même façon : même mise, même nombre d'essais, tout l'historique.",
                    ]
                ),
            ],
            className="stack",
        ),
        html.Div(
            [
                html.Div(chosen, className="wide"),
                html.Aside(
                    [
                        html.Section(
                            [
                                html.Div(id="summary", role="status", className="stack"),
                                html.Button(
                                    "Lancer le test", id="launch", className="main", disabled=True
                                ),
                                html.P(id="launched", role="status"),
                            ],
                            className="panel",
                        ),
                        jobs,
                    ]
                ),
            ],
            className="columns",
        ),
    ]


# Ticked values


def _line(parameter: Parameter, scope: str, heading=html.H3) -> html.Fieldset:
    """One option on its own line, with everything that can be ticked."""
    identity = {"scope": scope, "key": parameter.key}
    values = [(value.key, value.label, value.unavailable) for value in parameter.values]
    boxes = parts.ticks({"type": "tick", **identity}, values, parameter.checked, scope != "game")
    boxes.persistence, boxes.persistence_type = scope, "session"
    name = (
        html.Legend(parameter.label)
        if heading is html.H3
        else html.Legend(html.H4(parameter.label))
    )
    every = html.Button(
        "Tout cocher",
        id={"type": "all", **identity},
        className="quiet",
        **{"aria-label": f"Tout cocher ou tout décocher : {parameter.label}"},
    )
    helped = [html.P(parameter.help, className="note")] if parameter.help else []
    return html.Fieldset(
        [name, *helped, html.Div([boxes, every], className="row")],
        id={"type": "line", **identity},
        className="stack",
    )


def _choices(session: Session, game: Game) -> list:
    """Options of the game, then the model and its own parameters, then stakes and passes."""
    models = session.models()
    able = [model for model in models if model.supports(game) is None]
    unable = [model for model in models if model not in able]
    first = next((model.key for model in able if model.key == "random"), None)
    picker = dcc.RadioItems(
        id="model",
        options=[
            {
                "label": html.Span([html.Strong(model.name), html.Br(), html.Small(model.help)]),
                "value": model.key,
            }
            for model in able
        ],
        value=first or (able[0].key if able else None),
        className="boxes model",
        persistence=game.key,
        persistence_type="session",
    )
    blocks = [
        html.Div(
            [
                html.Div(
                    [_line(line, f"model:{model.key}", html.H4) for line in model.parameters(game)],
                    className="stack",
                ),
                _typed_tickets() if model.typed_tickets else None,
            ],
            id={"type": "model-block", "key": model.key},
            className="stack",
        )
        for model in able
    ]
    return [
        html.H2("Sur le bulletin", className="ruled"),
        *(_line(line, "game") for line in game.parameters()),
        html.H2("Le modèle de prédiction", className="ruled"),
        html.P(
            [
                "Le ",
                parts.term("Modèle", "modèle"),
                " choisit les numéros des grilles. Ses paramètres ne sont pas des options du "
                "bulletin.",
            ]
        ),
        picker,
        *(
            html.P(
                f"{model.name} : incompatible avec ce jeu. {model.supports(game)}",
                className="note",
            )
            for model in unable
        ),
        *blocks,
        dcc.Store(id="typed", data=_last_typed(session, game), storage_type="memory"),
        dcc.Store(id="form"),
        html.H2("Mise et nombre d'essais", className="ruled"),
        _stakes(),
        _passes(),
    ]


def _stakes() -> html.Fieldset:
    places = [NOTCHES.index(stake) for stake in FIRST_STAKES]
    amounts = [f"{french.number(stake)} €" for stake in NOTCHES]
    marks = {
        NOTCHES.index(stake): amounts[NOTCHES.index(stake)] for stake in (10, 500, 1000, 10_000)
    }
    common = {"min": 0, "max": len(NOTCHES) - 1, "step": 1, "allow_direct_input": False}
    common |= {"persistence": "stakes", "persistence_type": "session", "updatemode": "drag"}
    return html.Fieldset(
        [
            html.Legend("Mise par essai"),
            html.P(id="stake-list", role="status"),
            parts.slider(
                dcc.RangeSlider(id="stakes", value=places[:2], marks=marks, **common),
                ["Mise la plus basse", "Mise la plus haute"],
                amounts,
            ),
            html.P(id="step-text"),
            parts.slider(
                dcc.Slider(id="step", value=places[2], marks=None, **common),
                ["Pas entre deux mises"],
                amounts,
            ),
        ],
        className="stack",
    )


def _passes() -> html.Fieldset:
    labels = [french.count(count, "passage") for count in PASSES]
    return html.Fieldset(
        [
            html.Legend("Passages"),
            html.P(id="passes-text", role="status"),
            parts.slider(
                dcc.Slider(
                    id="passes",
                    min=0,
                    max=len(PASSES) - 1,
                    step=1,
                    value=2,
                    marks={place: french.number(count) for place, count in enumerate(PASSES)},
                    allow_direct_input=False,
                    persistence="passes",
                    persistence_type="session",
                ),
                ["Nombre de passages"],
                labels,
            ),
        ],
        className="stack",
    )


# Tickets typed by the user


def _last_typed(session: Session, game: Game) -> dict:
    """Tickets that were being typed, or those of the last test that had some."""
    if game.key in session.typed:
        return session.typed[game.key]
    for test in session.tests.all(game.key):
        if test.kind == "test" and test.definition.typed:
            return {
                form: [list(each) for each in some] for form, some in test.definition.typed.items()
            }
    return {}


def _typed_tickets() -> html.Div:
    return html.Div(
        [
            html.H4("Mes grilles"),
            html.P(
                "Elles sont jouées à chaque tirage, toujours les mêmes. Il en faut autant que le "
                "réglage jouable qui en joue le plus par tirage.",
                className="note",
            ),
            html.Div(id="forms", className="row"),
            html.Div(id="draft", className="stack"),
            html.Div(id="typed-list", className="stack"),
        ],
        className="stack",
    )


def form_name(form: Form, simple: bool = False) -> str:
    """Name a form of ticket from its pools."""
    if simple:
        return "Grille simple"
    counted = []
    for pool, count in zip(form.pools, form.counts, strict=True):
        label = pool.label[0].lower() + pool.label[1:]
        counted.append(f"{count} {label}")
    return " et ".join(counted)


def ticket_text(form: Form, ticket: list[int]) -> str:
    groups = []
    for place, pool in enumerate(form.pools):
        numbers = " ".join(map(str, ticket[form.columns(place)]))
        groups.append(numbers if place == 0 else f"{pool.label} {numbers}")
    return ", ".join(groups)


def draft_problem(form: Form, draft: list[list[int]], known: list[list[int]]) -> str | None:
    """Say what is to be corrected on the ticket that is being filled in."""
    wait, over = [], []
    for pool, wanted, ticked in zip(form.pools, form.counts, draft, strict=True):
        gap = wanted - len(ticked)
        label = pool.label[0].lower() + pool.label[1:]
        if gap > 0:
            wait.append(f"{gap} en {label}")
        elif gap < 0:
            over.append(f"{-gap} en {label}")
    if over:
        return f"Trop de cases cochées : {' et '.join(over)}."
    if wait:
        return f"Il reste à cocher : {' et '.join(wait)}."
    if sorted_ticket(draft) in [list(ticket) for ticket in known]:
        return "Cette grille est déjà dans votre liste."
    return None


def sorted_ticket(draft: list[list[int]]) -> list[int]:
    return [number for group in draft for number in sorted(group)]


# Lists prepared from the coverage


def _prepared_list(session: Session, game: Game, prepared: dict) -> list:
    pairs = prepared["pairs"]
    options = [_described(line) for line in game.parameters()]
    model = session.catalog.model(prepared["model"])
    lines = [_described(line) for line in model.parameters(game)] if model else []
    names = [
        f"{parts.setting_name(options, setting)} ; {parts.setting_name(lines, parameters)}"
        for setting, parameters in pairs[:500]
    ]
    more = len(pairs) - len(names)
    return [
        html.H2(f"{french.count(len(pairs), 'réglage choisi', 'réglages choisis')}"),
        html.P(
            f"Mise : {french.number(prepared['stake'] // 100)} €. "
            f"{french.count(prepared['passes'], 'passage')}. La mise et le nombre de passages "
            "sont ceux de la vue des réglages à compléter."
        ),
        html.Details(
            [
                html.Summary("Consulter la liste"),
                html.Ul([html.Li(name) for name in names]),
                html.P(f"et {french.number(more)} autres.") if more else None,
            ]
        ),
        html.Button("Renoncer à cette liste et cocher des cases", id="forget", className="second"),
        dcc.Store(id="listed", data=True),
    ]


def _described(line: Parameter) -> dict:
    return {
        "key": line.key,
        "label": line.label,
        "values": [[value.key, value.label, value.in_a_name] for value in line.values],
    }


# What the screen says before a test


def summary(found: Preparation, model: Model, typed: dict) -> list:
    """Say what will be computed, what cannot be, and how long it will take."""
    if found.blank is not None:
        return [
            html.H2("Il manque un choix"),
            html.P(f"Cochez au moins une valeur sur la ligne « {found.blank.label} »."),
        ]
    title = html.H2(french.count(found.settings, "réglage"))
    lines: list = []
    if found.results:
        trials = french.number(found.passes * found.draws)
        lines.append(
            html.P(
                f"{french.count(found.results, 'résultat')} à calculer, avec "
                f"{french.count(len(found.definition.stakes), 'mise')} et {trials} essais par "
                "réglage."
            )
        )
    elif found.explained:
        lines.append(html.P(found.explained))
    else:
        lines.append(html.P("Aucun réglage coché ne peut être joué avec ces mises."))
    reasons = {
        "forbidden": "interdites par le règlement",
        "expensive": "plus chères que la mise",
        "long": "demandant plus de tirages que l'historique n'en compte",
    }
    removed = [
        f"{french.number(count)} {reasons[reason]}"
        for reason, count in found.removed.items()
        if count
    ]
    if removed:
        lines.append(html.P(f"Combinaisons injouables : {', '.join(removed)}.", className="small"))
    if found.partly:
        some = french.count(
            found.partly, "combinaison n'est jouable", "combinaisons ne sont jouables"
        )
        lines.append(html.P(f"{some} qu'à certaines de ces mises.", className="small"))
    left = {key: count for key, count in found.missing(typed).items() if count}
    if left:
        count = french.count(sum(left.values()), "grille")
        lines.append(html.P([html.Strong(f"Encore {count} à saisir"), " avant de lancer le test."]))
    if found.unranked:
        why = (
            "Des grilles saisies sont trop peu nombreuses"
            if model.typed_tickets
            else "Ce test est trop court"
        )
        lines.append(
            html.P(
                [
                    f"{why} pour mesurer les gros gains. Des réglages ne seront pas classés (",
                    parts.term("Marge non fiable", "marge non fiable"),
                    ").",
                ],
                className="small",
            )
        )
    if found.estimate is not None:
        rough = ", durée approximative" if found.estimate.approximate else ""
        lines.append(
            html.P(
                [
                    html.Strong(f"Environ {parts.duration(found.estimate.total)}"),
                    f" sur cette machine{rough}. Premiers résultats en "
                    f"{parts.duration(found.estimate.first)}, puis les marges d'erreur.",
                ]
            )
        )
        if found.estimate.total > LONG:
            text = (
                "C'est un long test. Vous pouvez le mettre en pause, et il reprend où il en était."
            )
            lines.append(html.P(text, className="small"))
    return [title, *lines]


# Tests in the queue, and the others


def running_text(session: Session) -> str:
    """Progress of the current test, for the top of every page."""
    supervisor = session.supervisor
    if supervisor is None:
        return ""
    if supervisor.held:
        return "Des tests attendent votre accord pour reprendre"
    current = supervisor.current
    test = session.tests.get(current) if current else None
    if test is None:
        return ""
    return f"{job_name(test)} : {french.percent(supervisor.progress(test), 0)}"


def job_name(test: SavedTest) -> str:
    """Name a test, or the long calculation of a prediction, which waits in the same queue."""
    return f"Test n° {test.number}" if test.kind == "test" else "Chance d'une prédiction"


def _job(session: Session, test: SavedTest, ahead: SavedTest | None) -> html.Div:
    """One test, with what can be done with it."""
    supervisor, identity = session.supervisor, str(test.id)
    progress = supervisor.progress(test) if supervisor else 0.0
    if test.state == "finished":
        progress = 1.0
    computed = french.count(test.computed, "réglage calculé", "réglages calculés")
    detail = (
        f"{computed} sur {french.number(test.results)}, "
        f"{french.count(test.settled, 'marge')} sur {french.number(test.results)}"
    )
    if test.state == "finished":
        detail = french.count(test.results, "résultat")
    if test.failed:
        detail += f", {french.number(test.failed)} en échec"
    actions = []

    def button(action: str, label: str, style: str = "quiet") -> None:
        identities = {"type": "job", "action": action, "test": identity}
        called = job_name(test)
        name = {"aria-label": f"{label} : {called[0].lower()}{called[1:]}"}
        actions.append(html.Button(label, id=identities, className=style, **name))

    if test.state == "running":
        button("pause", "Mettre en pause")
    if test.can_resume:
        button("resume", "Reprendre")
    if test.state in ("waiting", "running", "paused"):
        button("stop", "Arrêter", "quiet danger")
    if test.computed:
        button("see", "Voir les résultats" if test.kind == "test" else "Voir la prédiction")
    if test.kind == "test" and test.state in ("finished", "stopped"):
        button("replay", "Lancer de nouveau" if test.lost else "Rejouer")
    reason = test.cause
    if test.state == "waiting" and ahead is not None:
        reason = f"Attend que le test n° {ahead.number}, en pause, soit repris ou arrêté."
        if ahead.kind != "test":
            reason = "Attend que la chance d'une prédiction, en pause, soit reprise ou arrêtée."
    names = f"{test.names['game']}, {test.names['model'].lower()}"
    return html.Div(
        [
            html.Div(
                [
                    html.Strong(f"{job_name(test)} : {names}"),
                    html.Span(STATES[test.state]),
                ],
                className="head",
            ),
            html.Div(html.Div(style={"width": f"{progress:.1%}"}), className="bar"),
            html.Span(detail, className="small"),
            html.P(reason, className="small") if reason else None,
            html.P(test.note, className="small") if test.note else None,
            html.Div(actions, className="row"),
        ],
        className="job",
    )


def _moving(session: Session) -> list[tuple]:
    """What can change in the list. The browser keeps it: it must stay short."""
    supervisor, found = session.supervisor, []
    for rank, test in enumerate(session.every_test()):
        if rank < FOLLOWED_TESTS or test.place is not None:
            progress = supervisor.progress(test) if supervisor and test.place else 0
            found.append((test.number, test.state, round(progress, 3), test.settled, test.cause))
    return found


def _jobs(session: Session, most: int = SHOWN_TESTS) -> list:
    # A short calculation is only shown with its prediction.
    tests = [test for test in session.every_test() if test.kind != "brief"]
    if not tests:
        return [html.P("Aucun test pour l'instant.", className="small")]
    queue = sorted((test for test in tests if test.place is not None), key=lambda test: test.place)
    others = [test for test in tests if test.place is None]
    others.sort(key=lambda test: test.created, reverse=True)
    ahead = queue[0] if queue and queue[0].state == "paused" else None
    shown = [_job(session, test, ahead if test is not ahead else None) for test in queue]
    shown += [_job(session, test, None) for test in others[:most]]
    if left := len(others[most:]):
        text = f"Afficher les calculs plus anciens ({french.number(left)})"
        shown.append(html.Button(text, id="more-jobs", className="second"))
    if session.supervisor is not None and session.supervisor.held:
        shown.insert(
            0,
            html.Div(
                [
                    html.P("L'appli a été fermée avant la fin de ces tests. Rien ne reprend seul."),
                    html.Button("Reprendre les tests", id="relaunch", className="main"),
                ],
                className="panel",
            ),
        )
    return shown


def _replay_panel(session: Session, test: SavedTest) -> html.Section:
    """Show what a saved test holds before it is played again."""
    game, model = session.catalog.game(test.game), session.catalog.model(test.model)
    title = html.H3(f"Rejouer le test n° {test.number}")
    close = html.Button("Annuler", id="replay-cancel", className="second")
    if game is None or model is None:
        gone = "Le fichier de son jeu ou de son modèle n'est plus proposé : il ne peut pas l'être."
        return html.Section([title, html.P(gone), close], className="panel ask")
    version = session.histories.get(test.history)
    if test.lost:
        version = session.history(game.key)
    found = prepare(
        session.database,
        game,
        model,
        version,
        session.table(game, version),
        test.definition,
        test.passes,
        session.cores,
    )
    stakes = [stake // 100 for stake in test.definition.stakes]
    period = f"{french.count(version.count, 'tirage')}"
    if game.data_source == "real":
        period += f", jusqu'au {french.long_date(version.last_day)}"
    lines = [
        f"{french.count(found.settings, 'réglage')}, {french.count(found.results, 'résultat')}.",
        f"{_stake_list(stakes)} {french.count(test.passes, 'passage')}, les mêmes qu'alors.",
        f"Historique : {period}.",
    ]
    if found.estimate is not None:
        lines.append(f"Durée estimée : environ {parts.duration(found.estimate.total)}.")
    now = ENGINE_VERSION, game.version, model.fingerprint
    changed = now != (test.engine, test.game_version, test.version)
    return html.Section(
        [
            title,
            *map(html.P, lines),
            parts.problem(
                "Le moteur de calcul, le jeu ou le modèle a changé depuis ce test : les "
                "résultats peuvent différer."
            )
            if changed
            else None,
            html.Div(
                [html.Button("Lancer le calcul", id="replay-confirm", className="main"), close],
                className="row",
            ),
        ],
        className="panel ask",
    )


def _stake_list(stakes: list[int]) -> str:
    """Write the stakes, in full when there are only a few."""
    amounts = [french.number(stake) for stake in stakes]
    if len(amounts) == 1:
        return f"Une seule mise : {amounts[0]} €."
    if len(amounts) > 6:
        return f"{len(amounts)} mises : {', '.join(amounts[:4])}… {amounts[-1]} €."
    return f"{len(amounts)} mises : {french.listing(amounts)} €."


def register(app: Dash, session: Session) -> None:
    """Connect the screen. Each callback reads what is ticked at that moment."""

    def asked(key, model_key, ids, values, stakes, step, passes, typed, prepared):
        """Gather what the screen asks for."""
        game, model = session.catalog.game(key), session.catalog.model(model_key)
        if prepared is not None:
            model = session.catalog.model(prepared["model"])
            pairs = tuple((setting, parameters) for setting, parameters in prepared["pairs"])
            return game, model, Definition((prepared["stake"],), pairs=pairs), prepared["passes"]
        scope = f"model:{model_key}"
        ticked = {"game": {}, scope: {}}
        for identity, value in zip(ids, values, strict=True):
            ticked.setdefault(identity["scope"], {})[identity["key"]] = value or []
        amounts, _ = stakes_between(NOTCHES[stakes[0]], NOTCHES[stakes[1]], NOTCHES[step])
        definition = Definition(
            tuple(amount * 100 for amount in amounts),
            ticked["game"],
            ticked[scope],
            typed=typed if model and model.typed_tickets else {},
        )
        return game, model, definition, PASSES[passes]

    def prepared_for(game: Game, model: Model, definition: Definition, passes: int) -> Preparation:
        version = session.history(game.key)
        table = session.table(game, version)
        return prepare(
            session.database, game, model, version, table, definition, passes, session.cores
        )

    TICKS = {"type": "tick", "scope": ALL, "key": ALL}  # noqa: N806

    @app.callback(
        Output({"type": "line", "scope": ALL, "key": ALL}, "className"),
        Output({"type": "model-block", "key": ALL}, "className"),
        Output({"type": "all", "scope": ALL, "key": ALL}, "children"),
        Input(TICKS, "value"),
        Input("model", "value"),
        State(TICKS, "id"),
        State({"type": "line", "scope": ALL, "key": ALL}, "id"),
        State({"type": "model-block", "key": ALL}, "id"),
        State(TICKS, "options"),
        State("game", "data"),
    )
    def adapt(values, model, ids, lines, blocks, options, key):
        """Show the lines that apply to what is ticked, and the parameters of the model."""
        game = session.catalog.game(key)
        if game is None:
            return no_update, no_update, no_update
        ticked = {
            each["key"]: value or []
            for each, value in zip(ids, values, strict=True)
            if each["scope"] == "game"
        }
        applies = {line.key: line.applies(ticked) for line in game.parameters()}
        shown = [
            "stack" if each["scope"] != "game" or applies.get(each["key"]) else "stack hidden"
            for each in lines
        ]
        full = [
            len(value or []) >= sum(not option["disabled"] for option in some)
            for value, some in zip(values, options, strict=True)
        ]
        return (
            shown,
            ["stack" if each["key"] == model else "stack hidden" for each in blocks],
            ["Tout décocher" if each else "Tout cocher" for each in full],
        )

    @app.callback(
        Output(TICKS, "value"),
        Input({"type": "all", "scope": ALL, "key": ALL}, "n_clicks"),
        State(TICKS, "value"),
        State(TICKS, "options"),
        State(TICKS, "id"),
        prevent_initial_call=True,
    )
    def tick_all(clicks, values, options, ids):
        """Tick or untick a whole line at once."""
        if not any(clicks or []):
            return [no_update] * len(ids)
        asked_for = {key: ctx.triggered_id[key] for key in ("scope", "key")}
        answers = []
        for value, some, each in zip(values, options, ids, strict=True):
            if {key: each[key] for key in ("scope", "key")} != asked_for:
                answers.append(no_update)
                continue
            every = [option["value"] for option in some if not option["disabled"]]
            answers.append([] if len(value or []) >= len(every) else every)
        return answers

    FORM = (  # noqa: N806
        State("game", "data"),
        Input("model", "value"),
        State(TICKS, "id"),
        Input(TICKS, "value"),
        Input("stakes", "value"),
        Input("step", "value"),
        Input("passes", "value"),
        Input("typed", "data"),
    )

    @app.callback(
        Output("summary", "children"),
        Output("launch", "disabled"),
        Output("stake-list", "children"),
        Output("step-text", "children"),
        Output("step", "disabled"),
        Output("passes-text", "children"),
        Output("forms", "children", allow_duplicate=True),
        Output("form", "data"),
        *FORM,
        State("form", "data"),
        prevent_initial_call="initial_duplicate",
    )
    def describe(key, model_key, ids, values, stakes, step, passes, typed, shown):
        """Say what the ticked values would compute, each time something changes."""
        typed = typed or {}
        game, model, definition, count = asked(
            key, model_key, ids, values, stakes, step, passes, typed, None
        )
        if game is None or model is None or session.history(key) is None:
            return (no_update,) * 8
        found = prepared_for(game, model, definition, count)
        amounts = [stake // 100 for stake in definition.stakes]
        lowest, highest = NOTCHES[stakes[0]], NOTCHES[stakes[1]]
        _, used = stakes_between(lowest, highest, NOTCHES[step])
        alone = lowest == highest
        step_text = f"Par pas de {french.number(used)} €."
        if alone:
            step_text = "Une seule mise est testée : le pas ne sert pas."
        elif used != NOTCHES[step]:
            step_text = (
                f"Le pas passe à {french.number(used)} €, le plus petit qui donne au plus 50 mises."
            )
        trials = french.number(count * found.draws)
        passes_text = (
            f"{french.count(count, 'passage')}, soit {trials} essais par réglage : "
            f"{PRECISION[count]}."
        )
        forms, chosen = _forms(found, typed, shown)
        return (
            summary(found, model, typed),
            not found.can_start,
            f"{_stake_list(amounts)} La mise n'est jamais dépassée.",
            step_text,
            alone,
            passes_text,
            forms if model.typed_tickets else no_update,
            chosen,
        )

    def _forms(found: Preparation, typed: dict, shown: str | None) -> tuple[list, str | None]:
        """One button per form of ticket to type, with what is left."""
        left = found.missing(typed)
        if not left:
            text = "Aucun réglage coché ne peut être joué avec ces mises."
            return [html.P(text, className="small")], None
        chosen = shown if shown in left else next((k for k in left if left[k]), next(iter(left)))
        buttons = []
        for key, (form, count) in found.needed.items():
            state = "complet" if not left[key] else f"encore {left[key]} sur {count}"
            name = form_name(form, simple=_is_simple(form, found))
            buttons.append(
                html.Button(
                    [html.Strong(name), html.Small(f"{french.count(count, 'grille')}, {state}")],
                    id={"type": "form", "key": key},
                    className="choice",
                    **parts.pressed(key == chosen),
                )
            )
        return buttons, chosen

    def _is_simple(form: Form, found: Preparation) -> bool:
        """Tell if this is the smallest ticket of the game."""
        return form.width == min(each.width for each in _every_form(found))

    def _every_form(found: Preparation) -> list[Form]:
        game = next(
            game
            for game in session.games()
            if game.largest_form.pools == next(iter(found.needed.values()))[0].pools
        )
        return [game.form(each).form for each in game.every_setting() if game.is_allowed(each)]

    @app.callback(
        Output("form", "data", allow_duplicate=True),
        Output({"type": "form", "key": ALL}, "aria-pressed"),
        Input({"type": "form", "key": ALL}, "n_clicks"),
        State({"type": "form", "key": ALL}, "id"),
        prevent_initial_call=True,
    )
    def choose_form(clicks, ids):
        if not any(clicks or []):
            return no_update, [no_update] * len(ids)
        key = ctx.triggered_id["key"]
        return key, ["true" if each["key"] == key else "false" for each in ids]

    def _needed_form(key: str, form_key: str) -> Form | None:
        game = session.catalog.game(key)
        return Form(game.largest_form.pools, tuple(int(count) for count in form_key.split("+")))

    @app.callback(
        Output("draft", "children"),
        Output("typed-list", "children"),
        Input("form", "data"),
        Input("typed", "data"),
        State("game", "data"),
        State("model", "value"),
    )
    def draw_ticket(form_key, typed, key, model_key):
        """Show an empty ticket to fill in, and those that are already typed."""
        model = session.catalog.model(model_key)
        if not form_key or model is None or not model.typed_tickets:
            return [], []
        form, known = _needed_form(key, form_key), (typed or {}).get(form_key, [])
        pools = [
            html.Div(
                [
                    html.Strong(f"{pool.label} : {wanted} à cocher"),
                    dcc.Checklist(
                        id={"type": "draft", "pool": place},
                        options=[
                            {"label": str(number), "value": number} for number in pool.numbers
                        ],
                        value=[],
                        className="boxes slip" + (" round" if place else ""),
                    ),
                ],
                className="stack",
            )
            for place, (pool, wanted) in enumerate(zip(form.pools, form.counts, strict=True))
        ]
        listed = [
            html.Div(
                [
                    html.Span(f"{place + 1}. {ticket_text(form, ticket)}"),
                    html.Button(
                        "Retirer",
                        id={"type": "drop", "form": form_key, "place": place},
                        className="quiet danger",
                        **{"aria-label": f"Retirer la grille {ticket_text(form, ticket)}"},
                    ),
                ],
                className="row",
            )
            for place, ticket in enumerate(known)
        ]
        paper = html.Div(
            [
                *pools,
                html.Div(
                    [
                        html.Button(
                            "Ajouter cette grille", id="add-ticket", className="main", disabled=True
                        ),
                        html.Span(id="draft-text", role="status", className="small"),
                    ],
                    className="row",
                ),
            ],
            className="paper stack",
        )
        return paper, listed

    @app.callback(
        Output("draft-text", "children"),
        Output("add-ticket", "disabled"),
        Input({"type": "draft", "pool": ALL}, "value"),
        State("form", "data"),
        State("typed", "data"),
        State("game", "data"),
    )
    def check_draft(draft, form_key, typed, key):
        if not draft or not form_key:
            return no_update, no_update
        form = _needed_form(key, form_key)
        wrong = draft_problem(form, draft, (typed or {}).get(form_key, []))
        return wrong or "La grille est complète.", wrong is not None

    @app.callback(
        Output("typed", "data"),
        Input("add-ticket", "n_clicks"),
        Input({"type": "drop", "form": ALL, "place": ALL}, "n_clicks"),
        State({"type": "draft", "pool": ALL}, "value"),
        State("form", "data"),
        State("typed", "data"),
        State("game", "data"),
        prevent_initial_call=True,
    )
    def change_typed(added, dropped, draft, form_key, typed, key):
        """Add the ticket that is filled in, or take one out of the list."""
        typed = {form: list(tickets) for form, tickets in (typed or {}).items()}
        if ctx.triggered_id == "add-ticket" and added:
            known = typed.setdefault(form_key, [])
            if draft_problem(_needed_form(key, form_key), draft, known) is None:
                known.append(sorted_ticket(draft))
            session.typed[key] = typed
            return typed
        if isinstance(ctx.triggered_id, dict) and any(dropped):
            typed[ctx.triggered_id["form"]].pop(ctx.triggered_id["place"])
            session.typed[key] = typed
            return typed
        return no_update

    @app.callback(
        Output("launched", "children"),
        Output("jobs", "data-seen", allow_duplicate=True),
        Input("launch", "n_clicks"),
        *(State(each.component_id, each.component_property, allow_optional=True) for each in FORM),
        State("listed", "data", allow_optional=True),
        State("prepared", "data"),
        prevent_initial_call=True,
    )
    def launch(clicks, key, model, ids, values, stakes, step, passes, typed, listed, prepared):
        if not clicks:
            return no_update, no_update
        exact = session.kept_list(prepared, key) if listed else None
        return _launch(*asked(key, model, ids, values, stakes, step, passes, typed or {}, exact))

    def _launch(game, model, definition, passes, replay_of=None, version=None):
        version = version or session.history(game.key)
        found = prepare(
            session.database,
            game,
            model,
            version,
            session.table(game, version),
            definition,
            passes,
            session.cores,
        )
        if not found.can_start:
            return "Ce test ne peut pas être lancé.", no_update
        test = session.supervisor.launch(game, model, definition, passes, version, replay_of)
        if definition.typed and replay_of is None:
            session.typed.pop(game.key, None)  # the next test starts from these ones
        number = session.tests.get(test).number
        return f"Le test n° {number} est dans la liste des calculs.", ""

    # A list prepared from the coverage

    @app.callback(
        Output("summary", "children", allow_duplicate=True),
        Output("launch", "disabled", allow_duplicate=True),
        Input("listed", "data"),
        State("prepared", "data"),
        State("game", "data"),
        prevent_initial_call="initial_duplicate",
    )
    def describe_list(listed, prepared, key):
        prepared = session.kept_list(prepared, key) if listed else None
        if prepared is None:
            return no_update, no_update
        game, model, definition, count = asked(key, None, [], [], None, None, None, {}, prepared)
        if model is None:
            return [html.P("Ce modèle n'est plus proposé.")], True
        found = prepared_for(game, model, definition, count)
        return summary(found, model, {}), not found.can_start

    @app.callback(
        Output("prepared", "data", allow_duplicate=True),
        Output("page", "children", allow_duplicate=True),
        Input("forget", "n_clicks"),
        State("game", "data"),
        prevent_initial_call=True,
    )
    def forget(clicks, key):
        if not clicks:
            return no_update, no_update
        return None, layout(session, key)

    # Following the tests

    @app.callback(
        Output("jobs", "children"),
        Output("jobs", "data-seen"),
        Input("tick", "n_intervals"),
        Input("jobs", "id"),
        Input("jobs-shown", "data"),
        State("jobs", "data-seen"),
    )
    def follow(_, __, most, seen):
        """Show the tests again when one of them has moved."""
        supervisor = session.supervisor
        state = repr((_moving(session), most, supervisor is not None and supervisor.held))
        if state == seen:
            return no_update, no_update
        return _jobs(session, most), state

    @app.callback(
        Output("jobs-shown", "data"),
        Input("more-jobs", "n_clicks"),
        State("jobs-shown", "data"),
        prevent_initial_call=True,
    )
    def show_older_tests(clicks, most):
        return most + SHOWN_TESTS if clicks else no_update

    @app.callback(
        Output("jobs", "data-seen", allow_duplicate=True),
        Output("replayed", "data"),
        Output("url", "pathname"),
        Output("url", "search"),
        Output("game", "data", allow_duplicate=True),
        Input({"type": "job", "action": ALL, "test": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def act(clicks):
        nothing = (no_update,) * 5
        if not any(clicks or []) or session.supervisor is None:
            return nothing
        action, test = ctx.triggered_id["action"], UUID(ctx.triggered_id["test"])
        if action == "see":
            saved = session.tests.get(test)
            session.choose_game(saved.game)
            if saved.kind != "test":
                return no_update, no_update, "/predire", "", saved.game
            return no_update, no_update, "/comparer", f"?tests={saved.number}", saved.game
        if action == "replay":
            return no_update, str(test), no_update, no_update, no_update
        actions = {
            "pause": session.supervisor.pause,
            "resume": session.supervisor.resume,
            "stop": session.supervisor.stop,
        }
        actions[action](test)
        return "", no_update, no_update, no_update, no_update

    @app.callback(
        Output("jobs", "data-seen", allow_duplicate=True),
        Input("relaunch", "n_clicks"),
        prevent_initial_call=True,
    )
    def relaunch(clicks):
        if not clicks:
            return no_update
        session.supervisor.relaunch_queue()
        return ""

    @app.callback(Output("replay", "children"), Input("replayed", "data"))
    def show_replay(test):
        if not test:
            return []
        return _replay_panel(session, session.tests.get(UUID(test)))

    @app.callback(
        Output("replayed", "data", allow_duplicate=True),
        Output("launched", "children", allow_duplicate=True),
        Output("jobs", "data-seen", allow_duplicate=True),
        Input("replay-confirm", "n_clicks"),
        State("replayed", "data"),
        prevent_initial_call=True,
    )
    def replay(clicks, test):
        """Play a saved test again, with the same passes and, if it can, the same history."""
        if not clicks or not test:
            return no_update, no_update, no_update
        saved = session.tests.get(UUID(test))
        game, model = session.catalog.game(saved.game), session.catalog.model(saved.model)
        version = None if saved.lost else session.histories.get(saved.history)
        text, seen = _launch(
            game, model, saved.definition, saved.passes, None if saved.lost else saved.id, version
        )
        return None, text, seen

    @app.callback(
        Output("replayed", "data", allow_duplicate=True),
        Input("replay-cancel", "n_clicks"),
        prevent_initial_call=True,
    )
    def cancel(clicks):
        return None if clicks else no_update
