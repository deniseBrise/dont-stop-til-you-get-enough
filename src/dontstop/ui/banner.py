"""The history of the chosen game: what it holds, and how to get or update it."""

import base64
import binascii
from datetime import date
from uuid import UUID

from dash import ALL, Dash, Input, Output, State, ctx, dcc, html, no_update

from dontstop import french
from dontstop.catalog.game import Game, HistoryFile
from dontstop.history.calendar import PARIS
from dontstop.history.reading import HistoryError
from dontstop.history.store import HistoryVersion
from dontstop.history.update import Proposal, Question, Report
from dontstop.ui import parts
from dontstop.ui.session import Session


def register(app: Dash, session: Session) -> None:
    @app.callback(
        Output("banner", "children"),
        Output("banner", "data-seen"),
        Output("history", "data"),
        Input("game", "data"),
        Input("ready", "data"),
        Input("url", "pathname"),
        Input("tick", "n_intervals"),
        State("banner", "data-seen"),
        State("history", "data"),
    )
    def show(key, ready, path, _, seen, known):
        """Show the history again when something has changed, and only then."""
        game = session.catalog.game(key) if ready else None
        if game is None or path == "/aide":
            return ([], "", no_update) if seen else (no_update, no_update, no_update)
        errand = session.errand
        version = session.history(key)
        proposal = session.updater.proposal(game, session.clock())
        questions = session.updater.questions(key)
        latest = str(version.id) if version else ""
        ended = errand and errand.game == key and not errand.running
        state = repr(
            (key, latest, proposal, questions, id(errand), errand and errand.running, ended)
        )
        if state == seen:
            return no_update, no_update, no_update
        content = _content(session, game, version, proposal, questions)
        return html.Div(content), state, latest if latest != known else no_update

    @app.callback(
        Output("banner", "data-seen", allow_duplicate=True),
        Input({"type": "history", "action": ALL}, "n_clicks"),
        State("game", "data"),
        prevent_initial_call=True,
    )
    def act(clicks, key):
        """Nothing leaves this computer before one of these buttons is used."""
        game = session.catalog.game(key)
        if not any(clicks) or game is None:
            return no_update
        action = ctx.triggered_id["action"]
        if action == "download":
            session.download(game)
        elif action == "generate":
            session.generate(game)
        elif action == "close":
            session.errand = None
        return ""

    @app.callback(
        Output("banner", "data-seen", allow_duplicate=True),
        Input("import", "contents"),
        State("import", "filename"),
        State("game", "data"),
        prevent_initial_call=True,
    )
    def import_file(contents, name, key):
        game = session.catalog.game(key)
        if not contents or game is None:
            return no_update

        def action() -> Report:
            try:
                content = base64.b64decode(contents.partition(",")[2], validate=True)
            except binascii.Error as error:
                raise HistoryError("Ce fichier n'a pas pu être lu.") from error
            file = HistoryFile(name or "fichier", content)
            return session.updater.import_file(game, file, session.clock())

        session.run_errand(game, "Lecture du fichier…", action)
        return ""

    @app.callback(
        Output("banner", "data-seen", allow_duplicate=True),
        Input({"type": "answer", "question": ALL, "follow": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def answer(clicks):
        if not any(clicks):
            return no_update
        asked = ctx.triggered_id
        session.updater.answer(UUID(asked["question"]), asked["follow"] == 1, session.clock())
        return ""


def _content(
    session: Session,
    game: Game,
    version: HistoryVersion | None,
    proposal: Proposal | None,
    questions: list[Question],
) -> list:
    errand = session.errand
    mine = errand is not None and errand.game == game.key
    shown: list = []
    if mine and errand.running:
        return [html.P(errand.label, role="status", className="panel")]
    if mine and errand.problem:
        shown.append(html.Div([parts.problem(errand.problem), _button("close", "Fermer", "quiet")]))
    if mine and errand.report is not None:
        shown.append(_report(game, errand.report))
    if questions:
        shown.append(_questions(questions))
    if version is None:
        shown.append(_first_history(game))
        return shown
    if proposal is not None:
        shown.append(_proposal(game, proposal, mine and errand.problem))
    shown.append(_about(session, game, version))
    return shown


def _button(action: str, label: str, style: str = "main") -> html.Button:
    return html.Button(label, id={"type": "history", "action": action}, className=style)


def _import() -> dcc.Upload:
    return dcc.Upload(
        html.Button("Importer un fichier", className="second"),
        id="import",
        multiple=False,
        max_size=20 * 1024 * 1024,
    )


def _first_history(game: Game) -> html.Section:
    """Say where the draws come from, before asking for them."""
    if game.data_source == "generated":
        return parts.empty(
            f"Il faut d'abord créer les tirages : {game.name}",
            "Les tirages de ce jeu ne sont pas réels : l'appli les crée elle-même, à partir "
            "d'une graine qu'elle garde.",
            _button("generate", "Créer les tirages"),
        )
    return parts.empty(
        f"Il faut d'abord l'historique du jeu : {game.name}",
        [
            "Il vient du site officiel : ",
            html.A(game.source_page, href=game.source_page, target="_blank", rel="noreferrer"),
            f". Le fichier pèse environ {french.number(max(1, game.source_size // 1000))} Ko. "
            "Rien n'est téléchargé sans votre accord.",
        ],
        _button("download", "Télécharger l'historique"),
        _import(),
    )


def _proposal(game: Game, proposal: Proposal, failed: bool) -> html.Section:
    sentences = []
    if proposal.draw is not None:
        sentences.append(
            f"Un tirage a eu lieu le {french.long_date(proposal.draw)}, après le dernier que "
            "vous avez."
        )
    for missing in proposal.missing:
        sentences.append(
            f"Il manque les tirages du {french.long_date(missing.first)} au "
            f"{french.long_date(missing.last)}, car le fichier {missing.file} a été refusé. Les "
            "résultats n'en tiennent pas compte."
        )
    actions = [_button("download", f"Mettre à jour : {game.name}")]
    if failed:
        actions.append(_import())
    return html.Section(
        [html.P(" ".join(sentences)), html.Div(actions, className="row")], className="panel"
    )


def _about(session: Session, game: Game, version: HistoryVersion) -> html.Details:
    """What the history holds, with the means to update it at any time."""
    draws = french.count(version.count, "tirage")
    if game.data_source == "generated":
        return html.Details(
            [html.Summary(f"Historique : {draws}, données générées")], className="small"
        )
    period = f"du {french.long_date(version.first_day)} au {french.long_date(version.last_day)}"
    updated = session.updater.last_update(game.key)
    lines = []
    if updated is not None:
        moment = french.moment(updated.astimezone(PARIS))
        lines.append(html.P(f"Dernière mise à jour le {moment}."))
    return html.Details(
        [
            html.Summary(f"Historique : {draws}, {period}"),
            html.Div(
                [
                    *lines,
                    html.Div(
                        [_button("download", f"Mettre à jour : {game.name}", "second"), _import()],
                        className="row",
                    ),
                ],
                className="stack",
            ),
        ],
        className="small",
    )


def _days(days: list[date]) -> str:
    """List a few dates, and count the others."""
    shown = [french.long_date(day) for day in days[:5]]
    if len(days) > 5:
        shown.append(french.count(len(days) - 5, "autre"))
    return french.listing(shown)


def _report(game: Game, report: Report) -> html.Section:
    """Tell what an update has just done."""
    version, lines = report.version, []
    if version is not None and game.data_source == "generated":
        lines.append(f"{french.count(version.count, 'tirage créé', 'tirages créés')}.")
    elif version is not None:
        added = french.count(report.added, "tirage ajouté", "tirages ajoutés")
        lines.append(
            f"{added}. L'historique compte {french.count(version.count, 'tirage')}, du "
            f"{french.long_date(version.first_day)} au {french.long_date(version.last_day)}."
        )
    if report.corrected:
        lines.append(f"Tirages corrigés d'après le fichier : {_days(report.corrected)}.")
    if report.overridden:
        lines.append(
            f"Pour le {_days(report.overridden)}, la valeur gardée jusqu'ici a été remplacée."
        )
    if report.gaps:
        lines.append(f"Il manque les tirages du {_days(report.gaps)}.")
    if report.before:
        ignored = french.count(report.before, "tirage ignoré", "tirages ignorés")
        lines.append(f"{ignored}, car antérieurs au {french.long_date(game.first_date)}.")
    if report.after:
        ignored = french.count(report.after, "tirage ignoré", "tirages ignorés")
        lines.append(
            f"{ignored} : l'appli ne connaît pas encore leurs règles. Installez une version plus "
            "récente."
        )
    for refused in report.refused:
        lines.append(f"Le fichier {refused.file} a été refusé. {refused.reason}")
    return html.Section(
        [*map(html.P, lines), html.Div(_button("close", "Fermer", "quiet"))],
        className="panel",
        role="status",
    )


def _questions(questions: list[Question]) -> html.Section:
    """Ask what to do with known draws that an imported file changes or leaves out."""
    items = []
    for question in questions:
        gone = question.offered is None
        text = (
            "ce tirage connu n'est pas dans le fichier. Faut-il le garder ?"
            if gone
            else "le fichier donne d'autres valeurs que celles que vous avez. Lesquelles garder ?"
        )
        labels = (
            ("Garder le tirage", "Le retirer, comme le fichier")
            if gone
            else ("Garder les miennes", "Prendre celles du fichier")
        )
        buttons = [
            html.Button(
                label,
                id={"type": "answer", "question": str(question.id), "follow": follow},
                className="second",
            )
            for follow, label in enumerate(labels)
        ]
        items.append(
            html.Div(
                [
                    html.P([html.Strong(f"{french.long_date(question.day)} : "), text]),
                    html.Div(buttons, className="row"),
                ],
                className="stack",
            )
        )
    return html.Section([html.H3("Une question sur l'historique"), *items], className="panel ask")
