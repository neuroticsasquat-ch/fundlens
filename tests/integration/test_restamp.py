"""The weekly restamp of a state's other live cycles (state foundation spec §3.5, NEU-3451): a donor
that fails the join guard after an older cycle was resolved comes off that cycle's gifts too. A
restamp that fails in a whole weekly run, load and publish included, is in
`test_weekly_states.py`."""

import io
from collections.abc import Iterator
from contextlib import redirect_stdout
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pytest

from fundlens import cli, markers, paths, states
from fundlens.r2 import R2
from fundlens.resolve import crosswalk, runner
from fundlens.settings import get_settings
from fundlens.transform.runner import Limits
from tests.integration.conftest import Snapshot, build_snapshot
from tests.integration.test_incremental import crosswalk_rows
from tests.integration.test_join_guard import MIXED, merge_people_into_one_donor
from tests.integration.test_resolve import MEMORY_LIMIT, resolve
from tests.integration.test_state_gold import STATE_BUILD, put_state_build, register_state
from tests.integration.test_state_resolve import contribution_rows
from tests.integration.test_trial import People, contributor_rows, key_of

# Live and never resolved; live and resolved; the run's.
UNRESOLVED, OLDER, NEWER = 2020, 2022, 2024
LIVE = "20261220T030000Z"
FAILED_BUILD = "20261222T030000Z"
# `mixed_held` is on the donor `merge_people_into_one_donor` gives two middle initials.
PEOPLE: People = {
    "held": ("Dubois, Raymond", "Rockville", "20850", "Astrax", "Engineer"),
    "mixed_held": ("Hayward, Lena", "Annapolis", "21401", "Annapolis Yacht Works", "Boatwright"),
}


def put_build(store: R2, work: Path, *, cycle: int, build_id: str) -> None:
    tables = {
        "contributor": contributor_rows(PEOPLE),
        "contribution": [row | {"cycle": cycle} for row in contribution_rows(people=PEOPLE)],
    }
    put_state_build(store, tables, work, build_id=build_id, cycle=cycle)  # pyright: ignore[reportArgumentType]


def donors(data_dir: Path, table: str) -> dict[str, int | None]:
    """The donor_id of each key's rows in the older cycle's local `table`."""
    prefix = paths.silver_partition(table, OLDER, LIVE, "XX")  # pyright: ignore[reportArgumentType]
    rows = duckdb.execute(
        "SELECT contributor_key, donor_id FROM read_parquet(?, hive_partitioning = false)",
        [str(paths.local_path(data_dir, prefix) / "**" / "*.parquet")],
    ).fetchall()
    assert len(rows) == len(PEOPLE)
    return dict(rows)


def older_objects(store: R2) -> dict[str, bytes]:
    prefix = paths.silver_partition("contribution", OLDER, LIVE, "XX")
    return {key: store.get(key) for key in store.list_keys(prefix + "/")}


@dataclass(frozen=True)
class Weekly:
    """The state's weekly steps for the newer cycle, twice: R2 fails while the older one is being
    restamped, then nothing does."""

    donor: dict[str, int]
    before: dict[str, int | None]
    # The older cycle's contribution parts in R2 before the steps that failed, and after them.
    r2_before: dict[str, bytes]
    r2_after_failure: dict[str, bytes]
    failed_first: set[str]
    built: list[str]
    failed: set[str]
    output: str
    snapshot: Snapshot


def restamp(snapshot_dir: Path, store: R2) -> list[crosswalk.Restamped]:
    return list(
        runner.restamp_live(
            store,
            jurisdiction="XX",
            but=NEWER,
            data_dir=snapshot_dir,
            limits=Limits(MEMORY_LIMIT, max_temp_directory_size="1GB", threads=None),
        )
    )


@pytest.fixture(scope="module")
def weekly(
    resolved_snapshot: Snapshot, migrated_template: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Weekly]:
    seen: dict[str, Any] = {}

    def steps(env: pytest.MonkeyPatch) -> None:
        register_state(env)
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        settings = get_settings()
        store = R2.from_settings(settings)
        data_dir = settings.data_dir
        work = tmp_path_factory.mktemp("restamp-files")

        def extract(cycle: int, store: R2, *, build_id: str, **_: Any) -> list[states.Extracted]:
            now = datetime.now(UTC)
            markers.write(
                "extracted",
                store,
                cycle=cycle,
                build_id=build_id,
                started_at=now,
                finished_at=now,
                row_counts={},
                jurisdiction="XX",
            )
            return []

        def seats(**_: object) -> None:
            pass

        def transform(*, cycle: int, build_id: str, jurisdiction: str) -> None:
            put_build(store, work, cycle=cycle, build_id=build_id)

        env.setitem(
            states.STATES, "XX", replace(states.STATES["XX"], extract=extract, join_threshold=0.95)
        )
        env.setattr(cli, "transform", transform)
        env.setattr(cli, "seats", seats)

        for cycle in (OLDER, NEWER):
            put_build(store, work, cycle=cycle, build_id=LIVE)
            result = resolve("--jurisdiction", "XX", "--cycle", str(cycle))
            assert result.exit_code == 0, result.output
        put_build(store, work, cycle=UNRESOLVED, build_id=LIVE)
        markers.write_live(store, {UNRESOLVED: LIVE, OLDER: LIVE, NEWER: LIVE}, "XX")
        rows = crosswalk_rows(settings.database_url)
        seen["donor"] = {person: rows[key_of(person, PEOPLE)][0] for person in PEOPLE}
        seen["before"] = donors(data_dir, "contribution")
        seen["r2_before"] = older_objects(store)

        # A week's federal keys give HAYWARD's donor a second middle initial.
        database = paths.resolution_database(data_dir)
        merge_people_into_one_donor(settings.database_url, database)
        with duckdb.connect(database) as con:
            con.execute(
                "INSERT INTO crosswalk SELECT unnest($added::VARCHAR[]), $donor",
                {"added": list(MIXED), "donor": seen["donor"]["mixed_held"]},
            )

        delete = R2.delete_keys
        with pytest.MonkeyPatch.context() as broken:

            def once(self: R2, keys: list[str]) -> int:
                broken.setattr(R2, "delete_keys", delete)
                raise OSError("R2 went away")

            # The new parts are up beside the old ones, which is when a reader counts gifts twice.
            broken.setattr(R2, "delete_keys", once)
            builds = cli._StateBuilds(NEWER, FAILED_BUILD)  # pyright: ignore[reportPrivateUsage]
            assert builds.build() == []
        seen["failed_first"] = builds.failed
        seen["r2_after_failure"] = older_objects(store)

        builds = cli._StateBuilds(NEWER, STATE_BUILD)  # pyright: ignore[reportPrivateUsage]
        with redirect_stdout(io.StringIO()) as output:
            seen["built"] = builds.build()
        seen["failed"], seen["output"] = builds.failed, output.getvalue()

    for snapshot in build_snapshot(
        "restamp",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=resolved_snapshot,
    ):
        yield Weekly(snapshot=snapshot, **seen)


def test_a_donor_the_guard_comes_to_refuse_leaves_the_older_cycles_gifts(weekly: Weekly) -> None:
    held, mixed = (key_of(person, PEOPLE) for person in ("held", "mixed_held"))
    assert weekly.before == {held: weekly.donor["held"], mixed: weekly.donor["mixed_held"]}
    assert (weekly.built, weekly.failed) == (["XX"], set())
    line = f"XX {OLDER}: restamped build {LIVE}, 1 of 2 contributions changed donor\n"
    assert line in weekly.output

    for table in ("contribution", "contributor"):
        assert donors(weekly.snapshot.data_dir, table) == {held: weekly.donor["held"], mixed: None}
    # R2 holds what the cache does.
    data_dir = weekly.snapshot.data_dir
    objects = older_objects(weekly.snapshot.store)
    assert objects != weekly.r2_before
    assert objects == {key: paths.local_path(data_dir, key).read_bytes() for key in objects}


def test_a_restamp_that_dies_part_way_fails_the_state_and_leaves_r2_as_it_was(
    weekly: Weekly,
) -> None:
    assert weekly.failed_first == {"XX"}
    # No sentinel among them: the federal load, which reads this live build, would stop at it.
    assert weekly.r2_after_failure == weekly.r2_before


def test_with_no_local_copy_a_half_written_build_is_left_alone(
    weekly: Weekly, tmp_path: Path
) -> None:
    store = weekly.snapshot.store
    sentinel = paths.rewrite_sentinel(OLDER, LIVE, "XX")
    before = older_objects(store)
    store.put(sentinel, b"")
    try:
        runner.put_back_live(store, jurisdiction="XX", data_dir=tmp_path)
        assert older_objects(store) == before | {sentinel: b""}
    finally:
        store.delete_keys([sentinel])


def test_a_cycle_whose_stamps_are_current_is_not_written_nor_one_never_resolved(
    weekly: Weekly, monkeypatch: pytest.MonkeyPatch
) -> None:
    def rewrite(*args: Any) -> None:
        raise AssertionError("the build was written again")

    monkeypatch.setattr(crosswalk, "_swap_in", rewrite)

    assert restamp(weekly.snapshot.data_dir, weekly.snapshot.store) == [
        crosswalk.Restamped(OLDER, LIVE, contributions=len(PEOPLE), changed=0)
    ]
