import numpy as np
import pytest

from dontstop.catalog.draws import Draws
from tests.fakes import fake_history


def test_the_draws_before_one_share_no_memory_with_the_history():
    history = fake_history(10)
    seen = history.before(4)

    assert len(seen) == 4
    for name, column in seen.columns.items():
        assert column.base is None
        column[:] = 0
        assert not (history[name][:4] == 0).all()


def test_the_first_draw_has_no_past():
    assert len(fake_history(3).before(0)) == 0


def test_a_column_needs_one_row_per_draw():
    with pytest.raises(ValueError, match="balls"):
        Draws(np.arange(3), {"balls": np.zeros((2, 5))})


def test_groups_of_draws_can_be_joined():
    history = fake_history(10)

    joined = Draws.join([history.take(slice(0, 4)), history.take(slice(4, 10))])

    assert (joined.days == history.days).all()
    assert (joined["balls"] == history["balls"]).all()
