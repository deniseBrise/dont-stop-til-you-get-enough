"""The help: every word of the app, where the data are, and ways to play left out."""

from dash import Dash, Input, Output, dcc, html

from dontstop.ui import parts
from dontstop.ui.glossary import search
from dontstop.ui.session import Session


def layout(session: Session, game: str | None, **_) -> list:
    return [
        html.Div(
            [
                html.H1("Aide et vocabulaire"),
                html.P(
                    "Dans l'appli, les mots soulignés en pointillés s'expliquent aussi d'un "
                    "clic, là où ils apparaissent."
                ),
            ],
            className="stack",
        ),
        html.Label(
            [
                html.Strong("Chercher un mot"),
                dcc.Input(
                    id="help-search",
                    type="search",
                    placeholder="battu, essai, marge…",
                    className="field",
                    debounce=False,
                ),
            ],
            className="stack",
        ),
        html.Div(_definitions(""), id="help-words", className="stack loose"),
        *_options(session),
        html.Section(
            [
                html.H2("Ce que l'appli fait, et ne fait pas", className="ruled"),
                html.P(
                    "Elle mesure le hasard, elle ne le bat pas. Les tirages sont indépendants : "
                    "un bon résultat passé ne garantit rien, et aucun modèle ne rend un numéro "
                    "plus probable."
                ),
                html.P(
                    [
                        "Vos données sont dans le dossier ",
                        html.Code(str(session.folder.path)),
                        " de cet ordinateur. Rien n'est envoyé. L'appli ne lit que le site "
                        "officiel d'un jeu, quand vous demandez une mise à jour.",
                    ]
                ),
            ],
            className="stack",
        ),
        html.Section(
            [
                html.H2("Jouer reste un jeu", className="ruled"),
                html.P(
                    [
                        "Besoin de parler de votre pratique du jeu ? Joueurs Info Service : ",
                        html.A(
                            "joueurs-info-service.fr",
                            href="https://www.joueurs-info-service.fr",
                            target="_blank",
                            rel="noreferrer",
                        ),
                        ", 09 74 75 13 13 (appel non surtaxé).",
                    ]
                ),
            ],
            className="stack",
        ),
    ]


def _definitions(text: str) -> list:
    found = search(text)
    if not found:
        return [html.P("Aucun mot ne correspond à cette recherche.", className="panel")]
    return [
        html.Section(
            [
                html.H2(title, className="ruled"),
                html.Dl(
                    [
                        html.Div([html.Dt(entry.word), html.Dd(entry.text)], id=entry.key)
                        for entry in entries
                    ]
                ),
            ],
            className="stack",
        )
        for title, entries in found
    ]


def _options(session: Session) -> list:
    """Explain the options of each game, and the ways to play that are not proposed."""
    sections = []
    for game in session.games():
        lines = [
            html.Div([html.Dt(line.label), html.Dd(line.help)])
            for line in game.parameters()
            if line.help
        ]
        sections.append(
            html.Section(
                [
                    html.H2(f"Les options du jeu : {game.name}", className="ruled"),
                    html.Dl(lines),
                    *parts.notes(game, "help", []),
                    *parts.notes(game, "results", []),
                ],
                className="stack",
            )
        )
    return sections


def register(app: Dash, session: Session) -> None:
    @app.callback(
        Output("help-words", "children"),
        Input("help-search", "value"),
        prevent_initial_call=True,
    )
    def filter_words(text):
        return _definitions(text or "")
