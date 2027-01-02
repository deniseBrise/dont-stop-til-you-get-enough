"""What a worker does. A unit is a few grains of the same kind, each with its own seed."""

import multiprocessing
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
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
from dontstop.evaluation.engine import Exact, KnownLaw, Laws, RealTickets
from dontstop.evaluation.indicators import IndicatorList
from dontstop.evaluation.margins import known_couples, margin_passes, rare_win_chance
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
from dontstop.history.store import Histories, HistoryVersion
from dontstop.jobs.process import follow_the_parent
from dontstop.storage.database import Database

LAW = COMPARED
"""Grain of the check of a model that compares its tickets with their law."""
SEND_EVERY = 0.2
"""Seconds between two messages: quick grains are sent together."""
MOST_LAWS = 16
"""Outcome laws that a worker keeps. The settings that share one follow each other, and a law
takes a few milliseconds to work out, but 1 MB or more: a test can ask for thousands of them."""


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
    coming: tuple[date, ...] = ()
    """Draws to predict, after those of the history."""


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
class MarginUnit:
    """A setting on made-up histories. Grains: numbers of these histories."""

    play: Play
    grains: tuple[int, ...]
    median: float
    """Median of the test, to count the trials that fall below it."""


@dataclass(frozen=True)
class Facts:
    """What does not depend on the passes of a setting."""

    exact: Exact | None
    references: list[float]
    """Values of the yardstick for its real stake."""
    real_stake: float
    rare_chance: float
    """Average chance that any ticket of this form wins 1,000 € or more."""
    couples: float | None
    """Different couples of a ticket and a draw, when the law is known."""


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


def made_up_history(game: Game, version: HistoryVersion, number: int) -> Timeline:
    """Make up a history, the same for every test on a version of the real one."""
    seed, history = version.id.int, version.draws
    rng = derived_rng(seed, "made-up history", number)
    draws = call_game(game, game.redraw, history, len(history), rng)
    return Timeline.made_up(game.key, draws, seed, number)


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
        if scene.coming:
            self.real = self.real.with_next(scene.coming)
        self.answers = Answers(self.database)
        self.table = ModelDataTable(self.database)
        self.passes = {passage.number: passage for passage in scene.passes}
        self._made_up: dict[int, Timeline] = {}
        self._known: dict = {}
        """Latest outcome laws of the real history, to use them again at the next settings."""
        self._recent: list[Kept] = []

    # Histories

    def timeline(self, made_up: int | None) -> Timeline:
        """Return the real history, or a made-up one, the same for every test."""
        if made_up is None:
            return self.real
        if made_up not in self._made_up:
            self._made_up[made_up] = made_up_history(self.game, self.version, made_up)
        return self._made_up[made_up]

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

    # Plays

    def source(self, play: Play, made_up: int | None) -> KnownLaw | RealTickets:
        """Get ready to play a setting over a history."""
        timeline = self.timeline(made_up)
        if not self.model.declares_law:
            return RealTickets(self.game, play, timeline.draws)
        laws = self._laws(play, timeline)
        known = self._known if made_up is None else None
        source = KnownLaw(self.game, play, laws, timeline.draws, known=known)
        while len(self._known) > MOST_LAWS:
            del self._known[next(iter(self._known))]  # the oldest one
        return source

    def _laws(self, play: Play, timeline: Timeline) -> Laws | list[Laws]:
        answers = self._answers(law_chain(self.model, play, self.scene.test), timeline)
        return answers if self.model.law_depends_on_history else answers[0]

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
            chain = ticket_chain(self.model, play, count, passage, self.scene.test)
            return np.stack(self._answers(chain, timeline))

        more = tickets(play.count + 1) if play.extra else None
        return source.run(tickets(play.count), more, rng)

    def play(self, unit: PlayUnit) -> Iterator[tuple[tuple, tuple[Tally, Facts]]]:
        """Play passes on the real history, and add up those that are quick."""
        source = self.source(unit.play, None)
        facts = self._facts(source)
        waiting: list[tuple[int, Tally]] = []
        sent = time.monotonic()
        for number in unit.grains:
            waiting.append((number, self.run_pass(source, self.passes[number], None)))
            if time.monotonic() - sent > SEND_EVERY or number == unit.grains[-1]:
                numbers, tallies = zip(*waiting, strict=True)
                yield numbers, (Tally.total(tallies), facts)
                waiting, sent = [], time.monotonic()

    def _facts(self, source: KnownLaw | RealTickets) -> Facts:
        play, history = source.play, self.real.draws
        known = isinstance(source, KnownLaw)
        real_stake = float(source.costs.mean())
        return Facts(
            exact=source.exact if known else None,
            references=self.scene.indicators.references(self.game, round(real_stake)).tolist(),
            real_stake=real_stake,
            rare_chance=rare_win_chance(self.game, play, history),
            couples=known_couples(play, self._laws(play, self.real), len(history))
            if known
            else None,
        )

    def margins(self, unit: MarginUnit) -> Iterator[tuple[tuple, np.ndarray]]:
        """Play a setting on made-up histories. Shape of each result: (passes, indicators)."""
        names = self.scene.indicators
        for number in unit.grains:
            source = self.source(unit.play, number)
            exact = source.exact if isinstance(source, KnownLaw) else None
            tallies = [
                self.run_pass(source, self.passes[each], number)
                for each in range(1, margin_passes(self.model.declares_law) + 1)
            ]
            yield (
                (number,),
                np.array([names.sample(exact, tally, unit.median) for tally in tallies]),
            )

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
        kinds = {
            ChainUnit: self.chain,
            PlayUnit: self.play,
            MarginUnit: self.margins,
            CheckUnit: self.check,
        }
        yield from kinds[type(unit)](unit)


def law_chain(model: Model, play: Play, test: UUID) -> Chain:
    """Chain of the laws of the tickets, or of a single one if it ignores the history."""
    return Chain(
        play.game,
        play.model,
        play.version,
        play.form,
        parameters_key(play.parameters),
        test=test if model.typed_tickets else None,
        timeless=not model.law_depends_on_history,
    )


def ticket_chain(model: Model, play: Play, count: int, passage: Passage, test: UUID) -> Chain:
    """Chain of the tickets that a pass plays, for a model without a law.

    Tickets typed by the user belong to their test: another one asks for its own.
    """
    return Chain(
        play.game,
        play.model,
        play.version,
        play.form,
        parameters_key(play.parameters),
        count,
        passage.id,
        test=test if model.typed_tickets else None,
    )


def start_bench(send: Callable[[object], None]) -> Callable[[object], Iterator]:
    """Prepare a worker: it first receives a scene, then the units to play in it."""
    bench: Bench | None = None

    def run(task) -> Iterator[tuple[tuple, object]]:
        nonlocal bench
        if isinstance(task, Scene):
            if bench is not None:
                bench.database.close()
            bench = Bench(task, send)
            return
        yield from bench.run(task)

    return run
