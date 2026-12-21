"""Silver `bundler` (every-FEC-dollar spec §9, ADR-0018, NEU-3156) on hand-made Form 3L lines: a
bundler is a row for each report that names them, only a counted filing is read, the bundler is as
filed, and the checks fail on rows the model never writes. The positions the model reads are held
to FEC's vendored lists."""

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
MODEL = SQL / "silver" / "19_bundler.sql"
CHECKS = ("silver_bundler_key.sql", "silver_bundler_counted.sql")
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
    start: date = date(2024, 1, 1),
    end: date = date(2024, 6, 30),
    amends: int | None = None,
    form: str = "F3LN",
) -> None:
    """A raw filing: a Form 3L report covering `start` to `end`, first read on `DAY`."""
    con.execute(
        "INSERT INTO electronic_filing VALUES (?, strptime(?, '%Y%m%d')::DATE, ?, '8.4',"
        " NULL, ?, ?, ?, 'MY', ?, ?, ?)",
        [DAY, DAY, filing, amends, form, committee, start, end, date(2024, 7, 15)],
    )


def line(con: duckdb.DuckDBPyConnection, filing: int, at: Mapping[int, str]) -> None:
    """A Form 3L line on `filing`: a Schedule A record named `SA3L`, by the positions it fills."""
    cells = {f"c{i}": at.get(i) for i in range(2, FIELDS + 1)}
    columns = ["day", "filing", "record_type", "form_type", "version", *cells]
    con.execute(
        f"INSERT INTO electronic_target ({', '.join(columns)})"
        f" VALUES ({', '.join('?' for _ in columns)})",
        [DAY, filing, "SA", "SA3L", "8.4", *cells.values()],
    )


def bundled(
    con: duckdb.DuckDBPyConnection,
    filing: int,
    *,
    tran_id: str = "B1",
    name: str = "A Lobbyist LLC",
    amount: str = "1000.00",
    employer: str = "",
    committee: str = CMTE,
) -> None:
    """A bundler: transaction id (3), organization name (7), city, state and zip (15, 16, 17),
    bundled amount (21) and employer (24)."""
    line(
        con,
        filing,
        {
            2: committee,
            3: tran_id,
            6: "ORG",
            7: name,
            13: "1 Main St",
            14: "Suite 2",
            15: "Washington",
            16: "dc",
            17: "20001",
            21: amount,
            24: employer,
        },
    )


def build(con: duckdb.DuckDBPyConnection, cycle: int = 2024) -> list[dict[str, object]]:
    """`raw_filing`, then `bundler`, run for `cycle`; the bundlers, one dict each, by committee,
    name, amount and file number."""
    con.execute(render(RAW_FILING, {"cycle": cycle}))
    con.execute(render(MODEL, {"cycle": cycle}))
    cursor = con.execute(
        "SELECT * FROM bundler ORDER BY committee_id, bundler_name, amount, file_num"
    )
    names = [column[0] for column in cursor.description or []]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


@cache
def check_sql(check: str) -> str:
    return (SQL / "checks" / check).read_text()


def failing(con: duckdb.DuckDBPyConnection, check: str) -> list[tuple[object, ...]]:
    return con.execute(check_sql(check)).fetchall()


def test_a_form_3l_line_is_one_row_with_the_bundler_as_filed(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    bundled(con, 100, employer="Acme Lobbying")

    [row] = build(con)

    assert (row["bundler_name"], row["bundler_entity_type"], row["amount"]) == (
        "A LOBBYIST LLC",
        "ORG",
        Decimal("1000.00"),
    )
    assert (row["street"], row["city"], row["state"], row["zip"]) == (
        "1 MAIN ST SUITE 2",
        "WASHINGTON",
        "DC",
        "20001",
    )
    assert (row["employer"], row["occupation"]) == ("ACME LOBBYING", None)
    assert (row["committee_id"], row["file_num"], row["tran_id"]) == (CMTE, 100, "B1")
    assert (row["coverage_start"], row["coverage_end"]) == (date(2024, 1, 1), date(2024, 6, 30))
    assert (row["cycle"], row["source"], row["jurisdiction"]) == (2024, "fec", "US")
    for check in CHECKS:
        assert failing(con, check) == []


def test_a_bundler_named_on_two_reports_is_a_row_for_each_and_the_amounts_add(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # A report lists what was bundled in its own period and restates none, unlike a loan or a debt:
    # the rows are never collapsed.
    filed(con, 100, start=date(2024, 1, 1), end=date(2024, 3, 31))
    filed(con, 101, start=date(2024, 4, 1), end=date(2024, 6, 30))
    bundled(con, 100, amount="1000.00")
    bundled(con, 101, amount="2500.50")

    rows = build(con)

    assert [(row["file_num"], row["amount"], row["coverage_end"]) for row in rows] == [
        (100, Decimal("1000.00"), date(2024, 3, 31)),
        (101, Decimal("2500.50"), date(2024, 6, 30)),
    ]
    assert len({row["source_record_id"] for row in rows}) == 2
    for check in CHECKS:
        assert failing(con, check) == []


def test_lines_of_one_filing_are_told_apart_even_when_one_transaction_id_repeats(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Nothing is dropped and no two rows share an id: the lines of one filing and one transaction
    # id are told apart by their place among them, given by the lines' own fields.
    filed(con, 100)
    bundled(con, 100, tran_id="B1", name="First", amount="10.00")
    bundled(con, 100, tran_id="B1", name="Second", amount="20.00")
    bundled(con, 100, tran_id="B1", name="Second", amount="20.00")

    rows = build(con)

    assert [(row["bundler_name"], row["amount"]) for row in rows] == [
        ("FIRST", Decimal("10.00")),
        ("SECOND", Decimal("20.00")),
        ("SECOND", Decimal("20.00")),
    ]
    assert len({row["source_record_id"] for row in rows}) == 3
    assert failing(con, "silver_bundler_key.sql") == []


def test_the_ids_are_the_same_on_every_build(con: duckdb.DuckDBPyConnection) -> None:
    filed(con, 100)
    bundled(con, 100, tran_id="B1")
    bundled(con, 100, tran_id="B2", name="Another")
    first = {row["tran_id"]: row["source_record_id"] for row in build(con)}
    con.execute("DROP TABLE bundler; DROP TABLE raw_filing")

    again = {row["tran_id"]: row["source_record_id"] for row in build(con)}

    assert first == again


def test_a_bundler_the_amendment_drops_is_no_bundler_of_the_cycle(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Only the counted filing of a chain is read (R1): the original named two bundlers, the
    # amendment that replaces it whole names one.
    filed(con, 100)
    bundled(con, 100, tran_id="B1", name="Kept")
    bundled(con, 100, tran_id="B2", name="Dropped")
    filed(con, 101, form="F3LA", amends=100)
    bundled(con, 101, tran_id="B1", name="Kept", amount="900.00")

    [row] = build(con)

    assert (row["bundler_name"], row["amount"], row["file_num"]) == (
        "KEPT",
        Decimal("900.00"),
        101,
    )


def test_a_bundler_is_a_cycles_when_its_report_is(con: duckdb.DuckDBPyConnection) -> None:
    filed(con, 100, start=date(2022, 7, 1), end=date(2022, 12, 31))
    bundled(con, 100, amount="10.00")
    filed(con, 200, start=date(2024, 7, 1), end=date(2024, 12, 31))
    bundled(con, 200, amount="40.00")

    assert [(row["cycle"], row["amount"]) for row in build(con, 2024)] == [(2024, Decimal("40"))]
    con.execute("DROP TABLE bundler; DROP TABLE raw_filing")
    assert [(row["cycle"], row["amount"]) for row in build(con, 2022)] == [(2022, Decimal("10"))]


def test_the_bundlers_name_is_the_organizations_else_last_and_first(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    line(con, 100, {3: "B1", 6: "IND", 8: "Roe", 9: "Rick", 21: "5.00"})
    line(con, 100, {3: "B2", 6: "ORG", 7: "Acme", 8: "ignored", 21: "6.00"})
    line(con, 100, {3: "B3", 6: "ORG", 21: "7.00"})

    rows = {row["amount"]: row for row in build(con)}

    assert rows[Decimal("5.00")]["bundler_name"] == "ROE, RICK"
    assert rows[Decimal("6.00")]["bundler_name"] == "ACME"
    # A filing that names no one: the row is kept, with no name.
    assert rows[Decimal("7.00")]["bundler_name"] is None


def test_a_filing_with_no_committee_lists_no_bundler(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "INSERT INTO electronic_filing VALUES (?, strptime(?, '%Y%m%d')::DATE, 100, '8.4',"
        " NULL, NULL, 'F3LN', NULL, 'MY', ?, ?, ?)",
        [DAY, DAY, date(2024, 1, 1), date(2024, 6, 30), date(2024, 7, 15)],
    )
    bundled(con, 100)

    assert build(con) == []


def test_a_loan_or_debt_record_is_no_bundler(con: duckdb.DuckDBPyConnection) -> None:
    filed(con, 100)
    record = {f"c{i}": None for i in range(2, FIELDS + 1)} | {"c3": "C1", "c21": "5000.00"}
    columns = ["day", "filing", "record_type", "form_type", "version", *record]
    con.execute(
        f"INSERT INTO electronic_target ({', '.join(columns)})"
        f" VALUES ({', '.join('?' for _ in columns)})",
        [DAY, 100, "SC", "SC/10", "8.4", *record.values()],
    )
    bundled(con, 100)

    [row] = build(con)

    assert row["bundler_name"] == "A LOBBYIST LLC"


def test_the_key_check_fails_on_two_rows_with_one_id() -> None:
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE bundler AS SELECT * FROM (VALUES"
            " (2024, 'fec', 7), (2024, 'fec', 7), (2024, 'fec', 8), (2022, 'fec', 7)"
            ") AS t(cycle, source, source_record_id)"
        )
        assert failing(con, "silver_bundler_key.sql") == [(2024, "fec", 7, 2)]


def test_the_counted_check_fails_on_a_bundler_of_an_uncounted_or_another_committees_filing(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    filed(con, 101, form="F3LA", amends=100)
    filed(con, 200, committee=OTHER)
    con.execute(render(RAW_FILING, {"cycle": 2024}))
    con.execute(
        "CREATE TABLE bundler AS SELECT * FROM (VALUES"
        " ('C00100001', 'A', 101), ('C00100001', 'B', 100), ('C00100001', 'C', 200),"
        " ('C00100001', 'D', 999)) AS t(committee_id, bundler_name, file_num)"
    )

    assert sorted(failing(con, "silver_bundler_counted.sql")) == [
        (CMTE, "B", 100),
        (CMTE, "C", 200),
        (CMTE, "D", 999),
    ]


# The positions the model reads, by the field's name in FEC's list (its "<n>-" prefix removed).
POSITIONS = {
    "SA": {
        3: "TRANSACTION ID",
        6: "ENTITY TYPE",
        7: "CONTRIBUTOR ORGANIZATION NAME",
        8: "CONTRIBUTOR LAST NAME",
        9: "CONTRIBUTOR FIRST NAME",
        13: "CONTRIBUTOR STREET 1",
        14: "CONTRIBUTOR STREET 2",
        15: "CONTRIBUTOR CITY",
        16: "CONTRIBUTOR STATE",
        17: "CONTRIBUTOR ZIP",
        21: "CONTRIBUTION AMOUNT {F3L Bundled}",
        24: "CONTRIBUTOR EMPLOYER",
        25: "CONTRIBUTOR OCCUPATION",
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
