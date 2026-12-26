"""Massachusetts' own silver checks of its receipts (state foundation spec §5, §11; NEU-3127), each
over a few hand-made rows."""

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from fundlens.transform.runner import render

CHECKS = Path(__file__).resolve().parents[2] / "sql" / "checks" / "ma"
# Item 1 is a deposit report's gift; each of the rest is on a report, or of a type, that is
# another's money or no one's gift.
ITEMS = [
    (1, "60", "201"),
    (2, "61", "201"),
    (3, "90", "201"),
    (4, "52", "354"),
    (5, "60", "210"),
    (6, "70", "202"),
]


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as con:
        for table in ("contribution", "committee_transfer", "organization_receipt"):
            con.execute(f"CREATE TABLE {table} (source_record_id UBIGINT)")
        con.execute("CREATE TABLE ocpf_report (Report_ID VARCHAR, Report_Type_ID VARCHAR)")
        con.execute(
            "CREATE TABLE ocpf_item (Item_ID VARCHAR, Report_ID VARCHAR, Record_Type_ID VARCHAR)"
        )
        for item, report_type, record_type in ITEMS:
            con.execute("INSERT INTO ocpf_report VALUES (?, ?)", [str(item), report_type])
            con.execute(
                "INSERT INTO ocpf_item VALUES (?, ?, ?)", [str(item), str(item), record_type]
            )
        yield con


def failing(con: duckdb.DuckDBPyConnection, check: str) -> list[tuple[object, ...]]:
    return con.execute(render(CHECKS / check, {})).fetchall()


def test_an_item_in_two_tables_fails(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("INSERT INTO contribution VALUES (1)")
    assert failing(con, "silver_receipt_counted_once.sql") == []

    con.execute("INSERT INTO committee_transfer VALUES (1)")

    assert failing(con, "silver_receipt_counted_once.sql") == [
        (1, "committee_transfer, contribution")
    ]


@pytest.mark.parametrize("table", ["contribution", "committee_transfer", "organization_receipt"])
def test_a_row_of_a_repeating_report_a_sub_item_or_a_lump_fails(
    con: duckdb.DuckDBPyConnection, table: str
) -> None:
    con.execute(f"INSERT INTO {table} VALUES (1)")
    assert failing(con, "silver_receipt_source.sql") == []

    con.execute(f"INSERT INTO {table} VALUES (2), (3), (4), (5), (6)")

    assert sorted(failing(con, "silver_receipt_source.sql"), key=str) == [
        (table, 2, "61", "201"),
        (table, 3, "90", "201"),
        (table, 4, "52", "354"),
        (table, 5, "60", "210"),
        (table, 6, "70", "202"),
    ]
