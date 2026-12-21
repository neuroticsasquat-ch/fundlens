"""Silver `loan` (every-FEC-dollar spec §9, ADR-0018, NEU-3154) on hand-made Schedule C records: a
loan listed on every report is one row at its latest report's balance, only a counted filing is
read, a candidate's own loan is marked, Schedules C-1 and C-2 join their loan, and the checks fail
on rows the model never writes. The positions the model reads are held to FEC's vendored lists."""

import csv
import io
import re
from collections.abc import Iterator, Mapping
from datetime import date
from decimal import Decimal
from functools import cache
from importlib.resources import files as package_files
from pathlib import Path

import duckdb
import pytest

from fundlens.fec.raw_filings import (
    FIELDS,
    FILING_COLUMNS,
    FIRST_TARGET_FORMAT,
    TARGET_COLUMNS,
)
from fundlens.transform.runner import render

SQL = Path(__file__).resolve().parents[2] / "sql"
RAW_FILING = SQL / "silver" / "00_raw_filing.sql"
MODEL = SQL / "silver" / "17_loan.sql"
CHECKS = ("silver_loan_key.sql", "silver_loan_one_per_item.sql", "silver_loan_counted.sql")
CMTE, OTHER = "C00100001", "C00100002"
DAY = "20240715"


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as connection:
        columns = ", ".join(f"{name} {kind}" for name, kind in FILING_COLUMNS.items())
        connection.execute(f"CREATE TABLE electronic_filing ({columns})")
        columns = ", ".join(f"{name} {kind}" for name, kind in TARGET_COLUMNS.items())
        connection.execute(f"CREATE TABLE electronic_target ({columns})")
        yield connection


def filed(
    con: duckdb.DuckDBPyConnection,
    filing: int,
    *,
    committee: str = CMTE,
    end: date = date(2024, 6, 30),
    amends: int | None = None,
    form: str = "F3XN",
) -> None:
    """A raw filing: a Form 3X report ending `end`, first read on `DAY`."""
    con.execute(
        "INSERT INTO electronic_filing VALUES (?, strptime(?, '%Y%m%d')::DATE, ?, '8.4',"
        " NULL, ?, ?, ?, 'Q2', NULL, ?, ?)",
        [DAY, DAY, filing, amends, form, committee, end, date(2024, 7, 15)],
    )


def record(con: duckdb.DuckDBPyConnection, filing: int, kind: str, at: Mapping[int, str]) -> None:
    """A Schedule C record (`kind` SC, SC1 or SC2) on `filing`, by the positions it fills."""
    cells = {f"c{i}": at.get(i) for i in range(2, FIELDS + 1)}
    columns = ["day", "filing", "record_type", "form_type", "version", *cells]
    con.execute(
        f"INSERT INTO electronic_target ({', '.join(columns)})"
        f" VALUES ({', '.join('?' for _ in columns)})",
        [DAY, filing, kind, kind, "8.4", *cells.values()],
    )


def loan(
    con: duckdb.DuckDBPyConnection,
    filing: int,
    *,
    tran_id: str = "C1",
    lender: str = "FIRST BANK",
    original: str = "10000.00",
    balance: str = "10000.00",
    incurred: str = "20240110",
    entity: str = "ORG",
    personal: str = "",
    committee: str = CMTE,
) -> None:
    """A Schedule C loan: transaction id (3), entity type (5), lender (6), original amount (19),
    paid to date (20), balance (21), incurred (22), due (23), rate (24), secured (25) and the
    personal-funds box (26)."""
    record(
        con,
        filing,
        "SC",
        {
            2: committee,
            3: tran_id,
            5: entity,
            6: lender,
            19: original,
            20: "0.00",
            21: balance,
            22: incurred,
            23: "20260110",
            24: "6.5%",
            25: "N",
            26: personal,
        },
    )


def build(con: duckdb.DuckDBPyConnection, cycle: int = 2024) -> list[dict[str, object]]:
    """`raw_filing`, then `loan`, run for `cycle`; the loans, one dict each, by committee, lender
    and date."""
    con.execute(render(RAW_FILING, {"cycle": cycle}))
    con.execute(render(MODEL, {"cycle": cycle}))
    cursor = con.execute("SELECT * FROM loan ORDER BY committee_id, lender_name, incurred_date")
    names = [column[0] for column in cursor.description or []]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


@cache
def check_sql(check: str) -> str:
    return (SQL / "checks" / check).read_text()


def failing(con: duckdb.DuckDBPyConnection, check: str) -> list[tuple[object, ...]]:
    return con.execute(check_sql(check)).fetchall()


def test_a_loan_listed_on_three_reports_is_one_row_at_the_last_reports_balance(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Q5b: every report restates the loan, so summing the rows overstates it 5.6 times. One row,
    # carrying the balance of the report with the latest coverage end, however it was numbered.
    filed(con, 100, end=date(2024, 3, 31))
    filed(con, 102, end=date(2024, 6, 30))
    filed(con, 101, end=date(2024, 9, 30))
    loan(con, 100, balance="10000.00")
    loan(con, 102, balance="8000.00")
    loan(con, 101, balance="7500.50")

    [row] = build(con)

    assert (row["original_amount"], row["balance"], row["reports"]) == (
        Decimal("10000.00"),
        Decimal("7500.50"),
        3,
    )
    assert (row["balance_as_of"], row["file_num"]) == (date(2024, 9, 30), 101)
    assert row["committee_id"] == CMTE
    assert (row["cycle"], row["source"], row["jurisdiction"]) == (2024, "fec", "US")
    for check in CHECKS:
        assert failing(con, check) == []


def test_a_loan_is_told_from_another_by_its_lender_date_and_amount(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    loan(con, 100, tran_id="C1")
    # Another amount, another date, another lender, another committee: each a loan of its own.
    loan(con, 100, tran_id="C2", original="20000.00", balance="20000.00")
    loan(con, 100, tran_id="C3", incurred="20240201")
    loan(con, 100, tran_id="C4", lender="  second bank ")
    filed(con, 200, committee=OTHER)
    loan(con, 200, committee=OTHER)

    rows = build(con)

    assert len(rows) == 5
    assert {row["lender_name"] for row in rows} == {"FIRST BANK", "SECOND BANK"}
    assert len({row["source_record_id"] for row in rows}) == 5
    for check in CHECKS:
        assert failing(con, check) == []


def test_a_loan_the_amendment_drops_is_no_loan_of_the_cycle(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Only the counted filing of a chain is read (R1): the original listed two loans, the
    # amendment that replaces it whole lists one.
    filed(con, 100)
    loan(con, 100, tran_id="C1")
    loan(con, 100, tran_id="C2", lender="SECOND BANK")
    filed(con, 101, form="F3XA", amends=100)
    loan(con, 101, tran_id="C1", balance="9000.00")

    [row] = build(con)

    assert (row["lender_name"], row["balance"], row["reports"], row["file_num"]) == (
        "FIRST BANK",
        Decimal("9000.00"),
        1,
        101,
    )


def test_a_loan_is_a_cycles_when_its_report_is_and_a_later_cycle_has_its_own_row(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # The 2022 report is 2022's, the 2024 report 2024's: the loan owed over both has a row in
    # each partition, at each cycle's close.
    filed(con, 100, end=date(2022, 12, 31))
    loan(con, 100, balance="10000.00")
    filed(con, 200, end=date(2024, 12, 31))
    loan(con, 200, balance="4000.00")

    assert [(row["cycle"], row["balance"]) for row in build(con, 2024)] == [(2024, Decimal("4000"))]
    con.execute("DROP TABLE loan; DROP TABLE raw_filing")
    assert [(row["cycle"], row["balance"]) for row in build(con, 2022)] == [
        (2022, Decimal("10000"))
    ]


def test_a_candidates_own_loan_is_marked_by_its_entity_type_or_its_personal_funds_box(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100, end=date(2024, 3, 31))
    filed(con, 101, end=date(2024, 6, 30))
    loan(con, 100, tran_id="C1", lender="TRONE, DAVID", entity="IND", personal="Y")
    # The box was ticked on one report only: the loan is the candidate's all the same.
    loan(con, 101, tran_id="C1", lender="TRONE, DAVID", entity="IND", personal="")
    loan(con, 100, tran_id="C2", lender="SMITH, JO", entity="CAN")
    loan(con, 100, tran_id="C3", lender="FIRST BANK", entity="ORG", personal="N")

    rows = {row["lender_name"]: row for row in build(con)}

    assert {name: row["is_candidate_loan"] for name, row in rows.items()} == {
        "TRONE, DAVID": True,
        "SMITH, JO": True,
        "FIRST BANK": False,
    }
    assert rows["TRONE, DAVID"]["reports"] == 2
    assert rows["FIRST BANK"]["lender_entity_type"] == "ORG"


def test_the_lenders_name_is_the_organizations_else_last_and_first(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    record(
        con,
        100,
        "SC",
        {3: "C1", 5: "IND", 7: "Trone", 8: "David", 19: "5.00", 22: "20240110", 27: "C0000001"},
    )
    record(con, 100, "SC", {3: "C2", 5: "ORG", 6: "Amalgamated Bank", 7: "ignored", 19: "6.00"})
    record(con, 100, "SC", {3: "C3", 5: "ORG", 19: "7.00", 28: "H0MD00001"})

    rows = {row["original_amount"]: row for row in build(con)}

    assert rows[Decimal("5.00")]["lender_name"] == "TRONE, DAVID"
    assert rows[Decimal("5.00")]["lender_committee_id"] == "C0000001"
    assert rows[Decimal("6.00")]["lender_name"] == "AMALGAMATED BANK"
    # A filing that names no lender: the row is kept, with no name.
    assert rows[Decimal("7.00")]["lender_name"] is None
    assert rows[Decimal("7.00")]["lender_candidate_id"] == "H0MD00001"


def test_the_terms_collateral_and_guarantors_come_from_the_latest_reports_c1_and_c2(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100, end=date(2024, 3, 31))
    filed(con, 101, end=date(2024, 6, 30))
    loan(con, 100, tran_id="C1")
    loan(con, 101, tran_id="C9")
    # The earlier report's C-1 and C-2 name its own transaction id; the latest report's name C9.
    record(con, 100, "SC1", {3: "D1", 4: "C1", 19: "N", 20: "Y", 21: "OLD COLLATERAL"})
    record(con, 101, "SC1", {3: "D2", 4: "c9", 19: "Y", 20: "Y", 21: "A BUILDING"})
    record(con, 101, "SC2", {3: "G1", 4: "C9", 5: "Doe", 6: "Jane", 17: "5000.00"})
    record(con, 101, "SC2", {3: "G2", 4: "C9", 5: "Roe", 6: "Rick", 17: "2500.50"})
    record(con, 101, "SC2", {3: "G3", 4: "C8", 5: "Elsewhere", 6: "Another", 17: "1.00"})

    [row] = build(con)

    assert (row["collateral"], row["others_liable"]) == ("A BUILDING", True)
    assert row["guarantors"] == "Doe, Jane; Roe, Rick"
    assert row["guaranteed_amount"] == Decimal("7500.50")
    assert (row["interest_rate"], row["is_secured"]) == ("6.5%", False)
    assert (row["incurred_date"], row["due_date"]) == (date(2024, 1, 10), date(2026, 1, 10))


def test_a_later_report_that_restates_only_the_c_line_keeps_the_terms_an_earlier_one_filed(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100, end=date(2024, 3, 31))
    filed(con, 101, end=date(2024, 6, 30))
    loan(con, 100, tran_id="C1", balance="10000.00")
    loan(con, 101, tran_id="C9", balance="6000.00")
    record(con, 100, "SC1", {3: "D1", 4: "C1", 19: "Y", 20: "Y", 21: "A BUILDING"})
    record(con, 100, "SC2", {3: "G1", 4: "C1", 5: "Doe", 6: "Jane", 17: "5000.00"})

    [row] = build(con)

    # The balance is the latest report's; the terms and guarantors are the latest that has them.
    assert (row["balance"], row["file_num"]) == (Decimal("6000.00"), 101)
    assert (row["collateral"], row["others_liable"]) == ("A BUILDING", True)
    assert (row["guarantors"], row["guaranteed_amount"]) == ("Doe, Jane", Decimal("5000.00"))


def test_a_loan_with_no_c1_or_c2_has_none_of_their_fields(con: duckdb.DuckDBPyConnection) -> None:
    filed(con, 100)
    loan(con, 100)

    [row] = build(con)

    assert [row[name] for name in ("collateral", "others_liable", "guarantors")] == [None] * 3
    assert row["guaranteed_amount"] is None


def test_a_filing_with_no_committee_lists_no_loan(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "INSERT INTO electronic_filing VALUES (?, strptime(?, '%Y%m%d')::DATE, 100, '8.4',"
        " NULL, NULL, 'F3XN', NULL, 'Q2', NULL, ?, ?)",
        [DAY, DAY, date(2024, 6, 30), date(2024, 7, 15)],
    )
    loan(con, 100)

    assert build(con) == []


def test_the_key_check_fails_on_two_rows_with_one_id() -> None:
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE loan AS SELECT * FROM (VALUES"
            " (2024, 'fec', 7), (2024, 'fec', 7), (2024, 'fec', 8), (2022, 'fec', 7)"
            ") AS t(cycle, source, source_record_id)"
        )
        assert failing(con, "silver_loan_key.sql") == [(2024, "fec", 7, 2)]


def test_the_one_per_item_check_fails_on_a_loan_taken_twice() -> None:
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE loan AS SELECT * FROM (VALUES"
            " ('C1', 'BANK', DATE '2024-01-10', 5.00), ('C1', 'BANK', DATE '2024-01-10', 5.00),"
            " ('C1', 'BANK', DATE '2024-01-10', 6.00), ('C2', 'BANK', DATE '2024-01-10', 5.00)"
            ") AS t(committee_id, lender_name, incurred_date, original_amount)"
        )
        assert failing(con, "silver_loan_one_per_item.sql") == [
            ("C1", "BANK", date(2024, 1, 10), Decimal("5.00"), 2)
        ]


def test_the_counted_check_fails_on_a_loan_of_an_uncounted_or_another_committees_filing(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    filed(con, 101, form="F3XA", amends=100)
    filed(con, 200, committee=OTHER)
    con.execute(render(RAW_FILING, {"cycle": 2024}))
    con.execute(
        "CREATE TABLE loan AS SELECT * FROM (VALUES"
        " ('C00100001', 'A', 101), ('C00100001', 'B', 100), ('C00100001', 'C', 200),"
        " ('C00100001', 'D', 999)) AS t(committee_id, lender_name, file_num)"
    )

    assert sorted(failing(con, "silver_loan_counted.sql")) == [
        (CMTE, "B", 100),
        (CMTE, "C", 200),
        (CMTE, "D", 999),
    ]


# The positions the model reads, by the field's name in FEC's list (its "<n>-" prefix removed).
POSITIONS = {
    "SC": {
        3: "TRANSACTION ID NUMBER",
        5: "ENTITY TYPE",
        6: "LENDER ORGANIZATION NAME",
        7: "LENDER LAST NAME",
        8: "LENDER FIRST NAME",
        19: "LOAN AMOUNT (Original)",
        20: "LOAN PAYMENT TO DATE",
        21: "LOAN BALANCE",
        22: "LOAN INCURRED DATE (Terms)",
        23: "LOAN DUE DATE (Terms)",
        24: "LOAN INTEREST RATE % (Terms)",
        25: "YES/NO (Secured?)",
        26: "YES/NO (Personal Funds)",
        27: "LENDER COMMITTEE ID NUMBER",
        28: "LENDER CANDIDATE ID NUMBER",
    },
    "SC1": {
        3: "TRANSACTION ID NUMBER",
        4: "BACK REFERENCE TRAN ID NUMBER",
        19: "C. YES/NO (Others liable?)",
        20: "D. YES/NO (Collateral?)",
        21: "D.1 DESC (Collateral)",
    },
    "SC2": {
        3: "TRANSACTION ID NUMBER",
        4: "BACK REFERENCE TRAN ID NUMBER",
        5: "GUARANTOR LAST NAME",
        6: "GUARANTOR FIRST NAME",
        17: "GUARANTEED AMOUNT",
    },
}


def test_the_positions_the_model_reads_are_those_of_every_vendored_format() -> None:
    text = package_files("fundlens.fec").joinpath("efiling_columns.csv").read_text()
    rows = list(csv.DictReader(io.StringIO(text)))
    # The electronic formats from 8: a paper filing and a format before 8 are read for their cover,
    # census and (from 6) Schedule A only (NEU-3157, NEU-3158).
    versions = sorted(
        {
            row["version"]
            for row in rows
            if not row["version"].startswith("P")
            and int(row["version"].split(".")[0]) >= FIRST_TARGET_FORMAT
        }
    )
    assert versions
    for version in versions:
        for kind, expected in POSITIONS.items():
            named = {
                int(row["position"]): re.sub(r"^\d+-", "", row["name"])
                for row in rows
                if row["version"] == version and row["record_type"] == kind
            }
            assert {position: named[position] for position in expected} == expected, (
                version,
                kind,
            )
