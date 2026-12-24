"""Silver `debt` (every-FEC-dollar spec §9, ADR-0018, NEU-3155) on hand-made Schedule D records: a
debt listed on every report is one row at its latest report's balance, only a counted filing is
read, a debt is shown as filed whoever owes it, and the checks fail on rows the model never writes.
The positions the model reads are held to FEC's vendored lists."""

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
MODEL = SQL / "silver" / "18_debt.sql"
CHECKS = ("silver_debt_key.sql", "silver_debt_one_per_item.sql", "silver_debt_counted.sql")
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
    """A Schedule D record on `filing`, by the positions it fills."""
    cells = {f"c{i}": at.get(i) for i in range(2, FIELDS + 1)}
    columns = ["day", "filing", "record_type", "form_type", "version", *cells]
    con.execute(
        f"INSERT INTO electronic_target ({', '.join(columns)})"
        f" VALUES ({', '.join('?' for _ in columns)})",
        [DAY, filing, kind, kind, "8.4", *cells.values()],
    )


def debt(
    con: duckdb.DuckDBPyConnection,
    filing: int,
    *,
    tran_id: str = "D1",
    creditor: str = "A VENDOR",
    purpose: str = "CONSULTING",
    balance: str = "5000.00",
    entity: str = "ORG",
    committee: str = CMTE,
) -> None:
    """A Schedule D debt: transaction id (3), entity type (4), creditor organization (5), purpose
    (16) and balance at close (20)."""
    record(
        con,
        filing,
        "SD",
        {
            2: committee,
            3: tran_id,
            4: entity,
            5: creditor,
            16: purpose,
            17: "0.00",
            18: balance,
            19: "0.00",
            20: balance,
        },
    )


def build(con: duckdb.DuckDBPyConnection, cycle: int = 2024) -> list[dict[str, object]]:
    """`raw_filing`, then `debt`, run for `cycle`; the debts, one dict each, by committee,
    creditor and purpose."""
    con.execute(render(RAW_FILING, {"cycle": cycle}))
    con.execute(render(MODEL, {"cycle": cycle}))
    cursor = con.execute("SELECT * FROM debt ORDER BY committee_id, creditor_name, purpose")
    names = [column[0] for column in cursor.description or []]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


@cache
def check_sql(check: str) -> str:
    return (SQL / "checks" / check).read_text()


def failing(con: duckdb.DuckDBPyConnection, check: str) -> list[tuple[object, ...]]:
    return con.execute(check_sql(check)).fetchall()


def test_a_debt_listed_on_three_reports_is_one_row_at_the_last_reports_balance(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Q5e: every report restates the debt, so summing the rows overstates it 5.4 times. One row,
    # carrying the balance of the report with the latest coverage end, however it was numbered.
    filed(con, 100, end=date(2024, 3, 31))
    filed(con, 102, end=date(2024, 6, 30))
    filed(con, 101, end=date(2024, 9, 30))
    debt(con, 100, balance="10000.00")
    debt(con, 102, balance="8000.00")
    debt(con, 101, balance="7500.50")

    [row] = build(con)

    assert (row["creditor_name"], row["purpose"]) == ("A VENDOR", "CONSULTING")
    assert (row["balance"], row["reports"]) == (Decimal("7500.50"), 3)
    assert (row["balance_as_of"], row["file_num"]) == (date(2024, 9, 30), 101)
    assert row["committee_id"] == CMTE
    assert (row["cycle"], row["source"], row["jurisdiction"]) == (2024, "fec", "US")
    for check in CHECKS:
        assert failing(con, check) == []


def test_a_debt_is_told_from_another_by_its_creditor_and_purpose(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    debt(con, 100, tran_id="D1")
    # Another purpose, another creditor, another committee: each a debt of its own; the same
    # creditor and purpose in other letters and spacing is the same debt.
    debt(con, 100, tran_id="D2", purpose="Mailers")
    debt(con, 100, tran_id="D3", creditor="  another vendor ")
    debt(con, 100, tran_id="D4", creditor="a vendor", purpose=" consulting ", balance="1.00")
    filed(con, 200, committee=OTHER)
    debt(con, 200, committee=OTHER)

    rows = build(con)

    assert len(rows) == 4
    assert {(row["creditor_name"], row["purpose"]) for row in rows} == {
        ("A VENDOR", "CONSULTING"),
        ("A VENDOR", "MAILERS"),
        ("ANOTHER VENDOR", "CONSULTING"),
    }
    assert len({row["source_record_id"] for row in rows}) == 4
    for check in CHECKS:
        assert failing(con, check) == []


def test_two_lines_of_one_debt_on_one_report_are_one_row_at_their_sum(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # NEU-3338: a report can list one debt on several lines, an invoice each. The row is at their
    # sum, and an earlier report's line adds nothing to it. Its other columns are those of the line
    # with the lowest transaction id, so a rebuild gives the same row.
    filed(con, 99, end=date(2024, 3, 31))
    debt(con, 99, tran_id="D0", balance="50.00")
    filed(con, 100)
    debt(con, 100, tran_id="D2", balance="900.00", entity="IND")
    debt(con, 100, tran_id="D1", balance="400.00")

    [row] = build(con)

    assert (row["balance"], row["reports"]) == (Decimal("1300.00"), 2)
    assert (row["creditor_entity_type"], row["file_num"]) == ("ORG", 100)


def test_a_debt_the_amendment_drops_is_no_debt_of_the_cycle(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Only the counted filing of a chain is read (R1): the original listed two debts, the
    # amendment that replaces it whole lists one.
    filed(con, 100)
    debt(con, 100, tran_id="D1")
    debt(con, 100, tran_id="D2", creditor="SECOND VENDOR")
    filed(con, 101, form="F3XA", amends=100)
    debt(con, 101, tran_id="D1", balance="9000.00")

    [row] = build(con)

    assert (row["creditor_name"], row["balance"], row["reports"], row["file_num"]) == (
        "A VENDOR",
        Decimal("9000.00"),
        1,
        101,
    )


def test_a_debt_is_a_cycles_when_its_report_is_and_a_later_cycle_has_its_own_row(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # The 2022 report is 2022's, the 2024 report 2024's: the debt owed over both has a row in
    # each partition, at each cycle's close.
    filed(con, 100, end=date(2022, 12, 31))
    debt(con, 100, balance="10000.00")
    filed(con, 200, end=date(2024, 12, 31))
    debt(con, 200, balance="4000.00")

    assert [(row["cycle"], row["balance"]) for row in build(con, 2024)] == [(2024, Decimal("4000"))]
    con.execute("DROP TABLE debt; DROP TABLE raw_filing")
    assert [(row["cycle"], row["balance"]) for row in build(con, 2022)] == [
        (2022, Decimal("10000"))
    ]


def test_a_debt_is_shown_as_filed_whoever_owes_it_and_whatever_the_sum(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # C00840389 filed $95M of debts to its own candidate (Q5f). Nothing is dropped or corrected:
    # it is a row like any other, and a debt paid off or owed to the candidate is no exception.
    filed(con, 100, committee="C00840389")
    debt(
        con,
        100,
        committee="C00840389",
        creditor="JOSEPH LUIZ GONZAGA III NNE",
        purpose="GENERAL FUND",
        balance="25216734.60",
        entity="CAN",
    )
    debt(
        con,
        100,
        tran_id="D2",
        committee="C00840389",
        creditor="A VENDOR",
        purpose="PAID",
        balance="0.00",
    )

    rows = build(con)

    assert [
        (row["creditor_name"], row["balance"], row["creditor_entity_type"]) for row in rows
    ] == [
        ("A VENDOR", Decimal("0.00"), "ORG"),
        ("JOSEPH LUIZ GONZAGA III NNE", Decimal("25216734.60"), "CAN"),
    ]


def test_the_creditors_name_is_the_organizations_else_last_and_first(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    record(con, 100, "SD", {3: "D1", 4: "IND", 6: "Roe", 7: "Rick", 16: "Travel", 20: "5.00"})
    record(con, 100, "SD", {3: "D2", 4: "ORG", 5: "Acme", 6: "ignored", 16: "Rent", 20: "6.00"})
    record(con, 100, "SD", {3: "D3", 4: "ORG", 16: "Mailers", 20: "7.00"})
    record(con, 100, "SD", {3: "D4", 4: "ORG", 5: "Quiet LLC", 20: "8.00"})

    rows = {row["balance"]: row for row in build(con)}

    assert rows[Decimal("5.00")]["creditor_name"] == "ROE, RICK"
    assert rows[Decimal("5.00")]["purpose"] == "TRAVEL"
    assert rows[Decimal("6.00")]["creditor_name"] == "ACME"
    # A filing that names no creditor, or gives no purpose: the row is kept, with none.
    assert rows[Decimal("7.00")]["creditor_name"] is None
    assert rows[Decimal("8.00")]["purpose"] is None


def test_a_filing_with_no_committee_lists_no_debt(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "INSERT INTO electronic_filing VALUES (?, strptime(?, '%Y%m%d')::DATE, 100, '8.4',"
        " NULL, NULL, 'F3XN', NULL, 'Q2', NULL, ?, ?)",
        [DAY, DAY, date(2024, 6, 30), date(2024, 7, 15)],
    )
    debt(con, 100)

    assert build(con) == []


def test_a_loan_record_is_no_debt(con: duckdb.DuckDBPyConnection) -> None:
    filed(con, 100)
    record(con, 100, "SC", {3: "C1", 5: "ORG", 6: "A BANK", 19: "5000.00", 21: "5000.00"})
    debt(con, 100)

    [row] = build(con)

    assert row["creditor_name"] == "A VENDOR"


def test_the_key_check_fails_on_two_rows_with_one_id() -> None:
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE debt AS SELECT * FROM (VALUES"
            " (2024, 'fec', 7), (2024, 'fec', 7), (2024, 'fec', 8), (2022, 'fec', 7)"
            ") AS t(cycle, source, source_record_id)"
        )
        assert failing(con, "silver_debt_key.sql") == [(2024, "fec", 7, 2)]


def test_the_one_per_item_check_fails_on_a_debt_taken_twice() -> None:
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE debt AS SELECT * FROM (VALUES"
            " ('C1', 'VENDOR', 'RENT'), ('C1', 'VENDOR', 'RENT'),"
            " ('C1', 'VENDOR', 'MAIL'), ('C2', 'VENDOR', 'RENT')"
            ") AS t(committee_id, creditor_name, purpose)"
        )
        assert failing(con, "silver_debt_one_per_item.sql") == [("C1", "VENDOR", "RENT", 2)]


def test_the_counted_check_fails_on_a_debt_of_an_uncounted_or_another_committees_filing(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    filed(con, 101, form="F3XA", amends=100)
    filed(con, 200, committee=OTHER)
    con.execute(render(RAW_FILING, {"cycle": 2024}))
    con.execute(
        "CREATE TABLE debt AS SELECT * FROM (VALUES"
        " ('C00100001', 'A', 101), ('C00100001', 'B', 100), ('C00100001', 'C', 200),"
        " ('C00100001', 'D', 999)) AS t(committee_id, creditor_name, file_num)"
    )

    assert sorted(failing(con, "silver_debt_counted.sql")) == [
        (CMTE, "B", 100),
        (CMTE, "C", 200),
        (CMTE, "D", 999),
    ]


# The positions the model reads, by the field's name in FEC's list (its "<n>-" prefix removed).
POSITIONS = {
    "SD": {
        3: "TRANSACTION ID NUMBER",
        4: "ENTITY TYPE",
        5: "CREDITOR ORGANIZATION NAME",
        6: "CREDITOR LAST NAME",
        7: "CREDITOR FIRST NAME",
        16: "PURPOSE OF DEBT OR OBLIGATION",
        20: "BALANCE AT CLOSE (This Period)",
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
