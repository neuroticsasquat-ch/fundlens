"""Silver `raw_filing` (every-FEC-dollar spec §9, ADR-0018, NEU-3153) on hand-made filings: which
filing of an amendment chain counts (R1, the latest, never an earlier one), the tie-break where two
chains of one committee end on one coverage date, the cycle a filing is in, and the checks that
fail on a table the model never writes."""

from collections.abc import Iterator
from datetime import date
from functools import cache
from pathlib import Path

import duckdb
import pytest

from fundlens.fec.raw_filings import FILING_COLUMNS
from fundlens.transform.runner import render

SQL = Path(__file__).resolve().parents[2] / "sql"
MODEL = SQL / "silver" / "00_raw_filing.sql"
CHECKS = ("silver_raw_filing_key.sql", "silver_raw_filing_one_counted.sql")
CMTE, OTHER = "C00100001", "C00100002"
END = date(2024, 6, 30)


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as connection:
        columns = ", ".join(f"{name} {kind}" for name, kind in FILING_COLUMNS.items())
        connection.execute(f"CREATE TABLE electronic_filing ({columns})")
        yield connection


def filed(
    con: duckdb.DuckDBPyConnection,
    filing: int,
    *,
    committee: str | None = CMTE,
    form: str = "F3XN",
    end: date | None = END,
    amends: int | None = None,
    signed: date | None = date(2024, 7, 15),
    day: str = "20240715",
    version: str = "8.4",
) -> None:
    con.execute(
        "INSERT INTO electronic_filing VALUES (?, try_strptime(left(?, 8), '%Y%m%d')::DATE, ?, ?,"
        " NULL, ?, ?, ?, 'Q2', NULL, ?, ?)",
        [day, day, filing, version, amends, form, committee, end, signed],
    )


def paper(
    con: duckdb.DuckDBPyConnection,
    filing: int,
    *,
    committee: str | None = CMTE,
    form: str = "F3XA",
    end: date | None = END,
) -> None:
    """A paper filing, as docquery's files are read: the day `paper`, no header naming the filing
    it amends and no archive day (NEU-3157)."""
    filed(con, filing, committee=committee, form=form, end=end, day="paper", version="P3.4")


def build(con: duckdb.DuckDBPyConnection, cycle: int = 2024) -> dict[int, bool]:
    """The model run for `cycle`; each of its filings, by file number, and whether it counts."""
    con.execute(render(MODEL, {"cycle": cycle}))
    return {
        filing: counted
        for filing, counted in con.execute(
            "SELECT source_record_id, counted FROM raw_filing ORDER BY 1"
        ).fetchall()
    }


@cache
def check_sql(check: str) -> str:
    return (SQL / "checks" / check).read_text()


def failing(con: duckdb.DuckDBPyConnection, check: str) -> list[tuple[object, ...]]:
    return con.execute(check_sql(check)).fetchall()


def test_of_an_original_and_two_amendments_only_the_last_counts_r1(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # R1 (NEU-2181, Q6): the latest filing of each amendment chain. The second amendment names the
    # first, not the original, and the chain is followed to its root.
    filed(con, 100)
    filed(con, 101, form="F3XA", amends=100)
    filed(con, 102, form="F3XA", amends=101)

    counts = build(con)

    assert counts == {100: False, 101: False, 102: True}
    chain = con.execute(
        "SELECT DISTINCT chain_root_file_num FROM raw_filing WHERE source_record_id > 100"
    ).fetchall()
    assert chain == [(100,)]
    assert con.execute(
        "SELECT amends_file_num FROM raw_filing WHERE source_record_id = 102"
    ).fetchall() == [(101,)]
    for check in CHECKS:
        assert failing(con, check) == []


def test_an_amendment_numbered_below_its_original_does_not_replace_it_unless_it_is_the_latest(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # The latest is by file number, and a filing amends one filed before it: two amendments of one
    # original are one chain, the higher file number counting.
    filed(con, 200)
    filed(con, 202, form="F3XA", amends=200)
    filed(con, 201, form="F3XA", amends=200)

    assert build(con) == {200: False, 201: False, 202: True}


def test_two_unlinked_filings_of_one_committee_and_coverage_end_count_only_the_later(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Q6h: a committee filed the report again as a new filing that names nothing. Both are chains
    # of one and R1 counts both; the tie-break counts the later chain alone.
    filed(con, 300)
    filed(con, 305, form="F3XT")

    counts = build(con)

    assert counts == {300: False, 305: True}
    assert failing(con, "silver_raw_filing_one_counted.sql") == []


def test_the_tie_break_looks_only_at_one_committee_one_report_form_and_a_coverage_end(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 400)
    # Another committee, the same end: both count.
    filed(con, 401, committee=OTHER)
    # The same committee's Form 3 beside its Form 3X: another form, both count.
    filed(con, 402, form="F3N")
    # Another coverage end.
    filed(con, 403, end=date(2024, 3, 31))
    # A notice has no coverage and a Form 24 may share a date with others that stand beside it.
    filed(con, 404, form="F24N", end=None)
    filed(con, 405, form="F24N", end=None)
    filed(con, 406, form="F5N", end=END)
    filed(con, 407, form="F5N", end=END)
    # A filing with no committee shares nothing with another.
    filed(con, 408, committee=None)
    filed(con, 409, committee=None)

    assert all(build(con).values())


def test_a_filing_whose_amended_filing_is_not_among_those_held_is_in_that_filings_chain(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # The original is in no day held (an earlier cycle's, or one before the archive's window): the
    # amendment names 90, which is its chain's root, and two amendments of it are one chain.
    filed(con, 500, form="F3XA", amends=90)
    filed(con, 501, form="F3XA", amends=90)

    assert build(con) == {500: False, 501: True}
    assert con.execute("SELECT DISTINCT chain_root_file_num FROM raw_filing").fetchall() == [(90,)]


def test_a_header_that_names_itself_or_a_loop_ends_the_walk_and_counts_one_filing(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 600, form="F3XA", amends=600)
    filed(con, 610, form="F3XA", amends=611, committee=OTHER)
    filed(con, 611, form="F3XA", amends=610, committee=OTHER)

    counts = build(con)

    assert counts[600] is True
    assert sum(counts[n] for n in (610, 611)) == 1


def test_a_filing_is_in_the_cycle_of_its_coverage_end_then_its_date_signed_then_its_day(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 700, end=date(2024, 12, 31))
    filed(con, 701, end=date(2025, 1, 1), committee=OTHER)
    filed(con, 702, form="F99", end=None, signed=date(2023, 5, 1))
    filed(con, 703, form="F99", end=None, signed=None, day="20250310")

    assert set(build(con, 2024)) == {700, 702}
    con.execute("DROP TABLE raw_filing")
    assert set(build(con, 2026)) == {701, 703}


def test_an_amendment_in_a_later_cycle_replaces_the_original_of_the_earlier(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # An amendment that moves the coverage into the next cycle: the original, of 2024, no longer
    # counts there, and the amendment counts in 2026's rows.
    filed(con, 800, end=date(2024, 12, 31))
    filed(con, 801, form="F3XA", amends=800, end=date(2025, 1, 31))

    assert build(con, 2024) == {800: False}
    con.execute("DROP TABLE raw_filing")
    assert build(con, 2026) == {801: True}


def test_a_paper_amendment_of_an_electronic_report_is_the_filing_that_counts(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # NEU-3157: FEC's paper archive holds almost no paper filing since 2019, so R1 counted the
    # electronic original of a report amended on paper. A paper filing names no filing it amends:
    # it joins the chain of the electronic report of its committee and coverage end.
    filed(con, 1000)
    paper(con, 1005)

    assert build(con) == {1000: False, 1005: True}
    assert con.execute(
        "SELECT source_record_id, chain_root_file_num, amends_file_num, format_version"
        " FROM raw_filing ORDER BY 1"
    ).fetchall() == [(1000, 1000, None, "8.4"), (1005, 1000, None, "P3.4")]
    for check in CHECKS:
        assert failing(con, check) == []


def test_a_paper_filing_joins_only_the_chain_of_its_committee_and_coverage_end(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 1100)
    # Another committee's, another coverage end's, and a notice's paper filing are chains of their
    # own, each counted beside the electronic report.
    paper(con, 1101, committee=OTHER)
    paper(con, 1102, end=date(2024, 3, 31))
    paper(con, 1103, form="F5N", end=END)

    assert build(con) == {1100: True, 1101: True, 1102: True, 1103: True}
    assert con.execute(
        "SELECT source_record_id, chain_root_file_num FROM raw_filing ORDER BY 1"
    ).fetchall() == [(1100, 1100), (1101, 1101), (1102, 1102), (1103, 1103)]


def test_a_paper_filing_numbered_before_the_electronic_amendments_leaves_the_latest_counting(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # R1 is the latest of the chain by number, paper or not: a paper amendment filed between an
    # electronic original and its electronic amendment is replaced by the amendment.
    filed(con, 1200)
    paper(con, 1205)
    filed(con, 1210, form="F3XA", amends=1200)

    assert build(con) == {1200: False, 1205: False, 1210: True}
    assert {
        root for (root,) in con.execute("SELECT chain_root_file_num FROM raw_filing").fetchall()
    } == {1200}


def test_an_electronic_amendment_that_names_a_paper_filing_is_in_its_chain(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # A paper original, then an electronic amendment that names it by `FEC-<number>`: the walk
    # follows the header to the paper filing, which is held, and the two are one chain.
    paper(con, 1300, form="F3XN")
    filed(con, 1310, form="F3XA", amends=1300)

    assert build(con) == {1300: False, 1310: True}
    assert {
        root for (root,) in con.execute("SELECT chain_root_file_num FROM raw_filing").fetchall()
    } == {1300}


def test_a_paper_filing_does_not_join_the_electronic_filing_that_amends_it(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # The paper filing is the root here: joining it to the electronic filing that names it would
    # make each the other's amendment and lose the chain's root.
    filed(con, 1400, form="F3XA", amends=1395)
    paper(con, 1395, form="F3XN")

    build(con)

    assert con.execute(
        "SELECT source_record_id, chain_root_file_num FROM raw_filing ORDER BY 1"
    ).fetchall() == [(1395, 1395), (1400, 1395)]


def test_a_paper_original_with_two_electronic_amendments_in_a_row_keeps_its_root(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Paper original, an electronic amendment of it, and an amendment of that: linking the paper
    # filing up to the last would close a three-filing loop with no root.
    paper(con, 1500, form="F3XN")
    filed(con, 1510, form="F3XA", amends=1500)
    filed(con, 1520, form="F3XA", amends=1510)

    assert build(con) == {1500: False, 1510: False, 1520: True}
    assert {
        root for (root,) in con.execute("SELECT chain_root_file_num FROM raw_filing").fetchall()
    } == {1500}


def test_a_paper_filing_with_no_coverage_end_is_a_chain_of_its_own_in_the_cycle_of_its_date(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 1500)
    paper(con, 1501, end=None)

    assert build(con) == {1500: True, 1501: True}


def test_a_cycle_with_no_filing_has_an_empty_table_of_the_same_columns(
    con: duckdb.DuckDBPyConnection,
) -> None:
    assert build(con) == {}
    assert [column[0] for column in con.execute("SELECT * FROM raw_filing").description] == [
        "cycle",
        "source",
        "source_record_id",
        "jurisdiction",
        "committee_id",
        "form",
        "report_code",
        "coverage_start",
        "coverage_end",
        "date_signed",
        "format_version",
        "amends_file_num",
        "chain_root_file_num",
        "counted",
    ]


def test_the_checks_fail_on_two_counted_filings_of_a_chain_or_of_a_coverage_end_or_a_repeated_key(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 900)
    filed(con, 901, form="F3XA", amends=900)
    build(con)
    assert failing(con, "silver_raw_filing_one_counted.sql") == []

    con.execute("UPDATE raw_filing SET counted = true")
    rules = {row[0] for row in failing(con, "silver_raw_filing_one_counted.sql")}
    assert rules == {"chain", "coverage end"}

    con.execute("UPDATE raw_filing SET source_record_id = 900")
    assert failing(con, "silver_raw_filing_key.sql") == [(2024, "fec", 900, 2)]
