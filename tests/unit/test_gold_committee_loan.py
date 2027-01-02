"""Gold `committee_loan` (every-FEC-dollar spec §9, NEU-3154) on hand-made silver rows: each loan of
a committee `committee_cycle` holds, ranked by the balance owed, under the candidate the committee
is credited to; and its three checks failing on rows the model never writes."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from fundlens.transform.runner import render

SQL = Path(__file__).resolve().parents[2] / "sql"
MODEL = SQL / "gold" / "28_committee_loan.sql"
CHECKS = SQL / "checks"
LOAN_COLUMNS = (
    "cycle INTEGER, source_record_id BIGINT, committee_id VARCHAR, lender_name VARCHAR,"
    " lender_entity_type VARCHAR, lender_committee_id VARCHAR, lender_candidate_id VARCHAR,"
    " is_candidate_loan BOOLEAN, original_amount DECIMAL(16, 2), balance DECIMAL(16, 2),"
    " balance_as_of DATE, incurred_date DATE, due_date DATE, interest_rate VARCHAR,"
    " is_secured BOOLEAN, collateral VARCHAR, guarantors VARCHAR"
)


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA silver")
        con.execute(f"CREATE TABLE silver.loan ({LOAN_COLUMNS})")
        # Three committees of 2024 and one of 2022; ALIAS's id redirects to TRONE's.
        con.execute(
            "CREATE TABLE committee_cycle (committee_id VARCHAR, cycle INTEGER);"
            " INSERT INTO committee_cycle VALUES ('C1', 2024), ('C2', 2024), ('C3', 2024),"
            " ('C1', 2022);"
            " CREATE TABLE credited (cycle INTEGER, committee_id VARCHAR, candidate_id VARCHAR,"
            " is_converted BOOLEAN);"
            # C1 is TRONE's campaign (under an alias id in 2024 and his own in 2022), C2 is
            # credited to a candidate candidate_cycle holds no row of, C3 to nobody.
            " INSERT INTO credited VALUES (2024, 'C1', 'ALIAS', false),"
            " (2022, 'C1', 'TRONE', false), (2024, 'C2', 'GHOST', false);"
            " CREATE TABLE candidate_cycle (cycle INTEGER, candidate_id VARCHAR);"
            " INSERT INTO candidate_cycle VALUES (2024, 'TRONE'), (2022, 'TRONE');"
            " CREATE TABLE candidate_redirect (old_candidate_id VARCHAR, candidate_id VARCHAR);"
            " INSERT INTO candidate_redirect VALUES ('ALIAS', 'TRONE')"
        )
        yield con


def lend(
    con: duckdb.DuckDBPyConnection,
    n: int,
    committee: str,
    lender: str | None,
    original: int,
    balance: int | None,
    *,
    cycle: int = 2024,
    own: bool | None = False,
) -> None:
    con.execute(
        "INSERT INTO silver.loan VALUES (?, ?, ?, ?, 'ORG', NULL, NULL, ?, ?, ?, DATE '2024-06-30',"
        " DATE '2024-01-10', NULL, '6.5%', NULL, NULL, NULL)",
        [cycle, n, committee, lender, own, original, balance],
    )


def build(con: duckdb.DuckDBPyConnection) -> list[tuple[object, ...]]:
    con.execute(render(MODEL, {}))
    return con.execute(
        "SELECT committee_id, cycle, rank, candidate_id, lender_name, is_candidate_loan, balance"
        " FROM committee_loan ORDER BY cycle, committee_id, rank"
    ).fetchall()


def failing(con: duckdb.DuckDBPyConnection, check: str) -> list[tuple[object, ...]]:
    return con.execute(render(CHECKS / check, {})).fetchall()


def test_loans_are_ranked_by_balance_owed_and_listed_under_the_candidate_credited(
    con: duckdb.DuckDBPyConnection,
) -> None:
    lend(con, 1, "C1", "BANK B", 500, 100)
    lend(con, 2, "C1", "TRONE, DAVID", 10_000_000, 9_949_194, own=True)
    # A loan paid off is still listed, below those with a balance; one with no balance last.
    lend(con, 3, "C1", "BANK A", 900, 0)
    lend(con, 4, "C1", "BANK C", 700, None)
    # A tie in the balance goes to the larger loan, then the lender's name.
    lend(con, 5, "C1", "BANK D", 800, 100)
    lend(con, 6, "C3", "A PARTY LENDER", 50, 50)
    lend(con, 7, "C1", "TRONE, DAVID", 8_000_000, 7_000_000, cycle=2022, own=True)

    rows = build(con)

    assert [(r[0], r[1], r[2], r[4]) for r in rows if r[1] == 2024 and r[0] == "C1"] == [
        ("C1", 2024, 1, "TRONE, DAVID"),
        ("C1", 2024, 2, "BANK D"),
        ("C1", 2024, 3, "BANK B"),
        ("C1", 2024, 4, "BANK A"),
        ("C1", 2024, 5, "BANK C"),
    ]
    # The alias's id is resolved to the id holding the candidate's money, in 2024 and 2022 alike.
    assert {(r[1], r[3]) for r in rows if r[0] == "C1"} == {(2024, "TRONE"), (2022, "TRONE")}
    assert [r[5] for r in rows if r[4] == "TRONE, DAVID"] == [True, True]
    assert [r[3] for r in rows if r[0] == "C3"] == [None]
    for check in ("gold_committee_loan_balance.sql", "gold_committee_loan_candidate.sql"):
        assert failing(con, check) == []


def test_a_committee_credited_to_a_candidate_with_no_row_is_listed_under_nobody(
    con: duckdb.DuckDBPyConnection,
) -> None:
    lend(con, 1, "C2", "GHOST BANK", 10, 10)

    assert build(con) == [("C2", 2024, 1, None, "GHOST BANK", False, Decimal("10.00"))]


def test_a_loan_of_a_committee_committee_cycle_lacks_is_not_listed(
    con: duckdb.DuckDBPyConnection,
) -> None:
    lend(con, 1, "C9", "BANK", 10, 10)
    lend(con, 2, "C1", "BANK", 10, 10, cycle=2020)

    assert build(con) == []
    # Nor is it held against the check: the committee has no page for it to be lost from.
    assert failing(con, "gold_committee_loan_balance.sql") == []


def test_the_balance_check_fails_where_gold_and_silver_differ(
    con: duckdb.DuckDBPyConnection,
) -> None:
    lend(con, 1, "C1", "BANK A", 100, 40)
    lend(con, 2, "C1", "BANK B", 100, 10)
    lend(con, 3, "C3", "BANK C", 100, 5)
    build(con)
    con.execute("UPDATE committee_loan SET balance = 41 WHERE lender_name = 'BANK A'")
    con.execute("DELETE FROM committee_loan WHERE committee_id = 'C3'")

    assert sorted(failing(con, "gold_committee_loan_balance.sql")) == [
        (2024, "C1", 2, 2, Decimal("51.00"), Decimal("50.00")),
        (2024, "C3", None, 1, None, Decimal("5.00")),
    ]


def test_the_candidate_check_fails_on_an_alias_or_a_candidate_the_cycle_lacks(
    con: duckdb.DuckDBPyConnection,
) -> None:
    con.execute(
        "CREATE TABLE committee_loan AS SELECT * FROM (VALUES"
        " (2024, 'C1', 1, 'TRONE'), (2024, 'C1', 2, 'ALIAS'), (2022, 'C1', 1, 'TRONE'),"
        " (2020, 'C1', 1, 'TRONE'), (2024, 'C3', 1, NULL)"
        ") AS t(cycle, committee_id, rank, candidate_id)"
    )

    assert sorted(failing(con, "gold_committee_loan_candidate.sql")) == [
        (2020, "C1", 1, "TRONE"),
        (2024, "C1", 2, "ALIAS"),
    ]


def test_the_rank_check_fails_on_a_gap_in_a_committees_loans(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # The check reads every top-N table, so each is an empty one but committee_loan.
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
        "committee_debt",
        "committee_bundler",
    ):
        con.execute(
            f"CREATE TABLE {table} (race_id VARCHAR, committee_id VARCHAR, candidate_id VARCHAR,"
            " payee_id VARCHAR, jurisdiction VARCHAR, donor_id BIGINT, measure_id VARCHAR,"
            " side VARCHAR, cycle INTEGER, rank INTEGER)"
        )
    con.execute(
        "CREATE TABLE committee_loan AS SELECT * FROM (VALUES"
        " ('C1', 2024, 1), ('C1', 2024, 3), ('C2', 2024, 1), ('C2', 2024, 2)"
        ") AS t(committee_id, cycle, rank)"
    )

    assert failing(con, "gold_rank_contiguous.sql") == [("committee_loan", "C1/2024", 2, 1, 3)]


def test_every_loan_is_listed_with_its_dates_and_terms(con: duckdb.DuckDBPyConnection) -> None:
    lend(con, 1, "C1", "BANK", 100, 40)
    build(con)

    assert con.execute(
        "SELECT balance_as_of, incurred_date, due_date, interest_rate, original_amount"
        " FROM committee_loan"
    ).fetchall() == [(date(2024, 6, 30), date(2024, 1, 10), None, "6.5%", Decimal("100.00"))]
