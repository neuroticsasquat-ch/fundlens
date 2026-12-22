"""The raw-filing reader (`fec.raw_filings`, every-FEC-dollar spec §9, NEU-3153) on hand-made day
zips: a filing's cover, header and records read by FEC's vendored lists, format 8.5 read with 8.4's,
a line that is not UTF-8 kept, and a format no list reads refused."""

import csv
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from importlib.resources import files as package_files
from pathlib import Path

import duckdb
import pytest

from fundlens.fec import raw_filings
from fundlens.fec.raw_filings import (
    AMOUNTS,
    COVER_FIELDS,
    COVERS,
    FIELDS,
    SCHEDULE_A_FIELDS,
    UnsupportedFormat,
    list_version,
    parse_day,
    parse_directory,
    register_columns,
    version_key,
)
from tests import fec_filings as fec

COMMITTEE = "C00100001"


@pytest.fixture(scope="module")
def lists() -> Iterator[duckdb.DuckDBPyConnection]:
    """One connection with FEC's vendored column lists registered; the tests only read them."""
    with duckdb.connect() as connection:
        register_columns(connection)
        yield connection


@pytest.fixture(scope="module")
def vendored(lists: duckdb.DuckDBPyConnection) -> list[str]:
    return sorted(
        version
        for (version,) in lists.execute("SELECT DISTINCT version FROM efiling_column").fetchall()
    )


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as connection:
        connection.execute("SET preserve_insertion_order = false")
        yield connection


def read(
    con: duckdb.DuckDBPyConnection,
    tmp_path: Path,
    filings: dict[int, bytes],
    *,
    name: str = "20240715",
) -> tuple[raw_filings.DayParse, Path]:
    """Parse a day zip of `filings`; the day's stats and the directory its Parquet is in."""
    zip_path = tmp_path / f"{name}.zip"
    tmp_path.mkdir(parents=True, exist_ok=True)
    zip_path.write_bytes(fec.day_zip(filings))
    out = tmp_path / "out"
    result = parse_day(con, zip_path, name, out=out, work=tmp_path / "work")
    return result, out


def rows(con: duckdb.DuckDBPyConnection, path: Path, order: str) -> list[dict[str, object]]:
    cursor = con.execute(f"SELECT * FROM read_parquet('{path}') ORDER BY {order}")
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def read_paper(
    con: duckdb.DuckDBPyConnection, tmp_path: Path, filings: dict[int, bytes]
) -> tuple[raw_filings.DayParse, Path]:
    """Parse paper filings as the paper "day" of bronze is: the stats, the Parquet directory."""
    files = tmp_path / "paper-files"
    files.mkdir(parents=True, exist_ok=True)
    for number, body in filings.items():
        (files / f"{number}.fec").write_bytes(body)
    out = tmp_path / "out"
    return parse_directory(con, files, len(filings), "paper", out=out, paper=True), out


def test_the_vendored_lists_are_electronic_formats_5_0_to_8_4_and_paper_formats_p1_0_to_p3_4(
    vendored: list[str],
) -> None:
    assert vendored == [
        "5.0",
        "5.1",
        "5.2",
        "5.3",
        "6.1",
        "6.2",
        "6.3",
        "6.4",
        "7.0",
        "8.0",
        "8.1",
        "8.2",
        "8.3",
        "8.4",
        "P1.0",
        "P2.2",
        "P2.3",
        "P2.4",
        "P2.6",
        "P3.0",
        "P3.1",
        "P3.2",
        "P3.3",
        "P3.4",
    ]


def test_format_8_5_is_read_with_8_4s_lists_and_an_unlisted_one_with_the_nearest_below(
    vendored: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    assert list_version("8.4", vendored) == ("8.4", False)
    # FEC published none for 8.5 (`eFilingFormats.zip` stops at 8.4).
    assert list_version("8.5", vendored) == ("8.4", True)
    assert not caplog.records
    # A format FEC has not named here yet is read with the nearest below, and says so.
    assert list_version("8.9", vendored) == ("8.4", True)
    assert "format 8.9 has no vendored column list" in caplog.text
    # 2006's filings say `5.30` for 5.3 (and 2007's `5.3`): the nearest below, which is 5.3's.
    assert list_version("5.3", vendored) == ("5.3", False)
    assert list_version("5.30", vendored) == ("5.3", True)
    assert "format 5.30 has no vendored column list: read with 5.3's" in caplog.text


@pytest.mark.parametrize("version", ["4.0", "3.00", "9.0", "", "eight"])
def test_a_format_no_list_reads_is_refused(vendored: list[str], version: str) -> None:
    with pytest.raises(UnsupportedFormat):
        list_version(version, vendored)


def test_every_vendored_list_gives_each_dollar_cover_and_schedule_a_field_a_position_it_reads(
    lists: duckdb.DuckDBPyConnection, vendored: list[str]
) -> None:
    con = lists
    # Format 6 on: the lists the reader reads Schedule A and the schedules of loans and debts by.
    # A format before 6 is read for its cover and census only (`FIRST_READ_FORMAT`).
    for version in (v for v in vendored if not v.startswith("P") and int(v[0]) >= 6):
        for sheet, pattern in AMOUNTS.items():
            position = raw_filings.field_position(con, version, sheet, pattern)
            assert position is not None and position <= FIELDS, (version, sheet)
        for field, pattern in SCHEDULE_A_FIELDS.items():
            position = raw_filings.field_position(con, version, "SA", pattern)
            assert position is not None and position <= FIELDS, (version, field)
        covers = con.execute(
            "SELECT DISTINCT record_type FROM efiling_column WHERE version = ?"
            " AND record_type IN (" + ", ".join(f"'{c}'" for c in COVERS) + ")",
            [version],
        ).fetchall()
        # Form 3L came with 6.4.
        assert len(covers) == len(COVERS) - (1 if version_key(version) < (6, 4) else 0), version
        # The cover's fields a form has sit in the first 50 fields, but one: Form 1M's date
        # signed (71st) is read as no date, and its cycle is its archive day's.
        beyond = con.execute(
            "SELECT record_type, position FROM efiling_column"
            " WHERE version = ? AND position > ?"
            " AND record_type IN (" + ", ".join(f"'{c}'" for c in COVERS) + ")"
            " AND (upper(name) LIKE '%REPORT CODE%' OR upper(name) LIKE '%COVERAGE%'"
            " OR upper(name) LIKE '%DATE SIGNED%')",
            [version, FIELDS],
        ).fetchall()
        assert beyond == [("F1M", 71)], version
    assert set(COVER_FIELDS) == {
        "report_code",
        "report_type",
        "coverage_from",
        "coverage_through",
        "date_signed",
    }


def test_every_list_before_format_6_gives_a_form_3_series_cover_its_report_code_and_coverage(
    lists: duckdb.DuckDBPyConnection,
) -> None:
    # A format before 6 names them `RPTCODE` and `DATE (COVERAGE FROM)`; its date signed is past
    # the 50th field of Forms 3, 3X and 3P, so a filing of it has none: its cycle is its
    # coverage's.
    raw_filings._cover_positions(lists)  # pyright: ignore[reportPrivateUsage]
    found = lists.execute(
        "SELECT wb, sheet, p_report_code, p_coverage_from, p_coverage_through, p_date_signed"
        " FROM covpos WHERE wb LIKE '5.%' AND sheet IN ('F3', 'F3X', 'F3P')"
    ).fetchall()
    assert len(found) == 4 * 3
    for wb, sheet, report_code, coverage_from, coverage_through, date_signed in found:
        for position in (report_code, coverage_from, coverage_through):
            assert position is not None and position <= FIELDS, (wb, sheet)
        assert date_signed is not None and date_signed > FIELDS, (wb, sheet)


def test_every_paper_list_gives_each_dollar_field_and_the_cover_a_position_it_reads(
    lists: duckdb.DuckDBPyConnection, vendored: list[str]
) -> None:
    # A paper format names a field for its page (`13 - 5 COVERAGE FROM DATE`): the dollar fields
    # are found by name in each of its ten versions, as an electronic list's are (NEU-3157).
    # What a paper filing lacks is a transaction id, so its Schedule A is not read.
    papers = [v for v in vendored if v.startswith("P")]
    assert len(papers) == 10
    for version in papers:
        for sheet, pattern in AMOUNTS.items():
            position = raw_filings.field_position(lists, version, sheet, pattern)
            assert position is not None and position <= FIELDS, (version, sheet)
        for sheet in ("F3", "F3X"):
            for like in raw_filings.PAPER_COVER_FIELDS.values():
                found = lists.execute(
                    "SELECT count(*) FROM efiling_column WHERE version = ? AND record_type = ?"
                    " AND upper(regexp_replace(regexp_replace(name, '^[0-9]+ *- *', ''), '\\s+',"
                    " ' ', 'g')) LIKE ?",
                    [version, sheet, like],
                ).fetchone()
                assert found is not None and found[0] >= 1, (version, sheet, like)


def test_the_vendored_lists_match_fecs_workbooks_in_shape() -> None:
    text = package_files("fundlens.fec").joinpath("efiling_columns.csv").read_text()
    rows_ = list(csv.DictReader(text.splitlines()))
    assert rows_[0].keys() == {"version", "record_type", "position", "name"}
    # A record type's positions run 1..n with none missing, in every version.
    by_record: dict[tuple[str, str], list[int]] = {}
    for row in rows_:
        by_record.setdefault((row["version"], row["record_type"]), []).append(int(row["position"]))
    for key, positions in by_record.items():
        assert sorted(positions) == list(range(1, len(positions) + 1)), key


def test_a_filings_header_cover_and_receipts_are_read_by_name(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    original = fec.filing_file(
        "8.4",
        [
            fec.cover_f3x(COMMITTEE),
            fec.schedule_a(COMMITTEE, "A1", "1000.25"),
            fec.schedule_a(COMMITTEE, "A2", "-50.10", line="SA17", last="", first="", memo="X"),
        ],
    )
    amendment = fec.filing_file(
        "8.4", [fec.cover_f3x(COMMITTEE, form="F3XA", end="20240630")], amends=1001
    )

    result, out = read(con, tmp_path, {1001: original, 1002: amendment})

    assert (result.filings, result.records, result.bad_amounts, result.latin1_lines) == (2, 6, 0, 0)
    assert rows(con, out / "filing.parquet", "filing") == [
        {
            "day": "20240715",
            "archive_day": date(2024, 7, 15),
            "filing": 1001,
            "version": "8.4",
            "report_id": None,
            "amends": None,
            "form": "F3XN",
            "committee_id": COMMITTEE,
            "report_code": "Q2",
            "coverage_from": date(2024, 4, 1),
            "coverage_through": date(2024, 6, 30),
            "date_signed": date(2024, 7, 15),
        },
        {
            "day": "20240715",
            "archive_day": date(2024, 7, 15),
            "filing": 1002,
            "version": "8.4",
            "report_id": "FEC-1001",
            "amends": 1001,
            "form": "F3XA",
            "committee_id": COMMITTEE,
            "report_code": "Q2",
            "coverage_from": date(2024, 4, 1),
            "coverage_through": date(2024, 6, 30),
            "date_signed": date(2024, 7, 15),
        },
    ]
    receipts = rows(con, out / "schedule_a.parquet", "tran_id")
    assert [
        (r["filing"], r["line"], r["tran_id"], r["name"], r["amount"], r["memo_code"])
        for r in receipts
    ] == [
        (1001, "SA11AI", "A1", "DONOR, PAT", Decimal("1000.25"), None),
        (1001, "SA17", "A2", None, Decimal("-50.10"), "X"),
    ]
    assert receipts[0]["amount_raw"] == "1000.25"
    assert (receipts[0]["employer"], receipts[0]["state"], receipts[0]["date"]) == (
        "ACME",
        "MD",
        "20240512",
    )


def test_the_census_holds_each_record_types_rows_and_dollars_per_filing(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    body = fec.filing_file(
        "8.4",
        [
            fec.cover_f3x(COMMITTEE),
            fec.schedule_a(COMMITTEE, "A1", "100.10"),
            fec.schedule_a(COMMITTEE, "A2", "200.20"),
            fec.loan(COMMITTEE, "L1", "5000.00", "4000.00"),
            fec.debt(COMMITTEE, "D1", "75.50"),
        ],
    )

    _, out = read(con, tmp_path, {7: body})

    census = {
        (r["form_type"], r["sheet"]): (r["rows"], r["amount"], r["bad_amounts"])
        for r in rows(con, out / "census.parquet", "form_type")
    }
    assert census[("SA11AI", "SA")] == (2, Decimal("300.30"), 0)
    # The loan's dollars are its original amount, the debt's its balance at close.
    assert census[("SC/10", "SC")] == (1, Decimal("5000.00"), 0)
    assert census[("SD10", "SD")] == (1, Decimal("75.50"), 0)
    assert census[("HDR", "HDR")][0] == 1
    assert census[("F3XN", "F3X")][0] == 1


def test_schedules_c_and_d_and_form_3ls_bundled_receipts_are_kept_whole_in_the_target_file(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    body = fec.filing_file(
        "8.4",
        [
            fec.cover_f3x(COMMITTEE),
            fec.schedule_a(COMMITTEE, "A1", "100.00"),
            fec.loan(COMMITTEE, "L1", "5000.00", "4000.00"),
            fec.debt(COMMITTEE, "D1", "75.50"),
            fec.bundled(COMMITTEE, "B1", "900.00"),
        ],
    )

    _, out = read(con, tmp_path, {7: body})

    target = rows(con, out / "target.parquet", "form_type")
    assert [(r["record_type"], r["form_type"], r["c3"]) for r in target] == [
        ("SA", "SA3L", "B1"),
        ("SC", "SC/10", "L1"),
        ("SD", "SD10", "D1"),
    ]
    loan = next(r for r in target if r["record_type"] == "SC")
    # Fields by position, FEC's list naming them: 19 is the loan amount, 21 its balance.
    assert (loan["c19"], loan["c21"]) == ("5000.00", "4000.00")
    # The bundled receipt is a Schedule A line, too.
    assert {r["tran_id"] for r in rows(con, out / "schedule_a.parquet", "tran_id")} == {"A1", "B1"}


def test_a_format_8_5_filing_is_read_with_no_failed_dollar_cast_and_8_4s_field_counts(
    con: duckdb.DuckDBPyConnection, lists: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    # Money records as 8.5 writes them keep 8.4's widths (NEU-2181, Q3), which is why 8.4's lists
    # read them: a width wider than 8.4's would be fields no list names.
    lines = [
        fec.cover_f3x(COMMITTEE, signed="20251020"),
        fec.schedule_a(COMMITTEE, "A1", "1234.56"),
        fec.loan(COMMITTEE, "L1", "5000.00", "4000.00"),
        fec.debt(COMMITTEE, "D1", "75.50"),
    ]
    body = fec.filing_file("8.5", lines)
    widths = dict(
        lists.execute(
            "SELECT record_type, max(position) FROM efiling_column WHERE version = '8.4'"
            " GROUP BY record_type"
        ).fetchall()
    )
    for kind, line in zip(("F3X", "SA", "SC", "SD"), lines, strict=True):
        assert len(line.split(fec.FS)) <= widths[kind]

    result, out = read(con, tmp_path, {2000: body}, name="20251020")

    assert result.bad_amounts == 0
    assert rows(con, out / "filing.parquet", "filing")[0]["version"] == "8.5"
    assert [r["amount"] for r in rows(con, out / "schedule_a.parquet", "tran_id")] == [
        Decimal("1234.56")
    ]
    assert {
        r["form_type"]: (r["amount"], r["bad_amounts"])
        for r in rows(con, out / "census.parquet", "form_type")
    }["SD10"] == (Decimal("75.50"), 0)


def test_a_dollar_field_that_does_not_cast_is_counted(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    body = fec.filing_file(
        "8.4", [fec.cover_f3x(COMMITTEE), fec.schedule_a(COMMITTEE, "A1", "$12,00")]
    )

    result, out = read(con, tmp_path, {3: body})

    assert result.bad_amounts == 1
    [receipt] = rows(con, out / "schedule_a.parquet", "tran_id")
    assert (receipt["amount"], receipt["amount_raw"]) == (None, "$12,00")


def test_a_line_that_is_not_utf8_is_read_not_dropped_and_its_neighbours_keep_their_text(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    # One line from Windows software: Latin-1 e-acute and a Windows-1252 apostrophe. The
    # neighbouring line is UTF-8 and must stay as it is.
    latin1 = fec.schedule_a(COMMITTEE, "A1", "10.00", last="SOLAGES", first="CARRI@").encode()
    latin1 = latin1.replace(b"CARRI@", b"CARRI\xc9")
    quoted = fec.schedule_a(COMMITTEE, "A2", "20.00", last="O@BRIEN").encode()
    quoted = quoted.replace(b"O@BRIEN", b"O\x92BRIEN")
    utf8 = fec.schedule_a(COMMITTEE, "A3", "30.00", last="ZÜRICH")
    body = fec.filing_file("8.4", [fec.cover_f3x(COMMITTEE), latin1, quoted, utf8])

    result, out = read(con, tmp_path, {5: body})

    assert result.latin1_lines == 2
    names = {r["tran_id"]: r["name"] for r in rows(con, out / "schedule_a.parquet", "tran_id")}
    assert names == {"A1": "SOLAGES, CARRIÉ", "A2": "O’BRIEN, PAT", "A3": "ZÜRICH, PAT"}
    assert result.records == 5


def test_a_paper_filings_header_cover_and_dollars_are_read_by_the_paper_lists(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    # Filing 1769604's shape (NEU-2181, Q1): `HDR`, the format in the second field, an F3XN cover
    # with its coverage in fields 13 and 14, itemized receipts and disbursements. Paper has no
    # header field naming a filing it amends, and the days of the archive are not its days.
    body = fec.paper_filing_file(
        [
            fec.paper_cover_f3x(COMMITTEE, report="Q1", start="20240101", end="20240331"),
            fec.paper_schedule_a(COMMITTEE, "5000.00"),
            fec.paper_schedule_a(COMMITTEE, "250.50"),
            fec.paper_schedule_b(COMMITTEE, "12.00"),
        ]
    )

    result, out = read_paper(con, tmp_path, {1769604: body})

    assert (result.name, result.files, result.filings, result.records) == ("paper", 1, 1, 5)
    # No dollar field failed to cast: each is found by name in the paper list.
    assert result.bad_amounts == 0
    assert rows(con, out / "filing.parquet", "filing") == [
        {
            "day": "paper",
            "archive_day": None,
            "filing": 1769604,
            "version": "P3.4",
            "report_id": None,
            "amends": None,
            "form": "F3XN",
            "committee_id": COMMITTEE,
            "report_code": "Q1",
            "coverage_from": date(2024, 1, 1),
            "coverage_through": date(2024, 3, 31),
            "date_signed": date(2024, 7, 15),
        }
    ]
    census = {
        r["form_type"]: (r["sheet"], r["rows"], r["amount"], r["bad_amounts"])
        for r in rows(con, out / "census.parquet", "form_type")
    }
    assert census["SA11AI"] == ("SA", 2, Decimal("5250.50"), 0)
    assert census["SB29"] == ("SB", 1, Decimal("12.00"), 0)
    # A paper filing's lines carry no transaction id of the bulk files', so none is kept.
    assert rows(con, out / "schedule_a.parquet", "filing") == []
    assert rows(con, out / "target.parquet", "filing") == []


def test_paper_filings_of_other_formats_and_one_with_no_format_are_read_not_refused(
    con: duckdb.DuckDBPyConnection, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    older = fec.paper_filing_file(
        [fec.paper_cover_f3x(COMMITTEE, end="20240630"), fec.paper_schedule_a(COMMITTEE, "1.00")],
        version="P3.2",
    )
    # A blank format, as FEC's keying leaves a few: read with the last published list.
    blank = fec.paper_filing_file([fec.paper_cover_f3x(COMMITTEE, end="20240930")], version="")
    # A format FEC has not named (P3.5): the nearest paper list below it, and never an electronic.
    newer = fec.paper_filing_file([fec.paper_cover_f3x(COMMITTEE, end="20241231")], version="P3.5")

    result, out = read_paper(con, tmp_path, {1: older, 2: blank, 3: newer})

    assert (result.filings, result.bad_amounts) == (3, 0)
    assert [
        (r["filing"], r["version"], r["coverage_through"])
        for r in rows(con, out / "filing.parquet", "filing")
    ] == [
        (1, "P3.2", date(2024, 6, 30)),
        (2, "P0.0", date(2024, 9, 30)),
        (3, "P3.5", date(2024, 12, 31)),
    ]
    assert "paper format 'P0.0' has no vendored list" in caplog.text
    assert "format P3.5 has no vendored column list" in caplog.text


def test_a_paper_format_is_read_with_a_paper_list_and_an_electronic_one_with_an_electronic_list(
    vendored: list[str],
) -> None:
    assert list_version("P3.4", vendored) == ("P3.4", False)
    assert list_version("P3.5", vendored) == ("P3.4", True)
    assert list_version("8.5", vendored) == ("8.4", True)
    with pytest.raises(UnsupportedFormat):
        list_version("P4.0", vendored)


def test_a_comma_separated_format_5_filing_is_read_with_its_report_id_after_the_name_delimiter(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    original = fec.comma_filing_file([fec.comma_cover_f3x(COMMITTEE)])
    amendment = fec.comma_filing_file(
        [fec.comma_cover_f3x(COMMITTEE, form="F3XA")], amends=2001, version="5.30"
    )

    result, out = read(con, tmp_path, {2001: original, 2002: amendment}, name="20070103")

    assert (result.filings, result.records, result.bad_amounts) == (2, 4, 0)
    assert [
        (r["filing"], r["version"], r["report_id"], r["amends"], r["form"], r["committee_id"])
        for r in rows(con, out / "filing.parquet", "filing")
    ] == [
        (2001, "5.3", None, None, "F3XN", COMMITTEE),
        (2002, "5.30", "FEC-2001", 2001, "F3XA", COMMITTEE),
    ]
    # `RPTCODE` and `DATE (COVERAGE FROM)` are the 5.3 names of the report code and coverage; the
    # date signed is the 107th field, which is not read.
    assert {
        (r["report_code"], r["coverage_from"], r["coverage_through"], r["date_signed"])
        for r in rows(con, out / "filing.parquet", "filing")
    } == {("YE", date(2007, 7, 1), date(2007, 12, 31), None)}


def test_a_comma_in_a_quoted_field_of_a_format_5_filing_is_not_a_separator(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    body = fec.comma_filing_file(
        [fec.comma_cover_f3x(COMMITTEE), fec.comma_schedule_a(COMMITTEE, "T1", "250.00")]
    )
    assert b'"DONOR, PAT"' in body

    result, out = read(con, tmp_path, {7: body}, name="20070103")

    # The Schedule A line is one record, its amount the 16th field: not split at the quoted comma.
    assert result.bad_amounts == 0
    census = {
        r["form_type"]: (r["rows"], r["amount"])
        for r in rows(con, out / "census.parquet", "form_type")
    }
    assert census["SA11AI"] == (1, Decimal("250.00"))


def test_a_format_5_filing_keeps_no_schedule_a_or_target_record(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    body = fec.comma_filing_file(
        [fec.comma_cover_f3x(COMMITTEE), fec.comma_schedule_a(COMMITTEE, "T1", "250.00")]
    )

    _, out = read(con, tmp_path, {7: body}, name="20070103")

    # Before format 6 a list names Schedule A's fields as its own; the bulk files hold the rows.
    # The census still counts the line (the comma-quote test above holds its amount).
    assert rows(con, out / "schedule_a.parquet", "1") == []
    assert rows(con, out / "target.parquet", "1") == []


def test_a_day_of_comma_separated_and_fs_separated_filings_reads_both(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    older = fec.comma_filing_file([fec.comma_cover_f3x(COMMITTEE)])
    newer = fec.filing_file(
        "8.4",
        [fec.cover_f3x(COMMITTEE), fec.schedule_a(COMMITTEE, "A1", "1000.25")],
    )

    result, out = read(con, tmp_path, {1: older, 2: newer})

    assert (result.files, result.filings, result.bad_amounts) == (2, 2, 0)
    assert [
        (r["filing"], r["version"], r["report_code"], r["coverage_through"])
        for r in rows(con, out / "filing.parquet", "filing")
    ] == [(1, "5.3", "YE", date(2007, 12, 31)), (2, "8.4", "Q2", date(2024, 6, 30))]
    # Only the newer format's Schedule A is kept.
    assert [r["tran_id"] for r in rows(con, out / "schedule_a.parquet", "tran_id")] == ["A1"]


def test_a_format_6_or_7_filing_keeps_schedule_a_but_not_the_schedules_silver_reads_by_position(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    body = fec.filing_file(
        "6.2",
        [
            fec.cover_f3x(COMMITTEE),
            fec.schedule_a(COMMITTEE, "A1", "1000.25"),
            fec.loan(COMMITTEE, "L1", "5000", "4000"),
        ],
    )

    result, out = read(con, tmp_path, {5: body}, name="20090116")

    assert (result.records, result.bad_amounts) == (4, 0)
    assert [r["tran_id"] for r in rows(con, out / "schedule_a.parquet", "tran_id")] == ["A1"]
    # 6.x and 7.0 keep only some of the positions silver `loan` reads: no target record.
    assert rows(con, out / "target.parquet", "1") == []
    assert {r["form_type"] for r in rows(con, out / "census.parquet", "form_type")} >= {"SC/10"}


def test_a_field_wrapped_in_quotes_is_read_without_them_and_an_empty_one_as_empty(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    body = fec.filing_file(
        "8.4",
        [
            fec.quoted(line)
            for line in (
                fec.cover_f3x(COMMITTEE),
                fec.schedule_a(COMMITTEE, "A1", "1000.25", memo="X"),
                fec.debt(COMMITTEE, "D1", "0"),
            )
        ],
    )

    result, out = read(con, tmp_path, {1: body})

    assert result.bad_amounts == 0
    [cover] = rows(con, out / "filing.parquet", "filing")
    assert (cover["committee_id"], cover["report_code"]) == (COMMITTEE, "Q2")
    [receipt] = rows(con, out / "schedule_a.parquet", "tran_id")
    # The organization name is `""`, which is no name: the person's is read.
    assert (receipt["name"], receipt["tran_id"], receipt["entity"]) == ("DONOR, PAT", "A1", "IND")
    assert (receipt["date"], receipt["amount"], receipt["amount_raw"], receipt["memo_code"]) == (
        "20240512",
        Decimal("1000.25"),
        "1000.25",
        "X",
    )
    assert (receipt["back_ref"], receipt["donor_committee_id"]) == (None, None)
    [debt] = rows(con, out / "target.parquet", "1")
    assert (debt["c3"], debt["c5"], debt["c20"]) == ("D1", "A VENDOR", "0")


@pytest.mark.parametrize("wrap", [False, True])
def test_a_quote_inside_a_value_is_kept(
    con: duckdb.DuckDBPyConnection, tmp_path: Path, wrap: bool
) -> None:
    lines = [
        fec.schedule_a(COMMITTEE, "A1", "10.00", first='JOHN "JACK"', employer='THE "BEST" CO'),
        fec.schedule_a(COMMITTEE, "A2", "10.00", employer='"BIG" AND "TALL"'),
    ]
    body = fec.filing_file(
        "8.4",
        [fec.cover_f3x(COMMITTEE), *(fec.quoted(line) if wrap else line for line in lines)],
    )

    _, out = read(con, tmp_path, {1: body})

    nickname, two = rows(con, out / "schedule_a.parquet", "tran_id")
    assert (nickname["name"], nickname["employer"]) == ('DONOR, JOHN "JACK"', 'THE "BEST" CO')
    assert two["employer"] == '"BIG" AND "TALL"'


def test_a_file_with_no_header_or_in_a_format_no_list_reads_is_refused(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    old = fec.filing_file("4.0", [fec.cover_f3x(COMMITTEE)])
    with pytest.raises(UnsupportedFormat, match="no vendored column list reads format 4.0"):
        read(con, tmp_path, {1: old})

    headless = (fec.cover_f3x(COMMITTEE) + "\r\n").encode()
    with pytest.raises(UnsupportedFormat, match="no HDR record"):
        read(con, tmp_path / "again", {2: headless})


def test_a_day_with_no_filing_in_it_writes_empty_files_and_the_zip_beside_them_is_ignored(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    zip_path = tmp_path / "20240101.zip"
    zip_path.write_bytes(fec.day_zip({}, extra={"readme.txt": b"nothing filed"}))

    result = parse_day(con, zip_path, "20240101", out=tmp_path / "out", work=tmp_path / "work")

    assert (result.files, result.records, result.filings) == (0, 0, 0)
    for kind in raw_filings.PARSED_FILES:
        assert rows(con, tmp_path / "out" / f"{kind}.parquet", "1") == []
    # The unzipped files are gone.
    assert not (tmp_path / "work" / "fec").exists()


def test_the_unzipped_files_are_gone_after_a_day_is_read(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    body = fec.filing_file("8.4", [fec.cover_f3x(COMMITTEE)])

    read(con, tmp_path, {9: body})

    assert not list((tmp_path / "work").rglob("*.fec"))
