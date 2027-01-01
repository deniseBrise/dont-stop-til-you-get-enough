"""What a worker does. A unit is a few grains of the same kind, each with its own seed."""

import multiprocessing
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from uuid import UUID

import numpy as np

from dontstop.catalog.choices import Form, Setting
from dontstop.catalog.discovery import load_game, load_model
from dontstop.catalog.game import Game
from dontstop.catalog.model import Model
from dontstop.evaluation.answers import Answers, Chain, parameters_key
from dontstop.evaluation.calls import CallError, ask_law, ask_tickets, call_game
from dontstop.evaluation.engine import Exact, KnownLaw, RealTickets
from dontstop.evaluation.indicators import IndicatorList
from dontstop.evaluation.model_data import DataView, Kept, ModelDataTable
from dontstop.evaluation.modelcheck import (
    COMPARED,
    MEMORY_PROBLEM,
    Answer,
    ModelCheck,
    Question,
    fictional_histories,
)
from dontstop.evaluation.passes import Passage, derived_rng
from dontstop.evaluation.planning import Play
from dontstop.evaluation.tally import Tally
from dontstop.evaluation.timeline import Timeline
from dontstop.history.store import Histories
from dontstop.jobs.process import follow_the_parent
from dontstop.storage.database import Database

LAW = COMPARED
"""Grain of the check of a model that compares its tickets with their law."""
SEND_EVERY = 0.2
"""Seconds between two messages: quick grains are sent together."""


@dataclass(frozen=True)
class GameFile:
    package: str
    name: str


@dataclass(frozen=True)
class ModelFile:
    """A model as it was read when the app started."""

    package: str
    name: str
    file: str
    source: str

    def load(self) -> Model:
        return load_model(self.package, self.name, self.file, self.source)


@dataclass(frozen=True)
class Scene:
    """Everything that the units of a test have in common."""

    database: Path
    game: GameFile
    model: ModelFile
    test: UUID
    history: UUID
    passes: tuple[Passage, ...]
    indicators: IndicatorList


@dataclass(frozen=True)
class ChainUnit:
    """Answers of the model for some draws in a row. Grains: places of these draws."""

    chain: Chain
    parameters: Setting
    passage: Passage | None
    made_up: int | None
    """Number of the made-up history, or None for the real one."""
    grains: tuple[int, ...]


@dataclass(frozen=True)
class PlayUnit:
    """Passes of a setting on the real history. Grains: numbers of the passes."""

    play: Play
    grains: tuple[int, ...]


@dataclass(frozen=True)
class CheckUnit:
    """Check of the model for a form of ticket and its parameters."""

    form: Form
    parameters: Setting
    other_forms: tuple[Form, ...]
    other_parameters: tuple[Setting, ...]
    typed: dict
    skipped: frozenset[str]
    grains: tuple[int, ...]
    """Places of the compared draws, then `LAW` for the law of the tickets."""


@dataclass(frozen=True)
class Step:
    """The model is called with another form or other parameters than the checked ones.

    If it gets stuck there, the step is skipped and nothing is held against it. An empty
    name means that the step is over.
    """

    name: str


@dataclass(frozen=True)
class Answered:
    """One answer of the model, and what it kept while preparing it."""

    moment: bytes
    answer: object
    kept: list[Kept]
    seconds: float


def _ask_a_new_process(model: ModelFile, question: Question, connection) -> None:
    follow_the_parent()
    try:
        connection.send(question.answer(model.load()))
    except CallError as error:
        connection.send(error)


class Bench:
    """A worker set up for a test: the history, the game and the model it plays."""

    def __init__(self, scene: Scene, send: Callable[[object], None] = lambda message: None):
        self.scene = scene
        self.send = send
        self.database = Database(scene.database)
        self.game: Game = load_game(scene.game.package, scene.game.name)
        self.model: Model = scene.model.load()
        self.version = Histories(self.database).get(scene.history)
        self.real = Timeline(self.game.key, self.version.draws, self.version.draw_ids)
        self.answers = Answers(self.database)
        self.table = ModelDataTable(self.database)
        self.passes = {passage.number: passage for passage in scene.passes}
        self._made_up: OrderedDict[int, Timeline] = OrderedDict()
        self._known: OrderedDict[int | None, dict] = OrderedDict()
        self._recent: list[Kept] = []

    # Histories

    def timeline(self, made_up: int | None) -> Timeline:
        """Return the real history, or a made-up one, the same for every test."""
        if made_up is None:
            return self.real
        if made_up not in self._made_up:
            seed = self.version.id.int
            rng = derived_rng(seed, "made-up history", made_up)
            history = self.version.draws
            draws = call_game(self.game, self.game.redraw, history, len(history), rng)
            self._made_up[made_up] = Timeline.made_up(self.game.key, draws, seed, made_up)
        return self._made_up[made_up]

    def known(self, made_up: int | None) -> dict:
        """Outcome laws already worked out for a history. Only the last ones are kept."""
        laws = self._known.setdefault(made_up, {})
        if len(laws) > (64 if made_up is None else 1):
            laws.clear()
        return laws

    # Chains

    def _view(self, timeline: Timeline, index: int) -> DataView:
        """What the model can read: the table, and what it has just kept in this process."""

        def find(model: Model, element: UUID, name: str) -> list[Kept]:
            recent = [row for row in self._recent if (row.element, row.name) == (element, name)]
            return [*self.table.find(model, element, name), *recent]

        return DataView(self.model, timeline, index, find)

    def chain(self, unit: ChainUnit) -> Iterator[tuple[tuple, Answered]]:
        """Ask the model, draw after draw."""
        timeline, chain = self.timeline(unit.made_up), unit.chain
        self._recent.clear()
        for index in unit.grains:
            began = time.perf_counter()
            view = self._view(timeline, index)
            common = self.model, self.game, chain.form, unit.parameters
            if chain.count:
                answer = ask_tickets(
                    *common, chain.count, unit.passage, timeline, index, self.scene.test, view
                )
            else:
                answer = ask_law(*common, timeline, index, self.scene.test, view)
            self._recent += view.pending
            seconds = time.perf_counter() - began
            moment = chain.moment(timeline, index)
            yield (index,), Answered(moment, answer, view.pending, seconds)

    def _answers(self, chain: Chain, timeline: Timeline) -> list:
        """Read back the answers for a whole history."""
        found = self.answers.load(chain)
        return [found[chain.moment(timeline, index)] for index in range(chain.length(timeline))]

    def law_chain(self, play: Play) -> Chain:
        return Chain(
            self.game.key,
            play.model,
            play.version,
            play.form,
            parameters_key(play.parameters),
            test=self.scene.test if self.model.typed_tickets else None,
            timeless=not self.model.law_depends_on_history,
        )

    # Plays

    def source(self, play: Play, made_up: int | None) -> KnownLaw | RealTickets:
        """Get ready to play a setting over a history."""
        timeline = self.timeline(made_up)
        if not self.model.declares_law:
            return RealTickets(self.game, play, timeline.draws)
        laws = self._answers(self.law_chain(play), timeline)
        laws = laws[0] if not self.model.law_depends_on_history else laws
        return KnownLaw(self.game, play, laws, timeline.draws, known=self.known(made_up))

    def run_pass(
        self, source: KnownLaw | RealTickets, passage: Passage, made_up: int | None
    ) -> Tally:
        """Play one pass. Its randomness depends on nothing else than what it plays."""
        play = source.play
        amount = ("stake", play.stake) if play.stake else ("draws", play.draws)
        rng = derived_rng(passage.seed, "engine", play.game, str(play.id), *amount, made_up)
        if isinstance(source, KnownLaw):
            return source.run(rng)
        timeline = self.timeline(made_up)

        def tickets(count: int) -> np.ndarray:
            return np.stack(self._answers(ticket_chain(play, count, passage), timeline))

        more = tickets(play.count + 1) if play.extra else None
        return source.run(tickets(play.count), more, rng)

    def play(self, unit: PlayUnit) -> Iterator[tuple[tuple, tuple[Tally, Exact | None]]]:
        """Play passes on the real history, and add up those that are quick."""
        source = self.source(unit.play, None)
        exact = source.exact if isinstance(source, KnownLaw) else None
        waiting: list[tuple[int, Tally]] = []
        sent = time.monotonic()
        for number in unit.grains:
            waiting.append((number, self.run_pass(source, self.passes[number], None)))
            if time.monotonic() - sent > SEND_EVERY or number == unit.grains[-1]:
                numbers, tallies = zip(*waiting, strict=True)
                yield numbers, (Tally.total(tallies), exact)
                waiting, sent = [], time.monotonic()

    # Check of the model

    def _ask_afresh(self, question: Question) -> Answer:
        """Ask a question to a model that nobody has called yet, in a new process."""
        context = multiprocessing.get_context("spawn")
        receiver, sender = context.Pipe(duplex=False)
        process = context.Process(
            target=_ask_a_new_process, args=(self.scene.model, question, sender), daemon=False
        )
        process.start()
        sender.close()
        try:
            answer = receiver.recv()
        except EOFError:
            problem = "a fait planter son processus"
            raise CallError("model", self.model.name, problem) from None
        finally:
            process.join()
            process.close()
        if isinstance(answer, CallError):
            raise answer
        return answer

    def check(self, unit: CheckUnit) -> Iterator[tuple[tuple, str | None]]:
        """Check the model, and say what is wrong at each step, if anything."""
        check = ModelCheck(
            game=self.game,
            model=self.model,
            form=unit.form,
            parameters=unit.parameters,
            other_forms=unit.other_forms,
            other_parameters=unit.other_parameters,
            histories=self._fictional,
            typed=unit.typed,
            fresh=self._ask_afresh,
            skipped=set(unit.skipped),
            on_step=lambda step: self.send(Step(step)),
        )
        for grain in unit.grains:
            if grain == LAW:
                yield (grain,), check.law_problem()
            else:
                yield (grain,), None if check.compare(grain) else MEMORY_PROBLEM

    @cached_property
    def _fictional(self) -> tuple[Timeline, Timeline]:
        return fictional_histories(self.game, self.version.draws)

    def run(self, unit) -> Iterator[tuple[tuple, object]]:
        """Run a unit, whatever its kind."""
        kinds = {ChainUnit: self.chain, PlayUnit: self.play, CheckUnit: self.check}
        yield from kinds[type(unit)](unit)


def ticket_chain(play: Play, count: int, passage: Passage) -> Chain:
    """Chain of the tickets that a pass plays, for a model without a law."""
    return Chain(
        play.game,
        play.model,
        play.version,
        play.form,
        parameters_key(play.parameters),
        count,
        passage.id,
    )
