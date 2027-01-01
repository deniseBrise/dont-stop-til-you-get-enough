"""What was tested for a model, a stake and a number of passes, and what is missing."""

from types import SimpleNamespace

import pytest

from dontstop.catalog.choices import canonical
from dontstop.evaluation.planning import GameTable
from dontstop.games.loto import Loto
from dontstop.history.store import Histories
from dontstop.jobs.coverage import FAILED, MISSING, OUTDATED, PLANNED, TESTED, coverage
from dontstop.jobs.definition import Definition
from dontstop.jobs.ledger import check_name
from dontstop.jobs.store import TestStore, choices_id, variant_id
from dontstop.storage.database import Database
from tests.fakes import fake_history
from tests.history.files import fake_file, loto_rows
from tests.jobs.office import Office, catalog_of, model_of
from tests.ranking.results import add_results, add_test

ALL = {"bonus": ["no", "yes"], "level": [1, 2, 3], "tickets": [1, 2]}
FIRST = {"bonus": "no", "tickets": 1}
SECOND = {"bonus": "no", "tickets": 2}
STAKE, PASSES = 3_000, 2


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    """A real test of every setting of a fictional game, and then no supervisor any more."""
    path = tmp_path_factory.mktemp("fake")
    office = Office(path, catalog=catalog_of(("rising",), ("random",)))
    office.finish(office.launch(game="fake-rising", passes=PASSES, **ALL))
    office.close()
    return path / "fake.sqlite3"


@pytest.fixture
def world(played, tmp_path):
    """A copy of these results, where a test can change their state."""
    copy = Database(tmp_path / "fake.sqlite3")
    source = Database(played)
    source.connection.backup(copy.connection)
    source.close()
    catalog = catalog_of(("rising",), ("random",))
    found = SimpleNamespace(
        database=copy,
        store=TestStore(copy),
        histories=Histories(copy),
        game=catalog.game("fake-rising"),
        model=catalog.model("random"),
    )
    yield found
    copy.close()


def look(world, stake=STAKE, passes=PASSES, model=None):
    version = world.histories.current(world.game.key)
    table = GameTable(world.game, version.draws)
    model = model or world.model
    return coverage(world.database, world.game, model, version, table, stake, passes)


def states(found):
    return {
        (play.setting["bonus"], play.setting.get("level"), play.setting["tickets"]): state
        for play, state in zip(found.plays, found.states, strict=True)
    }


def change(world, setting, **values):
    """Change the result of a setting, as if its test had gone otherwise."""
    names = ", ".join(f"{name} = ?" for name in values)
    key = choices_id(world.game.key, [setting]).bytes
    with world.database.write() as connection:
        connection.execute(f"UPDATE results SET {names} WHERE choices = ?", (*values.values(), key))


def set_test(world, **values):
    world.store.update(world.store.all()[0].id, **values)


def forget(world, *settings):
    with world.database.write() as connection:
        for setting in settings:
            key = choices_id(world.game.key, [setting]).bytes
            connection.execute("DELETE FROM results WHERE choices = ?", (key,))


def plan(world, settings, **options):
    """Put a test of these settings in the queue, without playing it."""
    definition = Definition((STAKE,), pairs=tuple((each, {"numbers": "all"}) for each in settings))
    history = world.histories.current(world.game.key).id
    counts = len(settings), len(settings)
    return world.store.create(
        world.game, world.model, definition, PASSES, history, counts, **options
    )


# The table « État d'un réglage »


def test_every_setting_with_its_margins_is_tested(world):
    found = look(world)

    assert len(found.plays) == 8
    assert set(found.states) == {TESTED}


def test_what_was_never_tested_is_missing(world):
    forget(world, FIRST)

    found = look(world)

    assert states(found)["no", None, 1] == MISSING
    assert found.states.count(MISSING) == 1


@pytest.mark.parametrize("options", [{"passes": 10}, {"stake": 2_700}])
def test_other_passes_or_another_stake_do_not_count(world, options):
    assert set(look(world, **options).states) == {MISSING}


def test_another_version_of_the_model_does_not_count(world):
    changed = model_of("random", model_of("random").source + "\n# another version\n")

    assert set(look(world, model=changed).states) == {MISSING}


def test_a_setting_in_the_queue_is_planned(world):
    forget(world, FIRST, SECOND)
    plan(world, [FIRST])

    found = states(look(world))

    assert found["no", None, 1] == PLANNED
    assert found["no", None, 2] == MISSING


@pytest.mark.parametrize("state", ["running", "paused", "waiting"])
def test_margins_that_are_still_to_come_are_planned(world, state):
    change(world, FIRST, state="computed")
    set_test(world, state=state, place=1, begun=1)

    assert states(look(world))["no", None, 1] == PLANNED


def test_a_test_stopped_before_its_margins_leaves_them_missing_and_can_be_resumed(world):
    change(world, FIRST, state="computed")
    set_test(world, state="stopped", begun=1)

    found = look(world)

    assert states(found)["no", None, 1] == MISSING
    assert [test.number for test in found.resumable] == [1]
    set_test(world, lost=1)
    assert look(world).resumable == []


@pytest.mark.parametrize("state", ["failed", "margin_failed"])
def test_a_failure_is_not_missing_but_can_be_tried_again(world, state):
    change(world, FIRST, state=state)

    found = look(world)

    assert states(found)["no", None, 1] == FAILED
    assert found.refused is None
    assert found.to_compute() == []
    assert [pair[0] for pair in found.to_compute(failed=True)] == [FIRST]


def test_a_failure_in_a_test_that_goes_on_is_a_failure(world):
    change(world, FIRST, state="failed")
    set_test(world, state="running", place=1, begun=1)

    assert states(look(world))["no", None, 1] == FAILED


def test_an_old_result_is_out_of_date_even_if_a_new_test_stopped_too_early(world):
    world.histories.save(world.game.key, fake_history(13))
    latest = world.histories.current(world.game.key).id
    with world.database.write() as connection:
        test = add_test(
            connection,
            2,
            latest,
            game=world.game.key,
            game_version=world.game.version,
            model="random",
            version=world.model.fingerprint,
            passes=PASSES,
            state="stopped",
        )
        keys = {
            "choices": choices_id(world.game.key, [FIRST]).bytes,
            "variant": variant_id("random", world.model.fingerprint, {"numbers": "all"}).bytes,
        }
        add_results(
            connection, test, 1, game=world.game.key, stakes=(STAKE,), state="computed", **keys
        )

    found = look(world)

    assert states(found)["no", None, 1] == OUTDATED
    assert [test.number for test in found.resumable] == [2]  # what it has played is kept


def test_a_model_that_was_refused_is_not_tried_again(world):
    change(world, FIRST, state="failed")
    versions = world.game.key, world.game.version, world.model.key, world.model.fingerprint
    key = check_name(versions, "2", {"numbers": "all"})
    with world.database.write() as connection:
        connection.execute(
            "INSERT INTO work_units VALUES (x'00', NULL, 'check', ?, '[0]', ?)",
            (key, "Le modèle fictif triche."),
        )

    assert look(world).refused == "Le modèle fictif triche."


def test_a_new_draw_then_a_new_price_leave_the_results_out_of_date(world):
    forget(world, SECOND)
    for draws in (13, 25):  # the second time, the price has changed: a trial has fewer draws
        world.histories.save(world.game.key, fake_history(draws))

        found = look(world)

        assert found.states.count(OUTDATED) == 7
        assert states(found)["no", None, 2] == MISSING
        assert len(found.to_compute()) == 8
    # A failure is no result, and is only worth something for its own history.
    change(world, FIRST, state="failed")
    assert states(look(world))["no", None, 1] == MISSING


def test_a_test_that_has_not_begun_will_use_the_latest_history(world):
    plan(world, [FIRST])
    world.histories.save(world.game.key, fake_history(13))

    assert states(look(world))["no", None, 1] == PLANNED


def test_a_replay_keeps_its_old_history(world):
    first = world.store.all()[0]
    plan(world, [FIRST], replay_of=first.id)
    world.histories.save(world.game.key, fake_history(13))

    assert states(look(world))["no", None, 1] == OUTDATED


@pytest.mark.parametrize("change_of", ["engine", "game_version"])
def test_an_old_engine_or_an_old_game_are_out_of_date(world, change_of):
    set_test(world, **{change_of: 0})

    assert set(look(world).states) == {OUTDATED}


# What is shown


def test_the_least_tested_values_come_first(world):
    forget(world, FIRST, SECOND, {"bonus": "yes", "level": 3, "tickets": 1})

    found = look(world).values()

    shown = [(each.parameter, each.value, each.tested, each.total) for each in found]
    assert shown == [
        ("Bonus", "sans", 0, 2),
        ("Niveau", "3", 1, 2),
        ("Grilles", "1", 2, 4),
        ("Numéros tirés par le modèle", "tous", 5, 8),
        ("Grilles", "2", 3, 4),
        ("Bonus", "avec", 5, 6),
        ("Niveau", "1", 2, 2),
        ("Niveau", "2", 2, 2),
    ]


def test_only_the_missing_settings_of_a_value_are_prepared(world):
    last = {"bonus": "yes", "level": 3, "tickets": 1}
    forget(world, FIRST, SECOND, last)
    found = look(world)
    values = {(each.parameter, each.value): each for each in found.values()}

    one = values["Niveau", "3"]

    assert one.left == 1
    assert found.to_compute(one) == [(last, {"numbers": "all"})]
    assert len(found.to_compute()) == 3
    definition = Definition((STAKE,), pairs=tuple(found.to_compute()))
    table = GameTable(world.game, world.histories.current(world.game.key).draws)
    planners = definition.planners(
        world.game, world.model, world.histories.current(world.game.key).draws, table
    )
    assert sum(planner.count((STAKE,))[1] for planner in planners) == 3


def test_a_result_shared_by_several_choices_counts_for_each(tmp_path):
    """At 20 € with the Loto, 1, 2 or 5 tickets per draw can all end up with the same ones."""
    database, game, model = Database(tmp_path / "loto.sqlite3"), Loto(), model_of("random")
    version = Histories(database).save("loto", game.read_history(fake_file(loto_rows(60))).draws)
    table = GameTable(game, version.draws)
    before = coverage(database, game, model, version, table, 2_000, 100)
    shared = next(play for play in before.plays if len(play.choices) > 2)
    with database.write() as connection:
        versions = {"game_version": game.version, "version": model.fingerprint}
        test = add_test(connection, 1, version.id, game="loto", model="random", **versions)
        older = shared.choices[:1]  # a smaller set, from when the prices were different
        connection.execute(
            "INSERT INTO choice_sets VALUES (?, 'loto', ?)",
            (choices_id("loto", older).bytes, canonical(older)),
        )
        add_results(
            connection,
            test,
            1,
            game="loto",
            stakes=(2_000,),
            choices=choices_id("loto", older).bytes,
            variant=variant_id("random", model.fingerprint, shared.parameters).bytes,
        )

    after = coverage(database, game, model, version, table, 2_000, 100)

    assert after.states.count(TESTED) == 1
    tested = {(each.key, each.value) for each in after.values() if each.tested}
    counts = {choice["tickets"] for choice in shared.choices}
    labels = {"1 grille" if count == 1 else f"{count} grilles" for count in counts}
    assert {("tickets", label) for label in labels} <= tested
    database.close()
