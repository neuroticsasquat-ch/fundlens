"""Massachusetts' own silver checks of its receipts and payments (state foundation spec §5, §11;
NEU-3127, NEU-3143), each over a few hand-made rows."""

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest

from fundlens.transform.runner import render

CHECKS = Path(__file__).resolve().parents[2] / "sql" / "checks" / "ma"
# Item 1 is a deposit report's gift; each of the rest is on a report, or of a type, that is
# another's money, no one's gift, or a payment.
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
        con.execute(
            "CREATE TABLE operating_expenditure (source_record_id UBIGINT, file_num BIGINT,"
            " report_type VARCHAR, amount DECIMAL(14, 2))"
        )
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


@pytest.mark.parametrize("table", ["committee_transfer", "operating_expenditure"])
def test_an_item_in_two_tables_fails(con: duckdb.DuckDBPyConnection, table: str) -> None:
    con.execute("INSERT INTO contribution VALUES (1)")
    assert failing(con, "silver_item_counted_once.sql") == []

    con.execute(f"INSERT INTO {table} (source_record_id) VALUES (1)")

    in_tables = ", ".join(sorted(("contribution", table)))
    assert failing(con, "silver_item_counted_once.sql") == [(1, in_tables)]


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


def test_a_payment_that_is_a_sub_item_or_on_a_report_that_repeats_anothers_fails(
    con: duckdb.DuckDBPyConnection,
) -> None:
    con.execute("INSERT INTO ocpf_report VALUES ('7', '70'), ('8', '11')")
    con.execute("INSERT INTO ocpf_item VALUES ('7', '7', '311'), ('8', '8', '304')")
    con.execute("INSERT INTO operating_expenditure (source_record_id) VALUES (7)")
    assert failing(con, "silver_spending_source.sql") == []

    con.execute("INSERT INTO operating_expenditure (source_record_id) VALUES (3), (4), (8)")

    # 3 is on a reimbursement report; 4 is a card charge; 8 is on an account's own report.
    assert sorted(failing(con, "silver_spending_source.sql"), key=str) == [
        (3, "90", "201"),
        (4, "52", "354"),
        (8, "11", "304"),
    ]


class Accounts:
    """`ocpf_report` and `operating_expenditure` with one account's year at a time: its year-end
    report, and a bank report with one payment."""

    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self.con = con
        self.reports = 0
        con.execute("DROP TABLE ocpf_report")
        con.execute(
            "CREATE TABLE ocpf_report (Report_ID VARCHAR, CPF_ID VARCHAR, Report_Type_ID VARCHAR,"
            " Report_Year VARCHAR, End_Date VARCHAR, Expenditures_Total VARCHAR)"
        )

    def report(self, filer: int, kind: str, end: str, spent: str | None = None) -> int:
        self.reports += 1
        self.con.execute(
            "INSERT INTO ocpf_report VALUES (?, ?, ?, '2024', ?, ?)",
            [str(self.reports), str(filer), kind, end, spent],
        )
        return self.reports

    def add(
        self, filer: int, *, spent: str, paid: str | None, bank_end: str = "12/31/2024"
    ) -> None:
        self.report(filer, "11", "12/31/2024", spent)
        bank = self.report(filer, "70", bank_end)
        if paid is not None:
            self.con.execute(
                "INSERT INTO operating_expenditure VALUES (?, ?, '70', ?)", [bank, bank, paid]
            )


def test_bank_payments_that_miss_the_year_ends_spending_at_over_1_in_20_accounts_fail(
    con: duckdb.DuckDBPyConnection,
) -> None:
    accounts = Accounts(con)
    assert failing(con, "silver_spending_year_end.sql") == []

    for filer in range(1, 20):
        # Within $1 is equal.
        accounts.add(filer, spent="100.00", paid="99.00")
    accounts.add(20, spent="100.00", paid="98.99")
    assert failing(con, "silver_spending_year_end.sql") == []

    accounts.add(21, spent="100.00", paid="101.01")

    assert failing(con, "silver_spending_year_end.sql") == [(21, 19)]


def test_an_account_with_no_payment_is_judged_if_it_reports_spending(
    con: duckdb.DuckDBPyConnection,
) -> None:
    """A build that lost every bank payment must not pass for having nothing to compare. One that
    reports no spending either is no evidence of anything."""
    accounts = Accounts(con)
    accounts.add(1, spent="100.00", paid=None)
    accounts.add(2, spent="0.00", paid=None)

    assert failing(con, "silver_spending_year_end.sql") == [(1, 0)]


def test_an_account_is_judged_once_its_bank_reports_reach_its_year_end(
    con: duckdb.DuckDBPyConnection,
) -> None:
    """In January a year-end report can come before the bank's December one."""
    accounts = Accounts(con)
    accounts.add(1, spent="100.00", paid="90.00", bank_end="11/30/2024")
    assert failing(con, "silver_spending_year_end.sql") == []

    accounts.report(1, "70", "12/31/2024")

    assert failing(con, "silver_spending_year_end.sql") == [(1, 0)]
