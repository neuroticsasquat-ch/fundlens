"""Which paper filings a cycle's bulk files name that nothing holds (`transform.paper`, spec §9,
NEU-3157): a filing number after the electronic archive's first that is in neither the archive nor
bronze."""

from collections.abc import Iterator

import duckdb
import pytest

from fundlens.fec.raw_filings import FILING_COLUMNS
from fundlens.transform.paper import missing_file_nums


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as connection:
        columns = ", ".join(f"{name} {kind}" for name, kind in FILING_COLUMNS.items())
        connection.execute(f"CREATE TABLE electronic_filing ({columns})")
        for name in ("indiv", "oth"):
            connection.execute(f"CREATE TABLE {name} (FILE_NUM BIGINT)")
        yield connection


def electronic(con: duckdb.DuckDBPyConnection, *numbers: int) -> None:
    for number in numbers:
        con.execute(
            "INSERT INTO electronic_filing (day, filing, version) VALUES ('20240715', ?, '8.4')",
            [number],
        )


def named(con: duckdb.DuckDBPyConnection, name: str, *numbers: int | None) -> None:
    for number in numbers:
        con.execute(f"INSERT INTO {name} VALUES (?)", [number])


def test_a_filing_the_bulk_files_name_that_the_archive_does_not_hold_is_wanted(
    con: duckdb.DuckDBPyConnection,
) -> None:
    electronic(con, 1000, 1001, 1003)
    # 1002 is numbered among the archive's and is in none of its days: a paper filing. Named by
    # many rows, or by two files, it is one number.
    named(con, "indiv", 1000, 1002, 1002, 1003)
    named(con, "oth", 1002, 1004, 1003)

    assert missing_file_nums(con, ["indiv", "oth"], set()) == [1002, 1004]


def test_a_filing_before_the_archives_first_is_not_looked_for(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Filed before the window the archive was read from (2022's in a 2024 build): paper filings
    # before 2019 are not read, and an electronic one of 2022 is no paper filing.
    electronic(con, 5000, 5005)
    named(con, "indiv", 4990, 5000, 5002)

    assert missing_file_nums(con, ["indiv"], set()) == [5002]


def test_a_filing_bronze_holds_and_a_row_with_no_filing_number_are_not_wanted(
    con: duckdb.DuckDBPyConnection,
) -> None:
    electronic(con, 100, 200)
    # FEC's older rows carry no filing (0, or none): neither names a filing.
    named(con, "indiv", 150, 160, 0, None)

    assert missing_file_nums(con, ["indiv"], {150}) == [160]


def test_with_no_electronic_filing_nothing_says_what_is_paper_and_nothing_is_wanted(
    con: duckdb.DuckDBPyConnection,
) -> None:
    named(con, "indiv", 150, 160)

    assert missing_file_nums(con, ["indiv"], set()) == []
    assert missing_file_nums(con, [], set()) == []
