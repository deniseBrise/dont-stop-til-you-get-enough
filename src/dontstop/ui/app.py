"""The local web app: its frame, and what it accepts to answer."""

import logging
import socket
from functools import wraps
from urllib.parse import parse_qs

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
    set_props,
)
from dash.development.base_component import Component
from flask import abort, request, send_from_directory
from werkzeug.serving import make_server

from dontstop import french
from dontstop.evaluation.calls import CallError
from dontstop.ui import banner, compare, coverage, data, help_page, parts, predict, tester
from dontstop.ui.session import Session

log = logging.getLogger(__name__)

TITLE = "DON’T STOP ’TIL YOU GET ENOUGH"
PAGES = (
    ("/tester", "Tester", tester),
    ("/comparer", "Comparer", compare),
    ("/predire", "Prédire", predict),
    ("/aide", "Aide", help_page),
)
VIEWS = {"/comparer/donnees": data, "/comparer/completer": coverage}
"""Other views of the screen « Comparer »."""
WITH_GAMES = (tester, compare, predict, data, coverage)

UNEXPECTED = "Cette action a rencontré une erreur imprévue. Le détail est dans le journal : {log}"


def typeset_children(value):
    """Give the texts of a component, and of everything in it, the spaces of French."""
    if isinstance(value, str):
        return french.typeset(value)
    if isinstance(value, list | tuple):
        return [typeset_children(each) for each in value]
    if isinstance(value, Component) and getattr(value, "children", None) is not None:
        value.children = typeset_children(value.children)
    return value


class App(Dash):
    """Typesets what the callbacks show, so that no screen has to think about it."""

    def callback(self, *arguments, **options):
        places = [each for each in arguments if isinstance(each, Output)]
        register = super().callback(*arguments, **options)

        def connect(function):
            @wraps(function)
            def answer(*values):
                found = function(*values)
                if len(places) == 1:
                    return _typeset_one(places[0], found)
                return tuple(map(_typeset_one, places, found))

            return register(answer)

        return connect


def _typeset_one(place: Output, value):
    return typeset_children(value) if place.component_property == "children" else value


def create_app(session: Session) -> Dash:
    app = App(
        __name__,
        title="Don’t stop ’til you get enough",
        update_title=None,
        suppress_callback_exceptions=True,
        on_error=lambda error: _unexpected(session, error),
    )
    app.layout = _layout
    protect(app.server)

    @app.server.get("/logo/<game>")
    def logo(game: str):
        found = session.catalog.game(game)
        file = session.updater.logo(found) if session.ready.is_set() and found else None
        if file is None:
            abort(404)
        answer = send_from_directory(file.parent, file.name)
        # An image never runs any code, even if it is opened by itself.
        answer.headers["Content-Security-Policy"] = "sandbox; default-src 'none'"
        return answer

    _frame_callbacks(app, session)
    banner.register(app, session)
    for module in (*(page for _, _, page in PAGES), *VIEWS.values()):
        module.register(app, session)
    return app


def _unexpected(session: Session, error: Exception) -> None:
    """Write the detail in the log, and a plain sentence on the screen.

    A game or a model that fails is named: the others can still be used.
    """
    log.error("a callback failed", exc_info=error)
    text = UNEXPECTED.format(log=session.folder.log)
    if isinstance(error, CallError):
        text = f"{error} Ce qui est enregistré n'a pas changé. Le détail est dans le journal : "
        text += str(session.folder.log)
    set_props("unexpected", {"children": french.typeset(text)})


def protect(server) -> None:
    """Refuse the requests that do not come from the interface itself.

    Another site, open in the same browser, could otherwise drive the app, even through a
    domain name that leads to this computer.
    """

    @server.before_request
    def check():
        host = request.headers.get("Host", "")
        port = request.environ.get("SERVER_PORT")
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            abort(403)
        if request.headers.get("Origin", f"http://{host}") != f"http://{host}":
            abort(403)
        if request.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none"):
            abort(403)

    @server.after_request
    def add_headers(answer):
        answer.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
        answer.headers["X-Content-Type-Options"] = "nosniff"
        answer.headers["Referrer-Policy"] = "no-referrer"
        return answer


def serve(app: Dash, port: int = 0):
    """Listen on this computer only, on a free port by default.

    The port is taken here because Werkzeug ends the program when it cannot have it, and
    could share it with another program on Windows. Raises OSError instead.
    """
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    with socket.create_server(("127.0.0.1", port)) as place:
        return make_server("127.0.0.1", port, app.server, threaded=True, fd=place.fileno())


# The frame around every screen


def _layout() -> html.Div:
    """The same for every page. It is read with a GET, so it must not change anything."""
    return html.Div(
        [
            dcc.Location(id="url", refresh=False),
            dcc.Interval(id="tick", interval=1000),
            dcc.Interval(id="slow-tick", interval=15_000),
            dcc.Store(id="game"),
            dcc.Store(id="history"),
            dcc.Store(id="ready", data=False),
            dcc.Store(id="prepared", storage_type="session"),
            html.Header(
                [
                    html.A(
                        [html.Img(src="/assets/logo.svg", alt="", width=58), html.Strong(TITLE)],
                        href="/tester",
                        className="brand",
                    ),
                    html.Nav(id="menu", **{"aria-label": "Navigation principale"}),
                    html.Div(id="status", role="status"),
                    html.Button("Quitter", id="quit", className="quiet"),
                ]
            ),
            html.P(id="unexpected", className="problem", role="alert"),
            html.Div(
                [
                    html.Nav(id="games", className="games", **{"aria-label": "Jeu affiché"}),
                    html.Main([html.Div(id="banner"), html.Div(id="page")]),
                ],
                id="shell",
                className="shell",
            ),
            html.Footer(id="footer"),
        ],
        id="app",
    )


def page_of(path: str | None):
    """Return the module of an address. The first page is the screen « Tester »."""
    path = (path or "/").rstrip("/")
    for address, _, module in PAGES:
        if path == address:
            return module
    return VIEWS.get(path, tester)


def _frame_callbacks(app: Dash, session: Session) -> None:
    app.clientside_callback(
        ClientsideFunction("frame", "follow"),
        Output("app", "data-path"),
        Input("url", "pathname"),
        Input("url", "hash"),
        Input("page", "children"),
    )

    @app.callback(Output("unexpected", "children"), Input("url", "pathname"), Input("game", "data"))
    def forget_the_last_error(*_):
        return ""

    @app.callback(Output("menu", "children"), Input("url", "pathname"))
    def menu(path):
        shown = page_of(path)
        shown = compare if shown in VIEWS.values() else shown
        return [
            dcc.Link(name, href=address, **({"aria-current": "page"} if module is shown else {}))
            if module is not shown
            else html.A(name, href=address, **{"aria-current": "page"})
            for address, name, module in PAGES
        ]

    @app.callback(
        Output("ready", "data"),
        Output("game", "data"),
        Output("page", "children", allow_duplicate=True),
        Input("tick", "n_intervals"),
        State("ready", "data"),
        prevent_initial_call="initial_duplicate",
    )
    def wait_for_the_data(_, ready):
        """Show how the opening goes, then let the screens appear."""
        if ready == "all":
            return no_update, no_update, no_update
        if session.ready.is_set():
            # Results can be read before the games and the models are loaded.
            state = "data" if session.loading else "all"
            if state == ready:
                return no_update, no_update, no_update
            return state, session.current_game(), no_update
        if session.problem:
            return no_update, no_update, parts.empty("Vos données", session.problem)
        done, total = session.conversion
        text = "Ouverture de vos données…"
        if total:
            text = f"Conversion de vos données à la nouvelle version : {done} sur {total}."
        return no_update, no_update, html.P(text, role="status")

    @app.callback(
        Output("page", "children"),
        Output("shell", "className"),
        Input("url", "pathname"),
        Input("url", "search"),
        Input("ready", "data"),
        Input("game", "data"),
        Input("history", "data"),
        State("prepared", "data"),
    )
    def page(path, search, ready, game, _, prepared):
        if not ready:
            return no_update, no_update
        module = page_of(path)
        # The help is the same for every game.
        if ctx.triggered_id in ("game", "history") and module not in WITH_GAMES:
            return no_update, no_update
        asked = {name: values[0] for name, values in parse_qs((search or "")[1:]).items()}
        content = module.layout(session, game, asked=asked, prepared=prepared)
        return content, "shell" if module in WITH_GAMES else "shell alone"

    @app.callback(
        Output("games", "children"),
        Output("games", "data-seen"),
        Input("game", "data"),
        Input("ready", "data"),
        Input("tick", "n_intervals"),
        State("games", "data-seen"),
    )
    def games(chosen, ready, _, seen):
        if not ready:
            return no_update, no_update
        errand = session.errand
        described = [_describe_game(session, game) for game in session.games()]
        described += [
            (key, name, "fichier retiré ou illisible", False)
            for key, name in session.gone_games().items()
        ]
        state = repr((described, chosen, session.loading, errand and errand.running))
        if state == seen:
            return no_update, no_update
        if session.loading:
            return [html.P("Chargement des jeux…", role="status")], state
        buttons = [_game_button(*each, chosen) for each in described]
        problems = [
            parts.problem(f"{french.listing(list(each.files))} : {each.message}.")
            for each in session.catalog.found.problems
        ]
        return [*buttons, *problems], state

    @app.callback(
        Output("game", "data", allow_duplicate=True),
        Input({"type": "game", "key": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def choose(clicks):
        if not any(clicks):
            return no_update
        key = ctx.triggered_id["key"]
        session.choose_game(key)
        return key

    @app.callback(
        Output("status", "children"),
        Output("status", "data-seen"),
        Input("tick", "n_intervals"),
        State("status", "data-seen"),
    )
    def status(_, seen):
        if not session.ready.is_set():
            return no_update, no_update
        compare.prepare(session)
        text = tester.running_text(session)
        if text == seen:
            return no_update, no_update
        return dcc.Link(text, href=f"/tester#{parts.JOBS_LIST}") if text else "", text

    @app.callback(
        Output("footer", "children"),
        Output("footer", "className"),
        Input("slow-tick", "n_intervals"),
        Input("url", "pathname"),
    )
    def footer(*_):
        return disk_text(session.folder.size(), session.folder.free())

    @app.callback(Output("app", "children"), Input("quit", "n_clicks"), prevent_initial_call=True)
    def leave(clicks):
        if not clicks:
            return no_update
        session.quit_requested.set()
        return html.Main(
            [
                html.H1("L'appli est fermée"),
                html.P(
                    "Le calcul en cours est en pause : vous le reprendrez au prochain "
                    "démarrage. Vous pouvez fermer cet onglet."
                ),
            ],
            className="closed",
        )


def _describe_game(session: Session, game) -> tuple[str, str, str, bool]:
    version = session.history(game.key)
    draws = french.count(version.count, "tirage") if version else "pas encore d'historique"
    if game.data_source == "generated":
        draws += ", données générées"
    return game.key, game.name, draws, session.updater.logo(game) is not None


def _game_button(key: str, name: str, about: str, logo: bool, chosen: str | None) -> html.Button:
    shown = html.Strong(name)
    if logo:
        shown = html.Img(src=f"/logo/{key}", alt=name, width=144)
    return html.Button(
        [shown, html.Span(about)],
        id={"type": "game", "key": key},
        className="game",
        **parts.pressed(key == chosen),
    )


def disk_text(used: int, free: int) -> tuple[str, str]:
    """Text of the footer, and its style: red once the data take as much as what is left."""
    text = f"Données : {parts.size(used)} sur {parts.size(free)} libres"
    if used >= free:
        return f"{text}, disque bientôt plein", "full"
    return text, ""
