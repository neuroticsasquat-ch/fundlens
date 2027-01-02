"""`gold_top_donor_not_self_funding.sql` (spec §2) on hand-made rows of two cycles, through `check`
as the load runs it: once for each cycle gold holds, whichever one is being loaded (NEU-3493)."""

import shutil
from collections.abc import Iterator, Sequence
from pathlib import Path

import duckdb
import pytest

from fundlens.transform.runner import ChecksFailed, check

CHECK = "gold_top_donor_not_self_funding.sql"
CHECKS = Path(__file__).resolve().parents[2] / "sql" / "checks"
# The cycle being loaded, and one carried over from its live build.
LOADED, CARRIED = 2024, 2022
OWNER, GIVER = 1, 2


@pytest.fixture(scope="module")
def sql_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """An `SQL_DIR` whose only gold check is this one."""
    directory = tmp_path_factory.mktemp("sql")
    (directory / "checks").mkdir()
    shutil.copy(CHECKS / CHECK, directory / "checks" / CHECK)
    return directory


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    """One candidate, H1, with one committee, C1, in a race of each cycle. OWNER is the candidate,
    who gave their own campaign 5,000 in each; GIVER gave it 300 in 2022 and 200 in 2024, and is
    every list's one donor."""
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA silver")
        con.execute(
            "CREATE TABLE silver.contribution AS SELECT * FROM (VALUES"
            f" (2022, {OWNER}, 'H1', 'C1', 5000, true), (2022, {GIVER}, 'H1', 'C1', 300, false),"
            f" (2024, {OWNER}, 'H1', 'C1', 5000, true), (2024, {GIVER}, 'H1', 'C1', 200, false)"
            ") AS t(cycle, donor_id, candidate_id, recipient_committee_id, amount,"
            " is_self_funding)"
        )
        con.execute(
            "CREATE TABLE race AS SELECT * FROM (VALUES ('R22', 2022), ('R24', 2024))"
            " AS t(race_id, cycle)"
        )
        con.execute(
            "CREATE TABLE candidate_cycle AS SELECT 'H1' AS candidate_id, cycle, race_id FROM race"
        )
        con.execute(
            "CREATE TABLE race_top_donor AS SELECT * FROM (VALUES"
            f" ('R22', {GIVER}, 300), ('R24', {GIVER}, 200)) AS t(race_id, donor_id, amount)"
        )
        for table, column, group in (
            ("candidate_top_donor", "candidate_id", "H1"),
            ("committee_top_donor", "committee_id", "C1"),
        ):
            con.execute(
                f"CREATE TABLE {table} AS SELECT '{group}' AS {column}, * FROM (VALUES"
                f" (2022, {GIVER}, 300), (2024, {GIVER}, 200)) AS t(cycle, donor_id, amount)"
            )
        yield con


def run(
    con: duckdb.DuckDBPyConnection,
    sql_dir: Path,
    *,
    cycles: Sequence[int] = (CARRIED, LOADED),
    steps: list[str] | None = None,
) -> None:
    check(
        con,
        sql_dir,
        {"cycle": LOADED, "build_id": "B"},
        tier="gold",
        consequence="nothing loaded",
        after=None if steps is None else steps.append,
        cycles=cycles,
    )


def test_lists_with_no_own_money_pass_with_a_step_for_each_cycle(
    con: duckdb.DuckDBPyConnection, sql_dir: Path
) -> None:
    steps: list[str] = []

    run(con, sql_dir, steps=steps)

    assert steps == [f"gold check {CHECK} {CARRIED}", f"gold check {CHECK} {LOADED}"]


@pytest.mark.parametrize("cycle", [CARRIED, LOADED])
@pytest.mark.parametrize(
    ("table", "group"),
    [("race_top_donor", "R"), ("candidate_top_donor", "H1"), ("committee_top_donor", "C1")],
)
# The candidate listed for their own money, and a donor whose amount has it added.
@pytest.mark.parametrize(("donor", "amount"), [(OWNER, 5000), (GIVER, 5300)])
def test_own_money_in_any_list_of_any_cycle_fails(
    con: duckdb.DuckDBPyConnection,
    sql_dir: Path,
    cycle: int,
    table: str,
    group: str,
    donor: int,
    amount: int,
) -> None:
    own = f"race_id = 'R{cycle % 100}'" if table == "race_top_donor" else f"cycle = {cycle}"
    con.execute(f"UPDATE {table} SET donor_id = {donor}, amount = {amount} WHERE {own}")

    with pytest.raises(ChecksFailed) as failed:
        run(con, sql_dir)

    group_id = f"R{cycle % 100}" if table == "race_top_donor" else group
    # The one row, of its own cycle's run alone.
    assert str(failed.value) == (
        f"gold checks failed, nothing loaded:\n{CHECK}: {(table, group_id, donor, amount)}"
    )


def test_a_check_run_by_cycle_refuses_to_check_no_cycle(
    con: duckdb.DuckDBPyConnection, sql_dir: Path
) -> None:
    with pytest.raises(ValueError, match=CHECK):
        run(con, sql_dir, cycles=())
