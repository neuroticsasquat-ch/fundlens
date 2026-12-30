"""The join guard (state foundation spec §8, ADR-0017, NEU-3450) on a small fake state beside the
resolved federal fixture: what a trial refuses, that a real run at the same threshold refuses the
same, and what a refused key's gifts carry. Its parts are in `tests/unit/test_join_guard.py`."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import duckdb
import psycopg
import pytest
from typer.testing import Result

from fundlens import markers, paths, states
from fundlens.r2 import R2
from fundlens.resolve import crosswalk
from fundlens.settings import get_settings
from tests.integration.conftest import Snapshot, build_snapshot
from tests.integration.test_incremental import crosswalk_rows
from tests.integration.test_resolve import MEMORY_LIMIT, clusters, resolve
from tests.integration.test_state_gold import STATE_BUILD, put_state_build, register_state
from tests.integration.test_state_resolve import contribution_rows
from tests.integration.test_trial import People, Tried, contributor_rows, key_of, trial

THRESHOLD = 0.95
# Three federal donors of the fixture. DUBOIS and BRANDVOLD have one key each and no middle initial.
# HAYWARD's donor also holds `MIXED`, two more keys with an initial each: several people in one.
PEOPLE: People = {
    "held": ("Dubois, Raymond", "Rockville", "20850", "Astrax", "Engineer"),
    "agrees": ("Dubois, Raymond", "Rockville", "20850", "Potomac Labs", "Chemist"),
    "other_zip": ("Dubois, Raymond", "Rockville", "20852", "Seneca Schools", "Teacher"),
    "other_first_name": ("Dubois, Ray", "Rockville", "20850", "Olney Books", "Librarian"),
    # Across the state: his employer and occupation join him to `agrees`, and so to the donor.
    "through_another": ("Dubois, Raymond", "Hagerstown", "21740", "Potomac Labs", "Chemist"),
    "mixed_held": ("Hayward, Lena", "Annapolis", "21401", "Annapolis Yacht Works", "Boatwright"),
    "mixed_agrees": ("Hayward, Lena", "Annapolis", "21401", "Potomac Labs", "Chemist"),
    "mixed_through": ("Hayward, Lena", "Hagerstown", "21740", "Potomac Labs", "Chemist"),
    # Each would leave the donor with one initial; together, with two.
    "initial_a": ("Brandvold, Ingrid A", "Annapolis", "21401", "Potomac Labs", "Chemist"),
    "initial_b": ("Brandvold, Ingrid B", "Annapolis", "21401", "Seneca Schools", "Teacher"),
    # One new donor, of the state's keys alone.
    "new_j": ("Fenwick, Rosalind J", "Bethesda", "20814", "Cascade Biologics", "Chemist"),
    "new_k": ("Fenwick, Rosalind K", "Bethesda", "20814", "Cascade Biologics", "Chemist"),
}
MIXED = ("HAYWARD, LENA A|21401||", "HAYWARD, LENA B|21401||")
REFUSED_NEW = {
    "other_zip",
    "other_first_name",
    "through_another",
    "mixed_agrees",
    "mixed_through",
    "initial_a",
    "initial_b",
}


def key(person: str) -> str:
    return key_of(person, PEOPLE)


def merge_people_into_one_donor(conninfo: str, database: Path) -> None:
    """Give HAYWARD's donor the keys `MIXED`, in the working file and the crosswalk alike, as a
    federal resolve that merged them left it."""
    held = key("mixed_held")
    with duckdb.connect(database) as con, psycopg.connect(conninfo) as conn:
        tables = [name for (name,) in con.execute("SHOW TABLES").fetchall()]
        for added in MIXED:
            for table in {"contributor", "cluster", "component", "unadjudicated"} & set(tables):
                con.execute(
                    f"INSERT INTO {table} SELECT * REPLACE ($added AS contributor_key)"
                    f" FROM {table} WHERE contributor_key = $held",
                    {"added": added, "held": held},
                )
            conn.execute(
                "INSERT INTO app.crosswalk (contributor_key, donor_id, assigned_at, build_id)"
                " SELECT %s, donor_id, assigned_at, build_id FROM app.crosswalk"
                " WHERE contributor_key = %s",
                (added, held),
            )


@dataclass(frozen=True)
class Guarded:
    """The state's trial, then its resolve at the same threshold, twice."""

    tried: Tried
    before: dict[str, tuple[Any, ...]]
    federal_clusters: dict[str, str]
    result: Result
    after: dict[str, tuple[Any, ...]]
    again: Result
    last: dict[str, tuple[Any, ...]]
    snapshot: Snapshot


@pytest.fixture(scope="module")
def guarded(
    resolved_snapshot: Snapshot, migrated_template: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Guarded]:
    seen: dict[str, Any] = {}

    def steps(env: pytest.MonkeyPatch) -> None:
        register_state(env)
        env.setitem(states.STATES, "XX", replace(states.STATES["XX"], join_threshold=THRESHOLD))
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        settings = get_settings()
        store = R2.from_settings(settings)
        work = tmp_path_factory.mktemp("guarded-files")
        merge_people_into_one_donor(
            settings.database_url, paths.resolution_database(settings.data_dir)
        )
        tables = {
            "contributor": contributor_rows(PEOPLE),
            "contribution": contribution_rows(people=PEOPLE),
        }
        put_state_build(store, tables, work)  # pyright: ignore[reportArgumentType]
        seen["tried"] = trial(store, work, PEOPLE)
        seen["before"] = crosswalk_rows(settings.database_url)
        seen["federal_clusters"] = clusters(settings.data_dir)
        for run, rows in (("result", "after"), ("again", "last")):
            seen[run] = resolve("--jurisdiction", "XX", "--cycle", "2024")
            assert seen[run].exit_code == 0, seen[run].output
            seen[rows] = crosswalk_rows(settings.database_url)

    for snapshot in build_snapshot(
        "guarded",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=resolved_snapshot,
    ):
        yield Guarded(snapshot=snapshot, **seen)


def test_the_trial_refuses_a_donor_of_two_initials_and_a_key_unlike_its_donors(
    guarded: Guarded,
) -> None:
    joins = guarded.tried.joins

    assert {person: (row["outcome"], row["refused_as"]) for person, row in joins.items()} == {
        "held": ("exact", None),
        "agrees": ("linked", None),
        "mixed_held": ("refused", "exact"),
        "new_j": ("none", None),
        "new_k": ("none", None),
    } | dict.fromkeys(REFUSED_NEW, ("refused", "linked"))
    # A refused key names the donor it was refused, and the pair that would have joined it.
    dubois, hayward = (guarded.before[key(p)][0] for p in ("held", "mixed_held"))
    assert joins["other_zip"]["donor_id"] == joins["through_another"]["donor_id"] == dubois
    assert joins["mixed_held"]["donor_id"] == joins["mixed_agrees"]["donor_id"] == hayward
    through = {person for person, row in joins.items() if row["through_state_key"]}
    assert through == {"through_another", "mixed_through"}
    assert joins["through_another"]["matched_key"] == key("agrees")
    assert joins["other_zip"]["match_probability"] >= THRESHOLD
    assert not any(joins[person]["near_miss_key"] for person in REFUSED_NEW)


def test_the_trial_counts_keys_and_dollars_joined_and_refused(guarded: Guarded) -> None:
    record = guarded.tried.record
    counts = (record.exact, record.linked, record.refused_exact, record.refused_linked)
    assert (record.keys, *counts, record.unjoined) == (12, 1, 1, 1, 7, 2)
    assert (record.new_donors_refused, record.donors) == (2, 1)
    # The two keys joined through another of the state's were both refused.
    assert record.linked_through_state_keys == 0
    # $100 a key.
    assert (record.amount_exact, record.amount_linked) == (100, 100)
    assert (record.amount_refused_exact, record.amount_refused_linked) == (100, 700)
    assert record.amount_unjoined == 200

    output = guarded.tried.result.output
    assert "join guard: 1 exact and 7 linked joins refused; 2 keys of new donors" in output
    assert "$100 exact, $100 linked, $100 refused exact, $700 refused linked, $200" in output


def test_the_real_run_refuses_what_the_trial_did_and_gives_no_id_to_a_refused_new_key(
    guarded: Guarded,
) -> None:
    assert "join guard: 7 new keys refused a donor" in guarded.result.output
    assert set(guarded.after) - set(guarded.before) == {
        key(person) for person in ("agrees", "new_j", "new_k")
    }
    assert guarded.after[key("agrees")][0] == guarded.before[key("held")][0]
    refused = {key(person) for person in REFUSED_NEW}
    with duckdb.connect(
        paths.resolution_database(guarded.snapshot.data_dir), read_only=True
    ) as con:
        tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
        assert "pending_key" not in tables
        for table in ("contributor", "cluster", "component", "unadjudicated", "crosswalk"):
            held = con.execute(f"SELECT contributor_key FROM {table}").fetchall()
            assert refused.isdisjoint(k for (k,) in held), table
        edges = con.execute("SELECT contributor_key_l, contributor_key_r FROM edge").fetchall()
        assert refused.isdisjoint(k for pair in edges for k in pair)


def test_no_federal_donor_or_cluster_changes(guarded: Guarded) -> None:
    # The refused exact key's donor among them: it keeps the key.
    assert {k: guarded.after[k] for k in guarded.before} == guarded.before
    standing = clusters(guarded.snapshot.data_dir)
    assert {k: standing[k] for k in guarded.federal_clusters} == guarded.federal_clusters


def test_a_refused_keys_gifts_carry_no_donor_id_and_sit_in_a_bucket(guarded: Guarded) -> None:
    dubois = guarded.after[key("held")][0]
    # The new donor of two initials is in the crosswalk, and its gifts are not stamped either.
    assert guarded.after[key("new_j")][0] == guarded.after[key("new_k")][0]
    expected = dict.fromkeys(map(key, PEOPLE)) | {key("held"): dubois, key("agrees"): dubois}

    data_dir = guarded.snapshot.data_dir
    with duckdb.connect() as con:
        for table in ("contribution", "contributor"):
            local = paths.local_path(
                data_dir, paths.silver_partition(table, 2024, STATE_BUILD, "XX")
            )
            rows = con.execute(
                "SELECT contributor_key, donor_id FROM read_parquet(?, hive_partitioning = false)",
                [str(local / "**" / "*.parquet")],
            ).fetchall()
            assert len(rows) == len(PEOPLE)
            assert dict(rows) == expected, table
        contribution = paths.silver_partition("contribution", 2024, STATE_BUILD, "XX")
        buckets = {paths.silver_bucket(2024, STATE_BUILD, n, "XX"): n for n in range(paths.BUCKETS)}
        for listed in guarded.snapshot.store.list_keys(contribution + "/"):
            directory, _, _ = listed.rpartition("/")
            assert directory in buckets, listed
            donors = con.execute(
                "SELECT DISTINCT donor_id FROM read_parquet(?, hive_partitioning = false)"
                " WHERE donor_id IS NOT NULL",
                [str(paths.local_path(data_dir, listed))],
            ).fetchall()
            assert {donor % paths.BUCKETS for (donor,) in donors} <= {buckets[directory]}
    marker = markers.read(
        "resolved", guarded.snapshot.store, cycle=2024, build_id=STATE_BUILD, jurisdiction="XX"
    )
    assert marker is not None
    assert marker.row_counts == {
        "cluster": len(PEOPLE) - len(REFUSED_NEW),
        "contribution": len(PEOPLE),
    }


def test_a_second_stamp_finds_the_build_current(
    guarded: Guarded, monkeypatch: pytest.MonkeyPatch
) -> None:
    def rewrite(*args: Any) -> None:
        raise AssertionError("the build was written again")

    monkeypatch.setattr(crosswalk, "_swap_in", rewrite)
    data_dir = guarded.snapshot.data_dir
    with duckdb.connect(paths.resolution_database(data_dir), read_only=True) as con:
        rows = crosswalk.onto_silver(
            con,
            guarded.snapshot.store,
            cycle=2024,
            build_id=STATE_BUILD,
            data_dir=data_dir,
            jurisdiction="XX",
        )
    assert rows == len(PEOPLE)


def test_the_next_run_judges_the_refused_keys_again_and_changes_nothing(guarded: Guarded) -> None:
    assert "7 new contributor keys of 12" in guarded.again.output
    assert "join guard: 7 new keys refused a donor" in guarded.again.output
    assert guarded.last == guarded.after


def test_the_output_names_no_one(guarded: Guarded) -> None:
    for output in (guarded.tried.result.output, guarded.result.output):
        for name in ("DUBOIS", "HAYWARD", "BRANDVOLD", "FENWICK"):
            assert name not in output.upper()
