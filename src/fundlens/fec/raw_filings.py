"""fundlens's own reader of FEC's raw electronic filings (every-FEC-dollar spec §9, ADR-0018).

A raw filing is one text file of FEC's electronic-filing archive: one record per line, fields
separated by the FS byte (`\\x1c`) from format 6 on; its first field names the record (`HDR`,
`F3XN`, `SA11AI`, `SC/10`).
FEC's day zips (`fec.archive`) hold one file per filing, and bronze keeps each zip as downloaded.
This module turns a day's zip into four Parquet files and keeps them in R2 beside silver
(`paths.parsed_day`, ADR-0002), parsing a day again only when its bronze zip or this reader has
changed (`READER_VERSION`):

- `filing.parquet`, one row per filing: the header (format version, the filing it amends), the
  cover (form, committee, report code, coverage, date signed);
- `census.parquet`, rows, dollars and failed dollar casts per filing and record type, the figures
  a reader is checked against another's by (NEU-2181, Q2c);
- `schedule_a.parquet`, every Schedule A record (`SA11AI`, `SA17`, Form 3L's `SA3L`) with the
  fields a join needs;
- `target.parquet`, the records of Schedules C and D (`SC`, `SC1`, `SC2`, `SD`) and Form 3L's
  `SA3L`, every field, by position (the vendored lists name them). Silver `loan` reads `SC`,
  `SC1` and `SC2`, silver `debt` `SD` and silver `bundler` `SA3L`, through the view
  `electronic_target` (`register_target`, NEU-3154, NEU-3155, NEU-3156).

DuckDB reads each file as 50 text columns split on FS, and a record's type picks its column list:
FEC's own, for the file's format version (`efiling_columns.csv`, vendored by
`fec.refresh_formats`), by the longest record type that the line's first field starts with.
Dollar fields and the cover's fields are found by their name in that list, so a version that
moves one still casts. Format 8.5, filed in since 2025-09-02, has no list of FEC's: it is read with
8.4's (`UNPUBLISHED_FORMATS`), since its money records keep 8.4's field counts (NEU-2181, Q3), and
a dollar that fails to cast is counted, per record type, in the census.

Filings from 2007 on are read, which is formats 5.3 to 8.5. A format before 6 (2007's, `5.3`) is a
comma-separated file with double-quoted text, and its header holds a name delimiter before the
report id; it gives its cover and census, not Schedule A (its lists name Schedule A's fields in
words that format 6 on does not use; `FIRST_READ_FORMAT`). Formats 6 and 7 give Schedule A too, and
no target record: silver `loan`, `debt` and `bundler` read those by position, which 8.0 to 8.4 keep
and 6.x and 7.0 only in part (`FIRST_TARGET_FORMAT`). NEU-3158 found that the 2008 cycle's raw
filings begin in 2007, in 5.3.

A paper filing (`fec.paper`, NEU-3157) is read the same way, from a file FEC keyed in a paper format
(`P1.0` to `P3.4`, vendored beside the electronic ones): its header names the format in its second
field, not its third, and its cover's fields are named for the page (`5 COVERAGE FROM DATE`).
Bronze holds each as downloaded, and `ensure_paper_parsed` reads them together into the same four
files, a "day" of its own named `paper`. Its Schedule A and target files are empty: a paper
filing's lines carry no transaction id to join the bulk files' rows by, and the bulk files hold
FEC's keying of them already (ADR-0018). Only its cover and census are read.

A file with bytes that are not UTF-8 is rewritten, each such line decoded as UTF-8, else
Windows-1252, else Latin-1 (as `transform.runner.copy_as_utf8` does for the bulk files), and read
again, so no line is lost. Which filing of an amendment chain counts is silver `raw_filing`'s
(`sql/silver/00_raw_filing.sql`).
"""

import hashlib
import json
import logging
import shutil
import zipfile
from collections.abc import Callable, Collection, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from importlib.resources import as_file
from importlib.resources import files as package_files
from pathlib import Path
from typing import cast

import duckdb

from fundlens import paths
from fundlens.r2 import R2, Listed

log = logging.getLogger(__name__)

# The archive these days are of (`fec.files.ARCHIVES`).
ARCHIVE = "electronic"
# Formats whose column lists FEC has not published, each read with the list of the format named.
# 8.5 came into use on 2025-09-02; `eFilingFormats.zip` stops at 8.4 (NEU-2181, Q3). A test holds
# a fixture 8.5 filing to 8.4's field counts and to no failed dollar cast.
UNPUBLISHED_FORMATS = {"8.5": "8.4"}
# A record's fields are read as this many text columns. Every list this project vendors puts the
# fields it reads in the first 50 (a test holds them to it).
FIELDS = 50
# The records that open a filing: its cover. A filing holds one.
COVERS = (
    "F1",
    "F1M",
    "F2",
    "F3",
    "F3X",
    "F3P",
    "F3L",
    "F4",
    "F5",
    "F6",
    "F7",
    "F9",
    "F13",
    "F24",
    "F99",
)
# The records of Schedules C and D, which `target.parquet` holds whole; Form 3L's `SA3L` joins
# them by its record name.
TARGETS = ("SC", "SC1", "SC2", "SD")
# Where each record type holds its dollars: a regular expression on the field's name in FEC's list
# (its "21-" prefix removed). Every type with a dollar field is here, so the census holds each
# one's rows and dollars, not only the schedules this project reads.
AMOUNTS = {
    "SA": "^(CONTRIBUTION AMOUNT|AMOUNT RECEIVED)",
    "SB": "^(EXPENDITURE AMOUNT|AMOUNT OF DISBURSEMENT)",
    "SC": "^(LOAN AMOUNT|ORIG\\. AMT OF LOAN)",
    "SC1": "^(LOAN AMOUNT|AMT OF LOAN)",
    "SC2": "^(GUARANTEED AMOUNT|AMOUNT GUARANTEED)",
    "SD": "^BALANCE AT CLOSE",
    "SE": "^(EXPENDITURE AMOUNT|AMOUNT)$",
    "SF": "^(EXPENDITURE AMOUNT|AMOUNT)$",
    "SH3": "^TOTAL AMOUNT TRANSFERRED",
    "SH4": "^(TOTAL FED-NONFED AMOUNT|TOTAL AMOUNT)$",
    "SH5": "^TOTAL AMOUNT TRANSFERRED",
    "SH6": "^(TOTAL FED-LEVIN AMOUNT|TOTAL AMOUNT)$",
    "SL": "^3\\.? TOTAL RECEIPTS",
    "F56": "^(CONTRIBUTION AMOUNT|AMOUNT)$",
    "F57": "^(EXPENDITURE AMOUNT|AMOUNT)$",
    "F65": "^(CONTRIBUTION AMOUNT|AMOUNT)$",
    "F76": "^(COMMUNICATION COST|COST OF COMMUNICATION)",
    "F92": "^AMOUNT RECEIVED",
    "F93": "^(EXPENDITURE AMOUNT|AMOUNT OF DISBURSEMENT)",
    "F132": "^(DONATION AMOUNT|AMOUNT RECEIVED)",
    "F133": "^(REFUND AMOUNT|AMOUNT OF EXPENDITURE)",
}
# Schedule A's fields a join needs, by their name in FEC's list (its "21-" prefix removed).
SCHEDULE_A_FIELDS = {
    "tran_id": "^TRANSACTION ID",
    "back_ref": "^BACK REFERENCE TRAN ID",
    "back_ref_sched": "^BACK REFERENCE SCHED",
    "entity": "^ENTITY TYPE",
    "organization": "^CONTRIBUTOR ORGANIZATION NAME",
    "last_name": "^CONTRIBUTOR LAST NAME",
    "first_name": "^CONTRIBUTOR FIRST NAME",
    "city": "^CONTRIBUTOR CITY",
    "state": "^CONTRIBUTOR STATE",
    "zip": "^CONTRIBUTOR ZIP",
    "date": "^CONTRIBUTION DATE",
    "amount": AMOUNTS["SA"],
    "employer": "^CONTRIBUTOR EMPLOYER",
    "occupation": "^CONTRIBUTOR OCCUPATION",
    "donor_committee_id": "^DONOR COMMITTEE FEC ID",
    "conduit": "^CONDUIT NAME",
    "memo_code": "^MEMO CODE",
    "memo_text": "^MEMO TEXT",
}
# The cover's fields, by their name (`LIKE` patterns on the name with its prefix removed): a
# format before 6 names the report code `RPTCODE` and each date `DATE (COVERAGE FROM)`.
COVER_FIELDS = {
    "report_code": ("REPORT CODE%", "RPTCODE"),
    "report_type": ("REPORT TYPE%",),
    "coverage_from": ("COVERAGE FROM%", "DATE (COVERAGE FROM)"),
    "coverage_through": ("COVERAGE THROUGH%", "DATE (COVERAGE TO)"),
    "date_signed": ("DATE SIGNED", "DATE (SIGNED)"),
}
# The first format whose Schedule A is read. Before it, a list names a contributor in one field and
# Schedule A's other fields by names of their own (`INDEMP`, `CONTRIB ORGANIZATION NAME`), which
# `SCHEDULE_A_FIELDS` does not read: a filing of 5.x (2007's) gives its cover and census, as a paper
# filing does, and the bulk files hold its transactions. Its header also differs: a name delimiter
# before the report id.
FIRST_READ_FORMAT = 6
# The first format whose Schedules C and D and Form 3L's `SA3L` are read, whole, into
# `target.parquet`. Silver `loan`, `debt` and `bundler` read them by position, and a test holds
# those positions to every list this reads: 8.0 to 8.4 keep them. 6.x and 7.0 keep some (`SD`,
# `SC2`, and `SC` from 6.2) and not others (`SC1`'s collateral description is named differently;
# Form 3L's bundled lines are `SA` records of another layout, with no `SA3L`), so a format is read
# whole or not at all. A filing of an earlier format has no target record: no loan, debt or bundler
# is read from the raw filings that the 2008, 2010 and 2012 cycles hold of 5.x to 7.0 yet.
FIRST_TARGET_FORMAT = 8

# What `filing.parquet` holds, as DuckDB types: the table `electronic_filing` of an archive with
# no day in bronze has these columns, empty.
FILING_COLUMNS = {
    "day": "VARCHAR",
    "archive_day": "DATE",
    "filing": "BIGINT",
    "version": "VARCHAR",
    "report_id": "VARCHAR",
    "amends": "BIGINT",
    "form": "VARCHAR",
    "committee_id": "VARCHAR",
    "report_code": "VARCHAR",
    "coverage_from": "DATE",
    "coverage_through": "DATE",
    "date_signed": "DATE",
}
# What `schedule_a.parquet` holds, as DuckDB types, beside the `day` it was read from: the table
# `electronic_schedule_a` of an archive with no day to read has these columns, empty.
SCHEDULE_A_COLUMNS = {
    "day": "VARCHAR",
    "filing": "BIGINT",
    "line": "VARCHAR",
    "tran_id": "VARCHAR",
    "back_ref": "VARCHAR",
    "back_ref_sched": "VARCHAR",
    "entity": "VARCHAR",
    "name": "VARCHAR",
    "city": "VARCHAR",
    "state": "VARCHAR",
    "zip": "VARCHAR",
    "date": "VARCHAR",
    "amount": "DECIMAL(18, 2)",
    "amount_raw": "VARCHAR",
    "employer": "VARCHAR",
    "occupation": "VARCHAR",
    "donor_committee_id": "VARCHAR",
    "conduit": "VARCHAR",
    "memo_code": "VARCHAR",
    "memo_text": "VARCHAR",
}
# What `target.parquet` holds, as DuckDB types, beside the `day` it was read from: a record of
# Schedules C and D, or Form 3L's `SA3L`, by the record's name in FEC's list for the filing's
# version, and its fields `c2` to `c50` by their position in that list (the first is the name).
TARGET_COLUMNS = {
    "day": "VARCHAR",
    "filing": "BIGINT",
    "record_type": "VARCHAR",
    "form_type": "VARCHAR",
    "version": "VARCHAR",
    **{f"c{i}": "VARCHAR" for i in range(2, FIELDS + 1)},
}
# What a paper filing's cover names its fields: the name of the field on the page, after the field's
# number and the page's own prefix (`13 - 5 COVERAGE FROM DATE`, `22 - Botm pg 1 TREAS DATE`, a
# Form 3P's `22 - DATE SIGNED`). `LIKE` patterns on the name, the "21-" prefix removed.
PAPER_COVER_FIELDS = {
    "report_code": "%REPORT CODE",
    "coverage_from": "%COVERAGE FROM DATE",
    "coverage_through": "%COVERAGE THROUGH DATE",
    "date_signed": "%TREAS DATE",
}
# The format a paper filing is read with when its header names none that any list reads (FEC's
# keying leaves a few blank): the last FEC published.
PAPER_FALLBACK_FORMAT = "P3.4"
# The "day" the paper filings of bronze are parsed as, and the `day` column of their rows.
PAPER_DAY = "paper"
# The files a parsed day holds, then `done.json`, which is written last.
PARSED_FILES = ("filing", "census", "schedule_a", "target")
DONE = "done.json"
# Which reader made a parse, in its marker: raised when what is read of a day changes, so that
# every day parsed by an older one is parsed again. 2: fields wrapped in quotes (NEU-3311).
READER_VERSION = "2"
# Parsed days' markers are read this many at a time.
_CHECKERS = 8
_FETCHERS = 8
# A record type's first field is 1-based and is the record's own name: `cN` is field N. Some
# filers' software wraps fields in double quotes, an empty one too (`""`), and an FS file is read
# with no quoting, so one wrapping pair is taken off as a field is read; a quote inside a value
# stays (NEU-3311). `_TWO_QUOTED` is a value that starts and ends with quotes of two different
# quoted words (`"A" via "B"`): its first inner quote follows a letter and more follows, so the
# ends are no pair.
_TWO_QUOTED = '^"[^"]*[^" (]".'
_CELLS = ", ".join(
    f"CASE WHEN length(c{i}) > 1 AND starts_with(c{i}, '\"') AND ends_with(c{i}, '\"')"
    f" AND NOT regexp_matches(c{i}, '{_TWO_QUOTED}')"
    f" THEN nullif(substring(c{i}, 2, length(c{i}) - 2), '') ELSE c{i} END AS c{i}"
    for i in range(1, FIELDS + 1)
)
# The two ways a `.fec` file's fields are separated, as `read_csv`'s options: FS bytes with no
# quoting (format 6 on), and commas with double-quoted text (before 6).
_FS_DIALECT = "delim = chr(28), quote = '', escape = ''"
_COMMA_DIALECT = "delim = ',', quote = '\"', escape = '\"'"
_COLUMNS = "{" + ", ".join(f"'c{i}': 'VARCHAR'" for i in range(1, FIELDS + 1)) + "}"


class UnsupportedFormat(Exception):
    """A filing is in a format no vendored list reads, or has no header to tell its format."""


@dataclass(frozen=True)
class DayParse:
    """What reading one day's zip found."""

    name: str
    files: int
    records: int
    filings: int
    # Lines that were not UTF-8, rewritten.
    latin1_lines: int
    # Dollar fields that did not cast, across every record type: a nonzero count says a list does
    # not read its format.
    bad_amounts: int


@dataclass(frozen=True)
class ParsedDay:
    """One day of bronze's archive, parsed: the R2 directory its Parquet is in."""

    name: str
    prefix: str
    parsed_now: bool


def version_key(version: str) -> tuple[int, ...]:
    """`8.4` as (8, 4), and a paper format's `P3.4` as (3, 4), so versions order as numbers do."""
    return tuple(int(part) for part in version.removeprefix("P").split("."))


def _before_format(version_sql: str, first: int) -> str:
    """The SQL test that the format `version_sql` names is before the format `first`."""
    return f"try_cast(split_part({version_sql}, '.', 1) AS INTEGER) < {first}"


def list_version(version: str, vendored: Collection[str]) -> tuple[str, bool]:
    """The vendored version whose lists read `version`, and whether they are another's.

    A version FEC published no lists for (`UNPUBLISHED_FORMATS`) is read with the one named; any
    other that is not vendored with the newest vendored of its major version below it, with a
    warning. Raises `UnsupportedFormat` when none is.
    """
    if version in vendored:
        return version, False
    if version in UNPUBLISHED_FORMATS and UNPUBLISHED_FORMATS[version] in vendored:
        return UNPUBLISHED_FORMATS[version], True
    try:
        wanted = version_key(version)
    except ValueError as exc:
        raise UnsupportedFormat(f"{version!r} is not a format version") from exc
    # A paper format (`P3.5`) is read with a paper list, an electronic one with an electronic list.
    below = [
        v
        for v in vendored
        if v.startswith("P") == version.startswith("P")
        and version_key(v)[0] == wanted[0]
        and version_key(v) <= wanted
    ]
    if not below:
        raise UnsupportedFormat(f"no vendored column list reads format {version}")
    nearest = max(below, key=version_key)
    log.warning("format %s has no vendored column list: read with %s's", version, nearest)
    return nearest, True


def register_columns(con: duckdb.DuckDBPyConnection) -> list[str]:
    """The table `efiling_column` (version, record_type, position, name), FEC's vendored lists;
    the versions it holds."""
    csv_file = package_files("fundlens.fec").joinpath("efiling_columns.csv")
    with as_file(csv_file) as path:
        con.execute(
            "CREATE OR REPLACE TEMP TABLE efiling_column AS SELECT version::VARCHAR AS version,"
            " record_type, position::INTEGER AS position, name FROM read_csv(?, header = true,"
            " columns = {'version': 'VARCHAR', 'record_type': 'VARCHAR', 'position': 'INTEGER',"
            " 'name': 'VARCHAR'})",
            [str(path)],
        )
    return [v for (v,) in con.execute("SELECT DISTINCT version FROM efiling_column").fetchall()]


def field_position(
    con: duckdb.DuckDBPyConnection, version: str, record_type: str, pattern: str
) -> int | None:
    """The first position of `record_type`'s list in `version` whose name, its "21-" prefix
    removed, matches the regular expression `pattern`."""
    [(position,)] = con.execute(
        "SELECT min(position) FROM efiling_column WHERE version = ? AND record_type = ?"
        " AND regexp_matches(regexp_replace(upper(trim(name)), '^[0-9]+ *- *', ''), ?)",
        [version, record_type, pattern],
    ).fetchall()
    return position


def _pick(position_column: str, alias: str) -> str:
    """The cell of `alias`'s row at the position `position_column` holds."""
    cases = " ".join(f"WHEN {i} THEN {alias}.c{i}" for i in range(1, FIELDS + 1))
    return f"CASE {position_column} {cases} END"


def _decode_line(line: bytes) -> str:
    for encoding in ("utf-8", "cp1252"):
        try:
            return line.decode(encoding)
        except UnicodeDecodeError:
            pass
    return line.decode("latin-1")


def _rewrite_as_utf8(path: Path) -> None:
    """Rewrite `path` as UTF-8, each of its lines decoded as UTF-8, else Windows-1252, else
    Latin-1: a filing from older software holds both side by side."""
    data = path.read_bytes()
    path.write_bytes(
        b"".join(_decode_line(line).encode() for line in data.splitlines(keepends=True))
    )


def unzip_filings(zip_path: Path, into: Path) -> int:
    """Extract every `.fec` file of the day zip into `into`, flat and named in lower case; how
    many. Anything else in the zip (a readme) is left."""
    into.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            base = Path(info.filename).name.lower()
            if info.is_dir() or not base.endswith(".fec"):
                continue
            with archive.open(info) as src, (into / base).open("wb") as out:
                shutil.copyfileobj(src, out)
            count += 1
    return count


def _is_comma_delimited(path: Path) -> bool:
    """Whether the file is in a format before 6, whose fields are separated by commas, text in
    double quotes: its first line, the header, holds commas and no FS byte."""
    with path.open("rb") as file:
        head = file.read(400)
    return b"\x1c" not in head and b"," in head


def _read_records(con: duckdb.DuckDBPyConnection, directory: Path) -> int:
    """The table `rec` from every `.fec` file under `directory`: a row a line, its filing, its
    record's name `t` and its 50 fields; the lines that were not UTF-8, rewritten.

    A file of a format before 6 (2007's, which is 5.3) is read as a comma-separated file with
    double quotes, the others by the FS byte; a day holds one kind or both.
    """
    files = sorted(directory.glob("*.fec"))
    commas = [path for path in files if _is_comma_delimited(path)]
    if not commas:
        return _read_files(con, f"'{directory}/*.fec'", _FS_DIALECT, create=True)
    others = set(files) - set(commas)
    rewritten = 0
    if others:
        listed = _file_list(sorted(others))
        rewritten += _read_files(con, listed, _FS_DIALECT, create=True)
    else:
        _empty_records(con)
    return rewritten + _read_files(con, _file_list(commas), _COMMA_DIALECT, create=False)


def _file_list(paths: list[Path]) -> str:
    return "[" + ", ".join("'" + str(path).replace("'", "''") + "'" for path in paths) + "]"


def _read_files(con: duckdb.DuckDBPyConnection, source: str, dialect: str, *, create: bool) -> int:
    """`rec`, made or (not `create`) added to, from the files `source` names (a glob or a list),
    read as `dialect` says; the lines that were not UTF-8 in them, rewritten."""
    read = f"""
        {"CREATE OR REPLACE TEMP TABLE rec AS" if create else "INSERT INTO rec"}
        SELECT CAST(regexp_extract(filename, '([0-9]+)\\.fec$', 1) AS BIGINT) AS filing,
            -- A line with no separator is free text: a Form 99 letter's lines. A header that
            -- names no format (a paper filing's, now and then) is a header all the same.
            CASE WHEN c2 IS NULL AND upper(trim(c1, '" ')) <> 'HDR' THEN '(TEXT LINE)'
                WHEN regexp_matches(upper(trim(c1, '" ')), '^H[1-6]')
                    THEN 'S' || upper(trim(c1, '" '))
                ELSE upper(trim(c1, '" ')) END AS t,
            {_CELLS}
        FROM read_csv({source}, {dialect}, header = false,
            auto_detect = false, columns = {_COLUMNS}, null_padding = true, strict_mode = false,
            filename = true{{extra}})"""
    try:
        con.execute(read.replace("{extra}", ""))
        return 0
    except duckdb.InvalidInputException:
        pass
    # Bytes that are not UTF-8: find each file that holds some, rewrite those and read again.
    con.execute("DROP TABLE IF EXISTS reject_errors; DROP TABLE IF EXISTS reject_scans")
    con.execute(read.replace("{extra}", ", ignore_errors = true, store_rejects = true"))
    [(lines,)] = con.execute("SELECT count(*) FROM reject_errors").fetchall()
    bad = [
        row[0]
        for row in con.execute(
            "SELECT DISTINCT f.file_path FROM reject_errors e"
            " JOIN reject_scans f USING (scan_id, file_id)"
        ).fetchall()
    ]
    for path in bad:
        _rewrite_as_utf8(Path(path))
    con.execute("DROP TABLE IF EXISTS reject_errors; DROP TABLE IF EXISTS reject_scans")
    con.execute(read.replace("{extra}", ""))
    log.info("%d lines not UTF-8 in %d files, rewritten", lines, len(bad))
    return int(lines)


def _empty_records(con: duckdb.DuckDBPyConnection) -> None:
    cells = ", ".join(f"c{i} VARCHAR" for i in range(1, FIELDS + 1))
    con.execute(f"CREATE OR REPLACE TEMP TABLE rec (filing BIGINT, t VARCHAR, {cells})")


def _record_types(
    con: duckdb.DuckDBPyConnection, vendored: Collection[str], *, paper: bool = False
) -> None:
    """The tables `hdr` (a row per filing: its format, the filing it amends) and `vt` (each
    format's record names and the record type and list version each is read as).

    A paper filing's header is `HDR`, the format (`P3.4`), the vendor: the format is the second
    field, where an electronic filing's third is. A paper filing names no filing it amends, and a
    format no list reads is read with `PAPER_FALLBACK_FORMAT`'s.
    """
    # A paper header with no format a list reads is `P0.0`, which `_list_version_of` reads as
    # `PAPER_FALLBACK_FORMAT`; it stays a paper filing, which no electronic format is.
    version = (
        "CASE WHEN regexp_matches(trim(c2, '\" '), '^P[0-9]') THEN trim(c2, '\" ') ELSE 'P0.0' END"
        if paper
        else "trim(c3, '\" ')"
    )
    # A format before 6 puts a name delimiter before the report id: its 7th field, not its 6th.
    before = _before_format("trim(c3, '\" ')", FIRST_READ_FORMAT)
    report_id = "c6" if paper else f"CASE WHEN {before} THEN c7 ELSE c6 END"
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE hdr AS
        SELECT filing, any_value({version}) AS version,
            any_value(trim({report_id}, '" ')) AS rpt_id
        FROM rec WHERE t = 'HDR' GROUP BY filing""")
    [(headerless,)] = con.execute(
        "SELECT count(DISTINCT filing) FROM rec WHERE filing NOT IN (SELECT filing FROM hdr)"
    ).fetchall()
    if headerless:
        raise UnsupportedFormat(f"{headerless} filings have no HDR record (comma-delimited?)")
    versions = [v for (v,) in con.execute("SELECT DISTINCT version FROM hdr").fetchall()]
    mapped = [(v, _list_version_of(v or "", vendored, paper=paper)) for v in versions]
    con.execute("CREATE OR REPLACE TEMP TABLE list_version (version VARCHAR, wb VARCHAR)")
    if mapped:
        con.executemany("INSERT INTO list_version VALUES (?, ?)", mapped)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE vt AS
        WITH d AS (SELECT DISTINCT h.version, r.t FROM rec r JOIN hdr h USING (filing))
        SELECT d.version, d.t, m.wb,
            (SELECT record_type FROM (
                SELECT DISTINCT record_type FROM efiling_column WHERE version = m.wb)
             WHERE starts_with(d.t, record_type) ORDER BY length(record_type) DESC LIMIT 1) AS sheet
        FROM d JOIN list_version m ON m.version = d.version""")


def _list_version_of(version: str, vendored: Collection[str], *, paper: bool) -> str:
    """The vendored version whose lists read `version`; for a paper filing, `PAPER_FALLBACK_FORMAT`
    where none does, with a warning."""
    try:
        return list_version(version, vendored)[0]
    except UnsupportedFormat:
        if not paper:
            raise
        log.warning(
            "paper format %r has no vendored list: read with %s's", version, PAPER_FALLBACK_FORMAT
        )
        return PAPER_FALLBACK_FORMAT


def _census(con: duckdb.DuckDBPyConnection) -> None:
    """The table `census`: rows, dollars and failed dollar casts per filing and record name."""
    amounts: list[tuple[str, str, int | None]] = []
    for wb, sheet in con.execute(
        "SELECT DISTINCT wb, sheet FROM vt WHERE sheet IS NOT NULL"
    ).fetchall():
        if sheet in AMOUNTS:
            amounts.append((wb, sheet, field_position(con, wb, sheet, AMOUNTS[sheet])))
    con.execute("CREATE OR REPLACE TEMP TABLE amt (wb VARCHAR, sheet VARCHAR, pos INTEGER)")
    if amounts:
        con.executemany("INSERT INTO amt VALUES (?, ?, ?)", amounts)
    amount = _pick("a.pos", "r")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE census AS
        SELECT r.filing, r.t AS form_type, vt.sheet, vt.version, count(*) AS rows,
            sum(try_cast({amount} AS DECIMAL(18, 2))) AS amount,
            count(*) FILTER (
                WHERE {amount} IS NOT NULL AND try_cast({amount} AS DECIMAL(18, 2)) IS NULL
            ) AS bad_amounts
        FROM rec r JOIN hdr h USING (filing)
        LEFT JOIN vt ON vt.version = h.version AND vt.t = r.t
        LEFT JOIN amt a ON a.wb = vt.wb AND a.sheet = vt.sheet
        GROUP BY ALL""")


def _cover_positions(con: duckdb.DuckDBPyConnection) -> None:
    """The table `covpos`: where each cover record type of each list version has its report code,
    coverage and date signed."""

    # A paper format's cover names a field for its page: `%COVERAGE FROM DATE`.
    def matches(field: str, likes: tuple[str, ...]) -> str:
        named = " OR ".join(f"name LIKE '{like}'" for like in likes)
        paper = PAPER_COVER_FIELDS.get(field)
        if paper is None:
            return named
        signed = " OR name = 'DATE SIGNED'" if field == "date_signed" else ""
        return f"{named} OR (wb LIKE 'P%' AND (name LIKE '{paper}'{signed}))"

    selects = ", ".join(
        f"min(pos) FILTER (WHERE {matches(field, likes)}) AS p_{field}"
        for field, likes in COVER_FIELDS.items()
    )
    covers = ", ".join(f"'{c}'" for c in COVERS)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE covpos AS
        WITH n AS (
            SELECT version AS wb, record_type AS sheet, position AS pos,
                upper(regexp_replace(regexp_replace(name, '^[0-9]+ *- *', ''), '\\s+', ' ', 'g'))
                    AS name
            FROM efiling_column WHERE record_type IN ({covers}))
        SELECT wb, sheet, {selects} FROM n GROUP BY ALL""")


def _write_filing(con: duckdb.DuckDBPyConnection, name: str, out: Path) -> None:
    _cover_positions(con)
    covers = ", ".join(f"'{c}'" for c in COVERS)

    def date_of(field: str) -> str:
        cell = f"nullif(trim({_pick(f'cp.p_{field}', 'c')}, '\" '), '')"
        return f"CAST(try_strptime({cell}, '%Y%m%d') AS DATE)"

    report = (
        f"coalesce(nullif(trim({_pick('cp.p_report_code', 'c')}, '\" '), ''),"
        f" nullif(trim({_pick('cp.p_report_type', 'c')}, '\" '), ''))"
    )
    con.execute(f"""
        COPY (
            SELECT '{name}' AS day,
                CAST(try_strptime(left('{name}', 8), '%Y%m%d') AS DATE) AS archive_day,
                h.filing, h.version,
                CASE WHEN h.version LIKE 'P%' THEN NULL ELSE nullif(h.rpt_id, '') END AS report_id,
                CASE WHEN h.version LIKE 'P%' THEN NULL
                    ELSE try_cast(regexp_extract(h.rpt_id, '^FEC-([0-9]+)', 1) AS BIGINT)
                END AS amends,
                c.t AS form, nullif(trim(c.c2, '" '), '') AS committee_id,
                {report} AS report_code,
                {date_of("coverage_from")} AS coverage_from,
                {date_of("coverage_through")} AS coverage_through,
                {date_of("date_signed")} AS date_signed
            FROM hdr h
            LEFT JOIN (
                SELECT r.*, vt.wb, vt.sheet FROM rec r JOIN hdr USING (filing)
                JOIN vt ON vt.version = hdr.version AND vt.t = r.t
                WHERE vt.sheet IN ({covers})
                QUALIFY row_number() OVER (PARTITION BY r.filing ORDER BY r.t) = 1
            ) c ON c.filing = h.filing
            LEFT JOIN covpos cp ON cp.wb = c.wb AND cp.sheet = c.sheet
            ORDER BY h.filing
        ) TO '{out}/filing.parquet' (FORMAT parquet, COMPRESSION zstd)""")


def _schedule_a_select(cells: Mapping[str, str], source: str) -> str:
    """One SELECT of Schedule A's columns, each `cells[field]` an expression over `r`."""
    organization, last, first = cells["organization"], cells["last_name"], cells["first_name"]
    name = (
        f"coalesce(nullif({organization}, ''),"
        f" nullif(concat_ws(', ', nullif({last}, ''), nullif({first}, '')), ''))"
    )
    return f"""
        SELECT r.filing, r.t AS line, {cells["tran_id"]} AS tran_id,
            {cells["back_ref"]} AS back_ref, {cells["back_ref_sched"]} AS back_ref_sched,
            {cells["entity"]} AS entity, {name} AS name,
            {cells["city"]} AS city, {cells["state"]} AS state, {cells["zip"]} AS zip,
            {cells["date"]} AS date,
            try_cast({cells["amount"]} AS DECIMAL(18, 2)) AS amount,
            {cells["amount"]} AS amount_raw,
            {cells["employer"]} AS employer, {cells["occupation"]} AS occupation,
            {cells["donor_committee_id"]} AS donor_committee_id,
            {cells["conduit"]} AS conduit, {cells["memo_code"]} AS memo_code,
            {cells["memo_text"]} AS memo_text
        {source}"""


def _write_schedule_a(con: duckdb.DuckDBPyConnection, out: Path, *, paper: bool = False) -> None:
    """`schedule_a.parquet`: every Schedule A record, its fields at the positions the vendored
    list of its own format gives them (one SELECT per list version a record is read with). A paper
    filing's is empty (no record is read): its lines have no transaction id of the bulk files'. So
    is a filing's before format 6 (`FIRST_READ_FORMAT`)."""
    before = _before_format("wb", FIRST_READ_FORMAT)
    versions = (
        []
        if paper
        else [
            wb
            for (wb,) in con.execute(
                f"SELECT DISTINCT wb FROM vt WHERE sheet = 'SA' AND NOT {before}"
            ).fetchall()
        ]
    )
    selects: list[str] = []
    for wb in sorted(versions):
        cells: dict[str, str] = {}
        for field, pattern in SCHEDULE_A_FIELDS.items():
            position = field_position(con, wb, "SA", pattern)
            cells[field] = f"r.c{position}" if position else "CAST(NULL AS VARCHAR)"
        source = (
            "FROM rec r JOIN hdr h USING (filing)"
            " JOIN vt ON vt.version = h.version AND vt.t = r.t"
            f" WHERE vt.sheet = 'SA' AND vt.wb = '{wb}'"
        )
        selects.append(_schedule_a_select(cells, source))
    if not selects:
        nothing = dict.fromkeys(SCHEDULE_A_FIELDS, "CAST(NULL AS VARCHAR)")
        selects.append(_schedule_a_select(nothing, "FROM rec r WHERE false"))
    con.execute(
        f"COPY ({' UNION ALL '.join(selects)}) TO '{out}/schedule_a.parquet'"
        " (FORMAT parquet, COMPRESSION zstd)"
    )


def _write_target(con: duckdb.DuckDBPyConnection, out: Path, *, paper: bool = False) -> None:
    """`target.parquet`: the records of Schedules C and D and Form 3L's `SA3L`, whole. A paper
    filing's is empty: its Schedules are laid out as its own format's, which silver `loan`, `debt`
    and `bundler` do not read; so is a filing's before format 8 (`FIRST_TARGET_FORMAT`)."""
    targets = ", ".join(f"'{t}'" for t in TARGETS)
    fields = ", ".join(f"r.c{i}" for i in range(2, FIELDS + 1))
    where = (
        "false"
        if paper
        else f"(vt.sheet IN ({targets}) OR r.t LIKE 'SA3L%')"
        f" AND NOT {_before_format('vt.version', FIRST_TARGET_FORMAT)}"
    )
    con.execute(f"""
        COPY (
            SELECT r.filing, coalesce(vt.sheet, r.t) AS record_type, r.t AS form_type,
                vt.version, {fields}
            FROM rec r JOIN hdr h USING (filing)
            JOIN vt ON vt.version = h.version AND vt.t = r.t
            WHERE {where}
        ) TO '{out}/target.parquet' (FORMAT parquet, COMPRESSION zstd)""")


def parse_day(
    con: duckdb.DuckDBPyConnection, zip_path: Path, name: str, *, out: Path, work: Path
) -> DayParse:
    """Read the day zip at `zip_path` into the four Parquet files of `out`.

    `work` is where the zip's files are unzipped, one day at a time; it holds nothing on return.
    Raises `UnsupportedFormat` when a filing has no header or is in a format no vendored list
    reads. The caller's connection should have `preserve_insertion_order` off: the day's records
    are not read in any order.
    """
    files_dir = work / "fec"
    shutil.rmtree(files_dir, ignore_errors=True)
    try:
        files = unzip_filings(zip_path, files_dir)
        return parse_directory(con, files_dir, files, name, out=out)
    finally:
        shutil.rmtree(files_dir, ignore_errors=True)


def parse_directory(
    con: duckdb.DuckDBPyConnection,
    files_dir: Path,
    files: int,
    name: str,
    *,
    out: Path,
    paper: bool = False,
) -> DayParse:
    """Read the `files` `.fec` files of `files_dir` into the four Parquet files of `out`, for the
    day `name`. A `paper` directory's are paper filings: read by FEC's paper lists, with no
    Schedule A or target records kept. The files stay where they are."""
    out.mkdir(parents=True, exist_ok=True)
    try:
        vendored = register_columns(con)
        latin1 = _read_records(con, files_dir) if files else 0
        if not files:
            _empty_records(con)
        _record_types(con, vendored, paper=paper)
        _census(con)
        _write_filing(con, name, out)
        _write_schedule_a(con, out, paper=paper)
        _write_target(con, out, paper=paper)
        con.execute(
            f"COPY (SELECT '{name}' AS day, * FROM census) TO '{out}/census.parquet'"
            " (FORMAT parquet, COMPRESSION zstd)"
        )
        [(records, filings, bad)] = con.execute(
            "SELECT (SELECT count(*) FROM rec), (SELECT count(DISTINCT filing) FROM rec),"
            " (SELECT coalesce(sum(bad_amounts), 0) FROM census)"
        ).fetchall()
    finally:
        for table in ("rec", "hdr", "vt", "list_version", "census", "amt", "covpos"):
            con.execute(f"DROP TABLE IF EXISTS {table}")
    if bad:
        log.warning("%s: %d dollar fields did not cast: a list does not read its format", name, bad)
    return DayParse(name, files, int(records), int(filings), latin1, int(bad))


def day_date(name: str) -> date:
    """The date a day zip's name starts with: `20240101`, `20240101_2`, `19970620-20010201`."""
    return date(int(name[0:4]), int(name[4:6]), int(name[6:8]))


def newest_zips(store: R2) -> dict[str, Listed]:
    """Bronze's newest object of each day of the archive, by the day's name."""
    newest: dict[str, Listed] = {}
    # Keys end in an ISO download date, so key order is download order.
    for listed in sorted(store.list_objects(f"bronze/{ARCHIVE}/"), key=lambda o: o.key):
        newest[listed.key.split("/")[-2]] = listed
    return newest


def _done_record(store: R2, prefix: str) -> dict[str, str] | None:
    try:
        body = store.get(f"{prefix}{DONE}")
    except FileNotFoundError:
        return None
    record: object = json.loads(body)
    if not isinstance(record, dict):
        return None
    return {str(key): str(value) for key, value in cast(dict[object, object], record).items()}


def _newest_parsed(store: R2) -> dict[str, str]:
    """Each parsed day's newest directory in R2, by day name."""
    newest: dict[str, str] = {}
    # Directories end in an ISO download date, so key order is download order.
    for key in sorted(store.list_keys(paths.parsed_archive_dir(ARCHIVE))):
        if key.endswith(f"/{DONE}"):
            newest[key.split("/")[-3]] = key.removesuffix(DONE)
    return newest


def _is_current(store: R2, prefix: str | None, zip_object: Listed) -> bool:
    if prefix is None:
        return False
    record = _done_record(store, prefix)
    return (
        record is not None
        and record.get("reader") == READER_VERSION
        and record.get("bronze_key") == zip_object.key
        and record.get("bronze_etag") == zip_object.etag
    )


def ensure_parsed(
    con: duckdb.DuckDBPyConnection,
    store: R2,
    *,
    since: date,
    work: Path,
    on_day: Callable[[DayParse], None] | None = None,
) -> list[ParsedDay]:
    """Parse every bronze day dated `since` or later whose parsed Parquet is missing, was made by
    an older reader or from another zip than bronze's newest for it; every day of bronze from
    `since`, in name order.

    A day is parsed from its zip, fetched into `work`, and its Parquet put in R2 (`done.json`
    last, so a parse that dies leaves a day to parse again); a day's older parses are deleted
    after. Nothing of any day stays under `work`.
    """
    zips = {name: listed for name, listed in newest_zips(store).items() if day_date(name) >= since}
    held = _newest_parsed(store)
    names = sorted(zips)

    def check(name: str) -> bool:
        return _is_current(store, held.get(name), zips[name])

    with ThreadPoolExecutor(_CHECKERS) as pool:
        current = list(pool.map(check, names))
    days: list[ParsedDay] = []
    for name, is_current in zip(names, current, strict=True):
        if is_current:
            days.append(ParsedDay(name, held[name], parsed_now=False))
            continue
        days.append(
            ParsedDay(name, _parse_into_r2(con, store, name, zips[name], work, on_day), True)
        )
    return days


def _parse_into_r2(
    con: duckdb.DuckDBPyConnection,
    store: R2,
    name: str,
    zip_object: Listed,
    work: Path,
    on_day: Callable[[DayParse], None] | None,
) -> str:
    prefix = paths.parsed_day(
        ARCHIVE, name, date.fromisoformat(paths.download_date_of(zip_object.key))
    )
    day_work = work / f"day-{name}"
    out = day_work / "parsed"
    try:
        local = store.download_to(zip_object.key, day_work / f"{name}.zip")
        result = parse_day(con, local, name, out=out, work=day_work)
        # Whatever the directory held is another zip's parse (a download the same day), or a
        # dead one's: gone before the new files are put, its marker first.
        store.delete_keys(sorted(store.list_keys(prefix), key=lambda k: not k.endswith(DONE)))
        for kind in PARSED_FILES:
            store.put(f"{prefix}{kind}.parquet", out / f"{kind}.parquet")
        record = {
            "reader": READER_VERSION,
            "bronze_key": zip_object.key,
            "bronze_etag": zip_object.etag,
            "filings": str(result.filings),
            "records": str(result.records),
        }
        store.put(f"{prefix}{DONE}", json.dumps(record).encode(), content_type="application/json")
    finally:
        shutil.rmtree(day_work, ignore_errors=True)
    older = [
        key
        for key in store.list_keys(paths.parsed_dir(ARCHIVE, name))
        if not key.startswith(prefix)
    ]
    store.delete_keys(older)
    log.info(
        "%s: %d filings, %s records read into %s",
        name,
        result.filings,
        f"{result.records:,}",
        prefix,
    )
    if on_day is not None:
        on_day(result)
    return prefix


def newest_paper(store: R2) -> dict[int, Listed]:
    """Bronze's newest download of each paper filing (`fec.paper`), by its file number."""
    newest: dict[int, Listed] = {}
    # Keys end in an ISO download date, so a filing's keys are in download order.
    for listed in sorted(store.list_objects(paths.bronze_paper_dir()), key=lambda o: o.key):
        newest[int(listed.key.split("/")[-2])] = listed
    return newest


def _paper_digest(newest: Mapping[int, Listed]) -> str:
    """What the paper filings of bronze are, in one string: a change to any of them, or a filing
    added, changes it."""
    lines = "\n".join(
        f"{number} {listed.key} {listed.etag}" for number, listed in sorted(newest.items())
    )
    return hashlib.sha256(lines.encode()).hexdigest()


def ensure_paper_parsed(
    con: duckdb.DuckDBPyConnection,
    store: R2,
    *,
    work: Path,
    on_day: Callable[[DayParse], None] | None = None,
) -> ParsedDay | None:
    """Read the paper filings bronze holds (`fec.paper`) into R2 as one "day" named `paper`, unless
    the Parquet there was read from just these by this reader; None when bronze holds none.

    Every filing is read again when one is added: they are a few hundred small files, and a day's
    marker records a digest of them all (`done.json`, written last as a day's is). The filings are
    fetched into `work` and none stays there.
    """
    newest = newest_paper(store)
    if not newest:
        return None
    latest = max(date.fromisoformat(Path(listed.key).stem) for listed in newest.values())
    prefix = paths.parsed_paper(latest)
    digest = _paper_digest(newest)
    record = _done_record(store, prefix)
    if (
        record is not None
        and record.get("reader") == READER_VERSION
        and record.get("bronze_digest") == digest
    ):
        return ParsedDay(PAPER_DAY, prefix, parsed_now=False)
    day_work = work / f"day-{PAPER_DAY}"
    files_dir = day_work / "fec"
    out = day_work / "parsed"
    shutil.rmtree(day_work, ignore_errors=True)
    files_dir.mkdir(parents=True)
    try:

        def fetch(item: tuple[int, Listed]) -> None:
            number, listed = item
            store.download_to(listed.key, files_dir / f"{number}.fec")

        with ThreadPoolExecutor(_FETCHERS) as pool:
            list(pool.map(fetch, sorted(newest.items())))
        result = parse_directory(con, files_dir, len(newest), PAPER_DAY, out=out, paper=True)
        # Whatever the directory held is another parse of this date's, or a dead one's: gone
        # before the new files are put, its marker first.
        store.delete_keys(sorted(store.list_keys(prefix), key=lambda k: not k.endswith(DONE)))
        for kind in PARSED_FILES:
            store.put(f"{prefix}{kind}.parquet", out / f"{kind}.parquet")
        marker = {
            "reader": READER_VERSION,
            "bronze_digest": digest,
            "filings": str(result.filings),
            "records": str(result.records),
        }
        store.put(f"{prefix}{DONE}", json.dumps(marker).encode(), content_type="application/json")
    finally:
        shutil.rmtree(day_work, ignore_errors=True)
    store.delete_keys(
        [key for key in store.list_keys(paths.parsed_paper_dir()) if not key.startswith(prefix)]
    )
    log.info(
        "%s: %d filings, %s records read into %s",
        PAPER_DAY,
        result.filings,
        f"{result.records:,}",
        prefix,
    )
    if on_day is not None:
        on_day(result)
    return ParsedDay(PAPER_DAY, prefix, parsed_now=True)


def register_electronic_filings(
    con: duckdb.DuckDBPyConnection, store: R2, days: Iterable[ParsedDay], *, work: Path
) -> int:
    """The table `electronic_filing` (`FILING_COLUMNS`) from the days' `filing.parquet`, fetched
    into `work`; its rows. A filing in two day zips is read once, from the first day's.
    """
    listed = list(days)
    directory = work / "parsed-filing"
    directory.mkdir(parents=True, exist_ok=True)

    def fetch(day: ParsedDay) -> str:
        local = directory / f"{day.name}.parquet"
        store.download_to(f"{day.prefix}filing.parquet", local)
        return str(local)

    with ThreadPoolExecutor(_FETCHERS) as pool:
        fetched = list(pool.map(fetch, listed))
    columns = ", ".join(f"{name} {kind}" for name, kind in FILING_COLUMNS.items())
    con.execute(f"CREATE OR REPLACE TABLE electronic_filing ({columns})")
    if fetched:
        names = ", ".join(FILING_COLUMNS)
        con.execute(
            f"INSERT INTO electronic_filing SELECT {names}"
            " FROM read_parquet(?, union_by_name = true)"
            " QUALIFY row_number() OVER (PARTITION BY filing ORDER BY day) = 1",
            [fetched],
        )
    shutil.rmtree(directory, ignore_errors=True)
    [(rows,)] = con.execute("SELECT count(*) FROM electronic_filing").fetchall()
    return int(rows)


def register_schedule_a(
    con: duckdb.DuckDBPyConnection, store: R2, days: Iterable[ParsedDay], *, work: Path
) -> int:
    """The view `electronic_schedule_a` (`SCHEDULE_A_COLUMNS`) over the days' `schedule_a.parquet`,
    fetched into `work`; the days it holds. The files stay under `work` for the view to read, so
    the caller removes `work` when it is done with the view (the transform does, with the rest of
    its scratch). A filing in two day zips has its rows in both days' files: a query keeps those
    of the day `electronic_filing` names for it. An archive with no day to read is an empty table.
    """
    listed = list(days)
    directory = work / "parsed-schedule-a"
    directory.mkdir(parents=True, exist_ok=True)

    def fetch(day: ParsedDay) -> str:
        local = directory / f"{day.name}.parquet"
        store.download_to(f"{day.prefix}schedule_a.parquet", local)
        return str(local)

    with ThreadPoolExecutor(_FETCHERS) as pool:
        fetched = list(pool.map(fetch, listed))
    if not fetched:
        columns = ", ".join(f"{name} {kind}" for name, kind in SCHEDULE_A_COLUMNS.items())
        con.execute(f"CREATE OR REPLACE TABLE electronic_schedule_a ({columns})")
        return 0
    casts = ", ".join(
        f"CAST({name} AS {kind}) AS {name}"
        for name, kind in SCHEDULE_A_COLUMNS.items()
        if name != "day"
    )
    files = ", ".join("'" + path.replace("'", "''") + "'" for path in fetched)
    con.execute(
        "CREATE OR REPLACE VIEW electronic_schedule_a AS"
        " SELECT regexp_extract(filename, '([^/]+)[.]parquet$', 1) AS day, "
        + casts
        + f" FROM read_parquet([{files}], union_by_name = true, filename = true)"
    )
    return len(fetched)


def register_target(
    con: duckdb.DuckDBPyConnection, store: R2, days: Iterable[ParsedDay], *, work: Path
) -> int:
    """The view `electronic_target` (`TARGET_COLUMNS`) over the days' `target.parquet`, fetched
    into `work`; the days it holds. As `register_schedule_a` does: the files stay under `work`
    for the view to read, a filing in two day zips has its records in both days' files (a query
    keeps those of the day `electronic_filing` names for it), and an archive with no day to read
    is an empty table.
    """
    listed = list(days)
    directory = work / "parsed-target"
    directory.mkdir(parents=True, exist_ok=True)

    def fetch(day: ParsedDay) -> str:
        local = directory / f"{day.name}.parquet"
        store.download_to(f"{day.prefix}target.parquet", local)
        return str(local)

    with ThreadPoolExecutor(_FETCHERS) as pool:
        fetched = list(pool.map(fetch, listed))
    if not fetched:
        columns = ", ".join(f"{name} {kind}" for name, kind in TARGET_COLUMNS.items())
        con.execute(f"CREATE OR REPLACE TABLE electronic_target ({columns})")
        return 0
    casts = ", ".join(
        f"CAST({name} AS {kind}) AS {name}"
        for name, kind in TARGET_COLUMNS.items()
        if name != "day"
    )
    files = ", ".join("'" + path.replace("'", "''") + "'" for path in fetched)
    con.execute(
        "CREATE OR REPLACE VIEW electronic_target AS"
        " SELECT regexp_extract(filename, '([^/]+)[.]parquet$', 1) AS day, "
        + casts
        + f" FROM read_parquet([{files}], union_by_name = true, filename = true)"
    )
    return len(fetched)
