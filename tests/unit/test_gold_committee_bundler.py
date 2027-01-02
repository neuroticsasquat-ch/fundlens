"""Gold `committee_bundler` (every-FEC-dollar spec §9, NEU-3156) on hand-made silver rows: each
bundler of a committee `committee_cycle` holds, ranked by the amount, under the candidate the
committee is credited to; and its checks failing on rows the model never writes."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from fundlens.transform.runner import render

SQL = Path(__file__).resolve().parents[2] / "sql"
MODEL = SQL / "gold" / "30_committee_bundler.sql"
CHECKS = SQL / "checks"
BUNDLER_COLUMNS = (
    "cycle INTEGER, source_record_id BIGINT, committee_id VARCHAR, bundler_name VARCHAR,"
    " bundler_entity_type VARCHAR, street VARCHAR, city VARCHAR, state VARCHAR, zip VARCHAR,"
    " employer VARCHAR, occupation VARCHAR, amount DECIMAL(16, 2), coverage_start DATE,"
    " coverage_end DATE"
)


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA silver")
        con.execute(f"CREATE TABLE silver.bundler ({BUNDLER_COLUMNS})")
        # Three committees of 2024 and one of 2022; ALIAS's id redirects to CASEY's.
        con.execute(
            "CREATE TABLE committee_cycle (committee_id VARCHAR, cycle INTEGER);"
            " INSERT INTO committee_cycle VALUES ('C1', 2024), ('C2', 2024), ('C3', 2024),"
            " ('C1', 2022);"
            " CREATE TABLE credited (cycle INTEGER, committee_id VARCHAR, candidate_id VARCHAR,"
            " is_converted BOOLEAN);"
            # C1 is CASEY's campaign (under an alias id in 2024 and his own in 2022), C2 is
            # credited to a candidate candidate_cycle holds no row of, C3 to nobody (a party).
            " INSERT INTO credited VALUES (2024, 'C1', 'ALIAS', false),"
            " (2022, 'C1', 'CASEY', false), (2024, 'C2', 'GHOST', false);"
            " CREATE TABLE candidate_cycle (cycle INTEGER, candidate_id VARCHAR);"
            " INSERT INTO candidate_cycle VALUES (2024, 'CASEY'), (2022, 'CASEY');"
            " CREATE TABLE candidate_redirect (old_candidate_id VARCHAR, candidate_id VARCHAR);"
            " INSERT INTO candidate_redirect VALUES ('ALIAS', 'CASEY')"
        )
        yield con


def bundle(
    con: duckdb.DuckDBPyConnection,
    n: int,
    committee: str,
    name: str | None,
    amount: int | None,
    *,
    cycle: int = 2024,
    end: str = "2024-06-30",
) -> None:
    con.execute(
        "INSERT INTO silver.bundler VALUES (?, ?, ?, ?, 'ORG', '1 MAIN ST', 'WASHINGTON', 'DC',"
        " '20001', NULL, NULL, ?, DATE '2024-01-01', ?::DATE)",
        [cycle, n, committee, name, amount, end],
    )


def build(con: duckdb.DuckDBPyConnection) -> list[tuple[object, ...]]:
    con.execute(render(MODEL, {}))
    return con.execute(
        "SELECT committee_id, cycle, rank, candidate_id, bundler_name, amount"
        " FROM committee_bundler ORDER BY cycle, committee_id, rank"
    ).fetchall()


def failing(con: duckdb.DuckDBPyConnection, check: str) -> list[tuple[object, ...]]:
    return con.execute(render(CHECKS / check, {})).fetchall()


def test_bundlers_are_ranked_by_amount_and_listed_under_the_candidate_credited(
    con: duckdb.DuckDBPyConnection,
) -> None:
    bundle(con, 1, "C1", "LOBBYIST B", 500)
    bundle(con, 2, "C1", "LOBBYIST A", 9_000)
    # A tie in the amount goes to the name, then to the earlier report; no amount is last.
    bundle(con, 3, "C1", "LOBBYIST D", 500)
    bundle(con, 4, "C1", "LOBBYIST B", 500, end="2024-03-31")
    bundle(con, 5, "C1", "LOBBYIST C", None)
    bundle(con, 6, "C3", "A PARTY'S LOBBYIST", 50)
    bundle(con, 7, "C1", "LOBBYIST A", 8_000, cycle=2022)

    rows = build(con)

    assert [(r[1], r[2], r[4]) for r in rows if r[1] == 2024 and r[0] == "C1"] == [
        (2024, 1, "LOBBYIST A"),
        (2024, 2, "LOBBYIST B"),
        (2024, 3, "LOBBYIST B"),
        (2024, 4, "LOBBYIST D"),
        (2024, 5, "LOBBYIST C"),
    ]
    # The earlier report of two equal rows comes first.
    ends = con.execute(
        "SELECT rank, coverage_end FROM committee_bundler"
        " WHERE committee_id = 'C1' AND cycle = 2024 AND bundler_name = 'LOBBYIST B' ORDER BY rank"
    ).fetchall()
    assert ends == [(2, date(2024, 3, 31)), (3, date(2024, 6, 30))]
    # The alias's id is resolved to the id holding the candidate's money, in 2024 and 2022 alike.
    assert {(r[1], r[3]) for r in rows if r[0] == "C1"} == {(2024, "CASEY"), (2022, "CASEY")}
    # A committee credited to nobody has its rows all the same.
    assert [r[3] for r in rows if r[0] == "C3"] == [None]
    for check in ("gold_committee_bundler_amount.sql", "gold_committee_bundler_candidate.sql"):
        assert failing(con, check) == []


def test_a_committee_credited_to_a_candidate_with_no_row_is_listed_under_nobody(
    con: duckdb.DuckDBPyConnection,
) -> None:
    bundle(con, 1, "C2", "GHOST LOBBYIST", 10)

    assert build(con) == [("C2", 2024, 1, None, "GHOST LOBBYIST", Decimal("10.00"))]


def test_a_bundler_of_a_committee_committee_cycle_lacks_is_not_listed(
    con: duckdb.DuckDBPyConnection,
) -> None:
    bundle(con, 1, "C9", "LOBBYIST", 10)
    bundle(con, 2, "C1", "LOBBYIST", 10, cycle=2020)

    assert build(con) == []
    # Nor is it held against the check: the committee has no page for it to be lost from.
    assert failing(con, "gold_committee_bundler_amount.sql") == []


def test_the_amount_check_fails_where_gold_and_silver_differ(
    con: duckdb.DuckDBPyConnection,
) -> None:
    bundle(con, 1, "C1", "LOBBYIST A", 40)
    bundle(con, 2, "C1", "LOBBYIST B", 10)
    bundle(con, 3, "C3", "LOBBYIST C", 5)
    build(con)
    con.execute("UPDATE committee_bundler SET amount = 41 WHERE bundler_name = 'LOBBYIST A'")
    con.execute("DELETE FROM committee_bundler WHERE committee_id = 'C3'")

    assert sorted(failing(con, "gold_committee_bundler_amount.sql")) == [
        (2024, "C1", 2, 2, Decimal("51.00"), Decimal("50.00")),
        (2024, "C3", None, 1, None, Decimal("5.00")),
    ]


def test_the_candidate_check_fails_on_an_alias_or_a_candidate_the_cycle_lacks(
    con: duckdb.DuckDBPyConnection,
) -> None:
    con.execute(
        "CREATE TABLE committee_bundler AS SELECT * FROM (VALUES"
        " (2024, 'C1', 1, 'CASEY'), (2024, 'C1', 2, 'ALIAS'), (2022, 'C1', 1, 'CASEY'),"
        " (2020, 'C1', 1, 'CASEY'), (2024, 'C3', 1, NULL)"
        ") AS t(cycle, committee_id, rank, candidate_id)"
    )

    assert sorted(failing(con, "gold_committee_bundler_candidate.sql")) == [
        (2020, "C1", 1, "CASEY"),
        (2024, "C1", 2, "ALIAS"),
    ]


def test_the_rank_check_fails_on_a_gap_in_a_committees_bundlers(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # The check reads every top-N table, so each is an empty one but committee_bundler.
    for table in (
        "race_top_committee",
        "race_top_spender",
        "committee_top_recipient",
        "race_top_donor",
        "candidate_top_donor",
        "committee_top_donor",
        "committee_top_organization",
        "committee_top_payee",
        "payee_top_payer",
        "donor_top_recipient",
        "ballot_measure_top_donor",
        "committee_loan",
        "committee_debt",
    ):
        con.execute(
            f"CREATE TABLE {table} (race_id VARCHAR, committee_id VARCHAR, candidate_id VARCHAR,"
            " payee_id VARCHAR, jurisdiction VARCHAR, donor_id BIGINT, measure_id VARCHAR,"
            " side VARCHAR, cycle INTEGER, rank INTEGER)"
        )
    con.execute(
        "CREATE TABLE committee_bundler AS SELECT * FROM (VALUES"
        " ('C1', 2024, 1), ('C1', 2024, 3), ('C2', 2024, 1), ('C2', 2024, 2)"
        ") AS t(committee_id, cycle, rank)"
    )

    assert failing(con, "gold_rank_contiguous.sql") == [("committee_bundler", "C1/2024", 2, 1, 3)]
