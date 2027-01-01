"""The average return of a prediction, exact as soon as the law of its tickets is known."""

from dontstop.evaluation.answers import Answers
from dontstop.evaluation.engine import KnownLaw
from dontstop.evaluation.timeline import Timeline
from dontstop.history.store import HistoryVersion
from dontstop.jobs.units import law_chain
from dontstop.predictions.wish import Wish
from dontstop.storage.database import Database


def known_return(
    database: Database, wish: Wish, history: HistoryVersion, draws: int, checked: bool
) -> float | None:
    """Work out the return from the laws that are already saved, without asking the model.

    `checked` tells if the check has accepted this version of the model for these tickets:
    otherwise its law cannot be trusted.
    """
    model = wish.model
    if not model.declares_law or not checked:
        return None
    play = wish.for_draws(draws)
    chain = law_chain(model, play, wish.test.id)
    timeline = Timeline(wish.game.key, history.draws, history.draw_ids)
    found = Answers(database).load(chain)
    moments = [chain.moment(timeline, index) for index in range(chain.length(timeline))]
    if any(moment not in found for moment in moments):
        return None
    answers = [found[moment] for moment in moments]
    laws = answers if model.law_depends_on_history else answers[0]
    return KnownLaw(wish.game, play, laws, history.draws).exact.value("return")
