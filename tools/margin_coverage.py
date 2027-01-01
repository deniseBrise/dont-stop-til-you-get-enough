"""Measure how often the intervals of the engine hold the true value.

Each round makes up a history whose law is known, tests a setting on it as the app does,
margins included, and checks whether the interval holds the true value: the average over
many other histories of the same law. The specs ask for 90 % at least.

The true median is that of all these histories together: a median over a few trials is
biased, and its average would not be the value that a long test gets close to.

usage: python tools/margin_coverage.py [rounds] [passes on each made-up history, as 2,10]
"""

import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from dontstop.catalog.game import HistoryFile
from dontstop.catalog.laws import TicketLaw
from dontstop.evaluation.engine import KnownLaw
from dontstop.evaluation.indicators import SHARES, IndicatorList
from dontstop.evaluation.margins import HISTORIES, half_width, interval
from dontstop.evaluation.passes import derived_rng
from dontstop.evaluation.planning import GameTable, Planner
from dontstop.evaluation.tally import Tally
from dontstop.games.loto import Loto
from dontstop.models.fixed import FixedModel
from dontstop.models.random import RandomModel

FILE = Path(__file__).parents[1] / "data" / "loto_201911.zip"
TICKET = (3, 9, 17, 25, 40, 2)
MEASURED = ("return", "median", "win", "big_win")
CASES = [(draws, kind) for draws in (10, 110) for kind in ("all", "low", "high", "one ticket")]
TEST_PASSES = (1, 100)
TRUTH = 400
TRUTH_PASSES = 4

loto = Loto()
names = IndicatorList.of(loto)
SETTING = {"second_draw": "no", "numero7": "none", "multiple": "no", "tickets": 1}


def prepare(margin_passes):
    global history, plays, tried
    tried = margin_passes
    history = loto.read_history(HistoryFile("history", FILE.read_bytes())).draws
    table = GameTable(loto, history)
    plays = {}
    for draws, kind in CASES:
        if kind == "one ticket":
            model, parameters, typed = FixedModel(), {}, {"5+1": [TICKET]}
            law = TicketLaw((TICKET[:5], TICKET[5:]))
        else:
            model, parameters, typed = RandomModel(), {"numbers": kind}, None
            numbers = {"all": range(1, 50), "low": range(1, 32), "high": range(32, 50)}[kind]
            law = TicketLaw((tuple(numbers), tuple(range(1, 11))))
        planner = Planner(loto, model, history, [SETTING], [parameters], typed, table)
        (play,) = planner.plays(draws * 220)
        plays[draws, kind] = play, (law,)


def made_up(source, *key):
    return loto.redraw(source, len(source), derived_rng(2027, *key))


def results(case, draws, known, *key, passes):
    """Play passes on a history."""
    play, laws = plays[case]
    source = KnownLaw(loto, play, laws, draws, known=known)
    return source, [source.run(derived_rng(1, *key, number)) for number in range(passes)]


def truth(number):
    draws, known = made_up(history, "truth", number), {}
    found = []
    for case in CASES:
        source, tallies = results(case, draws, known, "truth", number, passes=TRUTH_PASSES)
        found.append((source.exact, Tally.total(tallies)))
    return found


def one_round(number):
    draws = made_up(history, "round", number)
    others = [made_up(draws, "margin", number, each) for each in range(HISTORIES)]
    known, others_known = {}, [{} for _ in others]
    found = {}
    for case in CASES:
        played = [
            results(case, other, others_known[each], "margin", number, each, passes=max(tried))
            for each, other in enumerate(others)
        ]
        source, tallies = results(case, draws, known, "round", number, passes=max(TEST_PASSES))
        for passes in TEST_PASSES:
            tally = Tally.total(tallies[:passes])
            samples = np.array(
                [
                    [names.sample(each.exact, one, tally.median) for one in many]
                    for each, many in played
                ]
            )
            for count in tried:
                medians = names.with_medians(samples[:, :count], tally, passes)
                halves = half_width(np.moveaxis(medians, 2, 0), passes)
                found[case, passes, count] = names.values(source.exact, tally), halves
    return found


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    margin_passes = [int(each) for each in sys.argv[2].split(",")] if len(sys.argv) > 2 else [10]
    start = time.time()
    with ProcessPoolExecutor(
        os.cpu_count(), initializer=prepare, initargs=(margin_passes,)
    ) as pool:
        every = list(pool.map(truth, range(TRUTH), chunksize=10))
        true = {}
        for place, case in enumerate(CASES):
            tally = Tally.total(each[place][1] for each in every)
            values = [names.values(each[place][0], tally) for each in every]
            true[case] = np.mean(values, axis=0)
        done = list(pool.map(one_round, range(rounds)))
    print(f"{rounds} rounds, {time.time() - start:.0f} s")
    print("share of the intervals that hold the true value, and their average half width")
    print(f"{'':38}" + "".join(f"{name:>17}" for name in MEASURED))
    places = [names.names.index(name) for name in MEASURED]
    for case, passes, played in done[0]:
        cells = []
        for place, name in zip(places, MEASURED, strict=True):
            bounds = [
                interval(each[case, passes, played][0][place], half, name in SHARES)
                for each in done
                for half in [each[case, passes, played][1][place]]
            ]
            value = true[case][place]
            inside = np.mean([low - 1e-12 <= value <= high + 1e-12 for low, high in bounds])
            width = np.mean([each[case, passes, played][1][place] for each in done])
            cells.append(f"{inside:7.0%} ±{width:.5f} ")
        draws, kind = case
        print(f"{kind:10} {draws:3} draws {passes:4} p. ({played:2} each)  " + "".join(cells))


if __name__ == "__main__":
    main()
