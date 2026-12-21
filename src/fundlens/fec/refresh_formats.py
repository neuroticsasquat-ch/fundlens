"""Refresh the vendored column lists of FEC's electronic-filing formats (`task fec:formats`).

    python -m fundlens.fec.refresh_formats           # overwrite efiling_columns.csv
    python -m fundlens.fec.refresh_formats --check   # exit 1 if it differs, writing nothing

FEC's archive of electronic filings holds `eFilingFormats.zip` beside the day zips: for each
format version a workbook (`v8.4 e-filing headers.xlsx`) listing, for each record type, the name
of each of its fields in order. The reader (`fec.raw_filings`) names a record's fields from these
lists, so they are vendored as one CSV of (version, record type, position, name) for the versions
5.0 to 8.4: 8.x is what the 2023-on archive holds, and 5.x to 7.0 is what 2007 to 2011 holds, which
the backfill of the 2008 cycle on reads (NEU-3158). Versions 1 to 3 are not vendored: no day since
2007 uses them. FEC published no workbook for 8.5, filed in from 2025-09-02: the reader reads it
with 8.4's lists (`raw_filings.UNPUBLISHED_FORMATS`).

FEC's paper filings are keyed in formats of their own, P1.0 to P3.4, and `PaperFormats.zip`
(`bulk-downloads/paper/`) holds a workbook for each (`v3.4 paper headers.xlsx`). They are vendored
in the same CSV, a version's name starting with `P` (`P3.4`), which is how a paper filing's header
names it (NEU-3157).

The one place fundlens opens FEC's workbooks; the pipeline and the tests read only the vendored
CSV. Reading a workbook needs DuckDB's `excel` extension, which this tool installs on first use,
so it is for a developer's container, never a worker.
"""

import argparse
import csv
import io
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

import duckdb

from fundlens.settings import get_settings

COLUMNS_CSV = Path(__file__).parent / "efiling_columns.csv"
FORMATS_KEY = "bulk-downloads/electronic/eFilingFormats.zip"
PAPER_FORMATS_KEY = "bulk-downloads/paper/PaperFormats.zip"
TIMEOUT_SECONDS = 120
# The workbooks this project vendors: `FEC_v5x/v5_3 e-filing headers .xlsx`, `FEC_v7x/v7 e-filing
# headers .xlsx`, `FEC_v8x/v8.4 e-filing headers.xlsx`. The zip's other files are PDFs,
# whole-format workbooks and versions 1 to 3's, which the archive's days since 2007 never use.
_WORKBOOK = re.compile(r"eFilingFormats/FEC_v[5-8]x/v[5-8](?:[._]\d)? e-filing headers ?\.xlsx")
# The paper workbooks, `Paper_v3x/v3.4 paper headers.xlsx`; the zip's others are the whole-format
# workbooks FEC's own tools use and a workbook of every version at once.
_PAPER_WORKBOOK = re.compile(r"Paper_v\dx?/v\d\.\d paper headers\.xlsx")
_VERSION = re.compile(r"[vV]?(\d+(?:\.\d+)?)")


def fetch(archive_url: str, dest: Path, key: str = FORMATS_KEY) -> None:
    """Download the format zip at `key` (`eFilingFormats.zip` by default) from FEC's bucket to
    `dest`."""
    url = f"{archive_url.rstrip('/')}/{key}"
    with urlopen(Request(url, headers={"User-Agent": "fundlens"}), timeout=TIMEOUT_SECONDS) as r:
        with dest.open("wb") as out:
            shutil.copyfileobj(r, out)


def read_workbook(
    con: duckdb.DuckDBPyConnection, path: Path, *, prefix: str = ""
) -> list[tuple[str, str, int, str]]:
    """(version, record type, position, name) for every field of every record type of one
    workbook's first sheet: a row per record type, its version and type in the first two cells
    and its field names in the rest. `prefix` is put before each version (`P` for a paper
    workbook's)."""
    rows = con.execute(
        "SELECT * FROM read_xlsx(?, header = false, all_varchar = true, range = 'A1:IZ300',"
        " stop_at_empty = false)",
        [str(path)],
    ).fetchall()
    fields: list[tuple[str, str, int, str]] = []
    for row in rows:
        cells = list(row)
        while cells and cells[-1] is None:
            cells.pop()
        if len(cells) < 3 or cells[0] is None or cells[1] is None:
            continue
        match = _VERSION.fullmatch(cells[0].strip())
        if match is None:
            continue
        version = prefix + (match.group(1) if "." in match.group(1) else f"{match.group(1)}.0")
        record_type = cells[1].strip()
        for position, name in enumerate(cells[2:], start=1):
            fields.append((version, record_type, position, (name or "").strip()))
    return fields


def _read_zip(
    con: duckdb.DuckDBPyConnection,
    archive_url: str,
    key: str,
    workbook: re.Pattern[str],
    tmp: Path,
    *,
    prefix: str = "",
) -> list[tuple[str, str, int, str]]:
    """Every field of every record type of the workbooks of the format zip at `key` whose member
    name `workbook` matches."""
    zip_path = tmp / Path(key).name
    fetch(archive_url, zip_path, key)
    fields: list[tuple[str, str, int, str]] = []
    with zipfile.ZipFile(zip_path) as archive:
        for member in sorted(archive.namelist()):
            if not workbook.fullmatch(member):
                continue
            path = tmp / Path(member).name
            path.write_bytes(archive.read(member))
            fields.extend(read_workbook(con, path, prefix=prefix))
    return fields


def vendored_rows(archive_url: str) -> list[tuple[str, str, int, str]]:
    """Every field of every record type of FEC's electronic versions 5.0 to 8.4 and its paper
    versions P1.0 to P3.4, in a stable order."""
    with tempfile.TemporaryDirectory() as tmp:
        con = duckdb.connect()
        con.execute("INSTALL excel; LOAD excel")
        fields = _read_zip(con, archive_url, FORMATS_KEY, _WORKBOOK, Path(tmp))
        fields += _read_zip(
            con, archive_url, PAPER_FORMATS_KEY, _PAPER_WORKBOOK, Path(tmp), prefix="P"
        )
    # A version's record type that two workbooks list is one list, the later sheet's.
    unique = {
        (version, record_type, position): name for version, record_type, position, name in fields
    }
    return sorted(
        (version, record_type, position, name)
        for (version, record_type, position), name in unique.items()
    )


def render(rows: list[tuple[str, str, int, str]]) -> str:
    """`rows` as the vendored CSV's text."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["version", "record_type", "position", "name"])
    writer.writerows(rows)
    return out.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh the vendored e-filing column lists.")
    parser.add_argument("--check", action="store_true", help="Compare only; write nothing.")
    args = parser.parse_args(argv)
    live = render(vendored_rows(get_settings().fec_archive_url))
    if COLUMNS_CSV.exists() and COLUMNS_CSV.read_text() == live:
        print(f"{COLUMNS_CSV.name}: unchanged")
        return 0
    if args.check:
        print(f"{COLUMNS_CSV.name}: differs from FEC's")
        return 1
    COLUMNS_CSV.write_text(live)
    print(f"{COLUMNS_CSV.name}: updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
