"""What a state's trial resolve says each key would join (state foundation spec §8, NEU-3134), read
from hand-made linkage tables, and the working files it refuses. The command over a fixture is
`tests/integration/test_trial.py`."""

from pathlib import Path
from typing import Any

import duckdb
import pytest

from fundlens.resolve import runner

write_joins = runner._write_joins  # pyright: ignore[reportPrivateUsage]
count_joins = runner._count_joins  # pyright: ignore[reportPrivateUsage]
check_settled = runner._check_settled  # pyright: ignore[reportPrivateUsage]


# One person's keys to the join guard, which is not what these tests are about.
FED_A, FED_B, FED_C, BACK_A, BACK_B, ST_1, ST_2, ST_3 = (
    f"DOE, JAN|02138|{employer}|"
    for employer in ("FED A", "FED B", "FED C", "BACK A", "BACK B", "ST 1", "ST 2", "ST 3")
)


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
        "CREATE TEMP TABLE build AS SELECT unnest($keys::VARCHAR[]) AS contributor_key,"
        " 1 AS amount_total",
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
        clusters={FED_A: FED_A, FED_B: FED_A, FED_C: FED_C, ST_1: FED_A}
        | {ST_2: FED_A, ST_3: ST_3},
        known={FED_A: 1, FED_B: 1, FED_C: 2},
        new=[ST_1, ST_2, ST_3],
        edges=[
            (FED_A, ST_1, 0.96),
            (FED_B, ST_1, 0.99),
            (FED_C, ST_1, 0.93),
            # Its own pair with the donor is too weak: `st 1` joins it.
            (FED_A, ST_2, 0.94),
            (ST_1, ST_2, 0.97),
            (FED_A, ST_3, 0.91),
            (FED_C, ST_3, 0.92),
        ],
    )

    found = joins(con, [FED_B, ST_1, ST_2, ST_3], tmp_path)

    assert found == {
        # Held by the crosswalk already: joined exactly, and never scored.
        FED_B: {"outcome": "exact", "refused_as": None, "donor_id": 1} | NO_MATCH | NO_MISS,
        ST_1: {
            "outcome": "linked",
            "refused_as": None,
            "donor_id": 1,
            "match_probability": 0.99,
            "matched_key": FED_B,
            "through_state_key": False,
            "near_miss_probability": 0.93,
            "near_miss_key": FED_C,
            "near_miss_donor_id": 2,
        },
        ST_2: {
            "outcome": "linked",
            "refused_as": None,
            "donor_id": 1,
            "match_probability": 0.97,
            "matched_key": ST_1,
            "through_state_key": True,
        }
        | NO_MISS,
        ST_3: {"outcome": "none", "refused_as": None, "donor_id": None}
        | NO_MATCH
        | {"near_miss_probability": 0.92, "near_miss_key": FED_C, "near_miss_donor_id": 2},
    }


def test_a_new_key_joining_only_returning_keys_takes_the_donor_with_the_most_dollars(
    tmp_path: Path,
) -> None:
    # The crosswalk holds both, but the working file had lost them: they are linked as new keys.
    con = linked_file(
        clusters={BACK_A: BACK_A, BACK_B: BACK_A, ST_1: BACK_A},
        known={BACK_A: 1, BACK_B: 2},
        new=[BACK_A, BACK_B, ST_1],
        edges=[(BACK_A, ST_1, 0.98), (BACK_B, ST_1, 0.97)],
        amounts={BACK_A: 10, BACK_B: 500},
    )

    found = joins(con, [BACK_A, BACK_B, ST_1], tmp_path)

    assert {key: (row["outcome"], row["donor_id"]) for key, row in found.items()} == {
        BACK_A: ("exact", 1),
        BACK_B: ("exact", 2),
        ST_1: ("linked", 2),
    }
    # The strongest pair with a key now of that donor. Neither key is a donor it did not join.
    assert found[ST_1]["matched_key"] == BACK_A
    assert found[ST_1]["near_miss_key"] is None


def test_a_key_joining_a_returning_key_its_donor_has_left_behind_joins_no_donor(
    tmp_path: Path,
) -> None:
    # Donor 1 stays with the cluster holding most of its dollars; `back a`, apart from it, would
    # be a new donor's, and `st 1` with it.
    con = linked_file(
        clusters={FED_A: FED_A, BACK_A: BACK_A, ST_1: BACK_A, ST_2: BACK_A},
        known={FED_A: 1, BACK_A: 1},
        new=[BACK_A, ST_1, ST_2],
        edges=[(BACK_A, ST_1, 0.98), (ST_1, ST_2, 0.99)],
        amounts={FED_A: 500},
    )

    found = joins(con, [ST_1, ST_2], tmp_path)

    unjoined = {"outcome": "none", "refused_as": None, "donor_id": None} | NO_MATCH | NO_MISS
    assert found == {ST_1: unjoined, ST_2: unjoined}


def test_a_key_unlike_the_returning_key_it_joins_is_counted_refused_a_new_donor(
    tmp_path: Path,
) -> None:
    # As above, but `far` has another ZIP5: a real run would refuse it, though it joins no donor
    # that stands.
    far = "DOE, JAN|02139|ST 1|"
    con = linked_file(
        clusters={FED_A: FED_A, BACK_A: BACK_A, far: BACK_A, ST_2: BACK_A},
        known={FED_A: 1, BACK_A: 1},
        new=[BACK_A, far, ST_2],
        edges=[(BACK_A, far, 0.98), (BACK_A, ST_2, 0.99)],
        amounts={FED_A: 500},
    )

    found = joins(con, [far, ST_2], tmp_path)
    counts = count_joins(con, tmp_path / "contributor", tmp_path / "join.parquet")

    assert {row["outcome"] for row in found.values()} == {"none"}
    assert (counts["unjoined"], counts["refused_linked"]) == (2, 0)
    assert counts["new_donors_refused"] == 1


def test_a_working_file_a_dead_resolve_left_its_keys_in_is_refused() -> None:
    settled = linked_file(clusters={"a": "a"}, known={"a": 1}, new=[], edges=[])
    check_settled(settled)

    settled.execute("CREATE TABLE pending_key AS SELECT 'a' AS contributor_key")
    with pytest.raises(runner.NoBaseline, match="run that `fundlens resolve` again first"):
        check_settled(settled)

    unknown = linked_file(clusters={"a": "a", "b": "b"}, known={"a": 1}, new=[], edges=[])
    with pytest.raises(runner.NoBaseline, match="1 the crosswalk lacks"):
        check_settled(unknown)
