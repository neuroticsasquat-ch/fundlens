"""What a state's trial resolve says each key would join (state foundation spec §8, NEU-3134), read
from hand-made linkage tables, and the working files it refuses. The command over a fixture is
`tests/integration/test_trial.py`."""

from pathlib import Path
from typing import Any

import duckdb
import pytest

from fundlens.resolve import runner

write_joins = runner._write_joins  # pyright: ignore[reportPrivateUsage]
check_settled = runner._check_settled  # pyright: ignore[reportPrivateUsage]


def linked_file(
    *,
    clusters: dict[str, str],
    known: dict[str, int],
    new: list[str],
    edges: list[tuple[str, str, float]],
    amounts: dict[str, int] | None = None,
) -> duckdb.DuckDBPyConnection:
    """A working file as `attach` leaves it: each key's cluster, the crosswalk `known`, the keys
    linked this run `new` and their edges. A key's dollars are 1 unless `amounts` says otherwise."""
    con = duckdb.connect()
    keys = sorted(clusters)
    con.execute(
        "CREATE TABLE contributor AS SELECT unnest($keys::VARCHAR[]) AS contributor_key,"
        " unnest($amounts::INTEGER[]) AS amount_total",
        {"keys": keys, "amounts": [(amounts or {}).get(key, 1) for key in keys]},
    )
    con.execute(
        "CREATE TABLE cluster AS SELECT unnest($keys::VARCHAR[]) AS contributor_key,"
        " unnest($ids::VARCHAR[]) AS cluster_id",
        {"keys": keys, "ids": [clusters[key] for key in keys]},
    )
    con.execute(
        "CREATE TEMP TABLE known AS SELECT unnest($keys::VARCHAR[]) AS contributor_key,"
        " unnest($ids::BIGINT[]) AS donor_id",
        {"keys": list(known), "ids": list(known.values())},
    )
    con.execute(
        "CREATE TEMP TABLE new_key AS SELECT unnest($keys::VARCHAR[]) AS contributor_key",
        {"keys": new},
    )
    con.execute(
        "CREATE TABLE new_edge AS SELECT unnest($l::VARCHAR[]) AS contributor_key_l,"
        " unnest($r::VARCHAR[]) AS contributor_key_r, unnest($p::DOUBLE[]) AS match_probability",
        {
            "l": [left for left, _, _ in edges],
            "r": [right for _, right, _ in edges],
            "p": [probability for *_, probability in edges],
        },
    )
    return con


def joins(con: duckdb.DuckDBPyConnection, keys: list[str], work: Path) -> dict[str, dict[str, Any]]:
    """`_write_joins` for a build whose keys are `keys`, by key."""
    partition = work / "contributor"
    partition.mkdir()
    con.execute(
        "CREATE TEMP TABLE build AS SELECT unnest($keys::VARCHAR[]) AS contributor_key",
        {"keys": keys},
    )
    con.execute(f"COPY build TO '{partition / 'part-0000.parquet'}' (FORMAT parquet)")
    write_joins(con, partition, work / "join.parquet", state_threshold=0.95)
    found = con.execute(f"SELECT * FROM read_parquet('{work / 'join.parquet'}')")
    names = [column[0] for column in found.description or []]
    return {row[0]: dict(zip(names[1:], row[1:], strict=True)) for row in found.fetchall()}


NO_MATCH = {"match_probability": None, "matched_key": None, "through_state_key": False}
NO_MISS = {"near_miss_probability": None, "near_miss_key": None, "near_miss_donor_id": None}


def test_each_key_has_its_donor_the_pair_that_joined_it_and_its_best_near_miss(
    tmp_path: Path,
) -> None:
    con = linked_file(
        clusters={"fed a": "fed a", "fed b": "fed a", "fed c": "fed c", "st 1": "fed a"}
        | {"st 2": "fed a", "st 3": "st 3"},
        known={"fed a": 1, "fed b": 1, "fed c": 2},
        new=["st 1", "st 2", "st 3"],
        edges=[
            ("fed a", "st 1", 0.96),
            ("fed b", "st 1", 0.99),
            ("fed c", "st 1", 0.93),
            # Its own pair with the donor is too weak: `st 1` joins it.
            ("fed a", "st 2", 0.94),
            ("st 1", "st 2", 0.97),
            ("fed a", "st 3", 0.91),
            ("fed c", "st 3", 0.92),
        ],
    )

    found = joins(con, ["fed b", "st 1", "st 2", "st 3"], tmp_path)

    assert found == {
        # Held by the crosswalk already: joined exactly, and never scored.
        "fed b": {"outcome": "exact", "donor_id": 1} | NO_MATCH | NO_MISS,
        "st 1": {
            "outcome": "linked",
            "donor_id": 1,
            "match_probability": 0.99,
            "matched_key": "fed b",
            "through_state_key": False,
            "near_miss_probability": 0.93,
            "near_miss_key": "fed c",
            "near_miss_donor_id": 2,
        },
        "st 2": {
            "outcome": "linked",
            "donor_id": 1,
            "match_probability": 0.97,
            "matched_key": "st 1",
            "through_state_key": True,
        }
        | NO_MISS,
        "st 3": {"outcome": "none", "donor_id": None}
        | NO_MATCH
        | {"near_miss_probability": 0.92, "near_miss_key": "fed c", "near_miss_donor_id": 2},
    }


def test_a_new_key_joining_only_returning_keys_takes_the_donor_with_the_most_dollars(
    tmp_path: Path,
) -> None:
    # The crosswalk holds both, but the working file had lost them: they are linked as new keys.
    con = linked_file(
        clusters={"back a": "back a", "back b": "back a", "st 1": "back a"},
        known={"back a": 1, "back b": 2},
        new=["back a", "back b", "st 1"],
        edges=[("back a", "st 1", 0.98), ("back b", "st 1", 0.97)],
        amounts={"back a": 10, "back b": 500},
    )

    found = joins(con, ["back a", "back b", "st 1"], tmp_path)

    assert {key: (row["outcome"], row["donor_id"]) for key, row in found.items()} == {
        "back a": ("exact", 1),
        "back b": ("exact", 2),
        "st 1": ("linked", 2),
    }
    # The strongest pair with a key now of that donor. Neither key is a donor it did not join.
    assert found["st 1"]["matched_key"] == "back a"
    assert found["st 1"]["near_miss_key"] is None


def test_a_key_joining_a_returning_key_its_donor_has_left_behind_joins_no_donor(
    tmp_path: Path,
) -> None:
    # Donor 1 stays with the cluster holding most of its dollars; `back a`, apart from it, would
    # be a new donor's, and `st 1` with it.
    con = linked_file(
        clusters={"fed a": "fed a", "back a": "back a", "st 1": "back a", "st 2": "back a"},
        known={"fed a": 1, "back a": 1},
        new=["back a", "st 1", "st 2"],
        edges=[("back a", "st 1", 0.98), ("st 1", "st 2", 0.99)],
        amounts={"fed a": 500},
    )

    found = joins(con, ["st 1", "st 2"], tmp_path)

    unjoined = {"outcome": "none", "donor_id": None} | NO_MATCH | NO_MISS
    assert found == {"st 1": unjoined, "st 2": unjoined}


def test_a_working_file_a_dead_resolve_left_its_keys_in_is_refused() -> None:
    settled = linked_file(clusters={"a": "a"}, known={"a": 1}, new=[], edges=[])
    check_settled(settled)

    settled.execute("CREATE TABLE returning_key AS SELECT 'a' AS contributor_key")
    with pytest.raises(runner.NoBaseline, match="run that `fundlens resolve` again first"):
        check_settled(settled)

    unknown = linked_file(clusters={"a": "a", "b": "b"}, known={"a": 1}, new=[], edges=[])
    with pytest.raises(runner.NoBaseline, match="1 the crosswalk lacks"):
        check_settled(unknown)
