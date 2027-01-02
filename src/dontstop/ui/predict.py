"""The screen « Prédire »: the tickets of the next draws, and what the past ones have won."""

import hashlib
import json
import math
from functools import lru_cache
from uuid import UUID

from dash import ALL, Dash, Input, Output, State, ctx, dcc, html, no_update

from dontstop import french
from dontstop.catalog.choices import Form
from dontstop.catalog.game import Game, Match, NextDraw
from dontstop.evaluation.calls import CallError
from dontstop.history.calendar import PARIS
from dontstop.jobs.demand import Demand
from dontstop.jobs.ledger import check_name, checked_grains
from dontstop.jobs.names import describe_parameter
from dontstop.jobs.store import SavedTest
from dontstop.jobs.supervisor import BRIEF, chance_of, count_checks, next_draws
from dontstop.predictions.checks import Checked, Verifier
from dontstop.predictions.known import known_return
from dontstop.predictions.store import Prediction, PredictionStore
from dontstop.predictions.wish import NotPlayableError, Wish, read_wish
from dontstop.ui import parts
from dontstop.ui.compare import OBJECTIVE_NAMES, board_of, standing_of, with_results
from dontstop.ui.results import known, rank_text, setting_names
from dontstop.ui.session import Session

MOST_DRAWS = 10
PAGE = 100
"""Tickets sent to the browser at once."""
OFFERED = 10
"""Settings of the latest ranking that can be chosen without leaving the screen."""
SHOWN_CHECKS = 12


# The chosen setting


def layout(session: Session, key: str | None, asked=None, **_) -> list:
    game = session.catalog.game(key) if key else None
    title = html.H1("Prédire les prochains tirages" + (f" : {game.name}" if game else ""))
    if session.loading:
        return [title, html.P("Chargement des jeux et des modèles…", role="status")]
    if game is None:
        text = "Son fichier a été retiré, ou ne se charge plus. Ses résultats restent consultables."
        link = dcc.Link("Voir ses résultats", href="/comparer", className="main")
        return [title, parts.empty("Ce jeu ne peut plus être prédit", text, link)]
    if game.data_source != "real":
        text = "Ses tirages sont créés par l'appli : il n'y a aucun tirage à venir."
        return [title, parts.empty("Ce jeu ne se prédit pas", text)]
    if session.history(key) is None:
        text = "L'historique de ce jeu est nécessaire pour prédire ses tirages."
        return [title, html.P(text)]
    tests = with_results(session, key)
    if not tests:
        text = "Une prédiction applique un réglage testé. Lancez d'abord un test."
        link = dcc.Link("Tester des réglages", href="/tester", className="main")
        return [title, parts.empty("Aucun réglage testé pour l'instant", text, link)]
    options = _offered(session, key, tests)
    chosen = (asked or {}).get("resultat") or session.database.preference(f"prediction {key}")
    if not chosen or not _exists(session, key, chosen):
        chosen = options[0]["value"]
    if chosen not in [option["value"] for option in options]:
        options.insert(0, _option(session, chosen))
    return [
        html.Section(
            [
                html.Div(
                    [
                        title,
                        html.P(
                            "Tout réglage testé peut servir ici, même mal classé. La prédiction "
                            "l'applique, sans rendre ces numéros plus probables que d'autres."
                        ),
                    ],
                    className="stack",
                ),
                html.Label(
                    [
                        html.Strong("Réglage utilisé"),
                        dcc.Dropdown(
                            id="wish",
                            options=options,
                            value=chosen,
                            clearable=False,
                            optionHeight=60,
                        ),
                    ],
                    className="stack",
                ),
                dcc.Link("Choisir dans le classement", href="/comparer"),
                html.Div(id="wish-about", className="stack", role="status"),
                html.Div(
                    [
                        html.Button(
                            "−",
                            id="fewer",
                            className="second",
                            **{"aria-label": "Un tirage de moins"},
                        ),
                        html.Strong(id="draw-count", className="figure", role="status"),
                        html.Button(
                            "+",
                            id="more-draws",
                            className="second",
                            **{"aria-label": "Un tirage de plus"},
                        ),
                        html.Button("Prédire", id="predict", className="main"),
                    ],
                    className="row",
                    role="group",
                    **{"aria-label": "Nombre de tirages à prédire"},
                ),
            ],
            className="stack",
        ),
        html.Section(id="predicted", className="panel", **{"aria-label": "Grilles à jouer"}),
        html.Section(id="checked", className="stack", **{"aria-label": "Prédictions vérifiées"}),
        dcc.Store(id="count", data=1),
        dcc.Store(id="shown-day"),
        dcc.Store(id="ticket-page", data=0),
        dcc.Store(id="open-check"),
    ]


def _exists(session: Session, game: str, result: str) -> bool:
    """Tell if this is a result of this game: the address can name one of another game."""
    try:
        key = bytes.fromhex(result)
    except ValueError:
        return False
    query = "SELECT 1 FROM results WHERE id = ? AND game = ? AND stake > 0"
    return session.database.one(query, (key, game)) is not None


def _option(session: Session, result: str) -> dict:
    """Name a result by its setting, its model and its stake."""
    row = session.database.one(
        "SELECT test, stake, content, variants.parameters FROM results"
        " JOIN choice_sets ON choice_sets.id = choices JOIN variants ON variants.id = variant"
        " WHERE results.id = ?",
        (bytes.fromhex(result),),
    )
    test = session.tests.get(UUID(bytes=row["test"]))
    choices, parameters = json.loads(row["content"]), json.loads(row["parameters"])
    name, about = setting_names(test.names, choices, parameters)
    return {"label": f"{name}. {about}, {french.euros(row['stake'])}", "value": result}


def _offered(session: Session, key: str, tests: list[SavedTest]) -> list[dict]:
    """The settings already used for predictions, then the best ones of the latest test."""
    used = [each.result.hex() for each in reversed(PredictionStore(session.database).all(key))]
    board, _ = board_of(session, key, [tests[0].number], None, ())
    best = []
    if board is not None and not board.too_many:
        order = standing_of(session, board)[0].order[:OFFERED].tolist()
        best = [board.ids[row].hex() for row in order]
    else:
        row = session.database.one(
            "SELECT id FROM results WHERE test = ? AND state != 'failed' LIMIT 1",
            (tests[0].id.bytes,),
        )
        best = [row["id"].hex()]
    return [_option(session, each) for each in dict.fromkeys([*used[:OFFERED], *best])]


def _about(session: Session, wish: Wish) -> list:
    """Recall the rank of the setting, and what has changed since its test."""
    lines = []
    board, _ = board_of(session, wish.game.key, [wish.test.number], None, ())
    if board is not None and not board.too_many and wish.result in board.ids:
        standing, weights = standing_of(session, board)
        row = board.ids.index(wish.result)
        rank = rank_text(standing, row, standing.uncertain([row])[row])
        size = int((standing.ranks[board.stakes == board.stakes[row]] > 0).sum())
        objective = OBJECTIVE_NAMES[session.objective()[0]]
        place = f"Rang : {rank}"
        if standing.ranks[row]:
            place += f", sur {french.count(size, 'réglage classé', 'réglages classés')}"
        mentions = list(board.mentions(row))
        if board.beaten(weights)[row]:
            mentions.insert(0, "battu")
        said = f" ({', '.join(mentions)})" if mentions else ""
        lines.append(f"{place}, pour l'objectif « {objective} »{said}.")
    if wish.version_changed:
        lines.append(
            f"Ce résultat vient d'une ancienne version du modèle {wish.model.name}. Les grilles "
            "sont produites avec la version installée."
        )
    proposal = session.updater.proposal(wish.game, session.clock())
    if proposal is not None and proposal.draw is not None:
        lines.append(
            f"Un tirage a eu lieu le {french.long_date(proposal.draw)} : mettez d'abord "
            "l'historique à jour, plus haut, pour que le modèle en tienne compte. Sinon, les "
            "prochains tirages sont prédits sans lui."
        )
    return [html.P(line, className="small") for line in lines]


# The tickets


def _form_text(game: Game, form: Form, combinations: int, count: int) -> str:
    """Name the tickets to fill in."""
    if combinations == 1:
        return french.count(count, "grille simple", "grilles simples")
    counted = []
    for pool, wanted in zip(form.pools, form.counts, strict=True):
        label = pool.label[0].lower() + pool.label[1:]
        counted.append(f"{wanted} {label}")
    worth = f"{french.number(combinations)} grilles simples"
    text = (
        f"{french.count(count, 'grille multiple', 'grilles multiples')} de {' et '.join(counted)}"
    )
    return f"{text}, qui {'valent chacune' if count > 1 else 'vaut'} {worth}"


def _slips(game: Game, count: int, cents: int) -> str:
    """Count the slips that the rules need, when a single one is not enough."""
    limits = game.entry_limits
    if limits is None:
        return ""
    slips = max(math.ceil(count / limits.tickets), math.ceil(cents / limits.cents))
    return f", sur au moins {french.number(slips)} bulletins" if slips > 1 else ""


def _slip(form: Form, ticket: list[int]) -> html.Div:
    """Draw a single ticket as a paper slip."""
    drawn = []
    for place, pool in enumerate(form.pools):
        played = ticket[form.columns(place)]
        cells = [
            html.Span(str(number), className="on" if number in played else "")
            for number in pool.numbers
        ]
        text = " ".join(map(str, played))
        drawn.append(
            html.Div(
                [
                    html.Div(
                        cells,
                        className="grid10 round" if place else "grid10",
                        role="img",
                        **{"aria-label": f"{pool.label} : {text}"},
                    ),
                    html.P([html.Strong(f"{pool.label} : "), text]),
                ],
                className="stack",
            )
        )
    return html.Div(drawn, className="paper stack")


def _ticket(
    form: Form, rank: int, ticket: list[int], good=None, gain: int | None = None
) -> html.Li:
    """One line of a list of tickets. `good` holds the right numbers, by pool."""
    cells = [html.Span(str(rank), className="rank")]
    for place, pool in enumerate(form.pools):
        for number in ticket[form.columns(place)]:
            hit = good is not None and number in good.get(pool.key, ())
            kind = "ball" if place == 0 else "extra"
            cells.append(
                html.Span(
                    str(number),
                    className=f"{kind} hit" if hit else kind,
                    title=f"{pool.label}, bon numéro" if hit else pool.label,
                )
            )
    if gain is not None:
        cells.append(html.Strong(french.euros(gain)))
    return html.Li(cells)


def _pages(kind: str, page: int, total: int) -> list:
    """Buttons to go from a page of tickets to the next."""
    if total <= PAGE:
        return []
    first, last = page * PAGE + 1, min(total, (page + 1) * PAGE)
    text = f"Grilles {french.number(first)} à {french.number(last)} sur {french.number(total)}"
    return [
        html.Div(
            [
                html.Strong(text, role="status"),
                html.Button(
                    "Page précédente",
                    id={"type": "ticket-page", "of": kind, "step": -1},
                    className="second",
                    disabled=page == 0,
                ),
                html.Button(
                    "Page suivante",
                    id={"type": "ticket-page", "of": kind, "step": 1},
                    className="second",
                    disabled=last == total,
                ),
            ],
            className="row",
        )
    ]


def _extra_note(form: Form) -> str:
    """Say what the circled numbers of the list are."""
    others = [pool.label for pool in form.pools[1:]]
    return f" {french.listing(others)} : dans un rond." if others else ""


def _day_panel(wish: Wish, draw: NextDraw, prediction: Prediction, page: int) -> list:
    """What to play for one draw, and the tickets."""
    form, game = wish.form, wish.game
    tickets = prediction.tickets
    page = min(page, (len(tickets) - 1) // PAGE)
    cost = wish.cost(draw.day)
    text = _form_text(game, form, wish.combinations, len(tickets))
    closing = draw.deadline.astimezone(PARIS)
    options = [describe_parameter(line) for line in game.parameters()]
    lines = [
        html.H2(french.long_date(draw.day).capitalize()),
        html.P(
            f"{text[0].upper()}{text[1:]}, pour {french.euros(cost)}"
            f"{_slips(game, len(tickets), cost)}. À jouer avant {closing.hour} h "
            f"{closing.minute:02d}, heure de Paris.",
            className="lead",
        ),
        html.P(f"Options : {parts.setting_name(options, wish.setting)}.", className="small"),
    ]
    note = game.unpredictable(wish.setting)
    if note is not None:
        lines.append(html.P(note, className="small"))
    if len(tickets) == 1:
        return [*lines, _slip(form, tickets[0].tolist())]
    shown = tickets[page * PAGE : (page + 1) * PAGE].tolist()
    items = [_ticket(form, page * PAGE + n, each) for n, each in enumerate(shown, start=1)]
    title = f"{french.count(len(tickets), 'grille')}, dans l'ordre du modèle.{_extra_note(form)}"
    paper = [
        html.Strong(title),
        html.Ol(items, className="tickets"),
        *_pages("day", page, len(tickets)),
    ]
    return [*lines, html.Div(paper, className="paper stack")]


# What they cost, pay and win


def _figures(session: Session, wish: Wish, draws: list[NextDraw], asked: bool) -> list:
    """The price, the average return and the chance of winning, over every draw shown."""
    cost = sum(wish.cost(draw.day) for draw in draws)
    chance, text = _chance(session, wish, len(draws), asked)
    over = "" if len(draws) == 1 else f" pour ces {len(draws)} tirages"
    lines = [html.P([html.Strong(french.euros(cost), className="figure"), f" à miser{over}"])]
    back = _return(session, wish, len(draws), chance)
    if back is not None:
        value, half, rough = back
        amount = french.euros(value * cost, 2 if value * cost < 10_000 else 0)
        margin = f" ± {french.euros(half * cost, 2)}" if known(half) else ""
        mention = " (estimation, d'après le résultat testé)" if rough else ""
        lost = french.euros(max(0.0, cost - value * cost), 2 if cost < 10_000 else 0)
        lines.append(
            html.P(
                [
                    html.Strong(amount, className="figure"),
                    f"{margin} reviennent en moyenne{mention}, soit {lost} perdus",
                ]
            )
        )
    lines += text
    lines.append(
        html.P(
            "Ces grilles sont enregistrées. Elles seront vérifiées dès que leur tirage sera dans "
            "l'historique. Aucun modèle ne rend un numéro plus probable qu'un autre.",
            className="small",
        )
    )
    return lines


def _result_of(session: Session, test: SavedTest):
    return session.database.one("SELECT * FROM results WHERE test = ?", (test.id.bytes,))


def _return(
    session: Session, wish: Wish, draws: int, chance
) -> tuple[float, float | None, bool] | None:
    """Average return per euro: exact if the law is known, or taken from the tested result.

    Returns it with its margin, if it is known, and whether it is only an estimate.
    """
    if chance is not None and chance["state"] != "failed":
        return chance["v0"], chance["m0"], False
    if _refusal(session, wish) is not None:
        return None
    exact = _known(session, wish.result, draws, session.history(wish.game.key).id)
    if exact is not None:
        return exact, None, False
    now, test = session.installed(wish.game.key), wish.test
    if (test.engine, test.game_version) != (now.engine, now.game) or wish.version_changed:
        return None
    row = session.database.one("SELECT v0, m0 FROM results WHERE id = ?", (wish.result,))
    return row["v0"], row["m0"], True


@lru_cache(maxsize=32)
def _known(session: Session, result: bytes, draws: int, history: UUID) -> float | None:
    """Work out the exact return once, as the screen asks for it every second."""
    wish = read_wish(session.database, session.catalog, result)
    version = session.histories.get(history)
    planners = chance_of(wish, draws).planners(
        wish.game, wish.model, version.draws, session.table(wish.game, version)
    )
    left = count_checks(session.database, wish.game, wish.model, planners, (0,))
    return known_return(session.database, wish, version, draws, checked=not left)


def _refusal(session: Session, wish: Wish) -> str | None:
    """Tell why the check refused the model for these tickets, if it did."""
    versions = wish.game.key, wish.game.version, wish.model.key, wish.model.fingerprint
    name = check_name(versions, wish.form.key, wish.parameters)
    return checked_grains(session.database, name)[1]


def _chance(session: Session, wish: Wish, draws: int, asked: bool) -> tuple:
    """Find the chance of winning over some draws, or start to work it out."""
    label = "de finir gagnant" + ("" if draws == 1 else f" sur ces {draws} tirages")
    version = session.history(wish.game.key)
    if version.count < draws:
        few = french.count(version.count, "tirage")
        text = f"La chance {label} n'est pas calculée : l'historique ne compte que {few}."
        return None, [html.P(text)]
    test = session.supervisor.find_chance(wish, draws)
    if test is None:
        table = session.table(wish.game, version)
        estimate = session.supervisor.estimate_chance(wish, draws, table)
        if estimate is None:
            return None, [html.P(f"La chance {label} ne peut pas être calculée.")]
        if asked and estimate.total < BRIEF:
            session.supervisor.compute_chance(wish, draws, brief=True)
            return None, [html.P(f"Calcul de la chance {label}…")]
        text = f"Calculer la chance {label} (environ {parts.duration(estimate.total)})"
        return None, [html.Button(text, id="compute-chance", className="second")]
    row = _result_of(session, test)
    if row is None or (row["state"] == "computed" and test.state != "finished"):
        return row, _unfinished(session, test, label, row)
    if row["state"] == "failed":
        return row, [parts.problem(f"La chance {label} n'a pas pu être calculée. {row['cause']}")]
    return row, [_chance_line(row, label)]


def _chance_line(row, label: str) -> html.P:
    """Write a chance with its margin, or what replaces it."""
    half, value = row["m2"], html.Strong(french.percent(row["v2"]), className="figure")
    if known(half):
        return html.P([value, f" ± {french.number(half * 100, 1)} % de chances {label}"])
    why = "marge en attente"
    if row["state"] == "margin_failed":
        why = f"marge impossible à calculer. {row['cause']}"
    return html.P([value, f" de chances {label}, {why}"])


def _unfinished(session: Session, test: SavedTest, label: str, row) -> list:
    """Say where the calculation of a chance is, and how to go on with it."""
    lines = [] if row is None else [_chance_line(row, label)]
    if test.state in ("stopped", "paused"):
        cause = test.cause or "Ce calcul est arrêté."
        again = html.Button("Reprendre le calcul", id="resume-chance", className="second")
        return [*lines, html.P([f"Chance {label} : {cause} ", again])]
    if test.state == "waiting" and test.kind == "chance":
        text = f"Le calcul de la chance {label} attend son tour dans la liste des calculs."
        return [
            *lines,
            html.P([text, " ", dcc.Link("Voir la liste", href=f"/tester#{parts.JOBS_LIST}")]),
        ]
    progress = french.percent(session.supervisor.progress(test), 0)
    return [*lines, html.P(f"Calcul de la chance {label} : {progress}.")]


# Checked predictions


def _numbers(match: Match, labels: dict[str, str]) -> html.P:
    """The numbers of a draw. Those that a ticket got right are marked in its own line."""
    groups = []
    for key, drawn in match.drawn.items():
        good = match.good.get(key, [])
        name = "" if len(match.drawn) == 1 or key == next(iter(match.drawn)) else f"{labels[key]} "
        groups.append(name)
        for number in drawn:
            hit = number in good
            groups += [html.Span(str(number), className="ball hit" if hit else "ball"), " "]
    return html.P([html.Strong(f"{match.label} : "), *groups])


def _merged(matches: list[tuple[Match, ...]]) -> list[Match]:
    """The draws of the day, with every number that at least one ticket got right."""
    found = []
    for same in zip(*matches, strict=True):
        good = {
            key: [number for number in drawn if any(number in each.good[key] for each in same)]
            for key, drawn in same[0].drawn.items()
        }
        found.append(Match(same[0].label, same[0].drawn, good))
    return found


def _check_detail(game: Game, checked: Checked, page: int) -> html.Div:
    """Every ticket of a checked prediction, from the one that won the most."""
    form = Form(game.largest_form.pools, tuple(checked.prediction.play["form"]))
    labels = {pool.key: pool.label for pool in form.pools}
    places = checked.order[page * PAGE : (page + 1) * PAGE]
    every = [checked.matches(game, place) for place in places]
    items = []
    for place, matches in zip(places, every, strict=True):
        ticket = checked.prediction.tickets[place].tolist()
        if len(matches) == 1:
            good = matches[0].good
            items.append(_ticket(form, place + 1, ticket, good, int(checked.gains[place])))
            continue
        # A ticket can play several draws the same day: one line for each.
        for n, match in enumerate(matches):
            gain = int(checked.gains[place]) if n == 0 else None
            line = _ticket(form, place + 1, ticket, match.good, gain)
            line.children.append(html.Small(match.label))
            items.append(line)
    return html.Div(
        [
            *(_numbers(match, labels) for match in _merged(every)),
            html.Ol(items, className="tickets wide-lines"),
            *_pages("check", page, len(checked.order)),
        ],
        className="paper stack",
    )


def _check_row(session: Session, game: Game, checked: Checked, opened: bool, page: int) -> html.Div:
    prediction = checked.prediction
    names = session.tests.get(
        UUID(
            bytes=session.database.one(
                "SELECT test FROM results WHERE id = ?", (prediction.result,)
            )["test"]
        )
    ).names
    name, about = setting_names(names, [prediction.play["setting"]], prediction.play["parameters"])
    count = len(checked.gains)
    won = french.count(checked.winners, "grille gagnante", "grilles gagnantes")
    mentions = []
    if checked.replaced:
        mentions.append("Remplacée : une prédiction plus récente compte à sa place.")
    if checked.corrected_from is not None:
        before = french.euros(checked.corrected_from)
        mentions.append(f"Corrigée : ce tirage, ou son calcul, donnait {before} auparavant.")
    day = french.long_date(prediction.day)
    return html.Article(
        [
            html.Div(
                [
                    html.Div([html.Strong(day), html.Br(), html.Small(f"{name}. {about}")]),
                    html.Span(f"{won} sur {french.number(count)}"),
                    html.Span(f"{french.euros(checked.cost)} misés"),
                    html.Span([html.Strong(french.euros(checked.gain)), " gagnés"]),
                    html.Button(
                        "Masquer les grilles" if opened else "Voir les grilles",
                        id={"type": "open-check", "prediction": str(prediction.id)},
                        className="quiet",
                        **{
                            "aria-expanded": "true" if opened else "false",
                            "aria-label": f"Grilles du {day} : {name}",
                        },
                    ),
                ],
                className="check-row",
            ),
            *(html.P(mention, className="small") for mention in mentions),
            _check_detail(game, checked, page) if opened else None,
        ],
        className="job",
    )


def _excluded(game: Game, every: list[Checked], history) -> str:
    """Name what is handed out when playing, and so cannot be checked."""
    labels = []
    for checked in every:
        sides = game.side_law(checked.prediction.play["setting"], 1, history.draws)
        labels += [side.label for side in sides]
    return french.listing(list(dict.fromkeys(labels))) if labels else ""


def _checked_section(session: Session, game: Game, opened: str | None, page: int) -> list:
    """Predictions whose draw is known, and their total, then those that wait."""
    history = session.history(game.key)
    title = html.H2("Prédictions vérifiées")
    try:
        verifier = Verifier(session.database, game, history)
        every = verifier.check()
        totals = verifier.totals(every)
        excluded = _excluded(game, every, history)
        rows = [
            _check_row(session, game, each, str(each.prediction.id) == opened, page)
            for each in every[:SHOWN_CHECKS]
        ]
    except CallError as error:
        text = f"{error} Les prédictions enregistrées n'ont pas changé."
        return [title, parts.problem(text)]
    shown: list = [title]
    if every:
        gains, stakes = french.euros(totals.gains), french.euros(totals.stakes)
        counted = french.count(totals.count, "prédiction comptée", "prédictions comptées")
        shown += [
            html.P(
                [
                    html.Strong(f"{stakes} misés, {gains} gagnés. "),
                    f"{counted}, pertes comprises. En moyenne, ces grilles rendent "
                    f"{french.euros(totals.expected, 2)}, soit "
                    f"{french.euros(max(0.0, totals.stakes - totals.expected), 2)} perdus.",
                ]
            ),
            html.P(
                f"Sans compter {excluded}, dont les numéros sont attribués au moment de jouer : ni "
                "leur mise, ni leurs gains, ni leur retour.",
                className="small",
            )
            if excluded
            else None,
            html.P(
                [
                    html.Span("12", className="hit"),
                    " Bon numéro : il était dans la grille prédite, et il est sorti.",
                ],
                className="small",
            ),
            *rows,
        ]
        if len(every) > SHOWN_CHECKS:
            more = french.number(len(every) - SHOWN_CHECKS)
            shown.append(html.P(f"Et {more} plus anciennes, comptées dans le total."))
    else:
        shown.append(html.P("Aucune pour l'instant. Une prédiction est vérifiée après son tirage."))
    waiting = verifier.waiting()
    if waiting:
        days = sorted({each.day for each in waiting})
        listed = [french.long_date(day) for day in days[:5]]
        if len(days) > 5:
            listed.append(french.count(len(days) - 5, "autre date", "autres dates"))
        count = french.count(len(waiting), "prédiction attend", "prédictions attendent")
        shown.append(
            html.P(
                f"{count} son tirage : {french.listing(listed)}."
                if len(waiting) == 1
                else f"{count} leur tirage : {french.listing(listed)}."
            )
        )
    return shown


# The screen


def _agreed(session: Session, demand: Demand, count: int) -> bool:
    """Tell if the user has just agreed to the chance of winning that is shown.

    Asking for some draws is an agreement for these draws and this history, and only once:
    looking at other draws, or updating the history, starts nothing.
    """
    now = session.history(demand.wish.game.key).id
    asked_for = demand.count, demand.history.id
    if not demand.over or demand.chance_settled or asked_for != (count, now):
        return False
    demand.chance_settled = True
    return True


def _predicted(session: Session, wish: Wish, count: int, shown: str | None, page: int) -> tuple:
    """Everything about the tickets to play, and the days that can be shown."""
    demand = session.supervisor.demand
    mine = demand is not None and demand.wish.result == wish.result
    draws = next_draws(wish.game, session.clock(), count)
    found = PredictionStore(session.database).coming(wish, [draw.day for draw in draws])
    ready = [draw for draw in draws if draw.day in found]
    lines: list = []
    if mine and not demand.over:
        lines.append(
            html.P(
                [
                    "Le modèle prépare les grilles… ",
                    html.Button("Arrêter", id="cancel-demand", className="quiet danger"),
                ],
                role="status",
            )
        )
    elif mine and demand.state == "failed":
        lines.append(parts.problem(f"{demand.cause} Rien n'est enregistré pour ce tirage."))
    elif mine and demand.state == "stopped":
        lines.append(html.P("La demande a été arrêtée. Les grilles déjà prêtes sont gardées."))
    if len(draws) < count:
        lines.append(html.P(_why_fewer(wish.game, len(draws)), role="status"))
    left = len(draws) - len(ready)
    if ready and left and not (mine and not demand.over):
        text = french.count(
            left, "tirage n'est pas encore prédit", "tirages ne sont pas encore prédits"
        )
        lines.append(html.P(f"{text} : utilisez le bouton « Prédire »."))
    if not ready:
        if not lines and draws:
            first = french.long_date(draws[0].day)
            lines.append(
                html.P(f"Prochain tirage : {first}. Ses grilles ne sont pas encore prédites.")
            )
        return lines, []
    day = next((draw for draw in ready if draw.day.isoformat() == shown), ready[0])
    if len(ready) > 1:
        lines.append(
            html.Div(
                [
                    html.Button(
                        french.long_date(draw.day),
                        id={"type": "shown-day", "day": draw.day.isoformat()},
                        className="pill",
                        **parts.pressed(draw == day),
                    )
                    for draw in ready
                ],
                className="row",
                role="group",
                **{"aria-label": "Tirage affiché"},
            )
        )
    asked = mine and _agreed(session, demand, count)
    lines.append(
        html.Div(
            [
                html.Div(_day_panel(wish, day, found[day.day], page), className="wide stack"),
                html.Div(_figures(session, wish, ready, asked), className="stack figures"),
            ],
            className="columns",
        )
    )
    return lines, ready


def _why_fewer(game: Game, count: int) -> str:
    """Say why there are fewer draws than asked for."""
    if game.rules_end is None:
        return "Le jeu n'annonce pas d'autre tirage."
    end = french.long_date(game.rules_end)
    left = "Un seul tirage peut être prédit"
    if count != 1:
        left = f"Seuls {count} tirages peuvent être prédits" if count else "Aucun tirage à prédire"
    return f"{left} : l'appli ne connaît pas les règles du jeu après le {end}."


def register(app: Dash, session: Session) -> None:
    def wish_of(result: str | None) -> Wish:
        return read_wish(session.database, session.catalog, bytes.fromhex(result))

    @app.callback(
        Output("count", "data"),
        Output("draw-count", "children"),
        Output("fewer", "disabled"),
        Output("more-draws", "disabled"),
        Output("predict", "children"),
        Input("fewer", "n_clicks"),
        Input("more-draws", "n_clicks"),
        State("count", "data"),
    )
    def step(_, __, count):
        """Choose how many draws to predict, from 1 to 10."""
        count += {"fewer": -1, "more-draws": 1}.get(ctx.triggered_id, 0)
        count = min(max(count, 1), MOST_DRAWS)
        text = french.count(count, "tirage")
        return count, text, count == 1, count == MOST_DRAWS, f"Prédire {text}"

    @app.callback(
        Output("wish-about", "children"),
        Output("predict", "disabled"),
        Input("wish", "value"),
    )
    def about(result):
        try:
            return _about(session, wish_of(result)), False
        except (NotPlayableError, CallError) as error:
            return parts.problem(f"{error} Aucune grille ne peut être produite."), True

    @app.callback(
        Output("predicted", "data-seen"),
        Input("predict", "n_clicks"),
        State("wish", "value"),
        State("count", "data"),
        prevent_initial_call=True,
    )
    def ask(clicks, result, count):
        """Ask for the tickets. Only this button saves new predictions."""
        if not clicks:
            return no_update
        try:
            wish = wish_of(result)
            session.supervisor.predict(wish, count)
        except (NotPlayableError, CallError):
            return ""  # the screen says why by itself
        session.database.set_preference(f"prediction {wish.game.key}", result)
        return ""

    @app.callback(
        Output("predicted", "children"),
        Output("predicted", "data-seen", allow_duplicate=True),
        Input("tick", "n_intervals"),
        Input("wish", "value"),
        Input("count", "data"),
        Input("shown-day", "data"),
        Input("ticket-page", "data"),
        State("predicted", "data-seen"),
        prevent_initial_call="initial_duplicate",
    )
    def show(_, result, count, day, page, seen):
        """Show the tickets again when something has changed."""
        try:
            wish = wish_of(result)
            content, _ = _predicted(session, wish, count, day, page)
        except (NotPlayableError, CallError) as error:
            content = [parts.problem(str(error))]
        state = hashlib.sha256(repr(content).encode()).hexdigest()
        return (no_update, no_update) if state == seen else (content, state)

    @app.callback(
        Output("shown-day", "data"),
        Output("ticket-page", "data"),
        Input({"type": "shown-day", "day": ALL}, "n_clicks"),
        Input({"type": "ticket-page", "of": "day", "step": ALL}, "n_clicks"),
        Input("wish", "value"),
        State("ticket-page", "data"),
        prevent_initial_call=True,
    )
    def turn(_, __, ___, page):
        asked = ctx.triggered_id
        if asked == "wish":
            return None, 0
        if not isinstance(asked, dict) or not ctx.triggered[0]["value"]:
            return no_update, no_update
        if asked["type"] == "shown-day":
            return asked["day"], 0
        return no_update, max(0, page + asked["step"])

    @app.callback(
        Output("predicted", "data-seen", allow_duplicate=True),
        Input("cancel-demand", "n_clicks"),
        prevent_initial_call=True,
    )
    def cancel(clicks):
        if clicks:
            session.supervisor.cancel_demand()
        return no_update

    @app.callback(
        Output("predicted", "data-seen", allow_duplicate=True),
        Input("compute-chance", "n_clicks"),
        State("wish", "value"),
        State("count", "data"),
        prevent_initial_call=True,
    )
    def compute(clicks, result, count):
        """Start the calculation of a chance that the user has agreed to."""
        if not clicks:
            return no_update
        wish = wish_of(result)
        draws = next_draws(wish.game, session.clock(), count)
        found = PredictionStore(session.database).coming(wish, [draw.day for draw in draws])
        table = session.table(wish.game, session.history(wish.game.key))
        estimate = session.supervisor.estimate_chance(wish, len(found), table)
        if session.supervisor.find_chance(wish, len(found)) is None and estimate is not None:
            session.supervisor.compute_chance(wish, len(found), brief=estimate.total < BRIEF)
        return ""

    @app.callback(
        Output("predicted", "data-seen", allow_duplicate=True),
        Input("resume-chance", "n_clicks"),
        State("wish", "value"),
        State("count", "data"),
        prevent_initial_call=True,
    )
    def resume(clicks, result, count):
        if not clicks:
            return no_update
        wish = wish_of(result)
        draws = next_draws(wish.game, session.clock(), count)
        found = PredictionStore(session.database).coming(wish, [draw.day for draw in draws])
        test = session.supervisor.find_chance(wish, len(found))
        if test is not None:
            session.supervisor.resume(test.id)
        return ""

    @app.callback(
        Output("checked", "children"),
        Output("checked", "data-seen"),
        Input("open-check", "data"),
        Input("slow-tick", "n_intervals"),
        Input("predicted", "data-seen"),
        State("checked", "data-seen"),
        State("game", "data"),
    )
    def show_checked(opened, _, __, seen, key):
        game = session.catalog.game(key)
        if game is None or session.history(key) is None:
            return no_update, no_update
        opened = opened or {"id": None, "page": 0}
        count = session.database.one("SELECT count(*) FROM prediction_times")[0]
        state = repr((key, str(session.history(key).id), count, opened))
        if state == seen:
            return no_update, no_update
        return _checked_section(session, game, opened["id"], opened["page"]), state

    @app.callback(
        Output("open-check", "data"),
        Input({"type": "open-check", "prediction": ALL}, "n_clicks"),
        Input({"type": "ticket-page", "of": "check", "step": ALL}, "n_clicks"),
        State("open-check", "data"),
        prevent_initial_call=True,
    )
    def open_check(_, __, opened):
        asked = ctx.triggered_id
        if not isinstance(asked, dict) or not ctx.triggered[0]["value"]:
            return no_update
        if asked["type"] == "ticket-page":
            return {**opened, "page": max(0, opened["page"] + asked["step"])}
        if opened and opened["id"] == asked["prediction"]:
            return None
        return {"id": asked["prediction"], "page": 0}
