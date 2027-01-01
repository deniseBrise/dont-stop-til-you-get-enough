"""Call models and games, check what they answer, and name the one that fails."""

import traceback
from collections.abc import Callable
from contextlib import contextmanager
from typing import Literal
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import Form, Setting
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import Game
from dontstop.catalog.laws import OutcomeLaw, SideLaw, TicketLaw
from dontstop.catalog.model import Context, Model
from dontstop.evaluation.model_data import DataView
from dontstop.evaluation.passes import Passage, model_rng
from dontstop.evaluation.timeline import Timeline

type Culprit = Literal["model", "game", "engine"]


class CallError(Exception):
    """A model, a game or the engine failed. The message is a sentence for the user."""

    def __init__(self, culprit: Culprit, name: str, problem: str, detail: str = ""):
        self.culprit = culprit
        self.name = name
        self.problem = problem
        self.detail = detail
        """Technical detail, for the log only."""
        super().__init__(culprit, name, problem, detail)

    def __str__(self) -> str:
        if self.culprit == "engine":
            return f"Le moteur de calcul {self.problem}."
        who = "Le modèle" if self.culprit == "model" else "Le jeu"
        return f"{who} « {self.name} » {self.problem}."


class CallWatch:
    """Notes who has control, so that the app knows whom to blame if a process is stuck."""

    def __init__(self):
        self.enter: Callable[[Culprit, int], None] | None = None
        self.leave: Callable[[], None] | None = None


WATCH = CallWatch()


@contextmanager
def handed_to(culprit: Culprit, name: str, tickets: int = 0):
    """Hand control to a model or a game, and turn its errors into a `CallError`."""
    if WATCH.enter is not None:
        WATCH.enter(culprit, tickets)
    try:
        yield
    except CallError:
        raise
    except Exception as error:
        detail = "".join(traceback.format_exception(error))
        raise CallError(culprit, name, "a provoqué une erreur", detail) from error
    finally:
        if WATCH.leave is not None:
            WATCH.leave()


@contextmanager
def nothing_kept_on_error(data: DataView):
    """Forget what the model kept during a call that fails."""
    try:
        yield
    except CallError:
        data.pending.clear()
        raise


def call_game[T](game: Game, method: Callable[..., T], *arguments) -> T:
    """Call a method of a game."""
    with handed_to("game", game.name):
        return method(*arguments)


def ask_tickets(
    model: Model,
    game: Game,
    form: Form,
    parameters: Setting,
    count: int,
    passage: Passage,
    timeline: Timeline,
    index: int,
    test: UUID,
    data: DataView,
) -> np.ndarray:
    """Ask the model for the tickets of a pass at one draw, and check every one of them."""
    context = Context(
        test=test,
        passage=passage.id,
        seed=passage.seed,
        draw=timeline.ids[index],
        day=timeline.day(index),
        history=timeline.draws.before(index),
        history_ids=timeline.ids[: min(index, len(timeline))],
        data=data,
    )
    rng = model_rng(passage.seed, game.key, context.day, form)
    with nothing_kept_on_error(data):
        with handed_to("model", model.name, count):
            answer = model.tickets(form, dict(parameters), context, count, rng)
        return checked_tickets(answer, model, game, form, count)


def checked_tickets(answer, model: Model, game: Game, form: Form, count: int) -> np.ndarray:
    """Return the tickets with their numbers in order, or raise a `CallError`."""
    try:
        tickets = np.array(answer)
    except ValueError:
        tickets = np.array(None)
    if tickets.ndim == 2 and tickets.shape[1] == form.width and len(tickets) != count:
        raise CallError("model", model.name, f"a rendu {len(tickets)} grilles au lieu de {count}")
    if tickets.ndim != 2 or tickets.dtype.kind not in "iu":
        raise CallError("model", model.name, "a rendu une grille invalide")
    if not call_game(game, game.is_valid, tickets, form):
        raise CallError("model", model.name, "a rendu une grille invalide")
    for pool in range(len(form.pools)):
        tickets[:, form.columns(pool)].sort(axis=1)
    highest = max(pool.high for pool in form.pools)
    return tickets.astype(np.uint8 if highest < 256 else np.uint16)


def ask_law(
    model: Model,
    game: Game,
    form: Form,
    parameters: Setting,
    timeline: Timeline,
    index: int,
    test: UUID,
    data: DataView,
) -> tuple[TicketLaw, ...]:
    """Ask the model for the law of its tickets: one for all, or one per typed ticket."""
    # A law said to ignore the history gets none: the model cannot use it without saying so.
    known = index if model.law_depends_on_history else 0
    context = Context(
        test=test,
        passage=None,
        seed=None,
        draw=timeline.ids[index],
        day=timeline.day(index),
        history=timeline.draws.before(known),
        history_ids=timeline.ids[: min(known, len(timeline))],
        data=data,
    )
    with nothing_kept_on_error(data):
        with handed_to("model", model.name):
            answer = model.ticket_law(form, dict(parameters), context)
        laws = answer if isinstance(answer, tuple) and model.typed_tickets else (answer,)
        if not laws or not all(_is_law(law, form) for law in laws):
            raise CallError("model", model.name, "a décrit une loi invalide pour ses grilles")
    return tuple(
        TicketLaw(tuple(tuple(sorted(map(int, numbers))) for numbers in law.allowed))
        for law in laws
    )


def _is_law(law: object, form: Form) -> bool:
    if not isinstance(law, TicketLaw) or len(law.allowed) != len(form.pools):
        return False
    return all(
        len(set(numbers)) == len(numbers) >= wanted
        and all(number in pool.numbers for number in numbers)
        for numbers, pool, wanted in zip(law.allowed, form.pools, form.counts, strict=True)
    )


ROUNDING = 1e-9


def checked_law(game: Game, law: OutcomeLaw, draws: Draws) -> OutcomeLaw:
    """Check a law given by a game as strictly as the tickets of a model."""
    chances, amounts = law.probabilities, law.amounts
    valid = (
        chances.ndim == 2
        and chances.shape == amounts.shape == law.first_rank.shape
        and len(chances) in (1, len(draws))
        and amounts.dtype.kind in "iu"
        and law.first_rank.dtype.kind in "iu"
        and bool(np.isfinite(chances).all())
        and bool((chances >= -ROUNDING).all())
        and bool((chances.sum(axis=1) <= 1 + ROUNDING).all())
        and bool((amounts >= 0).all())
        and bool((law.first_rank >= 0).all())
    )
    if not valid:
        raise CallError("game", game.name, "a donné une probabilité ou un gain impossible")
    return law


def checked_sides(game: Game, sides: tuple[SideLaw, ...], draws: Draws) -> tuple[SideLaw, ...]:
    for side in sides:
        checked_law(game, side.law, draws)
        if side.count < 0:
            raise CallError("game", game.name, "a donné une probabilité ou un gain impossible")
    return sides
