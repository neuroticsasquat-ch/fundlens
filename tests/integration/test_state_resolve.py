"""`fundlens resolve --jurisdiction XX` on `test_trial`'s fake state beside the resolved federal
fixture, once its joins have passed their check (state foundation spec §8, ADR-0017, NEU-3138): its
donors are the ones a trial at the same threshold said, and no federal donor changes."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pytest
from typer.testing import Result

from fundlens import markers, paths, states
from fundlens.r2 import R2
from fundlens.resolve import runner
from fundlens.settings import get_settings
from tests.integration.conftest import Snapshot, build_snapshot
from tests.integration.test_incremental import crosswalk_rows
from tests.integration.test_resolve import MEMORY_LIMIT, clusters, resolve
from tests.integration.test_state_gold import STATE_BUILD, put_state_build, register_state
from tests.integration.test_trial import PEOPLE, RAISED, People, contributor_rows, key_of, trial

STATE = ("--jurisdiction", "XX", "--cycle", "2024")


def contribution_rows(code: str = "XX", people: People = PEOPLE) -> list[dict[str, Any]]:
    """A gift from each of `people` to state `code`'s one committee, as transform writes them."""
    return [
        {
            "cycle": 2024,
            "source": code.lower(),
            "jurisdiction": code,
            "source_record_id": n,
            "recipient_committee_id": f"{code}-1",
            "contributor_key": key_of(person, people),
            "entity_type": "IND",
            "amount": Decimal(100),
            "date": date(2024, 5, 1),
            "is_self_funding": False,
            "is_other_line": False,
            "is_non_contribution_account": False,
        }
        for n, person in enumerate(people, start=1)
    ]


@dataclass(frozen=True)
class Joined:
    """The state's trial at `RAISED`, its resolve at the same threshold, then a federal resolve,
    then the state's again after its keys left the working file, as a `resolve --full` leaves it."""

    trial: dict[str, int | None]
    # Those of its people the join guard refused.
    refused: set[str]
    before: dict[str, tuple[Any, ...]]
    after: dict[str, tuple[Any, ...]]
    federal_clusters: dict[str, str]
    result: Result
    federal: Result
    returned: Result
    last: dict[str, tuple[Any, ...]]
    snapshot: Snapshot


@pytest.fixture(scope="module")
def joined(
    resolved_snapshot: Snapshot, migrated_template: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Joined]:
    seen: dict[str, Any] = {}

    def steps(env: pytest.MonkeyPatch) -> None:
        register_state(env)
        env.setitem(states.STATES, "XX", replace(states.STATES["XX"], join_threshold=RAISED))
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        settings = get_settings()
        store = R2.from_settings(settings)
        work: Path = tmp_path_factory.mktemp("joined-files")
        tables = {"contributor": contributor_rows(), "contribution": contribution_rows()}
        put_state_build(store, tables, work)  # pyright: ignore[reportArgumentType]
        # With no RESOLVE_STATE_THRESHOLD, a trial runs at the threshold the state passed at.
        tried = trial(store, work)
        assert tried.record.state_threshold == RAISED
        seen["trial"] = {person: row["donor_id"] for person, row in tried.joins.items()}
        seen["refused"] = {p for p, row in tried.joins.items() if row["outcome"] == "refused"}
        seen["before"] = before = crosswalk_rows(settings.database_url)
        seen["federal_clusters"] = clusters(settings.data_dir)
        seen["result"] = resolve(*STATE)
        seen["after"] = crosswalk_rows(settings.database_url)
        seen["federal"] = resolve("--cycle", "2024")
        with duckdb.connect(paths.resolution_database(settings.data_dir)) as con:
            con.execute(
                "CREATE TEMP TABLE known AS SELECT unnest($keys::VARCHAR[]) AS contributor_key",
                {"keys": list(before)},
            )
            runner._forget_unknown(con, 2024)  # pyright: ignore[reportPrivateUsage]
        seen["returned"] = resolve(*STATE)
        seen["last"] = crosswalk_rows(settings.database_url)

    for snapshot in build_snapshot(
        "joined",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=resolved_snapshot,
    ):
        yield Joined(snapshot=snapshot, **seen)


def test_each_key_takes_the_donor_the_trial_said_or_a_new_one(joined: Joined) -> None:
    assert joined.result.exit_code == 0, joined.result.output
    # The donor has no key of `same_city`'s ZIP5: the join guard refuses it, so it has no id.
    assert key_of("same_city") not in joined.after
    given = {p: joined.after[key_of(p)][0] for p in PEOPLE if p != "same_city"}
    federal = {row[0] for row in joined.before.values()}

    assert joined.refused == {"same_city"}
    said = {p: donor for p, donor in joined.trial.items() if donor and p not in joined.refused}
    # `nearby_city` joins at the federal threshold, and not at the state's.
    assert set(said) == {"exact", "other_employer"}
    assert {person: given[person] for person in said} == said
    fresh = [given[person] for person in given if person not in said]
    assert len(set(fresh)) == len(fresh)
    assert federal.isdisjoint(fresh)


def test_no_federal_donor_or_cluster_changes(joined: Joined) -> None:
    assert {key: joined.after[key] for key in joined.before} == joined.before
    standing = clusters(joined.snapshot.data_dir)
    assert {key: standing[key] for key in joined.federal_clusters} == joined.federal_clusters


def test_the_states_silver_carries_its_donors_in_their_buckets(joined: Joined) -> None:
    store = joined.snapshot.store
    marker = markers.read("resolved", store, cycle=2024, build_id=STATE_BUILD, jurisdiction="XX")
    assert marker is not None
    assert marker.row_counts == {"cluster": len(PEOPLE) - 1, "contribution": len(PEOPLE)}
    given = {k: joined.after[k][0] if k in joined.after else None for k in map(key_of, PEOPLE)}
    prefix = paths.silver_partition("contribution", 2024, STATE_BUILD, "XX")
    # The refused key's gift is in the bucket its key hashes to.
    [(hashed,)] = duckdb.execute(
        f"SELECT (hash($key) % {paths.BUCKETS})::INTEGER", {"key": key_of("same_city")}
    ).fetchall()
    assert given[key_of("same_city")] is None
    parts = {
        f"{paths.silver_bucket(2024, STATE_BUILD, bucket, 'XX')}/{paths.part(0)}"
        for bucket in (hashed if d is None else d % paths.BUCKETS for d in given.values())
    }
    assert set(store.list_keys(prefix + "/")) == parts
    with duckdb.connect() as con:
        for table in ("contribution", "contributor"):
            local = paths.local_path(
                joined.snapshot.data_dir, paths.silver_partition(table, 2024, STATE_BUILD, "XX")
            )
            rows = con.execute(
                "SELECT contributor_key, donor_id FROM read_parquet(?, hive_partitioning = false)",
                [str(local / "**" / "*.parquet")],
            ).fetchall()
            assert dict(rows) == given, table


def test_the_next_federal_resolve_finds_its_baseline_and_nothing_new(joined: Joined) -> None:
    assert joined.federal.exit_code == 0, joined.federal.output
    assert "0 new contributor keys of" in joined.federal.output
    assert "join guard" not in joined.federal.output
    assert "crosswalk: 0 new donors, 0 keys re-pointed, 0 redirects" in joined.federal.output


def test_after_a_full_resolve_a_states_keys_return_to_their_donors(joined: Joined) -> None:
    assert joined.returned.exit_code == 0, joined.returned.output
    # The exact key is a federal one too, so it never left, and the refused one was never there.
    assert f"{len(PEOPLE) - 2} returning to the working file" in joined.returned.output
    assert joined.last == joined.after


def test_the_output_names_no_one(joined: Joined) -> None:
    output = joined.result.output
    assert f"XX 2024: build {STATE_BUILD}" in output
    assert f"state threshold {RAISED}" in output
    for name in ("DUBOIS", "FENWICK"):
        assert name not in output.upper()
