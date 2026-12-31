"""Massachusetts' `reported_total` model, and the check of its receipts, over hand-made reports
(state foundation spec §5, §11; NEU-3128): which reports' totals count, and how a year not closed
is compared."""

from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from fundlens.transform.runner import render

SQL = Path(__file__).resolve().parents[2] / "sql"
PARAMS: dict[str, object] = {"cycle": 2026, "jurisdiction": "MA"}


class Reports:
    """`ocpf_report` and `ocpf_item`, filled a report at a time, and the gift tables, empty: every
    gift here is unitemized."""

    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self.con = con
        self.count = 0
        con.execute(
            "CREATE TABLE ocpf_report (Report_ID VARCHAR, CPF_ID VARCHAR, Report_Type_ID VARCHAR,"
            " Report_Year VARCHAR, Start_Date VARCHAR, End_Date VARCHAR, Receipts_Total VARCHAR,"
            " Expenditures_Total VARCHAR, End_Balance VARCHAR, Liabilities_Itemized_Total VARCHAR,"
            " Receipts_Unitemized_Total VARCHAR)"
        )
        con.execute(
            "CREATE TABLE ocpf_item"
            " (Item_ID VARCHAR, Report_ID VARCHAR, Record_Type_ID VARCHAR, Amount VARCHAR)"
        )
        for table in ("contribution", "committee_transfer", "organization_receipt"):
            con.execute(
                f"CREATE TABLE {table}"
                " (source_record_id UBIGINT, transaction_type VARCHAR, amount DECIMAL(14, 2))"
            )

    def add(
        self,
        kind: str,
        start: date,
        end: date,
        receipts: int,
        *,
        filer: str = "1",
        spent: int = 0,
        balance: int | None = None,
        debts: int | None = None,
    ) -> None:
        self.count += 1
        self.con.execute(
            "INSERT INTO ocpf_report VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                str(self.count),
                filer,
                kind,
                str(end.year),
                f"{start:%m/%d/%Y}",
                f"{end:%m/%d/%Y}",
                str(receipts),
                str(spent),
                None if balance is None else str(balance),
                None if debts is None else str(debts),
                str(receipts),
            ],
        )

    def month(self, year: int, month: int, bank: int, deposited: int, *, filer: str = "1") -> None:
        """A bank report of `bank` and a deposit report of `deposited`."""
        start = date(year, month, 1)
        end = (start + timedelta(days=31)).replace(day=1) - timedelta(days=1)
        self.add("70", start, end, bank, filer=filer)
        self.add("60", end, end, deposited, filer=filer)

    def total(self, *columns: str) -> tuple[object, ...]:
        self.build()
        [row] = self.con.execute(f"SELECT {', '.join(columns)} FROM reported_total").fetchall()
        return row

    def build(self) -> None:
        for table in ("reported", "itemized", "counted_report", "reported_total"):
            self.con.execute(f"DROP TABLE IF EXISTS {table}")
        self.con.execute(render(SQL / "silver" / "ma" / "09_reported_total.sql", PARAMS))

    def failing(self) -> list[tuple[object, ...]]:
        self.build()
        check = SQL / "checks" / "ma" / "silver_reported_total_receipts.sql"
        return self.con.execute(render(check, PARAMS)).fetchall()


@pytest.fixture
def reports() -> Iterator[Reports]:
    with duckdb.connect() as con:
        yield Reports(con)


def test_bank_reports_fill_the_months_no_year_end_report_covers(reports: Reports) -> None:
    """A year-end report that begins in the account's second month, holding that month's bank
    report, and the next year's bank reports."""
    reports.add("70", date(2025, 5, 1), date(2025, 5, 31), 100, balance=100)
    reports.add("70", date(2025, 6, 1), date(2025, 6, 30), 20, balance=120)
    reports.add("11", date(2025, 6, 10), date(2025, 12, 31), 20, balance=120, debts=7)
    reports.add("70", date(2026, 1, 1), date(2026, 1, 31), 3, spent=1, balance=122)

    assert reports.total(
        "source_file", "receipts", "disbursements", "cash_on_hand_start", "cash_on_hand_end"
    ) == ("year_end+bank", Decimal(123), Decimal(1), Decimal(0), Decimal(122))
    # A bank report says nothing of debts, and last year's are not today's.
    assert reports.total("debts_owed_by") == (None,)


@pytest.mark.parametrize(("closed", "receipts"), [(True, 90), (False, 60)])
def test_an_iepacs_year_end_report_holds_its_7_day_reports(
    reports: Reports, closed: bool, receipts: int
) -> None:
    reports.add("64", date(2025, 9, 1), date(2025, 9, 7), 40)
    reports.add("64", date(2025, 9, 8), date(2025, 9, 14), 20)
    if closed:
        reports.add("36", date(2025, 1, 1), date(2025, 12, 31), 90, balance=90)

    assert reports.total("receipts") == (Decimal(receipts),)


def test_an_account_at_two_banks_has_the_balance_of_both(reports: Reports) -> None:
    for balance in (30, 12):
        reports.add("70", date(2026, 1, 1), date(2026, 1, 31), balance, balance=balance)

    assert reports.total("receipts", "cash_on_hand_end") == (Decimal(42), Decimal(42))


def test_an_external_activity_report_is_not_added(reports: Reports) -> None:
    """Its money is in the account's own reports once paid in."""
    reports.add("13", date(2025, 3, 1), date(2025, 6, 30), 25, balance=0)
    reports.add("11", date(2025, 6, 1), date(2025, 12, 31), 25, balance=25)

    assert reports.total("receipts") == (Decimal(25),)


def test_a_deposit_not_filed_yet_does_not_fail_a_year_not_closed(reports: Reports) -> None:
    """September's to November's: the last three months with a bank report."""
    for month in range(1, 12):
        reports.month(2026, month, 100, 100 if month < 9 else 0)

    assert reports.failing() == []


def test_a_deposit_missing_from_an_older_month_fails(reports: Reports) -> None:
    for month in range(1, 12):
        reports.month(2026, month, 100, 100 if month != 8 else 0)

    assert reports.failing() == [(1, 0, Decimal(700), Decimal(800))]


@pytest.mark.parametrize(
    ("newest", "deposited", "fails"),
    [
        (date(2025, 3, 31), 0, False),  # Nothing settled yet
        (date(2025, 4, 30), 9_100, False),  # January is settled: within 10% overall
        (date(2025, 4, 30), 8_900, True),
        (date(2026, 2, 28), 9_100, False),
        (date(2026, 3, 31), 9_100, True),  # The first year is settled: within 1%
    ],
)
def test_the_overall_limit_is_10_percent_until_the_first_year_is_settled(
    reports: Reports, newest: date, deposited: int, fails: bool
) -> None:
    """One large filer of January's is short, and 9 small ones match, so the share passes."""
    reports.month(2025, 1, 10_000, deposited, filer="big")
    for filer in range(9):
        reports.month(2025, 1, 1, 1, filer=str(filer))
    reports.add("70", newest.replace(day=1), newest, 0, filer="big")

    assert bool(reports.failing()) == fails


def test_a_report_says_only_what_its_kind_does(reports: Reports) -> None:
    """A 7-day report's debts are its days' alone; a segregated fund's reports give no spending."""
    reports.add("64", date(2026, 9, 1), date(2026, 9, 7), 40, spent=30, debts=5)
    assert reports.total("disbursements", "debts_owed_by") == (Decimal(30), None)

    reports.con.execute("DELETE FROM ocpf_report")
    reports.add("62", date(2026, 1, 1), date(2026, 6, 30), 40)
    assert reports.total("receipts", "disbursements") == (Decimal(40), None)


@pytest.mark.parametrize(("off", "fails"), [(3, False), (4, True)])
def test_under_85_percent_of_committees_within_1_percent_fails(
    reports: Reports, off: int, fails: bool
) -> None:
    """Of 20, each a small part of the money, so the overall difference passes."""
    reports.month(2026, 1, 1_000_000, 1_000_000, filer="big")
    for filer in range(19):
        reports.month(2026, 1, 100, 100 if filer >= off else 50, filer=str(filer))
    reports.month(2026, 4, 0, 0, filer="big")

    assert bool(reports.failing()) == fails


def test_a_filer_of_no_deposit_report_is_in_the_sums_alone(reports: Reports) -> None:
    reports.month(2026, 1, 1000, 1000)
    reports.add("70", date(2026, 1, 1), date(2026, 1, 31), 5, filer="2")
    reports.month(2026, 4, 0, 0)
    assert reports.failing() == []

    reports.add("70", date(2026, 1, 1), date(2026, 1, 31), 50, filer="3")
    assert reports.failing() == [(1, 1, Decimal(1000), Decimal(1055))]
