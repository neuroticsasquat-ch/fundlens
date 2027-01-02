"""What Massachusetts' silver models read (state foundation spec §3.3, §6): tables over the
cycle's newest bronze, and the vendored maps from OCPF's words to the canonical schema's.

- `ocpf_report`: `reports.txt` of the cycle's two years, one row per report, every column text as
  OCPF writes it and null where blank, then `recency`, its place among its filer's, latest first
  (`_RECENCY`).
- `ocpf_latest_report`: each filer's latest of those, one row per filer.
- `ocpf_item`: `report-items.txt` of the same years, one row per item of a report, every column text
  and null where blank. A view: `seats` never reads it. Adding it up counts money twice (spec §5):
  `sql/silver/ma/04_contribution.sql` says which items are receipts.
- `ocpf_filer`: `all_filers.txt`, every filer as it stands today.
- `account_type`, `office`, `party`: the vendored maps below.
- `ocpf_spending_report`, `ocpf_spending_item`: the reports of independent and other outside
  spending and their items, of every year OCPF has. Most spenders have no account of their own, and
  some are bank-reported committees. Views, as `ocpf_item` is.
- `ocpf_measure`, `ocpf_measure_committee`, `ocpf_committee_year`: the cycle's ballot measures, the
  committees on each side and OCPF's totals for them (`measures.register`).
- `race`, `ballot_flag`, `special_candidate`: the cycle's races, and the filers the state's lists
  put on a ballot or in a special (`seats.register`).

And `ocpf_name(last, first)`, a name in OCPF's two columns as the FEC writes one, a suffix after the
given name (`_NAME`). And the functions that read a payment, `ma_spending_category`,
`ma_own_money`, `ma_independent`, `ma_spender_key`, `ma_strip_bank_wording`, `ma_payee_key` and
`ma_person_name` (`spending.register`).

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
  first cycle elected on it (`maps.districts`). 2012 is `district_code_list.zip`, OCPF's list of
  April 2021; 2022 is the API's `districts` of 2026-12-25. Towns (office `Municipal`) are left out:
  their candidates file with the clerk.
"""

import shutil
import zipfile
from collections.abc import Sequence
from datetime import UTC, datetime
from importlib.resources import as_file
from pathlib import Path

import duckdb

from fundlens.states.base import Inputs
from fundlens.states.ma import measures, seats, spending
from fundlens.states.ma.catalogue import BulkZip, files, read_tsv
from fundlens.states.ma.extract import newest_bronze
from fundlens.states.ma.maps import VENDORED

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

# `Hoey, Jr.` and `Robert` are `Hoey, Robert Jr.`, and a name in one column alone is itself.
_SUFFIX = r"[, ]+((?:Jr|Sr)\.?|II|III|IV)$"
_NAME = f"""
CREATE MACRO ocpf_name(last, first) AS nullif(
    concat_ws(
        ', ',
        regexp_replace(last, '{_SUFFIX}', '', 'i'),
        nullif(
            concat_ws(' ', first, nullif(regexp_extract(last, '{_SUFFIX}', 1, 'i'), '')), ''
        )
    ),
    ''
)
"""


def _unzip(inputs: Inputs, file: str, *members: str) -> list[Path]:
    """`members` of the newest bronze zip of `file`, unzipped into the run's directory."""
    key = newest_bronze(inputs.store, inputs.cycle, file)
    if key is None:
        raise FileNotFoundError(f"no {file} in MA {inputs.cycle}'s bronze: run extract first")
    local = inputs.store.download_to(key, inputs.work / f"{file}.zip")
    unzipped = [inputs.work / f"{file}-{member}" for member in members]
    with zipfile.ZipFile(local) as archive:
        for member, path in zip(members, unzipped, strict=True):
            with archive.open(member) as source, path.open("wb") as dest:
                shutil.copyfileobj(source, dest)
    local.unlink()
    return unzipped


def _text(members: Sequence[Path]) -> str:
    """The query for every row of `members`, each value trimmed and a blank one null."""
    rows = " UNION ALL BY NAME ".join(f"SELECT * FROM {read_tsv(path)}" for path in members)
    return f"SELECT nullif(trim(COLUMNS(*)), '') FROM ({rows})"


def register(con: duckdb.DuckDBPyConnection, inputs: Inputs) -> None:
    """Create every table above on the transform's connection."""
    for table, name in _MAPS.items():
        with as_file(VENDORED.joinpath(name)) as path:
            con.execute(
                f"CREATE TABLE {table} AS"
                f" SELECT * FROM read_csv('{path}', header = true, all_varchar = true)"
            )
    year_files = [
        file.name
        for file in files(inputs.cycle, datetime.now(UTC).year)
        if isinstance(file, BulkZip) and "reports.txt" in file.members
    ]
    unzipped = [_unzip(inputs, file, "reports.txt", "report-items.txt") for file in year_files]
    reports = _text([path for path, _ in unzipped])
    con.execute(f"CREATE TABLE ocpf_report AS SELECT *, {_RECENCY} AS recency FROM ({reports})")
    con.execute("CREATE VIEW ocpf_latest_report AS SELECT * FROM ocpf_report WHERE recency = 1")
    con.execute(f"CREATE VIEW ocpf_item AS {_text([path for _, path in unzipped])}")
    con.execute(_NAME)
    spending.register(con)
    filers = _text(_unzip(inputs, "filers", "all_filers.txt"))
    con.execute(f"CREATE TABLE ocpf_filer AS {filers}")
    outside = _unzip(inputs, "outside_spending", "misc-reports.txt", "misc-report-items.txt")
    for view, path in zip(("ocpf_spending_report", "ocpf_spending_item"), outside, strict=True):
        con.execute(f"CREATE VIEW {view} AS {_text([path])}")
    measures.register(con, inputs)
    seats.register(con, inputs)
