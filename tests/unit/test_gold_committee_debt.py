"""Gold `committee_debt` (every-FEC-dollar spec §9, NEU-3155) on hand-made silver rows: each debt of
a committee `committee_cycle` holds, ranked by the balance owed; and its checks failing on rows the
model never writes."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from fundlens.transform.runner import render

SQL = Path(__file__).resolve().parents[2] / "sql"
MODEL = SQL / "gold" / "29_committee_debt.sql"
CHECKS = SQL / "checks"
DEBT_COLUMNS = (
    "cycle INTEGER, source_record_id BIGINT, committee_id VARCHAR, creditor_name VARCHAR,"
    " creditor_entity_type VARCHAR, purpose VARCHAR, balance DECIMAL(16, 2), balance_as_of DATE"
)


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA silver")
        con.execute(f"CREATE TABLE silver.debt ({DEBT_COLUMNS})")
        # Two committees of 2024 and one of 2022.
        con.execute(
            "CREATE TABLE committee_cycle (committee_id VARCHAR, cycle INTEGER);"
            " INSERT INTO committee_cycle VALUES ('C1', 2024), ('C2', 2024), ('C1', 2022)"
        )
        yield con


def owe(
    con: duckdb.DuckDBPyConnection,
    n: int,
    committee: str,
    creditor: str | None,
    balance: int | None,
    *,
    purpose: str | None = "RENT",
    cycle: int = 2024,
) -> None:
    con.execute(
        "INSERT INTO silver.debt VALUES (?, ?, ?, ?, 'ORG', ?, ?, DATE '2024-06-30')",
        [cycle, n, committee, creditor, purpose, balance],
    )


def build(con: duckdb.DuckDBPyConnection) -> list[tuple[object, ...]]:
    con.execute(render(MODEL, {}))
    return con.execute(
        "SELECT committee_id, cycle, rank, creditor_name, purpose, balance"
        " FROM committee_debt ORDER BY cycle, committee_id, rank"
    ).fetchall()


def failing(con: duckdb.DuckDBPyConnection, check: str) -> list[tuple[object, ...]]:
    return con.execute(render(CHECKS / check, {})).fetchall()


def test_debts_are_ranked_by_balance_owed_and_one_with_no_balance_is_last(
    con: duckdb.DuckDBPyConnection,
) -> None:
    owe(con, 1, "C1", "VENDOR B", 100)
    owe(con, 2, "C1", "TELEMARKETER", 11_045_327)
    # A debt paid off is still listed, below those with a balance; one with no balance last.
    owe(con, 3, "C1", "VENDOR A", 0)
    owe(con, 4, "C1", "VENDOR C", None)
    # A tie in the balance goes to the creditor's name, then the purpose.
    owe(con, 5, "C1", "VENDOR A", 100, purpose="AIR")
    owe(con, 6, "C2", "ANOTHER", 50)
    owe(con, 7, "C1", "TELEMARKETER", 9, cycle=2022)

    rows = build(con)

    assert [(r[2], r[3], r[4]) for r in rows if r[0] == "C1" and r[1] == 2024] == [
        (1, "TELEMARKETER", "RENT"),
        (2, "VENDOR A", "AIR"),
        (3, "VENDOR B", "RENT"),
        (4, "VENDOR A", "RENT"),
        (5, "VENDOR C", "RENT"),
    ]
    assert [(r[1], r[2], r[5]) for r in rows if r[0] == "C1" and r[1] == 2022] == [
        (2022, 1, Decimal("9.00"))
    ]
    assert [r[3] for r in rows if r[0] == "C2"] == ["ANOTHER"]
    assert failing(con, "gold_committee_debt_balance.sql") == []


def test_a_debt_of_a_committee_committee_cycle_lacks_is_not_listed(
    con: duckdb.DuckDBPyConnection,
) -> None:
    owe(con, 1, "C9", "VENDOR", 10)
    owe(con, 2, "C1", "VENDOR", 10, cycle=2020)

    assert build(con) == []
    # Nor is it held against the check: the committee has no page for it to be lost from.
    assert failing(con, "gold_committee_debt_balance.sql") == []


def test_the_balance_check_fails_where_gold_and_silver_differ(
    con: duckdb.DuckDBPyConnection,
) -> None:
    owe(con, 1, "C1", "VENDOR A", 40)
    owe(con, 2, "C1", "VENDOR B", 10)
    owe(con, 3, "C2", "VENDOR C", 5)
    build(con)
    con.execute("UPDATE committee_debt SET balance = 41 WHERE creditor_name = 'VENDOR A'")
    con.execute("DELETE FROM committee_debt WHERE committee_id = 'C2'")

    assert sorted(failing(con, "gold_committee_debt_balance.sql")) == [
        (2024, "C1", 2, 2, Decimal("51.00"), Decimal("50.00")),
        (2024, "C2", None, 1, None, Decimal("5.00")),
    ]


def test_the_rank_check_fails_on_a_gap_in_a_committees_debts(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # The check reads every top-N table, so each is an empty one but committee_debt.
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
        "committee_bundler",
    ):
        con.execute(
            f"CREATE TABLE {table} (race_id VARCHAR, committee_id VARCHAR, candidate_id VARCHAR,"
            " payee_id VARCHAR, jurisdiction VARCHAR, donor_id BIGINT, measure_id VARCHAR,"
            " side VARCHAR, cycle INTEGER, rank INTEGER)"
        )
    con.execute(
        "CREATE TABLE committee_debt AS SELECT * FROM (VALUES"
        " ('C1', 2024, 1), ('C1', 2024, 3), ('C2', 2024, 1), ('C2', 2024, 2)"
        ") AS t(committee_id, cycle, rank)"
    )

    assert failing(con, "gold_rank_contiguous.sql") == [("committee_debt", "C1/2024", 2, 1, 3)]


def test_every_debt_is_listed_with_its_purpose_and_the_date_of_its_balance(
    con: duckdb.DuckDBPyConnection,
) -> None:
    owe(con, 1, "C1", "VENDOR", 40)
    build(con)

    assert con.execute(
        "SELECT balance_as_of, purpose, creditor_entity_type FROM committee_debt"
    ).fetchall() == [(date(2024, 6, 30), "RENT", "ORG")]
