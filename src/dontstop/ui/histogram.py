"""How the trials of a setting are spread, from the worst to the best."""

from typing import NamedTuple

import numpy as np
from dash import html

from dontstop import french
from dontstop.evaluation.tally import Tally

SLICE = 50
"""Width of a bar, in brackets of 0.1 % of the stake: 5 %."""
SLICES = 40
"""The bars go up to twice the stake, and the last one holds everything above."""


class Slice(NamedTuple):
    low: int
    """In percent of the stake."""
    high: int | None
    share: float


def slices(tally: Tally) -> list[Slice]:
    """Gather the brackets of gains into a few slices."""
    counts = tally.brackets[: SLICE * SLICES].reshape(SLICES, SLICE).sum(axis=1)
    shares = np.append(counts, tally.trials - counts.sum()) / tally.trials
    width = SLICE // 10
    found = [Slice(n * width, (n + 1) * width, float(share)) for n, share in enumerate(shares)]
    return [*found[:-1], found[-1]._replace(high=None)]


def name(one: Slice) -> str:
    if one.high is None:
        return f"{one.low} % de la mise ou plus"
    return f"de {one.low} à {one.high} % de la mise"


def draw(tally: Tally) -> html.Figure:
    """Draw one bar per slice, with the same numbers in a table."""
    every = slices(tally)
    highest = max(one.share for one in every)
    bars = [
        html.Span(
            html.I(style={"height": f"{one.share / highest:.2%}"}),
            title=f"{french.percent(one.share)} des essais récupèrent {name(one)}",
        )
        for one in every
    ]
    rows = [
        html.Tr([html.Th(name(one), scope="row"), html.Td(french.percent(one.share))])
        for one in every
        if one.share
    ]
    ticks = [html.Span(f"{share} %") for share in (0, 50, 100, 150)]
    below = french.percent(sum(one.share for one in every if one.high and one.high <= 100))
    return html.Figure(
        [
            html.Figcaption(
                f"{french.number(tally.trials)} essais, regroupés par part de la mise récupérée. "
                f"{below} récupèrent moins que leur mise. La barre la plus haute vaut "
                f"{french.percent(highest)}."
            ),
            html.Div(
                [html.Div(bars, className="bars"), html.Div(ticks, className="scale-text")],
                className="histogram",
                **{"aria-hidden": "true"},
            ),
            html.Details(
                [
                    html.Summary("Lire ces nombres dans un tableau"),
                    html.Table(
                        [
                            html.Thead(
                                html.Tr(
                                    [
                                        html.Th("Part récupérée", scope="col"),
                                        html.Th("Essais", scope="col"),
                                    ]
                                )
                            ),
                            html.Tbody(rows),
                        ]
                    ),
                ]
            ),
        ]
    )
