"""The contract of a prediction model, and the check of its structure."""

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import Choice, Form, Parameter, Setting, cross
from dontstop.catalog.draws import Draws
from dontstop.catalog.game import ContractError, Game, check_parameters
from dontstop.catalog.laws import TicketLaw
from dontstop.catalog.rules import Day

TYPED = "typed"


def typed_name(form: Form) -> str:
    """Name under which a model finds the typed tickets of this form, kept with its test."""
    return f"{TYPED} {form.key}"


class ModelData(Protocol):
    """Table where a model keeps what it wants, without ever reading the future in it."""

    def put(self, element: UUID, name: str, value: Any) -> None:
        """Keep a value under the UUID of a test, a pass or a draw."""

    def get(self, element: UUID, name: str) -> Any:
        """Return the latest value the model may see, or None."""


@dataclass(frozen=True)
class Context:
    """Everything a model may know when it plays a draw."""

    test: UUID
    passage: UUID | None
    """None when the model describes a law, which holds for every pass."""
    seed: int | None
    """Seed of the pass, to make the same choices again. None for a law."""
    draw: UUID
    day: Day
    history: Draws
    """A copy of the draws that come before this one, and no other."""
    history_ids: Sequence[UUID]
    """UUID of each draw of `history`."""
    data: ModelData


class Model(ABC):
    """A prediction model. Drop a file that holds a subclass in `dontstop/models` to add one."""

    key: str
    name: str
    VERSION: int
    """Number shown to the user. The fingerprint of the file is what identifies a version."""
    help: str = ""
    typed_tickets: bool = False
    """True when the model plays tickets typed by the user."""
    law_depends_on_history: bool = True
    """False when `ticket_law` never looks at the history: it is then asked only once."""

    # Set when the file is loaded.
    file: str = ""
    source: str = ""
    fingerprint: str = ""

    @abstractmethod
    def supports(self, game: Game) -> str | None:
        """Return None if the model can fill the tickets of this game, or else why not."""

    @abstractmethod
    def parameters(self, game: Game) -> tuple[Parameter, ...]:
        """Parameters of the model for this game, in display order."""

    @abstractmethod
    def tickets(
        self,
        form: Form,
        parameters: Setting,
        context: Context,
        count: int,
        rng: np.random.Generator,
    ) -> np.ndarray:
        """Return `count` tickets, one per row, with the numbers of each pool side by side.

        All randomness must come from `rng`.
        """

    @abstractmethod
    def cost_hint(self) -> float:
        """Rough time of one answer, in seconds."""

    def ticket_law(
        self, form: Form, parameters: Setting, context: Context
    ) -> TicketLaw | tuple[TicketLaw, ...] | None:
        """Law of the tickets, if they are picked independently: one for all of them.

        A model that plays typed tickets returns one law per ticket.
        """
        return None

    @property
    def declares_law(self) -> bool:
        return type(self).ticket_law is not Model.ticket_law

    def crossed_parameters(self, game: Game, choices: Mapping[str, Sequence[Choice]]):
        """Ticked values of this model's parameters, crossed."""
        return cross(self.parameters(game), choices)


def check_model(model: Model) -> None:
    """Raise `ContractError` if the structure of the model is wrong. No ticket is asked for."""
    for name in ("key", "name"):
        if not isinstance(getattr(model, name, None), str) or not getattr(model, name):
            raise ContractError(f"{name}: absent ou invalide")
    if not isinstance(getattr(model, "VERSION", None), int):
        raise ContractError("VERSION: un nombre entier est attendu")
    if not isinstance(model.typed_tickets, bool):
        raise ContractError("typed_tickets: vrai ou faux est attendu")
    if not isinstance(model.law_depends_on_history, bool):
        raise ContractError("law_depends_on_history: vrai ou faux est attendu")
    hint = model.cost_hint()
    if not isinstance(hint, int | float) or not 0 <= hint < float("inf"):
        raise ContractError("cost_hint: une durée en secondes est attendue")


def check_model_with(model: Model, game: Game) -> None:
    """Check what the model says about one game."""
    reason = model.supports(game)
    if reason is None:
        check_parameters(model.parameters(game))
    elif not isinstance(reason, str) or not reason:
        raise ContractError("supports: une raison est attendue")
