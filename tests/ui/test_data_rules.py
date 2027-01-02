"""What the filters of « Toutes les données » ask for, without a browser."""

from math import inf

import pytest

from dontstop.ranking.explorer import Range
from dontstop.ui.data import _range


@pytest.mark.parametrize(
    ("condition", "values", "kept"),
    [
        ("greaterThanOrEqual", (200_000,), Range(None, 1 / 200_000)),
        ("lessThanOrEqual", (200_000,), Range(1 / 200_000, None)),
        ("inRange", (100_000, 200_000), Range(1 / 200_000, 1 / 100_000)),
        # « 1 sur N » is always above 0: this bound leaves nothing out…
        ("greaterThanOrEqual", (0,), Range(None, None)),
        ("greaterThanOrEqual", (-5,), Range(None, None)),
        ("inRange", (0, 200_000), Range(1 / 200_000, None)),
        # … and this one leaves everything out.
        ("lessThanOrEqual", (0,), Range(inf, None)),
        ("inRange", (-5, 0), Range(inf, None)),
        ("inRange", (100_000, None), Range(None, 1 / 100_000)),
    ],
)
def test_the_jackpot_is_filtered_as_it_is_shown(condition, values, kept):
    asked = dict(zip(("filter", "filterTo"), values, strict=False))

    found = _range("jackpot", {"filterType": "number", "type": condition} | asked)

    assert found == kept
