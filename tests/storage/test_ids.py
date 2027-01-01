from datetime import date
from uuid import UUID

from dontstop.storage import ids

DAY = date(2026, 12, 28)
SEED = 123456


def test_a_real_draw_is_known_by_its_game_and_date():
    first = ids.real_draw("loto", DAY)

    assert first == ids.real_draw("loto", DAY)
    # Fixed for ever: the predictions already saved rely on it.
    assert first == UUID("c5acb1ea-cf85-5c5e-b9d6-9a3fe08abd22")


def test_draws_that_look_alike_have_their_own_uuid():
    made = [
        ids.real_draw("loto", DAY),
        ids.real_draw("other", DAY),
        ids.real_draw("loto", date(2026, 12, 30)),
        ids.made_up_draw("loto", SEED, 0, None),
        ids.made_up_draw("loto", SEED, 0, 0),
        ids.made_up_draw("loto", SEED, 0, 1),
        ids.made_up_draw("loto", SEED, 1, 0),
        ids.made_up_draw("loto", SEED + 1, 0, 0),
        ids.made_up_draw("other", SEED, 0, 0),
    ]

    assert len(set(made)) == len(made)


def test_a_trial_is_known_by_its_pass_setting_stake_and_draws():
    a, b = ids.new(), ids.new()
    first, last = ids.real_draw("loto", DAY), ids.real_draw("loto", date(2026, 12, 30))
    made = [
        ids.trial(a, b, "stake", 33_000, first, last),
        ids.trial(b, a, "stake", 33_000, first, last),
        ids.trial(a, b, "draws", 33_000, first, last),
        ids.trial(a, b, "stake", 11_000, first, last),
        ids.trial(a, b, "stake", 33_000, last, first),
    ]

    assert len(set(made)) == len(made)
    assert made[0] == ids.trial(a, b, "stake", 33_000, first, last)


def test_a_setting_is_known_by_what_it_plays():
    assert ids.setting({"game": "loto", "tickets": [5]}) == ids.setting(
        {"tickets": [5], "game": "loto"}
    )
    assert ids.setting({"game": "loto"}) != ids.setting({"game": "fake"})
