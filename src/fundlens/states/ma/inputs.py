"""What Massachusetts' silver models read (state foundation spec §3.3, §6): tables over the
cycle's newest bronze, and the vendored maps from OCPF's words to the canonical schema's.

- `ocpf_report`: `reports.txt` of the cycle's two years, one row per report, every column text as
  OCPF writes it and null where blank, then `recency`, its place among its filer's, latest first
  (`_RECENCY`).
- `ocpf_latest_report`: each filer's latest of those, one row per filer.
- `ocpf_filer`: `all_filers.txt`, every filer as it stands today.
- `account_type`, `office`, `party`: the vendored maps below.

The maps, beside this module. A value the first two lack fails the build
(`sql/checks/ma/silver_committee_account_type.sql`, `silver_candidate_office.sql`):

- `account_types.csv` (code, description, is_candidate, committee_type): the filers file's account
  types, described as OCPF's `account_types.zip` and API do. A candidate's committee takes its type
  from the office sought. Left out are the types with no report of their own in a year file since
  2023: `B`, banks, which file bank reports for committees; `O`, local committees, which file with a
  town or city clerk; and `Z` and `z`, legacy closed filers, which the backfill measures (spec §10).
- `offices.csv` (ocpf_office, office, committee_type): the reports' offices. `H` and `S` are the
  schema's; the rest have no FEC code, so take a word. `N/A` is a candidate who names no office.
- `parties.csv` (label, party): the filers file's parties by FEC code. Any other is FEC's `OTH`.
- `districts.csv` (first_cycle, code, ocpf_office, name): OCPF's district codes on each map, by the
  first cycle elected on it (`districts`). 2012 is `district_code_list.zip`, OCPF's list of April
  2021; 2022 is the API's `districts` of 2026-12-25. Towns (office `Municipal`) are left out: their
  candidates file with the clerk.
"""

import csv
import shutil
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from importlib.resources import as_file
from importlib.resources import files as package_files
from pathlib import Path

import duckdb

from fundlens.states.base import Inputs
from fundlens.states.ma.catalogue import BulkZip, files, read_tsv
from fundlens.states.ma.extract import newest_bronze

_VENDORED = package_files("fundlens.states.ma")
# Each vendored map the models read, by its table.
_MAPS = {"account_type": "account_types.csv", "office": "offices.csv", "party": "parties.csv"}

# `ocpf_report`'s `recency`: 1 for a filer's latest report, 2 for the one before it. The latest is
# the one whose period ends last, not the one filed last: OCPF writes the office sought when a
# report is filed, and serves only a report's latest version, so a 2024 report amended in 2026 names
# the office sought in 2026. Of reports ending the same day an original comes before an amendment,
# for the same reason; then the last filed.
_RECENCY = """
row_number() OVER (
    PARTITION BY CPF_ID
    ORDER BY
        strptime(End_Date, '%m/%d/%Y') DESC NULLS LAST,
        Is_Amendment = 'True',
        strptime(Filing_Date, '%m/%d/%Y') DESC NULLS LAST,
        CAST(Report_ID AS BIGINT) DESC
)
"""


@dataclass(frozen=True)
class District:
    """One of OCPF's district codes on one map."""

    code: str
    # The office's name as OCPF writes it, a key of `offices.csv`.
    ocpf_office: str
    name: str


@cache
def _maps() -> dict[int, tuple[District, ...]]:
    """Every vendored map's districts, by the first cycle elected on it."""
    found: dict[int, list[District]] = {}
    for row in csv.DictReader(_VENDORED.joinpath("districts.csv").read_text().splitlines()):
        district = District(row["code"], row["ocpf_office"], row["name"])
        found.setdefault(int(row["first_cycle"]), []).append(district)
    return {first_cycle: tuple(districts) for first_cycle, districts in found.items()}


def districts(cycle: int) -> tuple[District, ...]:
    """The districts of the map `cycle` is elected on. Raises `ValueError` for a cycle before the
    first map vendored."""
    begun = [first_cycle for first_cycle in _maps() if first_cycle <= cycle]
    if not begun:
        raise ValueError(f"no Massachusetts district map for {cycle}")
    return _maps()[max(begun)]


def _member(inputs: Inputs, file: str, member: str) -> Path:
    """`member` of the newest bronze zip of `file`, unzipped into the run's directory."""
    key = newest_bronze(inputs.store, inputs.cycle, file)
    if key is None:
        raise FileNotFoundError(f"no {file} in MA {inputs.cycle}'s bronze: run extract first")
    local = inputs.store.download_to(key, inputs.work / f"{file}.zip")
    with zipfile.ZipFile(local) as archive, archive.open(member) as source:
        unzipped = inputs.work / f"{file}-{member}"
        with unzipped.open("wb") as dest:
            shutil.copyfileobj(source, dest)
    local.unlink()
    return unzipped


def _text(members: list[Path]) -> str:
    """The query for every row of `members`, each value trimmed and a blank one null."""
    rows = " UNION ALL BY NAME ".join(f"SELECT * FROM {read_tsv(path)}" for path in members)
    return f"SELECT nullif(trim(COLUMNS(*)), '') FROM ({rows})"


def register(con: duckdb.DuckDBPyConnection, inputs: Inputs) -> None:
    """Create every table above on the transform's connection."""
    for table, name in _MAPS.items():
        with as_file(_VENDORED.joinpath(name)) as path:
            con.execute(
                f"CREATE TABLE {table} AS"
                f" SELECT * FROM read_csv('{path}', header = true, all_varchar = true)"
            )
    year_files = [
        file.name
        for file in files(inputs.cycle, datetime.now(UTC).year)
        if isinstance(file, BulkZip) and "reports.txt" in file.members
    ]
    reports = _text([_member(inputs, file, "reports.txt") for file in year_files])
    con.execute(f"CREATE TABLE ocpf_report AS SELECT *, {_RECENCY} AS recency FROM ({reports})")
    con.execute("CREATE VIEW ocpf_latest_report AS SELECT * FROM ocpf_report WHERE recency = 1")
    filers = _text([_member(inputs, "filers", "all_filers.txt")])
    con.execute(f"CREATE TABLE ocpf_filer AS {filers}")
