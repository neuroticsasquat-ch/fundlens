# Raw electronic filings: what they hold, what reading them costs, and which filing counts

Measured for [NEU-2181](https://linear.app/neuroticsasquatch/issue/NEU-2181) on 2026-12-17, to the
spec `docs/specs/NEU-2181-raw-filings-spike.md`. Every input is FEC's public data. Nothing under
`src/`, `sql/`, `frontend/` or `tests/` changed, no dependency was added, and no fundlens store was
read. The work directory, its downloads and the API key were deleted at the end (§ How to re-run).

| What | Value |
| --- | --- |
| Run | 2026-12-17 11:22–15:31 UTC, `app` container of this worktree's dev stack (14 CPUs, 17.5 GB to Docker), DuckDB 2.0.1, Python 3.13 |
| Box timing (Q11) | 2026-12-17 14:04–14:09 UTC, production's worker (8 CPUs), DuckDB 2.0.1, by the user |
| Code | `main` at `2e45324`; `fec_line` and the orphaned-attribution rule read from `src/fundlens/fec/lines.py` and `sql/silver/04_contribution.sql` at that commit |
| Archive listing | `https://cg-519a459a-0ea3-42c2-b7bc-fa1143481f74.s3-us-gov-west-1.amazonaws.com/?list-type=2&prefix=bulk-downloads/` (anonymous listing), read 2026-12-17 11:20 UTC: 17,273 objects |
| Electronic archive window | 1,446 day zips, 2023-01-01 to 2026-12-16, 39.03 GB, every size checked against the listing. Downloaded from the bucket by key: `www.fec.gov` answered 0-byte bodies for 915 of them under load |
| Paper archive | 2,268 day zips that hold files, 611 MB |
| Format files | `bulk-downloads/electronic/eFilingFormats.zip` (`Last-Modified` 2022-06-02, versions 1 to 8.4) and `bulk-downloads/paper/PaperFormats.zip` (2019-12-06, P1.0 to P3.4) |
| `indiv24.zip` | `https://www.fec.gov/files/bulk-downloads/2024/indiv24.zip`, `Last-Modified: Sun, 13 Dec 2026 21:51:28 GMT`, 4,242,573,133 bytes; read from `itcont.txt` alone |
| `oth24.zip` | `…/2024/oth24.zip`, `Sun, 13 Dec 2026 21:53:58 GMT`, 505,079,488 bytes |
| `cm24.zip` | `…/2024/cm24.zip`, `Thu, 17 Dec 2026 06:40:05 GMT`, 883,375 bytes |
| `committee_summary_2024.csv` | `…/2024/committee_summary_2024.csv`, `Thu, 17 Dec 2026 10:13:51 GMT`, 7,862,627 bytes |
| `oppexp24.zip`, `pas224.zip` | `Sun, 13 Dec 2026 21:54:19` and `21:52:05 GMT`; 67,914,718 and 24,523,584 bytes |
| `independent_expenditure_2024.csv`, `CommunicationCosts_2024.csv`, `ElectioneeringComm_2024.csv` | `Thu, 17 Dec 2026 10:14:12`, `10:12:48`, `10:12:56 GMT`; 19,534,174, 237,322 and 18,370 bytes |
| `lobbyist_bundle.csv` | `…/data.fec.gov/lobbyist_bundle.csv`, `Thu, 17 Dec 2026 10:11:47 GMT`, 350,601 bytes |
| Parsers | fundlens's own reader (below), `fastfec` 0.4.1 (MIT, 2025-09-15), `fecfile` 0.9.1 (Apache-2.0, 2025-05-03), both in a throwaway venv, never in `pyproject.toml` |
| FEC's API | `api.open.fec.gov/v1`, an api.data.gov key at 60 calls an hour, sent as `X-Api-Key` from the shell; 42 calls in all |

## Headline

- **Raw filings are worth reading, electronic first.** They recover what the bulk files drop, for
  every committee: 2,584,765 itemized-line rows ($293.1M) the bulk files leave out of reports they
  hold, and 394 whole reports ($125.9M) they leave out altogether, conduits and two impossible
  reports apart (Q7). With them, 13,385 of 13,671 committees land within 1% of FEC's itemized
  figure, against 11,571 on the bulk rows alone.
- **The adopted parser is fundlens's own reader**, DuckDB over the records split by type with FEC's
  column lists: it equals `fastfec` on every record type's rows and dollars over the race week's
  7,328 filings, at 4.27 GB peak on the box (Q2, Q11). `fecfile` double-counts one filing. No
  dependency is needed. It read the whole window, 246.5 GB unzipped, in 1.03 h on the Mac.
- **Which filing counts: the latest filing of each amendment chain**, the chain followed through the
  header's `FEC-<number>`, paper included (R1). It puts 13,432 of 13,673 committees within 1% of
  `INDV_ITEM_CONTB`. Of the 241 it misses, 144 hold a paper filing neither archive has, 21 are FEC
  adding a superseded report, and 7 are FEC lacking a report the filings hold, the NRCC's
  September among them (Q6). FEC's own most-recent flag agrees with R1 on the 54 superseded filings
  only a coverage-end rule would count, and disagrees on 6 filings a later filing replaced without
  naming them; the reader needs a tie-break for two chains of one committee and coverage end (Q6h).
- **Schedules worth reading: loans (C), debts (D) and Form 3L's bundlers.** 10,313 loans
  ($1.07B original, $719M still owed), 9,384 of them a candidate's; 16,153 debts at their latest
  balance; 502 bundled gifts ($53.2M) by name at 67 committees. The raw rows overstate loans
  5.6 times and debts 5.4 times, because each report restates them (Q5). Form 5's donors are 98.5%
  in `indiv` already, and 2024 has 13 Form 9 donor rows.
- **The filed line and the memo parent replace two inferences.** `fec_line` disagrees with the
  filed line about 11(a)(i) on 17,753 non-memo rows ($242.2M) (Q8). The orphan rule's 1,041
  lines split by their raw parent: 831 ($77.3M) have a non-memo parent the bulk files omit, so the
  rule is right; 40 have their parent in bulk, so it double-counts $56,498.
- **Paper: not the archive.** The paper archive is a Senate archive: 2006–2018 hold over 99% of its
  Schedule A money, and after 2019 it holds almost nothing. It lacks most paper filings since: all 20 sampled of
  the 502 2024 bulk filings found in neither archive are paper filings that docquery serves under
  `/paper/posted/` (Q1, Q9).
- **FEC moved to format 8.5 on 2025-09-02 and published no column lists for it** in the archive.
  Its money records have 8.4's widths, and the 8.4 lists read them with no dollar field failing
  (Q3). A reader needs 8.5's lists before it trusts that.
- **A day's zip is not final.** 141 window days were rewritten more than three days late; they
  hold 1,059 filings numbered after the next day's first, against 2 on the other 1,305 days
  (Q1). An extract must re-download changed days, as it does for bulk files.

## How to re-run

The scripts below run in the `app` container of a dev stack, from the host, through `run.sh`,
which pipes `setup.py`, then the question's script, into Python. Every script writes into
`/data/fundlens/spike` in the container. About 50 GB of downloads and 250 GB of unzipping, one
day at a time; hold 60 GB free. Order: `listing.py`, `q1.py`, `fmt.py`, `fetch.py 20230101
20261216`, `fetchkeys.py`, `fetchbulk.py`, `fetchbulk2.py`, `loadbulk.py` (its second half is
`loadbulk2.py`), the reader over every window day, the paper days and Q10's days, then `build.py`,
`q1x.py`, `q1y.py`, `q6.py`, `q6d.py`, `q4.py`, `q7.py`, `q8.py`, `q3.py`, `q5.py`, `api.py`
(Q6g, with `FEC_API_KEY` set) and `api2.py` (Q5l), `q9.py`, `q10pick.py`, `q10.py`. Q2's race
week and Q11's box run are given with their questions. The API key is read from `FEC_API_KEY`
only; the whole run's work directory, `/data/fundlens/spike`, was deleted afterwards, the key
file with it.

<details><summary><code>run.sh</code></summary>

```sh
#!/bin/sh
# Usage: REPO=<repository root> run.sh qN [extra.py ...]: setup.py, the extras and qN.py into the dev stack's app container.
D=$(cd "$(dirname "$0")" && pwd)
cd "${REPO:?set REPO to the repository root, its dev stack up}"
q=$1; shift
files="$D/setup.py"; for e in "$@"; do files="$files $D/$e"; done
cat $files $D/$q.py | docker compose exec -T app uv run --quiet python - > $D/$q.out 2>&1
echo "EXIT $? $(date -u +%FT%TZ)" >> $D/$q.out
cat $D/$q.out
```

</details>

<details><summary><code>setup.py</code></summary>

```python
import time
from decimal import Decimal

import duckdb

S = "/data/fundlens/spike"
con = duckdb.connect(f"{S}/spike.duckdb")
con.execute(f"SET temp_directory = '{S}/tmpq'; SET memory_limit = '4GB'; SET threads = 4; SET preserve_insertion_order = false")


def show(title: str, sql: str) -> None:
    """Run `sql` and print its result as a Markdown table, with the seconds it took."""
    start = time.monotonic()
    rel = con.sql(sql)
    rows = rel.fetchall()
    print(f"\n**{title}  ({time.monotonic() - start:.0f} s)**\n")
    print("| " + " | ".join(rel.columns) + " |")
    print("|" + "---|" * len(rel.columns))
    plain = [c.lower() in ("filing", "file_num", "version", "versions", "day", "year", "cycle", "amends", "root", "picked")
             or c.lower().endswith(("_id", "_num", "_filing", "_day")) for c in rel.columns]
    for row in rows:
        cells = (
            "" if v is None else str(v) if p or isinstance(v, bool)
            else f"{v:,}" if isinstance(v, int) else f"{v:,.2f}" if isinstance(v, (Decimal, float)) else str(v)
            for v, p in zip(row, plain)
        )
        print("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
```

</details>

### The reader

One script, for one day zip at a time: `reader.py <electronic|paper> <day>...`. It unzips the day,
reads every `.fec` as 50 VARCHAR columns split on FS (`\x1c`), names each record by its first
field, and maps it to a record type by the longest prefix FEC's header workbooks list for the
file's own format version. A line with no separator is a Form 99 letter's free text. A file
with bytes that are not UTF-8 is rewritten from Latin-1 and read again, so no line is lost.
Formats before 6 separate fields with commas and quote text; those files are read as CSV. Each
dollar field is found by name in the workbook, so a version that moves a field still casts.
Per day it writes `filing.parquet` (a row per filing: header, form, committee, report code,
coverage, signing date, the cover's itemized line), `census.parquet` (rows, dollars and failed
casts per filing and form type), `sa.parquet` (Schedule A's join fields) and `target.parquet`
(Schedules C and D, Forms 5, 9 and 13, in full).

<details><summary><code>fmt.py</code></summary>

```python
"""Vendor FEC's column lists: every '* headers*.xlsx' in eFilingFormats.zip, first sheet, into columns.parquet."""
import glob
import re

con.execute("LOAD excel")
rows = []
for f in sorted(glob.glob(f"{S}/fmt/eFilingFormats/FEC_v*/*headers*.xlsx")) + sorted(glob.glob(f"{S}/fmt/paper/Paper_v*/*headers*.xlsx")):
    paper = "/paper/" in f
    rel = con.sql(f"SELECT * FROM read_xlsx('{f}', header = false, all_varchar = true, range = 'A1:IZ300', stop_at_empty = false)")
    n = 0
    for r in rel.fetchall():
        v = [x for x in r]
        while v and v[-1] is None:
            v.pop()
        if len(v) < 3 or v[0] is None or v[1] is None:
            continue
        ver, rec = v[0].strip(), v[1].strip()
        if not re.match(r"^v?[0-9]", ver):
            continue
        for pos, name in enumerate(v[2:], start=1):
            rows.append((f.rsplit('/', 1)[1], ("P" if paper else "") + ver.lstrip("vV"), rec, pos, (name or "").strip()))
        n += 1
    print(f.rsplit("/", 2)[1:], n, "record types")
con.execute("CREATE OR REPLACE TABLE fec_columns (workbook VARCHAR, version VARCHAR, rectype VARCHAR, pos INT, name VARCHAR)")
con.executemany("INSERT INTO fec_columns VALUES (?, ?, ?, ?, ?)", rows)
show("versions in the workbooks", "SELECT version, count(DISTINCT rectype) AS rectypes, max(pos) AS widest, any_value(workbook) AS workbook FROM fec_columns GROUP BY ALL ORDER BY version")
con.execute(f"COPY fec_columns TO '{S}/fec_columns.parquet'")
show("paper cover fields", """SELECT version, rectype, string_agg(pos || ':' || name, ' | ' ORDER BY pos) FROM fec_columns
WHERE version LIKE 'P%' AND rectype IN ('F3X', 'F3', 'F3P') AND (upper(name) SIMILAR TO '.*(REPORT|COVERAGE|11\\(A|17\\(A|ITEMIZED|FORM TYPE|FILER).*')
GROUP BY ALL ORDER BY 1, 2""")
```

</details>

Output, run 2026-12-17T14:12:20Z:
['FEC_v1x', 'v1 e-filing headers .xlsx'] 31 record types
['FEC_v2x', 'v2 e-filing headers .xlsx'] 32 record types
['FEC_v3x', 'v3 e-filing headers .xlsx'] 39 record types
['FEC_v5x', 'v5_0 e-filing headers .xlsx'] 51 record types
['FEC_v5x', 'v5_1 e-filing headers .xlsx'] 51 record types
['FEC_v5x', 'v5_2 e-filing headers .xlsx'] 52 record types
['FEC_v5x', 'v5_3 e-filing headers .xlsx'] 52 record types
['FEC_v6x', 'v6_1 e-filing headers .xlsx'] 53 record types
['FEC_v6x', 'v6_2 e-filing headers .xlsx'] 53 record types
['FEC_v6x', 'v6_3 e-filing headers .xlsx'] 53 record types
['FEC_v6x', 'v6_4 e-filing headers .xlsx'] 52 record types
['FEC_v7x', 'v7 e-filing headers .xlsx'] 49 record types
['FEC_v8x', 'v8 e-filing headers .xlsx'] 48 record types
['FEC_v8x', 'v8.1 e-filing headers .xlsx'] 48 record types
['FEC_v8x', 'v8.2 e-filing headers .xlsx'] 48 record types
['FEC_v8x', 'v8.3 e-filing headers.xlsx'] 48 record types
['FEC_v8x', 'v8.4 e-filing headers.xlsx'] 48 record types
['Paper_v1', 'v1.0 paper headers.xlsx'] 48 record types
['Paper_v2x', 'v2.2 paper headers.xlsx'] 48 record types
['Paper_v2x', 'v2.3 paper headers.xlsx'] 48 record types
['Paper_v2x', 'v2.4 paper headers.xlsx'] 48 record types
['Paper_v2x', 'v2.6 paper headers.xlsx'] 45 record types
['Paper_v3x', 'v3.0 paper headers.xlsx'] 46 record types
['Paper_v3x', 'v3.1 paper headers.xlsx'] 46 record types
['Paper_v3x', 'v3.2 paper headers.xlsx'] 46 record types
['Paper_v3x', 'v3.3 paper headers.xlsx'] 46 record types
['Paper_v3x', 'v3.4 paper headers.xlsx'] 49 record types

**versions in the workbooks  (0 s)**

| version | rectypes | widest | workbook |
|---|---|---|---|
| 1 | 31 | 198 | v1 e-filing headers .xlsx |
| 2 | 32 | 198 | v2 e-filing headers .xlsx |
| 3 | 39 | 198 | v3 e-filing headers .xlsx |
| 5.0 | 51 | 198 | v5_0 e-filing headers .xlsx |
| 5.1 | 51 | 198 | v5_1 e-filing headers .xlsx |
| 5.2 | 52 | 198 | v5_2 e-filing headers .xlsx |
| 5.3 | 52 | 198 | v5_3 e-filing headers .xlsx |
| 6.1 | 53 | 202 | v6_1 e-filing headers .xlsx |
| 6.2 | 53 | 202 | v6_2 e-filing headers .xlsx |
| 6.3 | 53 | 202 | v6_3 e-filing headers .xlsx |
| 6.4 | 51 | 202 | v6_4 e-filing headers .xlsx |
| 7.0 | 49 | 206 | v7 e-filing headers .xlsx |
| 8.0 | 48 | 206 | v8 e-filing headers .xlsx |
| 8.1 | 48 | 206 | v8.1 e-filing headers .xlsx |
| 8.2 | 48 | 206 | v8.2 e-filing headers .xlsx |
| 8.3 | 48 | 206 | v8.3 e-filing headers.xlsx |
| 8.4 | 48 | 206 | v8.4 e-filing headers.xlsx |
| P1.0 | 48 | 123 | v1.0 paper headers.xlsx |
| P2.2 | 48 | 123 | v2.2 paper headers.xlsx |
| P2.3 | 48 | 123 | v2.3 paper headers.xlsx |
| P2.4 | 48 | 123 | v2.4 paper headers.xlsx |
| P2.6 | 45 | 123 | v2.6 paper headers.xlsx |
| P3.0 | 46 | 123 | v3.0 paper headers.xlsx |
| P3.1 | 46 | 123 | v3.1 paper headers.xlsx |
| P3.2 | 46 | 208 | v3.2 paper headers.xlsx |
| P3.3 | 46 | 208 | v3.3 paper headers.xlsx |
| P3.4 | 49 | 208 | v3.4 paper headers.xlsx |

**paper cover fields  (0 s)**

| version | rectype | string_agg(((pos || ':') || "name"), ' | ' ORDER BY pos) |
|---|---|---|
| P1.0 | F3 | 1:1-F3 + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 12:12-4(a) => (c) REPORT CODE \| 15:15-5 COVERAGE FROM DATE \| 16:16-5 COVERAGE THROUGH DATE \| 32:32-11 (a) (i) Individuals Itemized \| 33:33-11 (a) (ii) Individuals Unitemized \| 63:63-11 (a) (i) Individuals Itemized \| 64:64-11 (a) (ii) Individuals Unitemized \| 88:88-23 Cash Beginning Reporting Period \| 99:99-J30 or D31 F3Z-1 REPORT CODE |
| P1.0 | F3X | 1:1-F3X + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 10:10-4 (a) => (d) REPORT CODE \| 13:13-5 COVERAGE FROM DATE \| 14:14-5 COVERAGE THROUGH DATE \| 29:29-11 (a) (i) Itemized \| 30:30-11 (a) (ii) Unitemized \| 79:79-11 (a) (i) Itemized \| 80:80-11 (a) (ii) Unitemized |
| P2.2 | F3 | 1:1-F3 + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 12:12-4(a) => (c) REPORT CODE \| 15:15-5 COVERAGE FROM DATE \| 16:16-5 COVERAGE THROUGH DATE \| 32:32-11 (a) (i) Individuals Itemized \| 33:33-11 (a) (ii) Individuals Unitemized \| 63:63-11 (a) (i) Individuals Itemized \| 64:64-11 (a) (ii) Individuals Unitemized \| 88:88-23 Cash Beginning Reporting Period \| 99:99-J30 or D31 F3Z-1 REPORT CODE |
| P2.2 | F3X | 1:1-F3X + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 10:10-4 (a) => (d) REPORT CODE \| 13:13-5 COVERAGE FROM DATE \| 14:14-5 COVERAGE THROUGH DATE \| 29:29-11 (a) (i) Itemized \| 30:30-11 (a) (ii) Unitemized \| 79:79-11 (a) (i) Itemized \| 80:80-11 (a) (ii) Unitemized |
| P2.3 | F3 | 1:1-F3 + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 12:12-4(a) => (c) REPORT CODE \| 15:15-5 COVERAGE FROM DATE \| 16:16-5 COVERAGE THROUGH DATE \| 32:32-11 (a) (i) Individuals Itemized \| 33:33-11 (a) (ii) Individuals Unitemized \| 63:63-11 (a) (i) Individuals Itemized \| 64:64-11 (a) (ii) Individuals Unitemized \| 88:88-23 Cash Beginning Reporting Period \| 99:99-J30 or D31 F3Z-1 REPORT CODE |
| P2.3 | F3X | 1:1-F3X + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 10:10-4 (a) => (d) REPORT CODE \| 13:13-5 COVERAGE FROM DATE \| 14:14-5 COVERAGE THROUGH DATE \| 29:29-11 (a) (i) Itemized \| 30:30-11 (a) (ii) Unitemized \| 79:79-11 (a) (i) Itemized \| 80:80-11 (a) (ii) Unitemized |
| P2.4 | F3 | 1:1-F3 + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 12:12-4(a) => (c) REPORT CODE \| 15:15-5 COVERAGE FROM DATE \| 16:16-5 COVERAGE THROUGH DATE \| 32:32-11 (a) (i) Individuals Itemized \| 33:33-11 (a) (ii) Individuals Unitemized \| 63:63-11 (a) (i) Individuals Itemized \| 64:64-11 (a) (ii) Individuals Unitemized \| 88:88-23 Cash Beginning Reporting Period \| 99:99-J30 or D31 F3Z-1 REPORT CODE |
| P2.4 | F3X | 1:1-F3X + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 10:10-4 (a) => (d) REPORT CODE \| 13:13-5 COVERAGE FROM DATE \| 14:14-5 COVERAGE THROUGH DATE \| 29:29-11 (a) (i) Itemized \| 30:30-11 (a) (ii) Unitemized \| 79:79-11 (a) (i) Itemized \| 80:80-11 (a) (ii) Unitemized |
| P2.6 | F3 | 1:1-F3 + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 12:12-4(a) => (c) REPORT CODE \| 15:15-5 COVERAGE FROM DATE \| 16:16-5 COVERAGE THROUGH DATE \| 32:32-11 (a) (i) Individuals Itemized \| 33:33-11 (a) (ii) Individuals Unitemized \| 63:63-11 (a) (i) Individuals Itemized \| 64:64-11 (a) (ii) Individuals Unitemized \| 88:88-23 Cash Beginning Reporting Period |
| P2.6 | F3X | 1:1-F3X + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 10:10-4 (a) => (d) REPORT CODE \| 13:13-5 COVERAGE FROM DATE \| 14:14-5 COVERAGE THROUGH DATE \| 29:29-11 (a) (i) Itemized \| 30:30-11 (a) (ii) Unitemized \| 79:79-11 (a) (i) Itemized \| 80:80-11 (a) (ii) Unitemized |
| P3.0 | F3 | 1:1-F3 + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 12:12-4(a) => (c) REPORT CODE \| 15:15-5 COVERAGE FROM DATE \| 16:16-5 COVERAGE THROUGH DATE \| 32:32-11 (a) (i) Individuals Itemized \| 33:33-11 (a) (ii) Individuals Unitemized \| 63:63-11 (a) (i) Individuals Itemized \| 64:64-11 (a) (ii) Individuals Unitemized \| 88:88-23 Cash Beginning Reporting Period |
| P3.0 | F3X | 1:1-F3X + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 10:10-4 (a) => (d) REPORT CODE \| 13:13-5 COVERAGE FROM DATE \| 14:14-5 COVERAGE THROUGH DATE \| 29:29-11 (a) (i) Itemized \| 30:30-11 (a) (ii) Unitemized \| 79:79-11 (a) (i) Itemized \| 80:80-11 (a) (ii) Unitemized |
| P3.1 | F3 | 1:1-F3 + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 12:12-4(a) => (c) REPORT CODE \| 15:15-5 COVERAGE FROM DATE \| 16:16-5 COVERAGE THROUGH DATE \| 32:32-11 (a) (i) Individuals Itemized \| 33:33-11 (a) (ii) Individuals Unitemized \| 63:63-11 (a) (i) Individuals Itemized \| 64:64-11 (a) (ii) Individuals Unitemized \| 88:88-23 Cash Beginning Reporting Period |
| P3.1 | F3X | 1:1-F3X + 3 FORM TYPE \| 2:2-2 FILER FEC COMMITTEE ID \| 10:10-4 (a) => (d) REPORT CODE \| 13:13-5 COVERAGE FROM DATE \| 14:14-5 COVERAGE THROUGH DATE \| 29:29-11 (a) (i) Itemized \| 30:30-11 (a) (ii) Unitemized \| 79:79-11 (a) (i) Itemized \| 80:80-11 (a) (ii) Unitemized |
| P3.2 | F3 | 1:1 - F3 + 3 FORM TYPE \| 2:2 - 2 FILER FEC COMMITTEE ID \| 12:12 - 4(a) => (c) REPORT CODE \| 15:15 - 5 COVERAGE FROM DATE \| 16:16 - 5 COVERAGE THROUGH DATE \| 32:32 - 11 (a) (i) Individuals Itemized \| 33:33 - 11 (a) (ii) Individuals Unitemized \| 63:63 - 11 (a) (i) Individuals Itemized \| 64:64 - 11 (a) (ii) Individuals Unitemized \| 88:88 - 23 Cash Beginning Reporting Period |
| P3.2 | F3P | 1:1 -  FORM TYPE \| 2:2 -  FILER COMMITTEE ID NUMBER \| 12:12 -  REPORT CODE \| 15:15 -  COVERAGE FROM DATE \| 16:16 -  COVERAGE THROUGH DATE \| 34:34 -  17(a.i) Individuals Itemized \| 35:35 -  17(a.ii) Individuals Unitemized \| 36:36 -  17(a.iii) Individual Contribution Total \| 121:122 -  17(a.i) Individuals Itemized \| 122:123 -  17(a.ii) Individuals Unitemized \| 123:124 -  17(a.iii) Individual Contribution Total |
| P3.2 | F3X | 1:1 - F3X + 3 FORM TYPE \| 2:2 - 2 FILER FEC COMMITTEE ID \| 10:10 - 4 (a) => (d) REPORT CODE \| 13:13 - 5 COVERAGE FROM DATE \| 14:14 - 5 COVERAGE THROUGH DATE \| 29:29 - 11 (a) (i) Itemized \| 30:30 - 11 (a) (ii) Unitemized \| 79:79 - 11 (a) (i) Itemized \| 80:80 - 11 (a) (ii) Unitemized |
| P3.3 | F3 | 1:1 - F3 + 3 FORM TYPE \| 2:2 - 2 FILER FEC COMMITTEE ID \| 12:12 - 4(a) => (c) REPORT CODE \| 15:15 - 5 COVERAGE FROM DATE \| 16:16 - 5 COVERAGE THROUGH DATE \| 32:32 - 11 (a) (i) Individuals Itemized \| 33:33 - 11 (a) (ii) Individuals Unitemized \| 63:63 - 11 (a) (i) Individuals Itemized \| 64:64 - 11 (a) (ii) Individuals Unitemized \| 88:88 - 23 Cash Beginning Reporting Period |
| P3.3 | F3P | 1:1 -  FORM TYPE \| 2:2 -  FILER COMMITTEE ID NUMBER \| 12:12 -  REPORT CODE \| 15:15 -  COVERAGE FROM DATE \| 16:16 -  COVERAGE THROUGH DATE \| 34:34 -  17(a.i) Individuals Itemized \| 35:35 -  17(a.ii) Individuals Unitemized \| 36:36 -  17(a.iii) Individual Contribution Total \| 121:122 -  17(a.i) Individuals Itemized \| 122:123 -  17(a.ii) Individuals Unitemized \| 123:124 -  17(a.iii) Individual Contribution Total |
| P3.3 | F3X | 1:1 - F3X + 3 FORM TYPE \| 2:2 - 2 FILER FEC COMMITTEE ID \| 10:10 - 4 (a) => (d) REPORT CODE \| 13:13 - 5 COVERAGE FROM DATE \| 14:14 - 5 COVERAGE THROUGH DATE \| 29:29 - 11 (a) (i) Itemized \| 30:30 - 11 (a) (ii) Unitemized \| 79:79 - 11 (a) (i) Itemized \| 80:80 - 11 (a) (ii) Unitemized |
| P3.4 | F3 | 1:1 - F3 + 3 FORM TYPE \| 2:2 - 2 FILER FEC COMMITTEE ID \| 12:12 - 4(a) => (c) REPORT CODE \| 15:15 - 5 COVERAGE FROM DATE \| 16:16 - 5 COVERAGE THROUGH DATE \| 32:32 - 11 (a) (i) Individuals Itemized \| 33:33 - 11 (a) (ii) Individuals Unitemized \| 63:63 - 11 (a) (i) Individuals Itemized \| 64:64 - 11 (a) (ii) Individuals Unitemized \| 88:88 - 23 Cash Beginning Reporting Period |
| P3.4 | F3P | 1:1 -  FORM TYPE \| 2:2 -  FILER COMMITTEE ID NUMBER \| 12:12 -  REPORT CODE \| 15:15 -  COVERAGE FROM DATE \| 16:16 -  COVERAGE THROUGH DATE \| 34:34 -  17(a.i) Individuals Itemized \| 35:35 -  17(a.ii) Individuals Unitemized \| 36:36 -  17(a.iii) Individual Contribution Total \| 121:122 -  17(a.i) Individuals Itemized \| 122:123 -  17(a.ii) Individuals Unitemized \| 123:124 -  17(a.iii) Individual Contribution Total |
| P3.4 | F3X | 1:1 - F3X + 3 FORM TYPE \| 2:2 - 2 FILER FEC COMMITTEE ID \| 10:10 - 4 (a) => (d) REPORT CODE \| 13:13 - 5 COVERAGE FROM DATE \| 14:14 - 5 COVERAGE THROUGH DATE \| 29:29 - 11 (a) (i) Itemized \| 30:30 - 11 (a) (ii) Unitemized \| 79:79 - 11 (a) (i) Itemized \| 80:80 - 11 (a) (ii) Unitemized |

<details><summary><code>reader.py</code></summary>

```python
"""fundlens's own .fec reader for the spike: reader.py <kind> <yyyymmdd> [...]. Day zip -> Parquet.

A raw filing is FS-delimited text (format 6 on; commas before), one record per line, its first field
the record's form type. DuckDB reads every line as 50 text columns, a record's type picks its column
list from FEC's own header workbooks (fec_columns, vendored by fmt.py), and four tables are written
per day: filing (HDR + cover), census (rows and dollars per filing and form type), sa (the Schedule A
fields the joins need) and target (every field of the named schedules' records).
"""
import os
import resource
import shutil
import sys
import time
import zipfile

import duckdb

S = os.environ.get("SPIKE_DIR", "/data/fundlens/spike")
COVER = ("F1", "F1M", "F2", "F3", "F3X", "F3P", "F3L", "F4", "F5", "F6", "F7", "F9", "F13", "F24", "F99")
# The field holding each record type's dollars, by the name FEC's workbook gives it.
AMOUNT = {  # a regex on the field's name, its "21-" or "21 - " prefix removed: electronic name|paper name
    "SA": "^(CONTRIBUTION AMOUNT|AMOUNT RECEIVED)", "SB": "^(EXPENDITURE AMOUNT|AMOUNT OF DISBURSEMENT)",
    "SC": "^(LOAN AMOUNT|ORIG\\. AMT OF LOAN)", "SC1": "^(LOAN AMOUNT|AMT OF LOAN)",
    "SC2": "^(GUARANTEED AMOUNT|AMOUNT GUARANTEED)", "SD": "^BALANCE AT CLOSE",
    "SE": "^(EXPENDITURE AMOUNT|AMOUNT)$", "SF": "^(EXPENDITURE AMOUNT|AMOUNT)$",
    "SH3": "^TOTAL AMOUNT TRANSFERRED", "SH4": "^(TOTAL FED-NONFED AMOUNT|TOTAL AMOUNT)$",
    "SH5": "^TOTAL AMOUNT TRANSFERRED", "SH6": "^(TOTAL FED-LEVIN AMOUNT|TOTAL AMOUNT)$",
    "SL": "^3\\.? TOTAL RECEIPTS", "F56": "^(CONTRIBUTION AMOUNT|AMOUNT)$", "F57": "^(EXPENDITURE AMOUNT|AMOUNT)$",
    "F65": "^(CONTRIBUTION AMOUNT|AMOUNT)$", "F76": "^(COMMUNICATION COST|COST OF COMMUNICATION)",
    "F92": "^AMOUNT RECEIVED", "F93": "^(EXPENDITURE AMOUNT|AMOUNT OF DISBURSEMENT)",
    "F132": "^(DONATION AMOUNT|AMOUNT RECEIVED)", "F133": "^(REFUND AMOUNT|AMOUNT OF EXPENDITURE)"}
TARGET = ("SC", "SC1", "SC2", "SD", "F56", "F57", "F91", "F92", "F93", "F94")
N = 50
COLS = "{" + ", ".join(f"'c{i}': 'VARCHAR'" for i in range(1, N + 1)) + "}"
C = ", ".join(f"c{i}" for i in range(1, N + 1))


def parse_day(con: duckdb.DuckDBPyConnection, kind: str, day: str) -> dict:
    t0 = time.monotonic()
    x = f"{S}/x/{kind}/{day}"
    out = f"{S}/out/{kind}/{day}"
    shutil.rmtree(x, ignore_errors=True)
    os.makedirs(x)
    os.makedirs(out, exist_ok=True)
    with zipfile.ZipFile(f"{S}/zips/{kind}/{day}.zip") as zf:
        zf.extractall(x)
    # Formats before 6 separate fields with commas, quoting text: move those files apart, read them as CSV.
    comma = 0
    for d, _, fs in list(os.walk(x)):
        for f in fs:
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                head = fh.read(400)
            if b"\x1c" not in head and b"," in head:
                os.makedirs(f"{x}/_comma", exist_ok=True)
                os.replace(p, f"{x}/_comma/{f}")
                comma += 1
    files = sum(len(f) for _, _, f in os.walk(x))
    unzipped = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(x) for f in fs)
    t1 = time.monotonic()
    delim = "chr(28)" if kind == "electronic" else "chr(28)"
    read = f"""
    CREATE OR REPLACE TEMP TABLE rec AS
    SELECT CAST(regexp_extract(filename, '([0-9]+)\\.fec$', 1) AS BIGINT) AS filing,
        -- A line with no separator is free text, a Form 99 letter's lines between [BEGINTEXT] and [ENDTEXT].
        CASE WHEN c2 IS NULL THEN '(TEXT LINE)'
            WHEN regexp_matches(upper(trim(c1, '" ')), '^H[1-6]') THEN 'S' || upper(trim(c1, '" ')) ELSE upper(trim(c1, '" ')) END AS t,
        {C}
    FROM read_csv({{files}}, delim = {{delim}}, quote = {{quote}}, escape = {{quote}}, header = false, auto_detect = false,
        columns = {COLS}, null_padding = true, strict_mode = false, filename = true{{extra}})"""
    fs_files = [os.path.join(d, f) for d, _, fs in os.walk(x) for f in fs if "/_comma" not in d]
    parts = []
    if fs_files:
        parts.append(read.replace("{files}", "[" + ", ".join(f"'{p}'" for p in fs_files) + "]").replace("{delim}", "chr(28)").replace("{quote}", "''"))
    if comma:
        parts.append(read.replace("{files}", f"'{x}/_comma/*.fec'").replace("{delim}", "','").replace("{quote}", "'\"'").replace(
            "CREATE OR REPLACE TEMP TABLE rec AS", "INSERT INTO rec"))
    if not fs_files:
        con.execute(f"CREATE OR REPLACE TEMP TABLE rec (filing BIGINT, t VARCHAR, {', '.join(f'c{i} VARCHAR' for i in range(1, N + 1))})")
    rejected = 0
    for read in parts:
     try:
         con.execute(read.replace("{extra}", ""))
     except duckdb.InvalidInputException:
         # A file with bytes that are not UTF-8: find each such file and rewrite it from Latin-1, then read again.
         con.execute("DROP TABLE IF EXISTS reject_errors; DROP TABLE IF EXISTS reject_scans")
         con.execute(read.replace("{extra}", ", ignore_errors = true, store_rejects = true"))
         bad = [r[0] for r in con.execute(
             "SELECT DISTINCT f.file_path FROM reject_errors e JOIN reject_scans f USING (scan_id, file_id)").fetchall()]
         rejected = con.execute("SELECT count(*) FROM reject_errors").fetchall()[0][0]
         for path in bad:
             with open(path, "rb") as f:
                 data = f.read()
             with open(path, "w", encoding="utf-8") as f:
                 f.write(data.decode("latin-1"))
         print(f"  {rejected} lines not UTF-8 in {len(bad)} files, rewritten from Latin-1", flush=True)
         con.execute(read.replace("{extra}", ""))
    # Each file's version (HDR field 3), then each distinct form type's record type in that version:
    # the longest record type in FEC's workbook that the form type starts with.
    con.execute("""
    CREATE OR REPLACE TEMP TABLE hdr AS
    -- Electronic: HDR, FEC, version. Paper: HDR, version (P1.0 to P3.4), vendor. Some paper vendors quote every field.
    SELECT filing, any_value(trim(CASE WHEN regexp_matches(trim(c2, '" '), '^P[0-9]') THEN c2 ELSE c3 END, '" ')) AS version,
        any_value(c4) AS soft_name, any_value(c5) AS soft_ver,
        any_value(c6) AS rpt_id, any_value(c7) AS rpt_num, count(*) AS hdr_rows
    FROM rec WHERE t = 'HDR' GROUP BY filing""")
    con.execute("""
    CREATE OR REPLACE TEMP TABLE vt AS
    WITH d AS (SELECT DISTINCT coalesce(h.version, '?') AS version, r.t FROM rec r LEFT JOIN hdr h USING (filing)),
    v AS (SELECT DISTINCT version AS wb FROM fec_columns),
    dv AS (SELECT d.*, (SELECT max(wb) FROM v WHERE wb <= d.version AND left(wb, 1) = left(d.version, 1)) AS wb FROM d)
    SELECT dv.version, dv.t, dv.wb,
        (SELECT rectype FROM (SELECT DISTINCT rectype FROM fec_columns WHERE version = dv.wb)
         WHERE starts_with(dv.t, rectype) ORDER BY length(rectype) DESC LIMIT 1) AS sheet
    FROM dv""")
    amount_rows = []
    for (wb, sheet) in con.execute("SELECT DISTINCT wb, sheet FROM vt WHERE sheet IS NOT NULL").fetchall():
        if sheet in AMOUNT:
            p = con.execute("""SELECT min(pos) FROM fec_columns WHERE version = ? AND rectype = ?
                AND regexp_matches(regexp_replace(upper(trim(name)), '^[0-9]+ *- *', ''), ?)""",
                            [wb, sheet, AMOUNT[sheet]]).fetchall()[0][0]
            amount_rows.append((wb, sheet, p))
    con.execute("CREATE OR REPLACE TEMP TABLE amt (wb VARCHAR, sheet VARCHAR, pos INT)")
    if amount_rows:
        con.executemany("INSERT INTO amt VALUES (?, ?, ?)", amount_rows)
    amount_case = "CASE a.pos " + " ".join(f"WHEN {i} THEN r.c{i}" for i in range(1, N + 1)) + " END"
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE census AS
    SELECT r.filing, r.t AS form_type, vt.sheet, vt.version, count(*) AS rows,
        sum(try_cast({amount_case} AS DECIMAL(18, 2))) AS amount,
        count(*) FILTER (WHERE {amount_case} IS NOT NULL AND try_cast({amount_case} AS DECIMAL(18, 2)) IS NULL) AS bad_amounts
    FROM rec r LEFT JOIN hdr h USING (filing)
    LEFT JOIN vt ON vt.version = coalesce(h.version, '?') AND vt.t = r.t
    LEFT JOIN amt a ON a.wb = vt.wb AND a.sheet = vt.sheet
    GROUP BY ALL""")
    # Cover fields by name in FEC's column list for the cover's own version: positions differ between
    # electronic and paper layouts (paper's coverage dates and line 11(a)(i) sit one field earlier).
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE covpos AS
    WITH n AS (SELECT version AS wb, rectype AS sheet, pos, upper(regexp_replace(name, '\\s+', ' ', 'g')) AS name
               FROM fec_columns WHERE rectype IN {COVER})
    SELECT wb, sheet,
        min(pos) FILTER (WHERE name LIKE '%REPORT CODE%' OR name LIKE '%REPORT TYPE%') AS p_report,
        min(pos) FILTER (WHERE name LIKE '%COVERAGE FROM%') AS p_from,
        min(pos) FILTER (WHERE name LIKE '%COVERAGE THROUGH%' OR name LIKE '%(COVERAGE TO)%') AS p_through,
        min(pos) FILTER (WHERE name LIKE '%DATE SIGNED%') AS p_signed,
        min(pos) FILTER (WHERE (name LIKE '%11 (A) (I)%ITEMIZED%' OR name LIKE '%11(A)I ITEMIZED%'
                                OR name LIKE '%11(A I.)%' OR name LIKE '%17(A.I)%' OR name LIKE '%17 (A) (I)%')
                         AND (sheet <> 'F3P' OR name LIKE '%17%')) AS p_item,
        min(pos) FILTER (WHERE regexp_matches(name, '6\\(C\\) TOTAL RECEIPTS|^[0-9]+ ?- ?7\\.? TOTAL RECEIPTS')) AS p_receipts
    FROM n GROUP BY ALL""")
    def pick(p: str) -> str:
        return "CASE cp." + p + " " + " ".join(f"WHEN {i} THEN c.c{i}" for i in range(1, N + 1)) + " END"
    con.execute(f"""
    COPY (SELECT '{day}' AS day, h.*, c.t AS form, c.c2 AS committee_id,
        {pick('p_report')} AS report_code, {pick('p_from')} AS cvg_from, {pick('p_through')} AS cvg_through,
        {pick('p_signed')} AS date_signed,
        try_cast({pick('p_item')} AS DECIMAL(18, 2)) AS line_itemized, {pick('p_item')} AS line_itemized_raw,
        try_cast({pick('p_receipts')} AS DECIMAL(18, 2)) AS total_receipts, cnt.covers
    FROM hdr h
    LEFT JOIN (SELECT r.filing, count(*) AS covers FROM rec r JOIN hdr USING (filing) JOIN vt ON vt.version = hdr.version AND vt.t = r.t
               WHERE vt.sheet IN {COVER} GROUP BY r.filing) cnt USING (filing)
    LEFT JOIN (SELECT r.* FROM rec r JOIN hdr USING (filing) JOIN vt ON vt.version = hdr.version AND vt.t = r.t
               WHERE vt.sheet IN {COVER} QUALIFY row_number() OVER (PARTITION BY r.filing ORDER BY r.t) = 1) c USING (filing)
    LEFT JOIN vt ON vt.version = h.version AND vt.t = c.t
    LEFT JOIN covpos cp ON cp.wb = vt.wb AND cp.sheet = vt.sheet
    ) TO '{out}/filing.parquet'""")
    con.execute(f"COPY (SELECT '{day}' AS day, * FROM census) TO '{out}/census.parquet'")
    if kind == "electronic":
      con.execute(f"""
    COPY (SELECT r.filing, r.t AS line, c3 AS tran_id, c4 AS back_ref, c5 AS back_ref_sched, c6 AS entity,
        coalesce(c7, nullif(concat_ws(', ', c8, c9), '')) AS name, c15 AS city, c16 AS state, c17 AS zip, c20 AS date,
        c21 AS amount, c24 AS employer, c25 AS occupation, c26 AS donor_cmte, c37 AS conduit, c43 AS memo_code, c44 AS memo_text
    FROM rec r JOIN vt ON vt.t = r.t AND vt.sheet = 'SA' JOIN hdr h ON h.filing = r.filing AND h.version = vt.version
    ) TO '{out}/sa.parquet' (COMPRESSION zstd)""")
      con.execute(f"""
    COPY (SELECT r.filing, vt.sheet, vt.version, r.t, {", ".join(f"r.c{i}" for i in range(2, N + 1))}
    FROM rec r JOIN hdr h USING (filing) JOIN vt ON vt.version = h.version AND vt.t = r.t
    WHERE vt.sheet IN {TARGET} OR r.t LIKE 'SA3L%') TO '{out}/target.parquet' (COMPRESSION zstd)""")
    stats = con.execute("SELECT count(*), count(DISTINCT filing) FROM rec").fetchall()[0]
    con.execute("DROP TABLE rec")
    shutil.rmtree(x)
    t2 = time.monotonic()
    return {"day": day, "files": files, "unzipped_gb": round(unzipped / 1e9, 2), "records": stats[0],
            "filings": stats[1], "latin1_lines": rejected, "comma_files": comma, "unzip_s": round(t1 - t0, 1), "parse_s": round(t2 - t1, 1),
            "max_rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2)}


if __name__ == "__main__":
    kind, days = sys.argv[1], sys.argv[2:]
    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{S}/tmp'; SET memory_limit = '{os.environ.get('MEM', '8GB')}'; "
                f"SET threads = {os.environ.get('THREADS', '12')}; SET preserve_insertion_order = false")
    con.execute(f"CREATE TABLE fec_columns AS FROM '{S}/fec_columns.parquet'")
    for day in days:
        if os.path.exists(f"{S}/out/{kind}/{day}/target.parquet") and not os.environ.get("FORCE"):
            continue
        cpu0 = time.process_time()
        r = parse_day(con, kind, day)
        r["cpu_s"] = round(time.process_time() - cpu0, 1)
        print(r, flush=True)
```

</details>

## Q1. The archive

<details><summary><code>listing.py</code></summary>

```python
"""List FEC's bulk-download bucket under electronic/ and paper/ into listing.parquet."""
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import duckdb

BUCKET = "https://cg-519a459a-0ea3-42c2-b7bc-fa1143481f74.s3-us-gov-west-1.amazonaws.com/"
NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
out = sys.argv[1] if len(sys.argv) > 1 else "/data/fundlens/spike/listing.parquet"
rows: list[tuple[str, int, str]] = []
for prefix in ("bulk-downloads/electronic/", "bulk-downloads/paper/"):
    token = None
    while True:
        q = {"list-type": "2", "prefix": prefix}
        if token:
            q["continuation-token"] = token
        with urllib.request.urlopen(BUCKET + "?" + urllib.parse.urlencode(q), timeout=60) as r:
            root = ET.fromstring(r.read())
        for c in root.findall("s3:Contents", NS):
            rows.append((c.findtext("s3:Key", namespaces=NS), int(c.findtext("s3:Size", namespaces=NS)),
                         c.findtext("s3:LastModified", namespaces=NS)))
        if root.findtext("s3:IsTruncated", namespaces=NS) != "true":
            break
        token = root.findtext("s3:NextContinuationToken", namespaces=NS)
con = duckdb.connect()
con.execute("CREATE TABLE listing (key VARCHAR, size BIGINT, last_modified TIMESTAMPTZ)")
con.executemany("INSERT INTO listing VALUES (?, ?, ?)", rows)
con.execute(f"COPY listing TO '{out}'")
print(len(rows), "objects")
```

</details>

<details><summary><code>q1.py</code></summary>

```python
con.sql(f"""CREATE OR REPLACE TABLE listing AS
SELECT *, split_part(key, '/', 2) AS kind,
    try_strptime(regexp_extract(key, '/([0-9]{{8}})(_2)?(\\.nofiles)?\\.zip$', 1), '%Y%m%d')::DATE AS day,
    key LIKE '%.nofiles.zip' AS nofiles
FROM '{S}/listing.parquet'""")
show("Q1a. The two archives: objects, zipped size, first and last day", """
SELECT kind, count(*) AS objects, count(day) AS day_zips, count(*) FILTER (WHERE nofiles) AS nofiles_days,
    round(sum(size) / 1e9, 2) AS gb, min(day) AS first_day, max(day) AS last_day
FROM listing GROUP BY kind ORDER BY kind""")
show("Q1b. By year of the day's date (the 1997–2001 and 2001 range zips under 1997 and 2001)", """
SELECT coalesce(year(day), CASE WHEN key LIKE '%19970620-%' THEN 1997 WHEN key LIKE '%20010201-%' THEN 2001 END) AS year,
    count(*) FILTER (WHERE kind = 'electronic') AS e_objects,
    round(sum(size) FILTER (WHERE kind = 'electronic') / 1e9, 2) AS e_gb,
    count(*) FILTER (WHERE kind = 'paper' AND NOT nofiles) AS p_days_with_files,
    round(sum(size) FILTER (WHERE kind = 'paper') / 1e6, 1) AS p_mb
FROM listing WHERE day IS NOT NULL OR key LIKE '%-20010%' GROUP BY ALL ORDER BY year""")
show("Q1c. Electronic day zips since 2018 rewritten after their day, by how late (Last-Modified minus the day)", """
WITH d AS (SELECT *, datediff('day', day, last_modified::DATE) AS late FROM listing
           WHERE kind = 'electronic' AND day >= '2018-01-01')
SELECT CASE WHEN late <= 3 THEN 'a. 0–3 days' WHEN late <= 30 THEN 'b. 4–30 days'
            WHEN late <= 365 THEN 'c. 31–365 days' ELSE 'd. over a year' END AS last_modified,
    count(*) AS zips, round(sum(size) / 1e9, 2) AS gb
FROM d GROUP BY ALL ORDER BY 1""")
show("Q1d. Rewritten zips (over 3 days late) since 2018, by the month of the rewrite", """
SELECT strftime(last_modified, '%Y-%m') AS rewritten, count(*) AS zips, min(day) AS earliest_day, max(day) AS latest_day,
    round(sum(size) / 1e9, 2) AS gb
FROM listing WHERE kind = 'electronic' AND day >= '2018-01-01' AND datediff('day', day, last_modified::DATE) > 3
GROUP BY ALL ORDER BY 1""")
show("Q1e. The archive window (2023-01-01 on) and the race week", """
SELECT 'window 2023-01-01 on' AS span, count(*) AS zips, round(sum(size) / 1e9, 2) AS gb FROM listing
WHERE kind = 'electronic' AND day >= '2023-01-01'
UNION ALL SELECT 'race week 2024-07-15..21', count(*), round(sum(size) / 1e9, 2) FROM listing
WHERE kind = 'electronic' AND day BETWEEN '2024-07-15' AND '2024-07-21'
UNION ALL SELECT 'all electronic', count(*), round(sum(size) / 1e9, 2) FROM listing WHERE kind = 'electronic'""")
show("Q1f. The ten largest electronic day zips", """
SELECT day, round(size / 1e9, 2) AS gb, last_modified FROM listing WHERE kind = 'electronic' AND day IS NOT NULL
ORDER BY size DESC LIMIT 10""")
```

</details>

Output, run 2026-12-17T15:30:36Z:
**Q1a. The two archives: objects, zipped size, first and last day  (0 s)**

| kind | objects | day_zips | nofiles_days | gb | first_day | last_day |
|---|---|---|---|---|---|---|
| electronic | 9,331 | 9,327 | 0 | 98.24 | 2000-10-15 | 2026-12-16 |
| paper | 7,942 | 7,940 | 5,672 | 0.62 | 2001-07-26 | 2026-12-16 |

**Q1b. By year of the day's date (the 1997–2001 and 2001 range zips under 1997 and 2001)  (0 s)**

| year | e_objects | e_gb | p_days_with_files | p_mb |
|---|---|---|---|---|
| 1997 | 1 | 0.08 | 0 |  |
| 2000 | 1 | 0.00 | 0 |  |
| 2001 | 245 | 0.07 | 0 | 0.00 |
| 2002 | 365 | 0.31 | 0 | 0.00 |
| 2003 | 360 | 0.26 | 0 | 0.00 |
| 2004 | 361 | 0.48 | 0 | 0.00 |
| 2005 | 358 | 0.37 | 7 | 1.80 |
| 2006 | 360 | 0.39 | 99 | 45.20 |
| 2007 | 363 | 0.33 | 67 | 20.80 |
| 2008 | 365 | 0.85 | 109 | 41.10 |
| 2009 | 364 | 0.60 | 79 | 26.80 |
| 2010 | 365 | 0.47 | 129 | 53.30 |
| 2011 | 364 | 0.51 | 88 | 30.30 |
| 2012 | 366 | 1.25 | 134 | 55.00 |
| 2013 | 360 | 1.12 | 97 | 45.10 |
| 2014 | 365 | 0.91 | 147 | 54.30 |
| 2015 | 363 | 0.61 | 106 | 39.60 |
| 2016 | 366 | 3.17 | 216 | 63.40 |
| 2017 | 365 | 3.47 | 301 | 62.70 |
| 2018 | 365 | 3.86 | 307 | 68.60 |
| 2019 | 365 | 1.64 | 133 | 1.30 |
| 2020 | 366 | 16.69 | 4 | 0.10 |
| 2021 | 365 | 10.43 | 11 | 0.10 |
| 2022 | 365 | 11.34 | 18 | 0.10 |
| 2023 | 365 | 2.37 | 16 | 0.10 |
| 2024 | 366 | 14.82 | 69 | 0.50 |
| 2025 | 365 | 5.49 | 94 | 0.80 |
| 2026 | 350 | 16.34 | 37 | 0.20 |

**Q1c. Electronic day zips since 2018 rewritten after their day, by how late (Last-Modified minus the day)  (0 s)**

| last_modified | zips | gb |
|---|---|---|
| a. 0–3 days | 2,769 | 27.13 |
| b. 4–30 days | 17 | 0.10 |
| c. 31–365 days | 36 | 4.63 |
| d. over a year | 450 | 51.14 |

**Q1d. Rewritten zips (over 3 days late) since 2018, by the month of the rewrite  (0 s)**

| rewritten | zips | earliest_day | latest_day | gb |
|---|---|---|---|---|
| 2018-03 | 5 | 2018-02-28 | 2018-03-04 | 0.00 |
| 2020-12 | 3 | 2020-12-22 | 2020-12-25 | 0.05 |
| 2021-07 | 1 | 2018-05-20 | 2018-05-20 | 0.09 |
| 2023-01 | 3 | 2023-01-12 | 2023-01-14 | 0.00 |
| 2023-03 | 3 | 2023-03-14 | 2023-03-16 | 0.03 |
| 2024-04 | 1 | 2024-04-23 | 2024-04-23 | 0.00 |
| 2024-06 | 1 | 2023-12-28 | 2023-12-28 | 0.00 |
| 2024-10 | 5 | 2021-11-21 | 2024-02-29 | 0.15 |
| 2024-11 | 23 | 2018-07-15 | 2024-07-30 | 0.11 |
| 2024-12 | 1 | 2018-04-21 | 2018-04-21 | 0.00 |
| 2025-02 | 9 | 2020-09-25 | 2023-07-27 | 0.21 |
| 2025-03 | 70 | 2018-07-02 | 2024-10-17 | 4.10 |
| 2025-04 | 2 | 2025-04-13 | 2025-04-14 | 0.01 |
| 2025-05 | 200 | 2018-01-25 | 2025-03-21 | 6.42 |
| 2025-06 | 3 | 2023-07-15 | 2025-03-28 | 0.18 |
| 2025-07 | 45 | 2018-04-05 | 2025-01-17 | 9.99 |
| 2026-02 | 16 | 2018-04-15 | 2019-12-20 | 0.86 |
| 2026-03 | 54 | 2020-01-31 | 2025-10-28 | 13.83 |
| 2026-10 | 2 | 2025-10-15 | 2025-10-16 | 0.08 |
| 2026-12 | 56 | 2018-01-31 | 2024-12-06 | 19.75 |

**Q1e. The archive window (2023-01-01 on) and the race week  (0 s)**

| span | zips | gb |
|---|---|---|
| race week 2024-07-15..21 | 7 | 1.67 |
| window 2023-01-01 on | 1,446 | 39.03 |
| all electronic | 9,331 | 98.24 |

**Q1f. The ten largest electronic day zips  (0 s)**

| day | gb | last_modified |
|---|---|---|
| 2022-12-15 | 2.98 | 2026-12-08 11:21:32+00:00 |
| 2026-01-31 | 2.79 | 2026-02-01 00:54:31+00:00 |
| 2020-12-04 | 2.14 | 2026-03-31 03:08:18+00:00 |
| 2024-01-31 | 2.06 | 2026-12-07 20:59:23+00:00 |
| 2024-10-16 | 1.66 | 2026-12-08 12:04:35+00:00 |
| 2020-10-15 | 1.62 | 2025-07-10 04:44:27+00:00 |
| 2026-10-21 | 1.62 | 2026-10-21 23:49:49+00:00 |
| 2021-03-03 | 1.60 | 2026-03-31 02:45:50+00:00 |
| 2022-02-01 | 1.55 | 2026-12-09 15:54:12+00:00 |
| 2025-08-01 | 1.53 | 2025-08-01 23:47:47+00:00 |

The archive starts with one zip for 1997–2001, then a zip per day from 2001-02-01. Paper holds
files on 2,268 days, almost all of them 2005–2019. Q1c counts a rewrite by `Last-Modified`
against the day: 2,769 zips since 2018 were rewritten within three days, normal settling, and 503
later, 450 of them over a year later, 51.14 GB. Rewrites come in bursts (Q1d): 56 zips in
December 2026 alone, back to 2018.

<details><summary><code>fetch.py</code></summary>

```python
"""Download FEC day zips by the listing's keys from FEC's public bucket, checking each size: fetch.py <first> <last> [kind]."""
import concurrent.futures as cf
import os
import sys
import time
import urllib.request

import duckdb

S = os.environ.get("SPIKE_DIR", "/data/fundlens/spike")
BUCKET = "https://cg-519a459a-0ea3-42c2-b7bc-fa1143481f74.s3-us-gov-west-1.amazonaws.com/"
first, last = sys.argv[1].replace("-", ""), sys.argv[2].replace("-", "")
kind = sys.argv[3] if len(sys.argv) > 3 else "electronic"
listing = os.environ.get("LISTING", f"{S}/listing.parquet")
keys = duckdb.sql(f"""SELECT key, size, CAST(last_modified AS VARCHAR) FROM '{listing}'
    WHERE key LIKE 'bulk-downloads/{kind}/%' AND key NOT LIKE '%.nofiles.zip'
    AND regexp_extract(key, '/([0-9]{{8}})(_2)?\\.zip$', 1) BETWEEN '{first}' AND '{last}' ORDER BY key""").fetchall()
os.makedirs(f"{S}/zips/{kind}", exist_ok=True)


def get(row: tuple[str, int, str]) -> tuple[str, int, str]:
    key, size, lm = row
    path = f"{S}/zips/{kind}/{key.rsplit('/', 1)[1]}"
    if os.path.exists(path) and os.path.getsize(path) == size:
        return key, size, "had"
    for attempt in range(6):
        try:
            with urllib.request.urlopen(BUCKET + key, timeout=900) as r, open(path + ".part", "wb") as f:
                while chunk := r.read(1 << 22):
                    f.write(chunk)
            if os.path.getsize(path + ".part") == size:
                os.replace(path + ".part", path)
                return key, size, lm
        except OSError:
            pass
        time.sleep(5 * (attempt + 1))
    return key, -1, "failed"


start = time.monotonic()
with cf.ThreadPoolExecutor(int(os.environ.get("FETCH_THREADS", "6"))) as ex:
    res = list(ex.map(get, keys))
for k, s, lm in res:
    if s < 0:
        print("FAILED", k, flush=True)
print(len(res), "zips", sum(s for _, s, _ in res if s > 0), "bytes", sum(1 for *_, lm in res if lm != "had"), "fetched",
      f"{time.monotonic() - start:.0f} s")
```

</details>

<details><summary><code>fetchkeys.py</code></summary>

```python
"""Download the paper archive's day zips that hold files, by the listing's keys."""
import concurrent.futures as cf
import os
import time
import urllib.request

import duckdb

S = "/data/fundlens/spike"
keys = [r[0] for r in duckdb.sql(f"SELECT key FROM '{S}/listing.parquet' WHERE key LIKE 'bulk-downloads/paper/%' AND key NOT LIKE '%.nofiles.zip' AND regexp_matches(key, '/[0-9]{{8}}\\.zip$')").fetchall()]
os.makedirs(f"{S}/zips/paper", exist_ok=True)
for f in os.listdir(f"{S}/zips/paper"):
    os.remove(f"{S}/zips/paper/{f}")


def get(key: str) -> tuple[str, int]:
    path = f"{S}/zips/paper/{key.rsplit('/', 1)[1]}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen("https://www.fec.gov/files/" + key, timeout=300) as r, open(path, "wb") as f:
                f.write(r.read())
            return key, os.path.getsize(path)
        except OSError:
            time.sleep(3 * (attempt + 1))
    return key, -1


t0 = time.monotonic()
with cf.ThreadPoolExecutor(8) as ex:
    res = list(ex.map(get, keys))
print(len(res), sum(1 for _, s in res if s < 0), "failed", sum(s for _, s in res if s > 0), "bytes", f"{time.monotonic() - t0:.0f} s")
```

</details>

<details><summary><code>fetchbulk.py</code></summary>

```python
import os, urllib.request
S = "/data/fundlens/spike/bulk"
os.makedirs(S, exist_ok=True)
for p in ["2024/indiv24.zip", "2024/oth24.zip", "2024/cm24.zip", "2024/committee_summary_2024.csv"]:
    with urllib.request.urlopen("https://www.fec.gov/files/bulk-downloads/" + p, timeout=1200) as r, open(f"{S}/{p.split('/')[1]}", "wb") as f:
        lm = r.headers.get("Last-Modified")
        while c := r.read(1 << 22):
            f.write(c)
    print(p, os.path.getsize(f"{S}/{p.split('/')[1]}"), lm, flush=True)
```

</details>

<details><summary><code>fetchbulk2.py</code></summary>

```python
import os, urllib.request
S = "/data/fundlens/spike/bulk"
for p in ["files/bulk-downloads/2024/oppexp24.zip", "files/bulk-downloads/2024/pas224.zip",
          "files/bulk-downloads/2024/independent_expenditure_2024.csv", "files/bulk-downloads/2024/CommunicationCosts_2024.csv",
          "files/bulk-downloads/2024/ElectioneeringComm_2024.csv", "files/bulk-downloads/data.fec.gov/lobbyist_bundle.csv",
          "files/bulk-downloads/2024/webk24.zip"]:
    name = p.rsplit("/", 1)[1]
    with urllib.request.urlopen("https://www.fec.gov/" + p, timeout=1200) as r, open(f"{S}/{name}", "wb") as f:
        lm = r.headers.get("Last-Modified")
        while c := r.read(1 << 22):
            f.write(c)
    print(p, os.path.getsize(f"{S}/{name}"), lm, flush=True)
```

</details>

<details><summary><code>loadbulk.py</code></summary>

```python
"""2024's indiv, oth, cm and committee_summary into tables of spike.duckdb (itcont.txt only: indiv24.zip repeats its rows by date)."""
import zipfile

B = f"{S}/bulk"
BULK = ["CMTE_ID", "AMNDT_IND", "RPT_TP", "TRANSACTION_PGI", "IMAGE_NUM", "TRANSACTION_TP", "ENTITY_TP", "NAME",
        "CITY", "STATE", "ZIP_CODE", "EMPLOYER", "OCCUPATION", "TRANSACTION_DT", "TRANSACTION_AMT", "OTHER_ID",
        "TRAN_ID", "FILE_NUM", "MEMO_CD", "MEMO_TEXT", "SUB_ID"]
cols = "{" + ", ".join(f"'{c}': 'VARCHAR'" for c in BULK) + "}"
for name, member in (("indiv", "itcont.txt"), ("oth", "itoth.txt")):
    with zipfile.ZipFile(f"{B}/{name}24.zip") as z:
        print(name, [(i.filename, i.file_size) for i in z.infolist()][:5], flush=True)
        z.extract(member, B)
    con.execute(f"""
    CREATE OR REPLACE TABLE {name} AS
    SELECT * REPLACE (CAST(TRANSACTION_AMT AS DECIMAL(16, 2)) AS TRANSACTION_AMT,
        CAST(FILE_NUM AS BIGINT) AS FILE_NUM, CAST(SUB_ID AS BIGINT) AS SUB_ID)
    FROM read_csv('{B}/{member}', delim = '|', quote = '', escape = '', header = false, auto_detect = false,
        columns = {cols})""")
    print(name, con.execute(f"SELECT count(*), count(DISTINCT SUB_ID) FROM {name}").fetchall(), flush=True)
    import os; os.remove(f"{B}/{member}")
CM = ["CMTE_ID", "CMTE_NM", "TRES_NM", "CMTE_ST1", "CMTE_ST2", "CMTE_CITY", "CMTE_ST", "CMTE_ZIP", "CMTE_DSGN",
      "CMTE_TP", "CMTE_PTY_AFFILIATION", "CMTE_FILING_FREQ", "ORG_TP", "CONNECTED_ORG_NM", "CAND_ID"]
with zipfile.ZipFile(f"{B}/cm24.zip") as z:
    z.extract("cm.txt", B)
cmcols = "{" + ", ".join(f"'{c}': 'VARCHAR'" for c in CM) + "}"
con.execute(f"""CREATE OR REPLACE TABLE cm AS SELECT * FROM read_csv('{B}/cm.txt', delim = '|', quote = '', escape = '',
    header = false, auto_detect = false, columns = {cmcols})""")
con.execute(f"""CREATE OR REPLACE TABLE cs AS
SELECT CMTE_ID AS committee_id, any_value(CMTE_NM) AS name, any_value(CMTE_TP) AS cmte_tp,
    any_value(CAST(INDV_ITEM_CONTB AS DECIMAL(16, 2))) AS item, count(*) AS cs_rows
FROM read_csv('{B}/committee_summary_2024.csv', header = true, all_varchar = true) GROUP BY CMTE_ID""")
print(con.execute("SELECT count(*), count(item) FROM cs").fetchall())
import os
OPP = ["CMTE_ID", "AMNDT_IND", "RPT_YR", "RPT_TP", "IMAGE_NUM", "LINE_NUM", "FORM_TP_CD", "SCHED_TP_CD", "NAME", "CITY",
       "STATE", "ZIP_CODE", "TRANSACTION_DT", "TRANSACTION_AMT", "TRANSACTION_PGI", "PURPOSE", "CATEGORY",
       "CATEGORY_DESC", "MEMO_CD", "MEMO_TEXT", "ENTITY_TP", "SUB_ID", "FILE_NUM", "TRAN_ID", "BACK_REF_TRAN_ID", "TRAIL_X"]
PAS = BULK[:16] + ["CAND_ID"] + BULK[16:]
for name, member, columns in (("oppexp", "oppexp.txt", OPP), ("pas2", "itpas2.txt", PAS)):
    with zipfile.ZipFile(f"{B}/{name}24.zip") as z:
        z.extract(member, B)
    c = "{" + ", ".join(f"'{x}': 'VARCHAR'" for x in columns) + "}"
    con.execute(f"""
    CREATE OR REPLACE TABLE {name} AS
    SELECT * {{EXC}}REPLACE (CAST(TRANSACTION_AMT AS DECIMAL(16, 2)) AS TRANSACTION_AMT,
        CAST(FILE_NUM AS BIGINT) AS FILE_NUM, CAST(SUB_ID AS BIGINT) AS SUB_ID)
    FROM read_csv('{B}/{member}', delim = '|', quote = '', escape = '', header = false, auto_detect = false,
        null_padding = true, columns = {c})""".replace("{EXC}", "EXCLUDE (TRAIL_X) " if "TRAIL_X" in columns else ""))
    print(name, con.execute(f"SELECT count(*), count(DISTINCT SUB_ID) FROM {name}").fetchall(), flush=True)
    os.remove(f"{B}/{member}")
for name, f in (("ie", "independent_expenditure_2024.csv"), ("cc", "CommunicationCosts_2024.csv"),
                ("ec", "ElectioneeringComm_2024.csv"), ("lb", "lobbyist_bundle.csv")):
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM read_csv('{B}/{f}', header = true, all_varchar = true)")
    print(name, con.execute(f"SELECT count(*) FROM {name}").fetchall(), flush=True)
```

</details>

<details><summary><code>loadbulk2.py</code></summary>

```python
import zipfile
B = f"{S}/bulk"
BULK = ["CMTE_ID", "AMNDT_IND", "RPT_TP", "TRANSACTION_PGI", "IMAGE_NUM", "TRANSACTION_TP", "ENTITY_TP", "NAME",
        "CITY", "STATE", "ZIP_CODE", "EMPLOYER", "OCCUPATION", "TRANSACTION_DT", "TRANSACTION_AMT", "OTHER_ID",
        "TRAN_ID", "FILE_NUM", "MEMO_CD", "MEMO_TEXT", "SUB_ID"]
cols = "{" + ", ".join(f"'{c}': 'VARCHAR'" for c in BULK) + "}"
import os
OPP = ["CMTE_ID", "AMNDT_IND", "RPT_YR", "RPT_TP", "IMAGE_NUM", "LINE_NUM", "FORM_TP_CD", "SCHED_TP_CD", "NAME", "CITY",
       "STATE", "ZIP_CODE", "TRANSACTION_DT", "TRANSACTION_AMT", "TRANSACTION_PGI", "PURPOSE", "CATEGORY",
       "CATEGORY_DESC", "MEMO_CD", "MEMO_TEXT", "ENTITY_TP", "SUB_ID", "FILE_NUM", "TRAN_ID", "BACK_REF_TRAN_ID", "TRAIL_X"]
PAS = BULK[:16] + ["CAND_ID"] + BULK[16:]
for name, member, columns in (("oppexp", "oppexp.txt", OPP), ("pas2", "itpas2.txt", PAS)):
    with zipfile.ZipFile(f"{B}/{name}24.zip") as z:
        z.extract(member, B)
    c = "{" + ", ".join(f"'{x}': 'VARCHAR'" for x in columns) + "}"
    con.execute(f"""
    CREATE OR REPLACE TABLE {name} AS
    SELECT * {{EXC}}REPLACE (CAST(TRANSACTION_AMT AS DECIMAL(16, 2)) AS TRANSACTION_AMT,
        CAST(FILE_NUM AS BIGINT) AS FILE_NUM, CAST(SUB_ID AS BIGINT) AS SUB_ID)
    FROM read_csv('{B}/{member}', delim = '|', quote = '', escape = '', header = false, auto_detect = false,
        null_padding = true, columns = {c})""".replace("{EXC}", "EXCLUDE (TRAIL_X) " if "TRAIL_X" in columns else ""))
    print(name, con.execute(f"SELECT count(*), count(DISTINCT SUB_ID) FROM {name}").fetchall(), flush=True)
    os.remove(f"{B}/{member}")
for name, f in (("ie", "independent_expenditure_2024.csv"), ("cc", "CommunicationCosts_2024.csv"),
                ("ec", "ElectioneeringComm_2024.csv"), ("lb", "lobbyist_bundle.csv")):
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM read_csv('{B}/{f}', header = true, all_varchar = true)")
    print(name, con.execute(f"SELECT count(*) FROM {name}").fetchall(), flush=True)
```

</details>

**What a rewritten day changes.** One copy of a day cannot show what it held before, so the
filings on late-rewritten days are compared with the next day's filing numbers: a filing numbered
after the next day's first was added to its day later. That happens 1,059 times on the 141 days
rewritten late, and twice on the 1,305 others. A rewrite adds filings to a past day.

<details><summary><code>build.py</code></summary>

```python
P = f"{S}/out/electronic"
t0 = time.monotonic()
con.execute(f"""
CREATE OR REPLACE TABLE f_all AS
SELECT filing, min(day) AS day, count(DISTINCT day) AS days, list(DISTINCT day ORDER BY day) AS day_list,
    any_value(COLUMNS(* EXCLUDE (filing, day)))
FROM read_parquet('{P}/*/filing.parquet', union_by_name = true) WHERE day >= '20230101' GROUP BY filing""")
con.execute(r"""
CREATE OR REPLACE TABLE f24 AS
SELECT *, CASE WHEN regexp_matches(cvg_through, '^[0-9]{8}$') THEN 'coverage'
               WHEN regexp_matches(date_signed, '^[0-9]{8}$') THEN 'date signed' ELSE 'archive day' END AS cycle_by,
    upper(left(form, 2)) AS f2, regexp_replace(upper(form), '[NAT]$', '') AS family,
    CASE WHEN form ~ '^F3[XPL]?A$|^F[0-9]+A$' OR rpt_id LIKE 'FEC-%' THEN 'amendment'
         WHEN form ~ 'T$' AND form ~ '^F3' THEN 'termination' ELSE 'new' END AS kind,
    try_cast(regexp_extract(rpt_id, '^FEC-([0-9]+)', 1) AS BIGINT) AS amends
FROM f_all
WHERE coalesce(CASE WHEN regexp_matches(cvg_through, '^[0-9]{8}$') THEN cvg_through END,
               CASE WHEN regexp_matches(date_signed, '^[0-9]{8}$') THEN date_signed END, day) BETWEEN '20230101' AND '20241231'""")
# A filing in two zips is read once, from the first day's output (f_all.day), so no row needs de-duplicating.
con.execute("CREATE OR REPLACE TEMP TABLE pick AS SELECT filing, day FROM f24")
con.execute(f"""
CREATE OR REPLACE TABLE census24 AS
SELECT c.* EXCLUDE (day) FROM read_parquet('{P}/*/census.parquet', union_by_name = true) c SEMI JOIN pick USING (filing, day)""")
con.execute(f"""
CREATE OR REPLACE TABLE sa24 AS
SELECT s.* EXCLUDE (filename) REPLACE (try_cast(s.amount AS DECIMAL(16, 2)) AS amount),
    s.amount AS amount_raw, upper(coalesce(s.memo_code, '')) = 'X' AS memo
FROM (SELECT *, regexp_extract(filename, '/([0-9]{{8}}(_2)?)/sa.parquet$', 1) AS day
      FROM read_parquet('{P}/*/sa.parquet', union_by_name = true, filename = true)) s
SEMI JOIN pick USING (filing, day)""")
con.execute(f"""
CREATE OR REPLACE TABLE target24 AS
SELECT t.* EXCLUDE (filename, day) FROM (SELECT *, regexp_extract(filename, '/([0-9]{{8}}(_2)?)/target.parquet$', 1) AS day
      FROM read_parquet('{P}/*/target.parquet', union_by_name = true, filename = true)) t
SEMI JOIN pick USING (filing, day)""")
print(f"build {time.monotonic() - t0:.0f} s", flush=True)
show("Build. Window filings, and those placed in the 2024 cycle", """
SELECT (SELECT count(*) FROM f_all) AS window_filings, (SELECT count(*) FROM f_all WHERE days > 1) AS in_two_or_more_zips,
    (SELECT count(*) FROM f24) AS cycle_2024_filings, (SELECT count(*) FROM sa24) AS sa_rows, (SELECT count(*) FROM target24) AS target_rows""")
show("Build. How each 2024 filing was placed", "SELECT cycle_by, count(*) AS filings FROM f24 GROUP BY 1 ORDER BY 2 DESC")
```

</details>

Output, run 2026-12-17T15:14:51Z:
build 103 s

**Build. Window filings, and those placed in the 2024 cycle  (0 s)**

| window_filings | in_two_or_more_zips | cycle_2024_filings | sa_rows | target_rows |
|---|---|---|---|---|
| 380,974 | 1 | 182,524 | 321,807,965 | 291,922 |

**Build. How each 2024 filing was placed  (0 s)**

| cycle_by | filings |
|---|---|
| coverage | 130,824 |
| archive day | 40,482 |
| date signed | 11,218 |

<details><summary><code>q1x.py</code></summary>

```python
con.execute(f"CREATE OR REPLACE TABLE paper_all AS SELECT filing, min(day) AS day, any_value(form) AS form, any_value(committee_id) AS committee_id FROM read_parquet('{S}/out/paper/*/filing.parquet', union_by_name = true) GROUP BY 1")
con.execute("""CREATE OR REPLACE TABLE bulkfiles AS
SELECT FILE_NUM, any_value(CMTE_ID) AS committee_id, count(*) AS rows, sum(TRANSACTION_AMT) AS amount, min(TRANSACTION_DT) AS a_date, 'indiv' AS src FROM indiv GROUP BY 1
UNION ALL SELECT FILE_NUM, any_value(CMTE_ID), count(*), sum(TRANSACTION_AMT), min(TRANSACTION_DT), 'oth' FROM oth GROUP BY 1""")
show("Q1g. 2024's bulk filings (indiv and oth) by where their FILE_NUM is found", """
WITH b AS (SELECT FILE_NUM, sum(rows) AS rows, sum(amount) AS amount FROM bulkfiles GROUP BY 1)
SELECT CASE WHEN FILE_NUM IN (SELECT filing FROM f_all) THEN 'electronic archive window'
            WHEN FILE_NUM IN (SELECT filing FROM paper_all) THEN 'paper archive'
            WHEN FILE_NUM < 1673789 THEN 'before the window (filed before 2023)'
            ELSE 'neither' END AS found_in, count(*) AS filings, sum(rows) AS rows, sum(amount) AS amount
FROM b GROUP BY 1 ORDER BY 2 DESC""")
show("Q1h. Paper filings in the electronic archive", """SELECT count(*) AS paper_filings_2023_on, count(*) FILTER (WHERE filing IN (SELECT filing FROM f_all)) AS also_in_electronic
FROM paper_all WHERE day >= '20230101'""")
con.execute("""CREATE OR REPLACE TABLE neither AS SELECT FILE_NUM, sum(rows) AS rows, sum(amount) AS amount, any_value(committee_id) AS committee_id FROM bulkfiles
WHERE FILE_NUM >= 1673789 AND FILE_NUM NOT IN (SELECT filing FROM f_all) AND FILE_NUM NOT IN (SELECT filing FROM paper_all) GROUP BY 1""")
con.execute(f"COPY (SELECT FILE_NUM FROM neither WHERE FILE_NUM < 1950000 ORDER BY hash(FILE_NUM) LIMIT 20) TO '{S}/q1_try.csv' (HEADER false)")
show("Q1i. The 'neither' filings by what the bulk rows are", """SELECT FILE_NUM // 50000 * 50000 AS from_num, count(*) AS filings, sum(rows) AS rows, sum(amount) AS amount FROM neither GROUP BY 1 ORDER BY 1""")
```

</details>

Output, run 2026-12-17T15:14:53Z:
**Q1g. 2024's bulk filings (indiv and oth) by where their FILE_NUM is found  (0 s)**

| found_in | filings | rows | amount |
|---|---|---|---|
| electronic archive window | 75,986 | 76,855,614 | 33,047,055,482.00 |
| neither | 502 | 18,579 | 5,421,341.00 |
| paper archive | 449 | 2,775 | 2,244,925.00 |
| before the window (filed before 2023) | 12 | 15 | 107,051.00 |

**Q1h. Paper filings in the electronic archive  (0 s)**

| paper_filings_2023_on | also_in_electronic |
|---|---|
| 2,809 | 0 |

**Q1i. The 'neither' filings by what the bulk rows are  (0 s)**

| from_num | filings | rows | amount |
|---|---|---|---|
| 1650000 | 5 | 7 | 17,271.00 |
| 1700000 | 185 | 1,219 | 1,116,028.00 |
| 1750000 | 123 | 890 | 794,524.00 |
| 1800000 | 5 | 15,253 | 2,781,795.00 |
| 1850000 | 184 | 1,210 | 711,723.00 |

<details><summary><code>q1y.py</code></summary>

```python
con.execute(f"""CREATE OR REPLACE TABLE lm AS SELECT regexp_extract(key, '/([0-9]{{8}})\\.zip$', 1) AS day, size, last_modified,
    date_diff('day', strptime(regexp_extract(key, '/([0-9]{{8}})\\.zip$', 1), '%Y%m%d'), last_modified::DATE) AS days_late
FROM '{S}/listing.parquet' WHERE key LIKE 'bulk-downloads/electronic/%' AND regexp_matches(key, '/[0-9]{{8}}\\.zip$')""")
show("Q1j. Window days rewritten more than three days late: their filings, and filings numbered after the next day's first (added on the rewrite)", """
WITH d AS (SELECT day, min(filing) AS lo, max(filing) AS hi, count(*) AS filings FROM f_all GROUP BY 1),
n AS (SELECT day, lo, hi, filings, lead(lo) OVER (ORDER BY day) AS next_lo FROM d)
SELECT lm.day, lm.days_late, n.filings, n.lo AS first_filing, n.hi AS last_filing,
    (SELECT count(*) FROM f_all f WHERE f.day = lm.day AND f.filing > n.next_lo) AS numbered_after_next_day,
    (SELECT count(*) FROM f_all f WHERE f.day = lm.day AND f.filing IN (SELECT FILE_NUM FROM bulkfiles)) AS in_bulk
FROM lm JOIN n USING (day) WHERE lm.days_late > 3 AND lm.day >= '20230101' ORDER BY lm.days_late DESC LIMIT 12""")
show("Q1k. All window days: filings numbered after the next day's first, by whether the day was rewritten late", """
WITH d AS (SELECT day, min(filing) AS lo FROM f_all GROUP BY 1), n AS (SELECT day, lead(lo) OVER (ORDER BY day) AS next_lo FROM d)
SELECT lm.days_late > 3 AS rewritten_late, count(DISTINCT lm.day) AS days, count(*) AS filings, count(*) FILTER (WHERE f.filing > n.next_lo) AS numbered_after_next_day
FROM f_all f JOIN n USING (day) JOIN lm USING (day) GROUP BY 1""")
```

</details>

Output, run 2026-12-17T15:30:50Z:
**Q1j. Window days rewritten more than three days late: their filings, and filings numbered after the next day's first (added on the rewrite)  (0 s)**

| day | days_late | filings | first_filing | last_filing | numbered_after_next_day | in_bulk |
|---|---|---|---|---|---|---|
| 20230105 | 1,432 | 242 | 1674263 | 1674504 | 0 | 1 |
| 20230106 | 1,431 | 286 | 1674505 | 1674790 | 0 | 2 |
| 20230131 | 1,406 | 3,434 | 1682768 | 1686977 | 1 | 17 |
| 20230201 | 1,405 | 1,006 | 1686203 | 1687211 | 0 | 7 |
| 20230412 | 1,335 | 353 | 1697236 | 1697600 | 0 | 108 |
| 20230413 | 1,335 | 470 | 1697601 | 1698092 | 0 | 160 |
| 20230414 | 1,334 | 1,156 | 1698093 | 1699256 | 0 | 528 |
| 20231015 | 1,150 | 924 | 1730499 | 1731424 | 0 | 447 |
| 20231016 | 1,149 | 538 | 1731425 | 1733071 | 1 | 221 |
| 20230207 | 1,147 | 160 | 1687781 | 1687940 | 0 | 18 |
| 20230208 | 1,146 | 176 | 1687941 | 1688116 | 0 | 16 |
| 20230321 | 1,105 | 178 | 1694534 | 1694716 | 0 | 56 |

**Q1k. All window days: filings numbered after the next day's first, by whether the day was rewritten late  (0 s)**

| rewritten_late | days | filings | numbered_after_next_day |
|---|---|---|---|
| False | 1,305 | 290,277 | 2 |
| True | 141 | 90,697 | 1059 |

**Amendments are in it:** 17,581 of the window's 131,368 cover filings are amendments, each naming
the filing it amends (Q6c). **No paper filing is in the electronic archive** (Q1h). Of 2024's
bulk filings, 75,986 are in the window, 449 in the paper archive, 12 filed before the window, and
502 in neither (Q1g). Twenty of those 502 were tried at
`https://docquery.fec.gov/dcdev/posted/<FILE_NUM>.fec` on 2026-12-17 and all twenty answered 404,
while the control, 1804570, answered 206. FEC's API, one call for the twenty
(`/v1/filings/?file_number=…`), says every one is a paper filing (`means_filed: paper`; 18
Forms 3X, a Form 3 and a Form 5, received 2023-04-10 to 2025-02-24), each served at
`https://docquery.fec.gov/paper/posted/<FILE_NUM>.fec`; 1769604 answered 200 there, 2,289 bytes
of format P3.4. The electronic archive holds every electronic filing the bulk files name.

## Q2. The race

The race week, 2024-07-15 to 2024-07-21: 7 zips, 1.67 GB zipped, 8.93 GB and 7,328 filings
unzipped, all format 8.4. Each parser ran alone in the same container.

| Parser | Wall | CPU | Peak memory | Failures | Notes |
| --- | --- | --- | --- | --- | --- |
| Own reader, `MEM=8GB` | ~89 s (unzip ~19 s, parse ~70 s) | | 8.22 GB | 0 | 7 lines Latin-1, in filings 1805132 and 1805244, rewritten and read |
| Own reader, `MEM=4GB` | not recorded | not recorded | 4.30 GB | 0 | |
| Own reader on the box (Q11), `MEM=4GB`, 6 threads | 185 s (unzip 30 s, parse 155 s) | 371 s | 4.27 GB | 0 | 450 MB of Parquet for the week |
| Own reader, `MEM=2GB` | | | 2.32 GB | 0 | the largest day parses in 38 s |
| `fastfec` 0.4.1, Python binding, one process | 742.3 s | 738.6 s | 0.03 GB | 0 | CSV per filing and form type, 8.6 GB of output |
| `fecfile` 0.9.1, one process | 759 s (89.3 s on 07-15, 670.0 s on the rest) | | 0.03 GB | 0 | Python objects only |

<details><summary><code>ffrun.py</code></summary>

```python
"""fastfec on every .fec under a directory: ffrun.py <dir> <out>. Prints wall, CPU and peak memory."""
import glob
import os
import resource
import sys
import time

from fastfec import FastFEC

src, out = sys.argv[1], sys.argv[2]
files = sorted(glob.glob(f"{src}/**/*.fec", recursive=True))
t0, c0 = time.monotonic(), time.process_time()
fails = []
with FastFEC() as ff:
    for path in files:
        n = os.path.basename(path)[:-4]
        try:
            with open(path, "rb") as f:
                ff.parse_as_files(f, f"{out}/{n}")
        except Exception as e:  # noqa: BLE001
            fails.append((n, repr(e)[:200]))
print({"files": len(files), "wall_s": round(time.monotonic() - t0, 1), "cpu_s": round(time.process_time() - c0, 1),
       "max_rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2), "failures": len(fails)})
for f in fails[:20]:
    print(f)
```

</details>

<details><summary><code>fecrun.py</code></summary>

```python
"""fecfile on every .fec under a directory: fecrun.py <dir> <out.csv>. Counts rows and dollars per filing and form type."""
import collections
import csv
import glob
import os
import resource
import sys
import time

import fecfile

KEYS = ("contribution_amount", "expenditure_amount", "loan_amount_original", "loan_amount",
        "balance_at_close_this_period", "total_amount", "donation_amount", "refund_amount")
src, out = sys.argv[1], sys.argv[2]
files = sorted(glob.glob(f"{src}/**/*.fec", recursive=True))
t0, c0 = time.monotonic(), time.process_time()
fails, warn = [], 0
with open(out, "w", newline="") as fo:
    w = csv.writer(fo)
    w.writerow(["filing", "form_type", "kind", "rows", "amount"])
    for path in files:
        n = os.path.basename(path)[:-4]
        agg: dict = collections.defaultdict(lambda: [0, 0.0])
        try:
            for item in fecfile.iter_file(path, {"as_strings": False}):
                d = item.data
                ft = (d.get("form_type") or "") if isinstance(d, dict) else ""
                a = agg[(ft.upper(), item.data_type)]
                a[0] += 1
                if isinstance(d, dict):
                    for k in KEYS:
                        v = d.get(k)
                        if isinstance(v, (int, float)):
                            a[1] += v
                            break
        except Exception as e:  # noqa: BLE001
            fails.append((n, repr(e)[:200]))
        for (ft, kind), (rows, amount) in agg.items():
            w.writerow([n, ft, kind, rows, round(amount, 2)])
print({"files": len(files), "wall_s": round(time.monotonic() - t0, 1), "cpu_s": round(time.process_time() - c0, 1),
       "max_rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2), "failures": len(fails)})
for f in fails[:30]:
    print(f)
```

</details>

<details><summary><code>fecrun2.py</code></summary>

```python
"""fecfile, for agreement only (untimed, one process per file): rows and the dollar field by position."""
import collections
import csv
import glob
import json
import multiprocessing as mp
import os
import sys
from decimal import Decimal, InvalidOperation

import fecfile

S = "/data/fundlens/spike"
POS = json.load(open(f"{S}/amtpos.json"))
TYPES = sorted(POS, key=len, reverse=True)


def sheet(ft: str) -> str | None:
    t = ft.upper()
    t = "S" + t if t[:1] == "H" and t[1:2].isdigit() else t
    return next((x for x in TYPES if t.startswith(x)), None)


def one(path: str) -> list:
    n = os.path.basename(path)[:-4]
    agg: dict = collections.defaultdict(lambda: [0, Decimal(0)])
    try:
        for item in fecfile.iter_file(path, {"as_strings": True}):
            d = item.data
            ft = (d.get("form_type") or "") if isinstance(d, dict) else ""
            a = agg[(ft.upper(), item.data_type)]
            a[0] += 1
            p = POS.get(sheet(ft) or "")
            if p and isinstance(d, dict):
                vals = list(d.values())
                if p - 1 < len(vals) and vals[p - 1]:
                    try:
                        a[1] += Decimal(str(vals[p - 1]))
                    except InvalidOperation:
                        pass
    except Exception as e:  # noqa: BLE001
        return [(n, "(FAILED)", repr(e)[:100], 0, 0)]
    return [(n, ft, kind, rows, amount) for (ft, kind), (rows, amount) in agg.items()]


files = sorted(glob.glob(f"{S}/x/race/*/*.fec"))
with mp.Pool(12) as pool, open(sys.argv[1], "w", newline="") as fo:
    w = csv.writer(fo)
    w.writerow(["filing", "form_type", "kind", "rows", "amount"])
    for rows in pool.imap_unordered(one, sorted(files, key=os.path.getsize, reverse=True)):
        w.writerows(rows)
print("done", len(files))
```

</details>

<details><summary><code>amtpos.py</code></summary>

```python
import json
AMOUNT = {"SA": "CONTRIBUTION AMOUNT", "SB": "EXPENDITURE AMOUNT", "SC": "LOAN AMOUNT", "SC1": "LOAN AMOUNT",
          "SC2": "GUARANTEED AMOUNT", "SD": "BALANCE AT CLOSE", "SE": "EXPENDITURE AMOUNT",
          "SF": "EXPENDITURE AMOUNT", "SH3": "TOTAL AMOUNT TRANSFERRED", "SH4": "TOTAL FED",
          "SH5": "TOTAL AMOUNT TRANSFERRED", "SH6": "TOTAL FED", "SL": "3. TOTAL RECEIPTS",
          "F56": "CONTRIBUTION AMOUNT", "F57": "EXPENDITURE AMOUNT", "F65": "CONTRIBUTION AMOUNT",
          "F76": "COMMUNICATION COST", "F92": "AMOUNT RECEIVED", "F93": "EXPENDITURE AMOUNT",
          "F132": "DONATION AMOUNT", "F133": "REFUND AMOUNT", "F3P31": "AMOUNT"}
pos = {}
for k, v in AMOUNT.items():
    r = con.execute("SELECT min(pos), any_value(name) FROM fec_columns WHERE version = '8.4' AND rectype = ? AND upper(name) LIKE ?", [k, f"%{v}%"]).fetchall()[0]
    pos[k] = r[0]
    print(k, r)
json.dump(pos, open(f"{S}/amtpos.json", "w"))
```

</details>

<details><summary><code>ffsum.py</code></summary>

```python
"""fastfec's output to (filing, form_type, rows, amount), reading each CSV with Python's csv module."""
import csv
import glob
import multiprocessing as mp
import os
from decimal import Decimal, InvalidOperation

AMT = ["contribution_amount", "expenditure_amount", "loan_amount_original", "loan_amount", "balance_at_close_this_period",
       "total_fed_levin_amount", "total_fed_nonfed_amount", "total_amount_transferred", "total_receipts",
       "amount_received", "communication_cost", "donation_amount", "refund_amount", "guaranteed_amount",
       "credit_amount_this_draw"]
csv.field_size_limit(1 << 30)


import json
POS = json.load(open(f"{S}/amtpos.json"))
TYPES = sorted({r[0] for r in con.execute("SELECT DISTINCT rectype FROM fec_columns WHERE version = '8.4'").fetchall()}, key=len, reverse=True)


def sheet(ft: str) -> str | None:
    t = ft.upper()
    t = "S" + t if t[:1] == "H" and t[1:2].isdigit() else t
    return next((x for x in TYPES if t.startswith(x)), None)


def one(p: str) -> tuple[int, str, int, Decimal | None]:
    filing, ft = os.path.relpath(p, f"{S}/ff").split("/", 1)
    with open(p, newline="", encoding="utf-8", errors="replace") as f:
        r = csv.reader(f)
        head = next(r, [])
        # The dollar field by its position in FEC's column list, the field the other two readers sum.
        i = POS.get(sheet(ft[:-4]) or "", None)
        i = i - 1 if i else None
        n, total = 0, Decimal(0)
        for row in r:
            n += 1
            if i is not None and i < len(row) and row[i]:
                try:
                    total += Decimal(row[i])
                except InvalidOperation:
                    pass
    return int(filing), ft[:-4], n, total if i is not None else None


paths = glob.glob(f"{S}/ff/*/**/*.csv", recursive=True)
with mp.Pool(12) as pool:
    rows = pool.map(one, paths, chunksize=64)
con.execute("CREATE OR REPLACE TABLE ff_census (filing BIGINT, form_type VARCHAR, rows BIGINT, amount DECIMAL(18, 2))")
con.executemany("INSERT INTO ff_census VALUES (?, ?, ?, ?)", rows)
print(con.execute("SELECT count(*), sum(rows) FROM ff_census").fetchall())
```

</details>

<details><summary><code>q2.py</code></summary>

```python
RACE = "('20240715','20240716','20240717','20240718','20240719','20240720','20240721')"
con.execute(f"""CREATE OR REPLACE TABLE own_census AS
SELECT * FROM read_parquet('{S}/out/electronic/2024071[5-9]/census.parquet') UNION ALL
SELECT * FROM read_parquet('{S}/out/electronic/2024072[01]/census.parquet')""")
con.execute(f"""CREATE OR REPLACE TABLE fecfile_census AS
SELECT filing, upper(form_type) AS form_type, kind, rows, CAST(amount AS DECIMAL(18, 2)) AS amount
FROM read_csv('{S}/fecfile_agree.csv', header = true, all_varchar = false)""")
con.execute("""
CREATE OR REPLACE MACRO norm(t) AS CASE WHEN regexp_matches(upper(t), '^H[1-6]') THEN 'S' || upper(t)
    WHEN lower(t) IN ('header', '') THEN 'HDR' ELSE upper(t) END;
CREATE OR REPLACE TABLE agree AS
WITH o AS (SELECT filing, CASE WHEN sheet IS NULL THEN '(F99 text line)' ELSE form_type END AS ft, any_value(sheet) AS sheet,
                  sum(rows) AS rows, sum(amount) AS amount FROM own_census GROUP BY ALL),
f AS (SELECT filing, norm(form_type) AS ft, sum(rows) AS rows, sum(amount) AS amount FROM ff_census GROUP BY ALL),
e AS (SELECT filing, CASE WHEN kind = 'header' THEN 'HDR' WHEN kind = 'F99_text' THEN '(F99 text line)' WHEN kind = 'text' THEN 'TEXT' ELSE norm(form_type) END AS ft,
             sum(rows) AS rows, sum(amount) AS amount FROM fecfile_census GROUP BY ALL)
SELECT coalesce(o.filing, f.filing, e.filing) AS filing, coalesce(o.ft, f.ft, e.ft) AS ft, o.sheet,
    o.rows AS own_rows, f.rows AS ff_rows, e.rows AS fecfile_rows, o.amount AS own_amount, f.amount AS ff_amount,
    e.amount AS fecfile_amount
FROM o FULL JOIN f USING (filing, ft) FULL JOIN e USING (filing, ft)""")
show("Q2c. Agreement per record type: (filing, form type) pairs, and those where a parser's rows or dollars differ from ours", """
SELECT coalesce(sheet, '(' || ft || ')') AS record_type, count(*) AS pairs, sum(own_rows) AS own_rows,
    count(*) FILTER (WHERE own_rows IS DISTINCT FROM ff_rows) AS ff_rows_differ,
    count(*) FILTER (WHERE own_rows IS DISTINCT FROM fecfile_rows) AS fecfile_rows_differ,
    sum(own_amount) AS own_amount,
    count(*) FILTER (WHERE own_amount IS NOT NULL AND own_amount IS DISTINCT FROM ff_amount) AS ff_dollars_differ,
    count(*) FILTER (WHERE own_amount IS NOT NULL AND own_amount IS DISTINCT FROM fecfile_amount) AS fecfile_dollars_differ
FROM agree GROUP BY ALL ORDER BY own_rows DESC NULLS LAST""")
show("Q2d. Pairs whose rows differ, F99 text apart", """
SELECT * FROM agree WHERE ft <> '(F99 text line)' AND (own_rows IS DISTINCT FROM ff_rows OR own_rows IS DISTINCT FROM fecfile_rows)
ORDER BY coalesce(own_rows, ff_rows, fecfile_rows) DESC LIMIT 40""")
show("Q2e. Pairs whose dollars differ, by record type: count and the largest difference", """
SELECT sheet, count(*) FILTER (WHERE own_amount IS DISTINCT FROM ff_amount) AS ff_pairs,
    max(abs(own_amount - ff_amount)) AS ff_max_diff, sum(own_amount - ff_amount) AS ff_net_diff,
    count(*) FILTER (WHERE own_amount IS DISTINCT FROM fecfile_amount) AS fecfile_pairs,
    max(abs(own_amount - fecfile_amount)) AS fecfile_max_diff, sum(own_amount - fecfile_amount) AS fecfile_net_diff
FROM agree WHERE own_amount IS NOT NULL GROUP BY ALL
HAVING ff_pairs > 0 OR fecfile_pairs > 0 ORDER BY 1""")
```

</details>

Output, run 2026-12-17T15:30:36Z:
**Q2c. Agreement per record type: (filing, form type) pairs, and those where a parser's rows or dollars differ from ours  (0 s)**

| record_type | pairs | own_rows | ff_rows_differ | fecfile_rows_differ | own_amount | ff_dollars_differ | fecfile_dollars_differ |
|---|---|---|---|---|---|---|---|
| SA | 8,917 | 22,787,005 | 0 | 3 | 5,463,223,697.09 | 0 | 3 |
| SB | 9,096 | 14,231,902 | 0 | 0 | 2,250,459,612.79 | 0 | 0 |
| TEXT | 770 | 65,548 | 0 | 0 |  | 0 | 0 |
| SH4 | 222 | 10,501 | 0 | 0 | 17,050,092.79 | 0 | 0 |
| SD | 998 | 8,746 | 0 | 0 | 62,986,369.26 | 0 | 0 |
| HDR | 7,328 | 7,328 | 0 | 1 |  | 0 | 0 |
| SC | 761 | 5,203 | 0 | 0 | 519,277,386.84 | 0 | 0 |
| F3X | 4,548 | 4,548 | 0 | 1 |  | 0 | 0 |
| SE | 389 | 3,988 | 0 | 0 | 8,181,195,470.58 | 0 | 0 |
| F3 | 1,936 | 1,936 | 0 | 0 |  | 0 | 0 |
| F56 | 6 | 1,522 | 0 | 0 | 579,782.26 | 0 | 0 |
| F65 | 180 | 916 | 0 | 0 | 101,781,881.91 | 0 | 0 |
| ((F99 text line)) | 93 | 832 | 93 | 93 |  | 0 | 0 |
| F1S | 67 | 625 | 0 | 0 |  | 0 | 0 |
| F57 | 26 | 541 | 0 | 0 | 3,797,511.80 | 0 | 0 |
| SH3 | 94 | 262 | 0 | 0 | 7,844,278.84 | 0 | 0 |
| F1 | 191 | 191 | 0 | 0 |  | 0 | 0 |
| F6 | 181 | 181 | 0 | 0 |  | 0 | 0 |
| F24 | 169 | 169 | 0 | 0 |  | 0 | 0 |
| F99 | 93 | 93 | 0 | 0 |  | 0 | 0 |
| F76 | 2 | 75 | 0 | 0 | 603,896.96 | 0 | 0 |
| SH2 | 44 | 68 | 0 | 0 |  | 0 | 0 |
| F2 | 68 | 68 | 0 | 0 |  | 0 | 0 |
| F3P | 67 | 67 | 0 | 0 |  | 0 | 0 |
| F2S | 12 | 56 | 0 | 0 |  | 0 | 0 |
| F3Z | 34 | 52 | 0 | 0 |  | 0 | 0 |
| SF | 12 | 51 | 0 | 0 | 903,939.30 | 0 | 0 |
| F3L | 45 | 45 | 0 | 0 |  | 0 | 0 |
| SL | 44 | 44 | 0 | 0 | 81,775.00 | 0 | 0 |
| SH1 | 38 | 39 | 0 | 0 |  | 0 | 0 |
| F5 | 26 | 26 | 0 | 0 |  | 0 | 0 |
| SC2 | 12 | 18 | 0 | 0 | 2,213,894.62 | 0 | 0 |
| SH6 | 7 | 15 | 0 | 0 | 189,141.80 | 0 | 0 |
| SC1 | 8 | 11 | 0 | 0 | 27,060,500.00 | 0 | 0 |
| F3S | 6 | 6 | 0 | 0 |  | 0 | 0 |
| SH5 | 5 | 5 | 0 | 0 | 64,166.77 | 0 | 0 |
| F7 | 2 | 2 | 0 | 0 |  | 0 | 0 |
| F1M | 2 | 2 | 0 | 0 |  | 0 | 0 |

**Q2d. Pairs whose rows differ, F99 text apart  (0 s)**

| filing | ft | sheet | own_rows | ff_rows | fecfile_rows | own_amount | ff_amount | fecfile_amount |
|---|---|---|---|---|---|---|---|---|
| 1805132 | SA11AI | SA | 470 | 470 | 940 | 301,207.02 | 301,207.02 | 602,414.04 |
| 1805132 | SA12 | SA | 15 | 15 | 16 | 324,473.14 | 324,473.14 | 333,884.90 |
| 1805132 | HDR | HDR | 1 | 1 | 2 |  |  | 0.00 |
| 1805132 | F3XN | F3X | 1 | 1 | 2 |  |  | 0.00 |
| 1805132 | SA11C | SA | 1 | 1 | 2 | 5,000.00 | 5,000.00 | 10,000.00 |

**Q2e. Pairs whose dollars differ, by record type: count and the largest difference  (0 s)**

| sheet | ff_pairs | ff_max_diff | ff_net_diff | fecfile_pairs | fecfile_max_diff | fecfile_net_diff |
|---|---|---|---|---|---|---|
| SA | 0 | 0.00 | 0.00 | 3 | 301,207.02 | -315,618.78 |

**Ours equals `fastfec` on every record type, rows and dollars.** The F99 text-line row is our
reader counting a letter's lines, which `fastfec` folds into the F99 record. `fecfile` differs on
one filing, 1805132: `iter_file` reads the file as UTF-8, meets a byte that is not, and starts
the file again as Latin-1 without dropping what it had already yielded, so every line before the
byte counts twice. That is `fecfile`'s error. **Decision line met: our own reader,** at
`MEM=4GB` (peak 4.30 GB, under 8 GB).

- **Licences and releases.** `fastfec`: MIT, 0.4.1 of 2025-09-15, the repository last pushed
  2026-04; a new FEC version reaches it when its maintainers add the version's mappings.
  `fecfile`: Apache-2.0, 0.9.1 of 2025-05-03, its README calling it early testing. Ours reads
  FEC's own workbooks, so a new version needs only its workbook.
- **Versions.** 8.0 to 8.4 list the same columns for every record type but F5, F57, F9 and SE,
  which 8.0–8.2 list shorter.

## Q3. The census (2024)

<details><summary><code>q3.py</code></summary>

```python
show("Q3a. The 2024 cycle's electronic filings by form", """
SELECT family AS form, count(*) AS filings, count(*) FILTER (WHERE kind = 'amendment') AS amendments, count(DISTINCT committee_id) AS filers,
    string_agg(DISTINCT version, ', ' ORDER BY version) AS versions
FROM f24 GROUP BY 1 ORDER BY 2 DESC""")
HELD = """CASE
    WHEN sheet = 'SA' AND form_type <> 'SA3L' THEN 'indiv, oth (Q4: by row)'
    WHEN sheet = 'SA3L' THEN 'lobbyist_bundle (totals per report, no names)'
    WHEN sheet = 'SB' THEN 'oppexp (operating), oth and pas2 (to committees and candidates), indiv (refunds 2nY)'
    WHEN sheet = 'SE' THEN 'pas2 (24A, 24E), ie_24_48 (24- and 48-hour notices)'
    WHEN sheet = 'F57' THEN 'oth, pas2 (24E at Form 5 filers), ie_24_48'
    WHEN sheet = 'F56' THEN 'indiv (type 10 at Form 5 filers), in part'
    WHEN sheet = 'F92' THEN 'indiv (type 19)'
    WHEN sheet IN ('F93', 'F94') THEN 'ElectioneeringComm (disbursements, per candidate)'
    WHEN sheet = 'F76' THEN 'CommunicationCosts'
    WHEN sheet = 'SF' THEN 'pas2 (24F, 24N)'
    WHEN sheet = 'F65' THEN 'none (48-hour contribution notices; the gifts reach indiv from the next report)'
    WHEN sheet IN ('SC', 'SC1', 'SC2') THEN 'none (loans; their receipts are indiv/oth 16C-16R)'
    WHEN sheet = 'SD' THEN 'none (debts)'
    WHEN sheet LIKE 'SH%' THEN 'none (federal/non-federal allocation)'
    WHEN sheet = 'SL' THEN 'none (Levin fund summary); its receipts are SA lines SL1A, SL2'
    WHEN sheet IN ('F132', 'F133') THEN 'none (inaugural committee donations and refunds)'
    WHEN sheet IN ('F3', 'F3X', 'F3P', 'F3L', 'F5', 'F6', 'F7', 'F9', 'F13', 'F24', 'F4') THEN 'committee_summary, weball, webk (summary lines only)'
    WHEN sheet IN ('F1', 'F1S', 'F1M', 'F2', 'F2S', 'F8', 'F8II', 'F8III', 'F10', 'F11', 'F12') THEN 'cm, cn, ccl (registrations, as they stand today)'
    WHEN sheet IN ('F3S', 'F3PS', 'F3Z', 'F3ZT', 'F3PS') THEN 'none (summary sub-pages)'
    WHEN sheet IN ('F99', 'TEXT', 'HDR') OR form_type = '(TEXT LINE)' THEN 'none (letters, memo text, header)'
    ELSE 'none' END"""
show("Q3b. Every record type in the 2024 cycle's filings, all filings (superseded included), and on counted ones (R1)", f"""
SELECT coalesce(sheet, '(no column list)') AS sheet, count(DISTINCT c.filing) AS filings, sum(c.rows) AS rows, sum(c.amount) AS amount,
    sum(c.rows) FILTER (WHERE c.filing IN (SELECT filing FROM counted)) AS rows_counted,
    sum(c.amount) FILTER (WHERE c.filing IN (SELECT filing FROM counted)) AS amount_counted, sum(c.bad_amounts) AS bad_amounts,
    any_value({HELD}) AS held_by
FROM census24 c GROUP BY 1 ORDER BY 3 DESC""")
show("Q3c. Schedule A by line on counted filings (R1): rows, dollars not memo, and the share bulk holds (Q4's join)", """
SELECT line, count(*) AS rows, sum(amount) FILTER (WHERE NOT memo) AS amount_not_memo, count(*) FILTER (WHERE matched) AS in_bulk,
    round(100.0 * count(*) FILTER (WHERE matched) / count(*), 1) AS pct_rows_in_bulk
FROM j WHERE filing IN (SELECT filing FROM counted) GROUP BY 1 ORDER BY 2 DESC LIMIT 30""")
show("Q3d. Schedule B on counted filings by line against oppexp's rows by (FILE_NUM, LINE_NUM)", """
WITH raw AS (SELECT regexp_replace(c.form_type, '^SB', '') AS line, sum(c.rows) AS rows, sum(c.amount) AS amount FROM census24 c
             WHERE c.sheet = 'SB' AND c.filing IN (SELECT filing FROM counted) GROUP BY 1),
op AS (SELECT upper(LINE_NUM) AS line, count(*) AS rows, sum(TRANSACTION_AMT) AS amount FROM oppexp WHERE FILE_NUM IN (SELECT filing FROM counted) GROUP BY 1)
SELECT coalesce(raw.line, op.line) AS line, raw.rows AS raw_rows, raw.amount AS raw_amount, op.rows AS oppexp_rows, op.amount AS oppexp_amount
FROM raw FULL JOIN op USING (line) ORDER BY coalesce(raw.rows, 0) DESC LIMIT 20""")
show("Q3e. Bulk rows on counted filings that are not Schedule A, by file and type: where Schedules B and E land", """
SELECT src, TRANSACTION_TP, count(*) AS rows, sum(TRANSACTION_AMT) AS amount FROM (
  SELECT 'indiv' AS src, TRANSACTION_TP, TRANSACTION_AMT, FILE_NUM FROM indiv UNION ALL SELECT 'oth', TRANSACTION_TP, TRANSACTION_AMT, FILE_NUM FROM oth
  UNION ALL SELECT 'pas2', TRANSACTION_TP, TRANSACTION_AMT, FILE_NUM FROM pas2)
WHERE FILE_NUM IN (SELECT filing FROM counted) AND regexp_matches(TRANSACTION_TP, '^[24]') GROUP BY ALL ORDER BY 3 DESC LIMIT 15""")
show("Q3f. Independent expenditures: raw SE and Form 24s against ie_24_48 and pas2 by filing", """
SELECT 'raw SE rows on F24 filings' AS what, sum(rows) AS rows, sum(amount) AS amount FROM census24 WHERE sheet = 'SE' AND filing IN (SELECT filing FROM f24 WHERE family = 'F24')
UNION ALL SELECT 'ie_24_48 rows naming those filings', count(*), sum(try_cast(exp_amo AS DECIMAL(16, 2))) FROM ie WHERE try_cast(file_num AS BIGINT) IN (SELECT filing FROM f24 WHERE family = 'F24')
UNION ALL SELECT 'raw SE rows on counted F3X filings', sum(rows), sum(amount) FROM census24 WHERE sheet = 'SE' AND filing IN (SELECT filing FROM counted)
UNION ALL SELECT 'pas2 24A/24E rows naming counted filings', count(*), sum(TRANSACTION_AMT) FROM pas2 WHERE TRANSACTION_TP IN ('24A', '24E') AND FILE_NUM IN (SELECT filing FROM counted)""")
```

</details>

Output, run 2026-12-17T15:24:44Z:
**Q3a. The 2024 cycle's electronic filings by form  (0 s)**

| form | filings | amendments | filers | versions |
|---|---|---|---|---|
| F3X | 98,233 | 11,082 | 9,218 | 8.4, 8.5 |
| F3 | 30,047 | 6,173 | 3,886 | 8.4, 8.5 |
| F1 | 16,208 | 9,645 | 9,627 | 8.4 |
| F6 | 11,538 | 494 | 1,166 | 8.4 |
| F24 | 10,756 | 1,018 | 854 | 8.4 |
| F99 | 6,436 | 0 | 3,561 | 8.4 |
| F2 | 6,046 | 2,290 | 4,341 | 8.4 |
| F3P | 1,312 | 328 | 163 | 8.4, 8.5 |
| F5 | 1,237 | 164 | 191 | 8.4, 8.5 |
| F3L | 317 | 5 | 85 | 8.4, 8.5 |
| F1M | 300 | 24 | 277 | 8.4 |
| F9 | 56 | 18 | 23 | 8.4 |
| F7 | 31 | 1 | 8 | 8.4 |
| F4 | 7 | 2 | 3 | 8.4 |

**Q3b. Every record type in the 2024 cycle's filings, all filings (superseded included), and on counted ones (R1)  (0 s)**

| sheet | filings | rows | amount | rows_counted | amount_counted | bad_amounts | held_by |
|---|---|---|---|---|---|---|---|
| SA | 87,801 | 321,807,965 | 100,784,768,921.71 | 264,148,020 | 54,941,904,266.76 | 0 | indiv, oth (Q4: by row) |
| SB | 92,683 | 168,934,894 | 36,390,072,794.96 | 157,530,177 | 25,237,814,323.10 | 0 | oppexp (operating), oth and pas2 (to committees and candidates), indiv (refunds 2nY) |
| TEXT | 18,873 | 570,424 |  | 360,350 |  | 0 | none (letters, memo text, header) |
| SH4 | 6,400 | 368,372 | 531,805,571.48 | 228,141 | 313,158,181.28 | 0 | none (federal/non-federal allocation) |
| HDR | 182,524 | 182,524 |  | 112,007 |  | 0 | none (letters, memo text, header) |
| SE | 14,926 | 172,083 | 56,008,879,430.89 | 67,274 | 4,429,200,531.39 | 0 | pas2 (24A, 24E), ie_24_48 (24- and 48-hour notices) |
| SD | 16,774 | 157,884 | 1,980,765,141.39 | 110,681 | 1,066,690,448.98 | 0 | none (debts) |
| F65 | 11,533 | 102,960 | 13,127,160,190.67 |  |  | 0 | none (48-hour contribution notices; the gifts reach indiv from the next report) |
| F3X | 98,233 | 98,233 |  | 87,153 |  | 0 | committee_summary, weball, webk (summary lines only) |
| SC | 12,723 | 80,556 | 8,139,106,877.73 | 59,815 | 5,958,256,672.87 | 0 | none (loans; their receipts are indiv/oth 16C-16R) |
| (no column list) | 6,436 | 75,267 |  |  |  | 0 | none (letters, memo text, header) |
| F57 | 1,204 | 36,859 | 1,232,972,989.01 |  |  | 0 | oth, pas2 (24E at Form 5 filers), ie_24_48 |
| F3 | 30,047 | 30,047 |  | 23,869 |  | 0 | committee_summary, weball, webk (summary lines only) |
| F1S | 4,817 | 27,522 |  |  |  | 0 | cm, cn, ccl (registrations, as they stand today) |
| F1 | 16,208 | 16,208 |  |  |  | 0 | cm, cn, ccl (registrations, as they stand today) |
| F56 | 155 | 15,358 | 26,676,780.76 |  |  | 0 | indiv (type 10 at Form 5 filers), in part |
| F6 | 11,538 | 11,538 |  |  |  | 0 | committee_summary, weball, webk (summary lines only) |
| F24 | 10,756 | 10,756 |  |  |  | 0 | committee_summary, weball, webk (summary lines only) |
| SH3 | 2,987 | 7,372 | 277,562,573.80 | 4,907 | 167,710,684.25 | 0 | none (federal/non-federal allocation) |
| F99 | 6,436 | 6,436 |  |  |  | 0 | none (letters, memo text, header) |
| F2 | 6,046 | 6,046 |  |  |  | 0 | cm, cn, ccl (registrations, as they stand today) |
| F2S | 1,040 | 5,393 |  |  |  | 0 | cm, cn, ccl (registrations, as they stand today) |
| SF | 233 | 2,701 | 127,873,585.93 | 1,124 | 93,253,209.48 | 0 | pas2 (24F, 24N) |
| F3S | 2,065 | 2,065 |  | 1,626 |  | 0 | none (summary sub-pages) |
| SH2 | 1,077 | 1,464 |  | 972 |  | 0 | none (federal/non-federal allocation) |
| SL | 1,412 | 1,416 | 3,708,646.69 | 873 | 2,374,189.45 | 0 | none (Levin fund summary); its receipts are SA lines SL1A, SL2 |
| SH1 | 1,315 | 1,397 |  | 981 |  | 0 | none (federal/non-federal allocation) |
| F3P | 1,312 | 1,336 |  | 997 |  | 0 | committee_summary, weball, webk (summary lines only) |
| F5 | 1,237 | 1,237 |  |  |  | 0 | committee_summary, weball, webk (summary lines only) |
| F3Z | 336 | 1,002 |  | 605 |  | 0 | none (summary sub-pages) |
| F76 | 22 | 876 | 7,998,180.95 |  |  | 0 | CommunicationCosts |
| SH6 | 149 | 401 | 4,983,543.04 | 268 | 3,227,662.23 | 0 | none (federal/non-federal allocation) |
| F3L | 317 | 317 |  |  |  | 0 | committee_summary, weball, webk (summary lines only) |
| F1M | 300 | 300 |  |  |  | 0 | cm, cn, ccl (registrations, as they stand today) |
| SC2 | 182 | 281 | 53,780,030.47 | 210 | 49,099,068.98 | 0 | none (loans; their receipts are indiv/oth 16C-16R) |
| SH5 | 88 | 134 | 3,207,130.41 | 87 | 2,031,582.16 | 0 | none (federal/non-federal allocation) |
| SC1 | 87 | 111 | 544,296,691.42 | 72 | 293,247,055.34 | 0 | none (loans; their receipts are indiv/oth 16C-16R) |
| F94 | 49 | 97 |  |  |  | 0 | ElectioneeringComm (disbursements, per candidate) |
| F93 | 56 | 91 | 14,104,994.10 |  |  | 0 | ElectioneeringComm (disbursements, per candidate) |
| F91 | 47 | 81 |  |  |  | 0 | none |
| F3PS | 66 | 66 |  | 47 |  | 0 | none (summary sub-pages) |
| F9 | 56 | 56 |  |  |  | 0 | committee_summary, weball, webk (summary lines only) |
| F7 | 31 | 31 |  |  |  | 0 | committee_summary, weball, webk (summary lines only) |
| F92 | 3 | 13 | 7,540,526.12 |  |  | 0 | indiv (type 19) |
| F4 | 7 | 7 |  |  |  | 0 | committee_summary, weball, webk (summary lines only) |
| F3P31 | 2 | 2 |  | 1 |  | 0 | none |

**Q3c. Schedule A by line on counted filings (R1): rows, dollars not memo, and the share bulk holds (Q4's join)  (2 s)**

| line | rows | amount_not_memo | in_bulk | pct_rows_in_bulk |
|---|---|---|---|---|
| SA11AI | 235,774,426 | 14,996,948,153.57 | 50,470,770 | 21.40 |
| SA18 | 11,924,644 | 934,669,998.42 | 11,848,341 | 99.40 |
| SA17A | 7,851,599 | 988,100,102.57 | 4,169,996 | 53.10 |
| SA12 | 5,238,442 | 2,401,986,059.75 | 5,162,763 | 98.60 |
| SA16 | 1,769,179 | 184,174,894.24 | 1,037,496 | 58.60 |
| SA17 | 1,116,468 | 2,711,317,298.89 | 684,934 | 61.30 |
| SA11C | 334,112 | 1,652,293,663.88 | 76,782 | 23.00 |
| SA15 | 104,526 | 240,640,634.58 | 3,409 | 3.30 |
| SA21 | 8,557 | 10,743,914.05 | 8,259 | 96.50 |
| SA14 | 7,833 | 25,330,847.25 | 82 | 1.00 |
| SA11D | 6,661 | 24,563,052.34 | 6,420 | 96.40 |
| SA13A | 3,760 | 337,675,711.39 | 3,685 | 98.00 |
| SA11B | 3,605 | 77,397,016.16 | 1,381 | 38.30 |
| SA17D | 1,613 | 1,205,232,495.47 | 1,446 | 89.60 |
| SA20A | 809 | 43,425,480.29 | 1 | 0.10 |
| SA17C | 631 | 963,821.67 | 555 | 88.00 |
| SASL1A | 396 | 2,230,036.68 | 319 | 80.60 |
| SA19A | 260 | 80,362,956.33 | 260 | 100.00 |
| SA13 | 215 | 108,645,909.01 | 125 | 58.10 |
| SASL2 | 134 | 138,069.46 | 0 | 0.00 |
| SA13B | 118 | 3,236,154.48 | 73 | 61.90 |
| SA17B | 18 | 3,020,889.99 | 8 | 44.40 |
| SA19B | 10 | 760,254.47 | 9 | 90.00 |
| SA20C | 2 | 5,567.60 | 0 | 0.00 |
| SA20B | 2 | 545.51 | 0 | 0.00 |

**Q3d. Schedule B on counted filings by line against oppexp's rows by (FILE_NUM, LINE_NUM)  (0 s)**

| line | raw_rows | raw_amount | oppexp_rows | oppexp_amount |
|---|---|---|---|---|
| 23 | 152,433,258 | 10,617,845,455.07 | 204,065 | 2,133,390,930.78 |
| 28A | 2,562,967 | 241,296,882.60 |  |  |
| 17 | 1,138,475 | 3,506,975,843.10 | 1,133,743 | 3,462,276,109.04 |
| 21B | 909,075 | 4,657,042,964.41 | 860,470 | 4,456,704,280.60 |
| 29 | 213,516 | 1,454,847,117.16 |  |  |
| 30B | 102,834 | 532,041,475.21 |  |  |
| 20A | 93,143 | 64,636,471.47 |  |  |
| 21 | 38,465 | 227,814,699.81 | 17 | 19,999.33 |
| 22 | 28,061 | 3,556,187,599.69 |  |  |
| 20C | 3,461 | 7,547,297.91 |  |  |
| 18 | 2,899 | 91,544,915.77 |  |  |
| 19A | 1,680 | 70,731,523.10 |  |  |
| 25 | 888 | 728,513.77 |  |  |
| 28C | 705 | 67,470,777.05 |  |  |
| 26 | 242 | 100,973,751.60 |  |  |
| 28B | 122 | 436,659.76 |  |  |
| 19B | 81 | 2,082,119.52 |  |  |
| SL5 | 73 | 368,249.58 |  |  |
| 20B | 67 | 85,062.22 |  |  |
| SL4C | 55 | 1,251,328.27 |  |  |

**Q3e. Bulk rows on counted filings that are not Schedule A, by file and type: where Schedules B and E land  (1 s)**

| src | TRANSACTION_TP | rows | amount |
|---|---|---|---|
| indiv | 24T | 6,868,439 | 2,198,023,607.00 |
| indiv | 22Y | 1,426,777 | 169,442,933.00 |
| oth | 24K | 1,371,853 | 1,674,678,029.00 |
| pas2 | 24K | 615,841 | 507,497,948.00 |
| indiv | 24I | 146,055 | 17,940,666.00 |
| oth | 24E | 48,670 | 1,870,203,209.00 |
| pas2 | 24E | 48,669 | 1,870,203,192.00 |
| oth | 24G | 28,065 | 3,605,135,725.00 |
| oth | 24A | 17,535 | 2,471,281,894.00 |
| pas2 | 24A | 17,535 | 2,471,281,894.00 |
| indiv | 20Y | 15,711 | 37,680,926.00 |
| oth | 42 | 4,982 | 122,746,672.00 |
| oth | 41 | 4,331 | 26,568,136.00 |
| oth | 22Z | 3,658 | 14,439,964.00 |
| oth | 24Z | 2,994 | 5,188,551.00 |

**Q3f. Independent expenditures: raw SE and Form 24s against ie_24_48 and pas2 by filing  (0 s)**

| what | rows | amount |
|---|---|---|
| raw SE rows on F24 filings | 58,883 | 48,534,717,667.55 |
| raw SE rows on counted F3X filings | 67,274 | 4,429,200,531.39 |
| pas2 24A/24E rows naming counted filings | 66,204 | 4,341,485,086.00 |
| ie_24_48 rows naming those filings | 58,036 | 48,524,360,905.94 |

The cycle holds 182,524 electronic filings: 130,824 placed by coverage, 11,218 by signing date
and 40,482 (registrations, letters) by archive day. Every record maps to a column list: the
75,267 rows with none are letters' text lines. No dollar field failed to cast. Q3c's 21.4% for
line 11(a)(i) is the conduits: their 166M itemized-line rows reach `indiv` as 6.9M earmark
rows (`24T`), and are counted at the recipient. Lines 15 (3.3% in bulk), 14 (1.0%) and 20A (0.1%)
are other receipts that the bulk files hardly hold. Schedule B's line 17 and 21B
reach `oppexp` almost whole; line 23, contributions to other committees, reaches `oth`/`pas2`
rather than `oppexp`.

**Formats.** 233,999 window filings are 8.4 (to 2025-09-02) and 146,975 are **8.5** (from
2025-09-02). `eFilingFormats.zip` stops at 8.4; the reader read 8.5 with 8.4's lists. A record's
field count in an 8.4 day (2024-07-17) and an 8.5 day (2025-10-20) agree for every money record
type (SA 45–46, SB 44–45, H4 33–34, F3X 123–124); F99 (15 against 17–18) and F1S (37 against
38) are wider in 8.5.

**In no file fundlens reads,** one line each:
- **SC, SC1, SC2** — loans, their lenders, terms, guarantors and balances; the bulk files hold only
  the receipt of the loan (`16C`–`16R`).
- **SD** — debts, with creditor, purpose and balance.
- **SH1–SH6** — how a party or PAC split costs between federal and non-federal money.
- **SL** — the Levin fund summary; its receipts are Schedule A lines.
- **F65** — 48-hour notices of large late gifts to a candidate, reported again on the next
  Form 3.
- **F91** — Form 9's list of the communication's controllers.
- **F132, F133** — inaugural committee donations and refunds (none in this window).
- **F3S, F3Z, F3PS** — summary sub-pages; **HDR, F99, text lines** — headers and letters.

## Q4. The join

<details><summary><code>q4.py</code></summary>

```python
con.execute("""CREATE OR REPLACE TABLE bulk_sa AS
SELECT 'indiv' AS src, CMTE_ID, FILE_NUM, TRAN_ID, TRANSACTION_TP, TRANSACTION_AMT, MEMO_CD, MEMO_TEXT, ENTITY_TP, NAME, SUB_ID, IMAGE_NUM, TRANSACTION_DT FROM indiv
UNION ALL
SELECT 'oth', CMTE_ID, FILE_NUM, TRAN_ID, TRANSACTION_TP, TRANSACTION_AMT, MEMO_CD, MEMO_TEXT, ENTITY_TP, NAME, SUB_ID, IMAGE_NUM, TRANSACTION_DT FROM oth""")
show("Q4a. Repeated keys: (FILE_NUM, TRAN_ID) among raw Schedule A rows of one filing, and among bulk rows", """
SELECT 'raw Schedule A' AS side, count(*) AS keys_repeated, sum(n) AS rows_in_them FROM (SELECT filing, tran_id, count(*) AS n FROM sa24 GROUP BY 1, 2 HAVING count(*) > 1)
UNION ALL
SELECT 'indiv + oth', count(*), sum(n) FROM (SELECT FILE_NUM, TRAN_ID, count(*) AS n FROM bulk_sa GROUP BY 1, 2 HAVING count(*) > 1)""")
con.execute("""CREATE OR REPLACE TABLE j AS
SELECT s.filing, s.tran_id, s.line, s.amount, s.memo, b.src, b.TRANSACTION_AMT AS bulk_amount, b.FILE_NUM IS NOT NULL AS matched
FROM sa24 s LEFT JOIN (SELECT * FROM bulk_sa QUALIFY row_number() OVER (PARTITION BY FILE_NUM, TRAN_ID ORDER BY SUB_ID) = 1) b
  ON b.FILE_NUM = s.filing AND b.TRAN_ID = s.tran_id""")
show("Q4b. Raw Schedule A of the 2024 cycle's filings against indiv and oth on (FILE_NUM, TRAN_ID)", """
SELECT CASE WHEN matched THEN 'matched, ' || src ELSE 'raw only' END AS side,
    count(*) AS rows, count(DISTINCT filing) AS filings, sum(amount) FILTER (WHERE NOT memo) AS amount_not_memo, sum(amount) FILTER (WHERE memo) AS amount_memo
FROM j GROUP BY 1 ORDER BY 2 DESC""")
show("Q4c. Raw-only rows: on filings bulk names at all, or on filings bulk has nothing of", """
SELECT CASE WHEN filing IN (SELECT FILE_NUM FROM bulkfiles) THEN 'filing in bulk' ELSE 'filing not in bulk' END AS filing_side,
    count(*) AS rows, count(DISTINCT filing) AS filings, sum(amount) FILTER (WHERE NOT memo) AS amount_not_memo FROM j WHERE NOT matched GROUP BY 1""")
show("Q4d. Bulk rows with no raw Schedule A row, by where their filing is", """
SELECT CASE WHEN b.FILE_NUM IN (SELECT filing FROM paper_all) OR b.FILE_NUM IN (SELECT FILE_NUM FROM neither WHERE FILE_NUM < 1950000) THEN 'paper filing'
            WHEN b.FILE_NUM NOT IN (SELECT filing FROM f_all) THEN 'filing not in the window'
            WHEN b.FILE_NUM NOT IN (SELECT filing FROM f24) THEN 'filing outside the 2024 cycle by our placing'
            WHEN b.TRANSACTION_TP SIMILAR TO '(2|4)[0-9A-Z]*' THEN 'electronic filing in the cycle: a Schedule B or E type (refunds, contributions made, independent expenditures)'
            ELSE 'electronic filing in the cycle: a Schedule A type' END AS where_, b.src, count(*) AS rows, sum(TRANSACTION_AMT) AS amount
FROM bulk_sa b ANTI JOIN sa24 s ON s.filing = b.FILE_NUM AND s.tran_id = b.TRAN_ID GROUP BY ALL ORDER BY 3 DESC""")
show("Q4e. Cents: matched rows whose bulk amount differs from the filed one", """
SELECT count(*) FILTER (WHERE bulk_amount <> amount) AS rows_differ, count(*) FILTER (WHERE bulk_amount = -amount AND amount <> 0) AS sign_flipped,
    count(*) FILTER (WHERE abs(bulk_amount - amount) < 1 AND bulk_amount <> amount) AS under_a_dollar,
    sum(amount - bulk_amount) FILTER (WHERE NOT memo AND bulk_amount <> -amount) AS net_filed_minus_bulk,
    sum(abs(amount - bulk_amount)) FILTER (WHERE NOT memo AND bulk_amount <> -amount) AS gross
FROM j WHERE matched""")
PARTIES = "('C00003418','C00010603','C00000935','C00027466','C00042366','C00075820')"
show("Q4f. Q9f reproduced: the six parties' filed 11(a)(i) rows neither bulk file holds, on the filings their indiv rows name", f"""
WITH f AS (SELECT DISTINCT CMTE_ID, FILE_NUM FROM indiv WHERE CMTE_ID IN {PARTIES})
SELECT cs.name AS party, count(*) AS rows, sum(j.amount) AS amount, count(DISTINCT j.filing) AS filings
FROM j JOIN f ON f.FILE_NUM = j.filing JOIN cs ON cs.committee_id = f.CMTE_ID
WHERE NOT j.matched AND j.line IN ('SA11AI', 'SA11A1') AND NOT j.memo GROUP BY 1 ORDER BY 1""")
```

</details>

Output, run 2026-12-17T15:18:44Z:
**Q4a. Repeated keys: (FILE_NUM, TRAN_ID) among raw Schedule A rows of one filing, and among bulk rows  (45 s)**

| side | keys_repeated | rows_in_them |
|---|---|---|
| indiv + oth | 18,554 | 37,394 |
| raw Schedule A | 0 |  |

**Q4b. Raw Schedule A of the 2024 cycle's filings against indiv and oth on (FILE_NUM, TRAN_ID)  (3 s)**

| side | rows | filings | amount_not_memo | amount_memo |
|---|---|---|---|---|
| raw only | 247,462,552 | 47,948 | 17,978,760,346.10 | 60,183,269,640.64 |
| matched, indiv | 56,187,348 | 64,639 | 14,921,675,893.70 | 273,951,147.09 |
| matched, oth | 18,158,065 | 19,409 | 4,822,589,912.81 | 2,604,521,981.37 |

**Q4c. Raw-only rows: on filings bulk names at all, or on filings bulk has nothing of  (1 s)**

| filing_side | rows | filings | amount_not_memo |
|---|---|---|---|
| filing in bulk | 189,695,520 | 30,534 | 4,685,401,858.28 |
| filing not in bulk | 57,767,032 | 17,414 | 13,293,358,487.82 |

**Q4d. Bulk rows with no raw Schedule A row, by where their filing is  (36 s)**

| where_ | src | rows | amount |
|---|---|---|---|
| electronic filing in the cycle: a Schedule B or E type (refunds, contributions made, independent expenditures) | indiv | 1,839,384 | 169,372,612.00 |
| electronic filing in the cycle: a Schedule B or E type (refunds, contributions made, independent expenditures) | oth | 465,067 | 10,329,826,475.00 |
| electronic filing in the cycle: a Schedule A type | indiv | 145,266 | 44,344,070.00 |
| electronic filing in the cycle: a Schedule A type | oth | 42,241 | 84,700,226.00 |
| paper filing | indiv | 20,110 | 5,708,063.00 |
| paper filing | oth | 1,244 | 1,958,203.00 |
| filing outside the 2024 cycle by our placing | oth | 87 | 22,343,103.00 |
| filing outside the 2024 cycle by our placing | indiv | 23 | 8,085,837.00 |
| filing not in the window | indiv | 8 | 94,113.00 |
| filing not in the window | oth | 7 | 12,938.00 |

**Q4e. Cents: matched rows whose bulk amount differs from the filed one  (2 s)**

| rows_differ | sign_flipped | under_a_dollar | net_filed_minus_bulk | gross |
|---|---|---|---|---|
| 23,533,243 | 415,742 | 22,824,071 | 40,816,632.51 | 40,895,706.49 |

**Q4f. Q9f reproduced: the six parties' filed 11(a)(i) rows neither bulk file holds, on the filings their indiv rows name  (11 s)**

| party | rows | amount | filings |
|---|---|---|---|
| DCCC | 2,361 | 172,715.82 | 24 |
| DNC SERVICES CORP / DEMOCRATIC NATIONAL COMMITTEE | 20,962 | 1,733,072.22 | 23 |
| DSCC | 49,008 | 1,636,447.85 | 23 |
| NRCC | 26,703 | 1,921,147.20 | 6 |
| NRSC | 36 | 244,721.00 | 15 |
| REPUBLICAN NATIONAL COMMITTEE | 8,494 | 1,858,426.62 | 24 |

- **(`FILE_NUM`, `TRAN_ID`) is unique among a filing's Schedule A rows**: no repeat in 321.8M
  raw rows. The bulk files repeat 18,554 keys (37,394 rows).
- **The raw filing's number is the bulk row's `FILE_NUM`** for 75,986 filings (Q1g).
- Q4b's 247.5M raw-only rows are mostly superseded reports (amendments restate a whole report, and
  the bulk files keep the last), and the conduits' itemized-line rows. Q4d's bulk-only rows on
  electronic filings in the cycle are mostly not Schedule A at all: refunds (`22Y`), contributions
  made (`24K`), independent expenditures (`24A`, `24E`).
- **Cents.** 23.5M matched rows differ from their filed amount, 22.8M of them by under a dollar:
  the bulk files round to whole dollars. 415,742 have their sign flipped.
- **Q9's six parties, reproduced** (Q4f) to the row and the dollar for the DCCC, DNC, DSCC, NRSC and RNC. The
  NRCC is one row ($75) under Q9f: `indiv24.zip` was rewritten on 2026-12-13, after Q9's copy,
  and the likely reason is that it now holds that row; not checked.

## Q5. The named schedules

Counted filings here are Q6's R1 applied to every form: the latest filing of each amendment
chain.

<details><summary><code>q5.py</code></summary>

```python
# Counted filings of every form: the latest filing in each amendment chain (Q6's R1, applied to every form).
con.execute("CREATE OR REPLACE TABLE chain AS SELECT filing, committee_id, family, cvg_through, coalesce(amends, filing) AS root, amends FROM f24")
for i in range(10):
    if not con.execute("""UPDATE chain SET root = p.amends FROM chain p WHERE chain.root = p.filing AND p.amends IS NOT NULL AND p.amends <> chain.root""").fetchall()[0][0]:
        break
con.execute("CREATE OR REPLACE TABLE counted_any AS SELECT filing, committee_id, family, cvg_through FROM chain QUALIFY filing = max(filing) OVER (PARTITION BY committee_id, root)")
con.execute("""CREATE OR REPLACE TABLE tg AS SELECT t.*, f.committee_id AS filer, f.family, f.cvg_through, f.date_signed, f.day,
    t.filing IN (SELECT filing FROM counted_any) AS counted FROM target24 t JOIN f24 f USING (filing) WHERE t.version LIKE '8.%'""")
D = lambda c: f"try_cast({c} AS DECIMAL(16, 2))"
show("Q5a0. Form 3L's bundled rows (line SA3L) in the Schedule A extract", "SELECT count(*) AS rows, count(DISTINCT filing) AS filings, sum(amount) AS amount FROM sa24 WHERE line = 'SA3L'")
show("Q5a. The five schedules: all 2024 filings and counted ones", f"""
SELECT sheet, count(DISTINCT filing) AS filings, count(*) AS rows, count(DISTINCT filing) FILTER (WHERE counted) AS counted_filings,
    count(*) FILTER (WHERE counted) AS counted_rows, count(DISTINCT filer) FILTER (WHERE counted) AS filers,
    sum(CASE sheet WHEN 'SC' THEN {D('c19')} WHEN 'SD' THEN {D('c20')} WHEN 'F56' THEN {D('c18')} WHEN 'F92' THEN {D('c19')} WHEN 'SA3L' THEN {D('c21')} END) FILTER (WHERE counted) AS counted_row_dollars
FROM tg WHERE sheet IN ('SC', 'SC1', 'SC2', 'SD', 'F56', 'F92', 'SA3L') GROUP BY 1 ORDER BY 1""")
# Loans: one item per (filer, lender, incurred date, original amount); its latest balance is the last report's.
con.execute("""CREATE OR REPLACE TABLE loan AS
SELECT filer, upper(trim(coalesce(nullif(c6, ''), c7 || ', ' || c8))) AS lender, c5 AS entity, c22 AS incurred, try_cast(c19 AS DECIMAL(16, 2)) AS original,
    try_cast(c21 AS DECIMAL(16, 2)) AS balance, try_cast(c20 AS DECIMAL(16, 2)) AS paid, c26 AS personal_funds, cvg_through, filing, c3 AS tran_id
FROM tg WHERE sheet = 'SC' AND counted""")
show("Q5b. Loans (Schedule C): rows against distinct loans at their latest balance", """
WITH item AS (SELECT filer, lender, incurred, original, arg_max(balance, cvg_through || lpad(filing::VARCHAR, 9, '0')) AS latest_balance, count(*) AS reports,
                     bool_or(personal_funds = 'Y') AS personal, any_value(entity) AS entity FROM loan GROUP BY 1, 2, 3, 4)
SELECT (SELECT count(*) FROM loan) AS rows, (SELECT sum(original) FROM loan) AS row_sum_original, (SELECT sum(balance) FROM loan) AS row_sum_balance,
    count(*) AS loans, sum(original) AS loans_original, sum(latest_balance) AS loans_latest_balance,
    count(*) FILTER (WHERE entity = 'CAN' OR personal) AS candidate_loans, sum(original) FILTER (WHERE entity = 'CAN' OR personal) AS candidate_original
FROM item""")
show("Q5c. The ten largest loans", """
SELECT l.filer AS committee_id, any_value(cs.name) AS name, lender, incurred, original, arg_max(balance, cvg_through) AS latest_balance, count(*) AS reports
FROM loan l LEFT JOIN cs ON cs.committee_id = l.filer GROUP BY l.filer, lender, incurred, original ORDER BY original DESC LIMIT 10""")
show("Q5d. What indiv and oth hold of loans: loan receipts 16C-16R on the counted covers", """
SELECT src, TRANSACTION_TP, count(*) AS rows, sum(TRANSACTION_AMT) AS amount FROM bulk_sa
WHERE TRANSACTION_TP SIMILAR TO '16[C-R]' AND FILE_NUM IN (SELECT filing FROM counted) GROUP BY ALL ORDER BY 4 DESC""")
con.execute("""CREATE OR REPLACE TABLE debt AS
SELECT filer, upper(trim(coalesce(nullif(c5, ''), c6 || ', ' || c7))) AS creditor, c4 AS entity, upper(trim(c16)) AS purpose,
    try_cast(c17 AS DECIMAL(16, 2)) AS beginning, try_cast(c18 AS DECIMAL(16, 2)) AS incurred, try_cast(c20 AS DECIMAL(16, 2)) AS balance, cvg_through, filing
FROM tg WHERE sheet = 'SD' AND counted""")
show("Q5e. Debts (Schedule D): rows against distinct debts at their latest balance", """
WITH item AS (SELECT filer, creditor, purpose, arg_max(balance, cvg_through || lpad(filing::VARCHAR, 9, '0')) AS latest_balance, sum(incurred) AS incurred, count(*) AS reports
              FROM debt GROUP BY 1, 2, 3)
SELECT (SELECT count(*) FROM debt) AS rows, (SELECT sum(balance) FROM debt) AS row_sum_balance, count(*) AS debts, sum(latest_balance) AS debts_latest_balance,
    sum(incurred) AS incurred_in_cycle, count(DISTINCT filer) AS filers,
    sum(latest_balance) FILTER (WHERE filer IN (SELECT committee_id FROM cs)) AS latest_balance_filers_in_committee_summary FROM item""")
show("Q5f. The ten largest debts at their latest balance", """
SELECT d.filer AS committee_id, any_value(cs.name) AS name, creditor, purpose, arg_max(balance, cvg_through) AS latest_balance, count(*) AS reports
FROM debt d LEFT JOIN cs ON cs.committee_id = d.filer GROUP BY d.filer, creditor, purpose ORDER BY latest_balance DESC LIMIT 10""")
# Donors of Form 5 spenders and Form 9 sponsors, and Form 3L's bundled gifts.
con.execute("""CREATE OR REPLACE TABLE donor AS
SELECT 'F56' AS sheet, filing, filer, counted, c3 AS tran_id, c4 AS entity, upper(trim(coalesce(nullif(c5, ''), c6 || ', ' || c7))) AS name, c6 AS last_name,
    c11 AS street, c15 AS zip, c17 AS date, try_cast(c18 AS DECIMAL(16, 2)) AS amount, c19 AS employer, c20 AS occupation FROM tg WHERE sheet = 'F56'
UNION ALL
SELECT 'F92', filing, filer, counted, c3, c6, upper(trim(coalesce(nullif(c7, ''), c8 || ', ' || c9))), c8, c13, c17, c18, try_cast(c19 AS DECIMAL(16, 2)), NULL, NULL FROM tg WHERE sheet = 'F92'
UNION ALL
SELECT 'SA3L', s.filing, f.committee_id, s.filing IN (SELECT filing FROM counted_any), s.tran_id, s.entity, upper(trim(s.name)), s.name, s.city, s.zip, s.date, s.amount, s.employer, s.occupation
FROM sa24 s JOIN f24 f USING (filing) WHERE s.line = 'SA3L'""")
show("Q5g. Form 5, Form 9 and Form 3L rows on counted filings: fill rates and entity types", """
SELECT sheet, count(*) AS rows, sum(amount) AS amount, count(DISTINCT filer) AS filers,
    round(100.0 * count(*) FILTER (WHERE trim(coalesce(name, '')) NOT IN ('', ',')) / count(*), 1) AS pct_name,
    round(100.0 * count(*) FILTER (WHERE trim(coalesce(employer, '')) <> '') / count(*), 1) AS pct_employer,
    round(100.0 * count(*) FILTER (WHERE trim(coalesce(occupation, '')) <> '') / count(*), 1) AS pct_occupation,
    round(100.0 * count(*) FILTER (WHERE trim(coalesce(street, '')) <> '' AND trim(coalesce(zip, '')) <> '') / count(*), 1) AS pct_address,
    round(100.0 * count(*) FILTER (WHERE regexp_matches(date, '^[0-9]{8}$')) / count(*), 1) AS pct_date,
    round(100.0 * count(*) FILTER (WHERE entity = 'IND') / count(*), 1) AS pct_ind
FROM donor WHERE counted GROUP BY 1 ORDER BY 1""")
show("Q5h. The ten largest filers of each", """
SELECT * FROM (SELECT sheet, d.filer AS committee_id, any_value(cs.name) AS cs_name, count(*) AS rows, sum(amount) AS amount,
    row_number() OVER (PARTITION BY sheet ORDER BY sum(amount) DESC) AS rank FROM donor d LEFT JOIN cs ON cs.committee_id = d.filer WHERE counted GROUP BY 1, 2)
WHERE rank <= 10 ORDER BY sheet, rank""")
show("Q5i. What indiv and oth already hold of them, by (FILE_NUM, TRAN_ID)", """
SELECT d.sheet, count(*) AS rows, count(b.FILE_NUM) AS in_bulk, sum(d.amount) AS amount, sum(d.amount) FILTER (WHERE b.FILE_NUM IS NOT NULL) AS amount_in_bulk,
    string_agg(DISTINCT b.src || ':' || b.TRANSACTION_TP, ', ') AS bulk_types
FROM donor d LEFT JOIN bulk_sa b ON b.FILE_NUM = d.filing AND b.TRAN_ID = d.tran_id WHERE d.counted GROUP BY 1 ORDER BY 1""")
show("Q5j. indiv's type 19 and 19J (Form 9 donations) on 2024 filings, and how many match a raw F92 row", """
SELECT TRANSACTION_TP, count(*) AS rows, sum(TRANSACTION_AMT) AS amount,
    count(*) FILTER (WHERE EXISTS (SELECT 1 FROM donor d WHERE d.sheet = 'F92' AND d.filing = b.FILE_NUM AND d.tran_id = b.TRAN_ID)) AS match_f92
FROM bulk_sa b WHERE TRANSACTION_TP IN ('19', '19J') GROUP BY 1""")
show("Q5k. Form 9: can an amended statement be told from a second one?", """
SELECT form, count(*) AS filings, count(*) FILTER (WHERE amends IS NOT NULL) AS names_the_filing_it_amends,
    count(*) FILTER (WHERE amends IS NOT NULL AND amends IN (SELECT filing FROM f24)) AS amended_filing_in_window
FROM f24 WHERE family = 'F9' GROUP BY 1 ORDER BY 1""")
con.execute(f"COPY (SELECT sheet, filer, count(*) AS rows FROM (SELECT 'SC' AS sheet, filer FROM loan UNION ALL SELECT 'SD', filer FROM debt UNION ALL SELECT 'F56', filer FROM donor WHERE sheet = 'F56' AND counted) GROUP BY 1, 2 QUALIFY row_number() OVER (PARTITION BY sheet ORDER BY count(*) DESC) BETWEEN 6 AND 10) TO '{S}/q5_api.csv' (HEADER true)")
```

</details>

Output, run 2026-12-17T15:22:41Z:
**Q5a0. Form 3L's bundled rows (line SA3L) in the Schedule A extract  (0 s)**

| rows | filings | amount |
|---|---|---|
| 591 | 260 | 59,812,626.22 |

**Q5a. The five schedules: all 2024 filings and counted ones  (0 s)**

| sheet | filings | rows | counted_filings | counted_rows | filers | counted_row_dollars |
|---|---|---|---|---|---|---|
| F56 | 155 | 15,358 | 113 | 10,905 | 54 | 17,463,738.22 |
| F92 | 3 | 13 | 3 | 13 | 2 | 7,540,526.12 |
| SC | 12,723 | 80,556 | 10,080 | 59,829 | 1,737 | 5,959,826,102.87 |
| SC1 | 87 | 111 | 57 | 74 | 29 |  |
| SC2 | 182 | 281 | 142 | 211 | 26 |  |
| SD | 16,774 | 157,884 | 12,737 | 110,701 | 2,152 | 1,073,038,985.30 |

**Q5b. Loans (Schedule C): rows against distinct loans at their latest balance  (0 s)**

| rows | row_sum_original | row_sum_balance | loans | loans_original | loans_latest_balance | candidate_loans | candidate_original |
|---|---|---|---|---|---|---|---|
| 59,829 | 5,959,826,102.87 | 5,122,790,647.33 | 10,313 | 1,070,881,473.15 | 719,276,391.93 | 9,384 | 827,697,981.41 |

**Q5c. The ten largest loans  (0 s)**

| committee_id | name | lender | incurred | original | latest_balance | reports |
|---|---|---|---|---|---|---|
| C00484642 | SMP | AMALGAMATED BANK | 20241023 | 25,000,000.00 | 25,000,000.00 | 2 |
| C00000935 | DCCC | BANK OF AMERICA, N.A. | 20240916 | 20,000,000.00 | 20,000,000.00 | 2 |
| C00042366 | DSCC | AMALGAMATED BANK | 20240628 | 20,000,000.00 | 20,000,000.00 | 3 |
| C00000935 | DCCC | BANK OF AMERICA, N.A. | 20221003 | 20,000,000.00 | 0.00 | 4 |
| C00042366 | DSCC | AMALGAMATED BANK | 20220729 | 20,000,000.00 | 0.00 | 6 |
| C00075820 | NRCC | "CHAIN BRIDGE BANK N.A." | 20241016 | 15,000,000.00 | 15,000,000.00 | 3 |
| C00075820 | NRCC | "CHAIN BRIDGE BANK" | 20220831 | 15,000,000.00 | 0.00 | 5 |
| C00484642 | SMP | AMALGAMATED BANK | 20221020 | 10,000,000.00 | 0.00 | 1 |
| C00000935 | DCCC | BANK OF AMERICA, N.A. | 20240916 | 10,000,000.00 | 10,000,000.00 | 1 |
| C00653196 | DAVID TRONE FOR MARYLAND | TRONE, DAVID | 20220627 | 10,000,000.00 | 9,949,194.00 | 9 |

**Q5d. What indiv and oth hold of loans: loan receipts 16C-16R on the counted covers  (0 s)**

| src | TRANSACTION_TP | rows | amount |
|---|---|---|---|
| oth | 16C | 3,970 | 413,267,487.00 |
| oth | 16G | 116 | 2,074,126.00 |
| oth | 16F | 3 | 512,581.00 |

**Q5e. Debts (Schedule D): rows against distinct debts at their latest balance  (0 s)**

| rows | row_sum_balance | debts | debts_latest_balance | incurred_in_cycle | filers | latest_balance_filers_in_committee_summary |
|---|---|---|---|---|---|---|
| 110,701 | 1,073,038,985.30 | 16,153 | 199,013,605.81 | 349,806,895.85 | 2,152 | 102,995,126.76 |

**Q5f. The ten largest debts at their latest balance  (0 s)**

| committee_id | name | creditor | purpose | latest_balance | reports |
|---|---|---|---|---|---|
| C00840389 |  | JOSEPH LUIZ GONZAGA III NNE | GENERAL FUND | 25,216,734.60 | 1 |
| C00840389 |  | JOSEPH LUIZ GONZAGA  NNE | CANDIDATE SALARY/COMMITTEE OBLIGATIONS | 25,043,346.92 | 1 |
| C00840389 |  | JOSEPH LUIZ GONZAGA III NNE | CANDIDATE SALARY/COMMITTEE OBLIGATIONS | 24,893,209.99 | 1 |
| C00840389 |  | JOSEPH LUIZ GONZAGA  NNE | OR AGGREGATE AT THIS TIME FOR CANDIDATE SALARY ACCOUNTTING FEE'S TO CORRECT ALL REPORTS | 20,000,000.00 | 2 |
| C00828541 | NEVER SURRENDER, INC. | TMONE LLC DBA MASS MARKETS | TELEMARKETING & DATA MANAGEMENT SERVICES | 11,045,327.17 | 2 |
| C00828541 | NEVER SURRENDER, INC. | USSS | REFUND: TRAVEL: AIR | 4,676,752.79 | 16 |
| C00004036 | SEIU COPE (SERVICE EMPLOYEES INTERNATIONAL UNION COMMITTEE ON POLITICAL EDUCATION) | SEIU GENERAL FUND | STICKERS, RALLY SIGNS, BUTTONS, T-SHIRTS, SALARY & BENEFITS | 1,501,557.35 | 4 |
| C00388876 | AMERICA COMING TOGETHER | ACXIOM CORPORATION | CONSULTING COMPUTERS - DISPUTED | 1,035,161.23 | 8 |
| C00496497 | NEWT 2012 | MOBY DICK AIRWAYS, LTD | AIR TRAVEL | 977,322.00 | 8 |
| C00890392 | BUILDING AMERICA | MOVEMENT LABS, LLC | TEXTING SERVICES | 854,642.75 | 3 |

**Q5g. Form 5, Form 9 and Form 3L rows on counted filings: fill rates and entity types  (0 s)**

| sheet | rows | amount | filers | pct_name | pct_employer | pct_occupation | pct_address | pct_date | pct_ind |
|---|---|---|---|---|---|---|---|---|---|
| F56 | 10,905 | 17,463,738.22 | 54 | 100.00 | 98.10 | 98.00 | 100.00 | 100.00 | 98.80 |
| F92 | 13 | 7,540,526.12 | 2 | 100.00 | 0.00 | 0.00 | 100.00 | 100.00 | 0.00 |
| SA3L | 502 | 53,181,261.03 | 67 | 100.00 | 48.20 | 47.20 | 100.00 | 0.00 | 47.80 |

**Q5h. The ten largest filers of each  (0 s)**

| sheet | committee_id | cs_name | rows | amount | rank |
|---|---|---|---|---|---|
| F56 | C90018904 | THE CONSERVATIVE CAUCUS DBA AMERICANS FOR CONSTITUTIONAL LIBERTY | 10,095 | 2,919,959.75 | 1 |
| F56 | C90016627 | WORKER POWER | 1 | 2,000,000.00 | 2 |
| F56 | C90018300 | MID-ATLANTIC LABORERS POLITICAL EDUCATION FUND | 20 | 1,556,879.61 | 3 |
| F56 | C90016106 | AFL-CIO COMMITTEE ON POLITICAL EDUCATION TREASURY FUND | 3 | 1,546,157.99 | 4 |
| F56 | C90019472 | MONTANA RURAL VOTERS (WORC) | 20 | 1,469,083.33 | 5 |
| F56 | C90022476 | STAND UP FOR OHIO (OHIO ORGANIZING CAMPAIGN) | 7 | 1,218,200.82 | 6 |
| F56 | C90022229 | BRIGHTER FUTURE ALLIANCE | 32 | 1,028,183.20 | 7 |
| F56 | C90016510 | PLANNED PARENTHOOD ADVOCATES OF WISCONSIN POLITICAL FUND | 9 | 1,025,078.90 | 8 |
| F56 | C90016023 | 32BJ UNITED AMERICAN DREAM FUND | 6 | 337,500.00 | 9 |
| F56 | C90019357 | FOOD AND WATER ACTION | 5 | 320,180.00 | 10 |
| F92 | C30003412 |  | 11 | 7,385,526.12 | 1 |
| F92 | C30001978 |  | 2 | 155,000.00 | 2 |
| SA3L | C00042366 | DSCC | 79 | 9,382,059.26 | 1 |
| SA3L | C00867937 | TRUMP 47 COMMITTEE, INC. | 17 | 9,185,798.06 | 2 |
| SA3L | C00744946 | HARRIS VICTORY FUND | 13 | 9,110,862.90 | 3 |
| SA3L | C00000935 | DCCC | 149 | 6,869,557.50 | 4 |
| SA3L | C00842336 | BELLFORMISSOURI | 4 | 3,166,328.62 | 5 |
| SA3L | C00606939 | ROSEN FOR NEVADA | 11 | 1,829,265.15 | 6 |
| SA3L | C00795211 | DON DAVIS FOR NC | 8 | 1,397,063.70 | 7 |
| SA3L | C00264564 | MENENDEZ FOR SENATE | 3 | 1,081,865.00 | 8 |
| SA3L | C00431056 | BOB CASEY FOR SENATE INC | 14 | 912,875.57 | 9 |
| SA3L | C00770941 | TRUMP SAVE AMERICA JOINT FUNDRAISING COMMITTEE | 4 | 903,350.00 | 10 |

**Q5i. What indiv and oth already hold of them, by (FILE_NUM, TRAN_ID)  (1 s)**

| sheet | rows | in_bulk | amount | amount_in_bulk | bulk_types |
|---|---|---|---|---|---|
| F56 | 10,905 | 10,743 | 17,463,738.22 | 15,491,083.74 | indiv:10 |
| F92 | 13 | 0 | 7,540,526.12 |  |  |
| SA3L | 502 | 0 | 53,181,261.03 |  |  |

**Q5j. indiv's type 19 and 19J (Form 9 donations) on 2024 filings, and how many match a raw F92 row  (0 s)**

| TRANSACTION_TP | rows | amount | match_f92 |
|---|---|---|---|

**Q5k. Form 9: can an amended statement be told from a second one?  (0 s)**

| form | filings | names_the_filing_it_amends | amended_filing_in_window |
|---|---|---|---|
| F9A | 18 | 18 | 17 |
| F9N | 38 | 0 | 0 |

<details><summary><code>api.py</code></summary>

```python
import json, os, urllib.request, urllib.error
K = os.environ["FEC_API_KEY"]
calls = 0
def get(path):
    global calls
    calls += 1
    req = urllib.request.Request("https://api.open.fec.gov/v1" + path, headers={"X-Api-Key": K})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": e.code, "body": e.read()[:200].decode(errors="replace")}
EP = {"SC": ("/schedules/schedule_c/", "cycle=2024"), "SD": ("/schedules/schedule_d/", "cycle=2024"),
      "F56": ("/schedules/schedule_a_form5/", "two_year_transaction_period=2024")}
rows = []
for sheet, (ep, cyc) in EP.items():
    d = get(f"{ep}?{cyc}&per_page=1")
    n = d.get("pagination", {}).get("count")
    rows.append((sheet, "(all filers)", n, (n + 99) // 100 if n else None, None, None, None, d.get("error")))
    for filer, ours in con.execute("SELECT filer, rows FROM read_csv_auto(?) WHERE sheet = ?", [f"{S}/q5_api.csv", sheet]).fetchall():
        d = get(f"{ep}?{cyc}&committee_id={filer}&per_page=100")
        res = d.get("results", [])
        keys = [(int(x["file_number"]), x["transaction_id"]) for x in res if x.get("file_number")]
        con.execute("CREATE OR REPLACE TEMP TABLE k (filing BIGINT, tran_id VARCHAR)")
        if keys:
            con.executemany("INSERT INTO k VALUES (?, ?)", keys)
        src = "sa24" if sheet == "SA3L" else "target24"
        hit, hit_counted = con.execute(f"""SELECT count(*) FILTER (WHERE EXISTS (SELECT 1 FROM target24 t WHERE t.filing = k.filing AND t.c3 = k.tran_id)),
            count(*) FILTER (WHERE k.filing IN (SELECT filing FROM counted_any)) FROM k""").fetchall()[0]
        rows.append((sheet, filer, d.get("pagination", {}).get("count"), None, ours, len(keys), hit, hit_counted if "error" not in d else d.get("error")))
con.execute("CREATE OR REPLACE TABLE api_q5 (sheet VARCHAR, filer VARCHAR, api_rows BIGINT, calls_full_pull BIGINT, our_counted_rows BIGINT, api_rows_read BIGINT, found_in_raw BIGINT, on_counted_filings VARCHAR)")
con.executemany("INSERT INTO api_q5 VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
# Q6: FEC's most-recent flag on the filings the rules disagree on, up to 200.
diff = [r[0] for r in con.execute("""
    WITH p AS (SELECT filing, count(DISTINCT rule) AS n FROM picks WHERE rule NOT LIKE 'R4%' GROUP BY 1)
    SELECT p.filing FROM p JOIN cov USING (filing) WHERE p.n < 4 AND cov.medium = 'electronic' ORDER BY hash(p.filing) LIMIT 200""").fetchall()]
flags = []
for i in range(0, len(diff), 100):
    q = "&".join(f"file_number={n}" for n in diff[i:i + 100])
    d = get(f"/filings/?per_page=100&{q}")
    flags += [(x["file_number"], x.get("most_recent"), x.get("amendment_indicator"), x.get("form_type")) for x in d.get("results", [])]
con.execute("CREATE OR REPLACE TABLE api_q6 (filing BIGINT, most_recent BOOLEAN, amendment_indicator VARCHAR, form_type VARCHAR)")
if flags:
    con.executemany("INSERT INTO api_q6 VALUES (?, ?, ?, ?)", flags)
d = get("/filings/?cycle=2024&filer_type=paper&per_page=1")
d2 = get("/filings/?cycle=2024&filer_type=paper&form_type=F3X&per_page=1")
print("paper 2024 filings (API):", d.get("pagination", {}).get("count"), d.get("error"), "| of them F3X:", d2.get("pagination", {}).get("count"))
print("calls", calls, "| rule-disagreement filings sent", len(diff), "returned", len(flags))
show("Q5l. FEC's API against the raw filings, five filers per schedule (2024)", "SELECT * FROM api_q5")
show("Q6g. FEC's most-recent flag on the filings the rules disagree on, by which rules pick each", """
WITH p AS (SELECT filing, string_agg(left(rule, 3), ' ' ORDER BY rule) AS picked_by FROM picks WHERE rule NOT LIKE 'R4%' GROUP BY 1)
SELECT picked_by, count(*) AS filings, count(*) FILTER (WHERE a.most_recent) AS most_recent_true, count(*) FILTER (WHERE NOT a.most_recent) AS most_recent_false
FROM api_q6 a JOIN p USING (filing) GROUP BY 1 ORDER BY 2 DESC""")
```

</details>

<details><summary><code>api2.py</code></summary>

```python
import json, os, urllib.request, urllib.error
K = os.environ["FEC_API_KEY"]
calls = 0
def get(path):
    global calls
    calls += 1
    req = urllib.request.Request("https://api.open.fec.gov/v1" + path, headers={"X-Api-Key": K})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": e.code, "body": e.read()[:200].decode(errors="replace")}
# Schedule C ignores cycle (a 2026 row came back for cycle=2022); report_year narrows it. Schedule D takes coverage dates.
# Form 5's endpoint ignores committee_id, so only its cycle total is compared.
EP = {"SC": ("/schedules/schedule_c/", "report_year=2023&report_year=2024"),
      "SD": ("/schedules/schedule_d/", "min_coverage_end_date=2023-01-01&max_coverage_end_date=2024-12-31"),
      "F56": ("/schedules/schedule_a_form5/", "two_year_transaction_period=2024")}
rows = []
for sheet, (ep, cyc) in EP.items():
    d = get(f"{ep}?{cyc}&per_page=1")
    n = d.get("pagination", {}).get("count")
    rows.append((sheet, "(all filers)", n, (n + 99) // 100 if n else None, None, None, None, d.get("error")))
    for filer, ours in con.execute("SELECT filer, rows FROM read_csv_auto(?) WHERE sheet = ? AND sheet <> 'F56'", [f"{S}/q5_api.csv", sheet]).fetchall():
        d = get(f"{ep}?{cyc}&committee_id={filer}&per_page=100")
        res = d.get("results", [])
        keys = [(int(x["file_number"]), x["transaction_id"]) for x in res if x.get("file_number")]
        con.execute("CREATE OR REPLACE TEMP TABLE k (filing BIGINT, tran_id VARCHAR)")
        if keys:
            con.executemany("INSERT INTO k VALUES (?, ?)", keys)
        src = "sa24" if sheet == "SA3L" else "target24"
        hit, hit_counted = con.execute(f"""SELECT count(*) FILTER (WHERE EXISTS (SELECT 1 FROM target24 t WHERE t.filing = k.filing AND t.c3 = k.tran_id)),
            count(*) FILTER (WHERE k.filing IN (SELECT filing FROM counted_any)) FROM k""").fetchall()[0]
        rows.append((sheet, filer, d.get("pagination", {}).get("count"), None, ours, len(keys), hit, hit_counted if "error" not in d else d.get("error")))
con.execute("CREATE OR REPLACE TABLE api_q5 (sheet VARCHAR, filer VARCHAR, api_rows BIGINT, calls_full_pull BIGINT, our_counted_rows BIGINT, api_rows_read BIGINT, found_in_raw BIGINT, on_counted_filings VARCHAR)")
con.executemany("INSERT INTO api_q5 VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
d = None
print("calls", calls)
show("Q5l. FEC's API against the raw filings, five filers per schedule (2024)", "SELECT * FROM api_q5")
```

</details>

Output, run 2026-12-17:
calls 13

**Q5l. FEC's API against the raw filings, five filers per schedule (2024)  (0 s)**

| sheet | filer | api_rows | calls_full_pull | our_counted_rows | api_rows_read | found_in_raw | on_counted_filings |
|---|---|---|---|---|---|---|---|
| SC | (all filers) | 768,080 | 7,681 |  |  |  |  |
| SC | C00581926 | 2,937 |  | 974 | 100 | 23 | 23 |
| SC | C00447474 | 2,203 |  | 814 | 100 | 72 | 72 |
| SC | C00495507 | 2,928 |  | 740 | 100 | 39 | 39 |
| SC | C00721548 | 1,297 |  | 561 | 100 | 21 | 21 |
| SC | C00565366 | 2,272 |  | 536 | 100 | 3 | 3 |
| SD | (all filers) | 111,497 | 1,115 |  |  |  |  |
| SD | C00700187 | 1,736 |  | 1,736 | 100 | 100 | 100 |
| SD | C00691931 | 1,684 |  | 1,684 | 100 | 100 | 100 |
| SD | C00606962 | 1,510 |  | 1,510 | 100 | 100 | 100 |
| SD | C00495010 | 1,396 |  | 1,396 | 100 | 100 | 100 |
| SD | C00869073 | 1,285 |  | 1,285 | 100 | 100 | 100 |
| F56 | (all filers) | 10,856 | 109 |  |  |  |  |

- **Loans (Schedule C).** 59,829 rows on counted filings are 10,313 loans: the raw rows sum to
  $5.96B original, the loans to $1.07B, at a latest balance of $719M. 9,384 loans ($828M) are a
  candidate's own. The bulk files hold the receipts of 4,089 ($416M, `16C`, `16G`, `16F` in
  `oth`), with no lender's terms or balance. **API:** `schedule_c` filters neither by `cycle` nor
  `report_year` (both return the committee's every cycle: 2,937 rows for C00581926, against our
  974 for 2024), so a full pull is the whole table, 7,681 calls; every API row read that sits on
  a 2024 filing is in the raw filings. Q5b counts a loan once per (committee, lender, date incurred, original amount), and Q5e a
  debt once per (committee, creditor, purpose). **Page question:** *who lent this campaign its money, on
  what terms, and how much is still owed?* — David Trone's $9.95M still owed to himself on his last
  report of the cycle.
- **Debts (Schedule D).** 110,701 rows are 16,153 debts: $1.07B as rows, $199M at their latest
  balance, $103M of it at committees FEC summarizes. The rest is one filer's impossible debts
  (C00840389, $95M to its own candidate) and other committees FEC does not summarize.
  **API:** `schedule_d` with coverage dates returns exactly our rows for all five filers (1,736,
  1,684, 1,510, 1,396 and 1,285), and 111,497 rows for the cycle against our 110,701: a full pull
  is 1,115 calls. **Page question:** *what does this committee owe, and to whom?* — Never
  Surrender's $11.0M to its telemarketer.
- **Form 5 contributors (F56).** 10,905 rows ($17.5M) at 54 filers on counted filings; 10,743
  ($15.5M) are in `indiv` already as type 10 under the same (`FILE_NUM`, `TRAN_ID`). Fill rates are
  near complete and 98.8% are individuals. **API:** `schedule_a_form5` holds 10,856 rows for 2024
  and ignores `committee_id`. **Page question:** none the bulk files cannot already answer.
- **Form 9 contributors (F92).** 13 rows, $7.5M, at 2 filers in 2024, with no employer or
  occupation fields in the form; `indiv` holds no type 19 for 2024. **Form 9 amendments can be
  told apart:** all 18 `F9A` name the statement they amend, 17 of them in the window. **Page
  question:** who paid for an electioneering ad — but 2024 has too few rows to answer it.
- **Form 3L bundlers (`SA3L`).** A Schedule A line of Form 3L, read with Schedule A's columns: 502
  rows on counted filings, $53.2M, at 67 committees, each a lobbyist or registrant by name;
  `lobbyist_bundle` holds only each report's two totals. No API endpoint. **Page question:**
  *which lobbyists bundled money for this candidate, and how much?* — Bob Casey's 14 bundled rows,
  $912,876.

Loans and debts carry their names and amounts on nearly every row:

<details><summary><code>q5m.py</code></summary>

```python
show("Q5m. Loans and debts on counted filings: fill rates", """
SELECT 'SC loans' AS sheet, count(*) AS rows, round(100.0 * count(*) FILTER (WHERE nullif(trim(lender), ',') IS NOT NULL) / count(*), 1) AS pct_name,
    round(100.0 * count(*) FILTER (WHERE entity IS NOT NULL AND entity <> '') / count(*), 1) AS pct_entity,
    round(100.0 * count(*) FILTER (WHERE incurred IS NOT NULL AND incurred <> '') / count(*), 1) AS pct_date,
    round(100.0 * count(*) FILTER (WHERE original IS NOT NULL) / count(*), 1) AS pct_amount,
    round(100.0 * count(*) FILTER (WHERE balance IS NOT NULL) / count(*), 1) AS pct_balance, NULL AS pct_purpose FROM loan
UNION ALL
SELECT 'SD debts', count(*), round(100.0 * count(*) FILTER (WHERE nullif(trim(creditor), ',') IS NOT NULL) / count(*), 1),
    round(100.0 * count(*) FILTER (WHERE entity IS NOT NULL AND entity <> '') / count(*), 1), NULL, NULL,
    round(100.0 * count(*) FILTER (WHERE balance IS NOT NULL) / count(*), 1),
    round(100.0 * count(*) FILTER (WHERE purpose IS NOT NULL AND purpose <> '') / count(*), 1) FROM debt""")
```

</details>

Output, run 2026-12-17T15:49:36Z:
**Q5m. Loans and debts on counted filings: fill rates  (0 s)**

| sheet | rows | pct_name | pct_entity | pct_date | pct_amount | pct_balance | pct_purpose |
|---|---|---|---|---|---|---|---|
| SC loans | 59,829 | 100.00 | 99.90 | 100.00 | 100.00 | 100.00 |  |
| SD debts | 110,701 | 100.00 | 100.00 |  |  | 100.00 | 99.70 |

## Q6. Which filing counts

<details><summary><code>q6.py</code></summary>

```python
# Covers of the 2024 cycle, electronic and paper, each in its amendment chain.
con.execute(f"""
CREATE OR REPLACE TABLE cov AS
SELECT filing, 'electronic' AS medium, committee_id, family, form, report_code, cvg_from, cvg_through, line_itemized, amends,
    coalesce(amends, filing) AS root, day
FROM f24 WHERE family IN ('F3', 'F3X', 'F3P')
UNION ALL
SELECT filing, 'paper', committee_id, regexp_replace(upper(form), '[NAT]$', ''), form, report_code, cvg_from, cvg_through,
    line_itemized, NULL, filing, day
FROM read_parquet('{S}/out/paper/*/filing.parquet', union_by_name = true)
WHERE regexp_replace(upper(form), '[NAT]$', '') IN ('F3', 'F3X', 'F3P') AND cvg_through BETWEEN '20230101' AND '20241231'
QUALIFY row_number() OVER (PARTITION BY filing ORDER BY day) = 1""")
# An amendment names the filing it amends (HDR's FEC-<number>), which may itself be an amendment: follow to the root.
for i in range(10):
    n = con.execute("""UPDATE cov SET root = p.amends FROM cov p
        WHERE cov.root = p.filing AND p.amends IS NOT NULL AND p.amends <> cov.root""").fetchall()[0][0]
    if not n:
        break
# A paper cover joins the electronic chain with its committee and coverage end; else it is a chain of its own.
con.execute("""UPDATE cov SET root = e.root FROM (SELECT committee_id, cvg_through, min(root) AS root FROM cov WHERE medium = 'electronic' GROUP BY ALL) e
    WHERE cov.medium = 'paper' AND e.committee_id = cov.committee_id AND e.cvg_through = cov.cvg_through""")
con.execute("""CREATE OR REPLACE TABLE itemrows AS SELECT filing, sum(rows) AS rows FROM census24
    WHERE form_type IN ('SA11AI', 'SA11A1', 'SA17A') GROUP BY 1""")
con.execute("""CREATE OR REPLACE TABLE named AS SELECT DISTINCT CMTE_ID AS committee_id, FILE_NUM AS filing FROM indiv
    UNION SELECT DISTINCT CMTE_ID, FILE_NUM FROM oth""")
con.execute("""
CREATE OR REPLACE TABLE picks AS
SELECT 'R1 latest, paper included' AS rule, committee_id, filing FROM cov QUALIFY filing = max(filing) OVER (PARTITION BY committee_id, root)
UNION ALL
SELECT 'R2 latest electronic', committee_id, filing FROM cov WHERE medium = 'electronic'
    QUALIFY filing = max(filing) OVER (PARTITION BY committee_id, root)
UNION ALL
SELECT 'R3 latest with itemized rows or line', committee_id, filing FROM cov LEFT JOIN itemrows USING (filing)
    WHERE coalesce(itemrows.rows, 0) > 0 OR coalesce(line_itemized, 0) <> 0
    QUALIFY filing = max(filing) OVER (PARTITION BY committee_id, root)
UNION ALL
SELECT 'R4 the filings bulk rows name', committee_id, filing FROM cov SEMI JOIN named USING (committee_id, filing)
UNION ALL
SELECT 'R2b latest electronic by coverage end, not chain', committee_id, filing FROM cov WHERE medium = 'electronic'
    QUALIFY filing = max(filing) OVER (PARTITION BY committee_id, cvg_through)""")
con.execute("""
CREATE OR REPLACE TABLE score AS
SELECT *, CASE WHEN abs(picked_line - item) <= 0.01 * abs(item) THEN 'within 1%'
               WHEN picked_line > item THEN 'over' ELSE 'under' END AS verdict
FROM (SELECT r.rule, cs.committee_id, cs.name, cs.cmte_tp, cs.item, coalesce(sum(c.line_itemized), 0) AS picked_line, count(c.filing) AS filings
      FROM cs CROSS JOIN (SELECT DISTINCT rule FROM picks) r
      LEFT JOIN picks p ON p.rule = r.rule AND p.committee_id = cs.committee_id
      LEFT JOIN cov c ON c.filing = p.filing
      WHERE cs.item IS NOT NULL GROUP BY ALL)""")
show("Q6a. Each rule against INDV_ITEM_CONTB, every 2024 committee with the figure", """
SELECT rule, count(*) AS committees, count(*) FILTER (WHERE verdict = 'within 1%') AS within_1pct,
    count(*) FILTER (WHERE verdict = 'over') AS over, count(*) FILTER (WHERE verdict = 'under') AS under,
    sum(item) AS fec_itemized, sum(picked_line) AS picked_line,
    sum(abs(picked_line - item)) FILTER (WHERE verdict <> 'within 1%') AS abs_error_outside_1pct
FROM score GROUP BY 1 ORDER BY 1""")
show("Q6b. The DSCC's June 2024 (1804570) and the NRCC's September (1833804) under each rule", """
SELECT s.rule, s.name, s.item, s.picked_line, s.picked_line - s.item AS minus_fec, s.verdict,
    bool_or(p.filing IN (1804570, 1833804)) AS picks_the_report
FROM score s LEFT JOIN picks p USING (rule, committee_id) WHERE s.committee_id IN ('C00042366', 'C00075820') GROUP BY ALL ORDER BY 2, 1""")
show("Q6c. Electronic covers' chains: filings per chain, and chains whose filings differ in coverage", """
SELECT count(DISTINCT root) AS chains, count(*) AS filings, count(*) FILTER (WHERE amends IS NOT NULL) AS amendments,
    count(*) FILTER (WHERE amends IS NOT NULL AND amends NOT IN (SELECT filing FROM cov)) AS amends_a_filing_not_in_window,
    (SELECT count(*) FROM (SELECT root FROM cov WHERE medium = 'electronic' GROUP BY root HAVING count(DISTINCT cvg_through) > 1)) AS chains_with_two_coverage_ends,
    count(*) FILTER (WHERE medium = 'paper') AS paper_covers
FROM cov""")
```

</details>

Output, run 2026-12-17T15:14:54Z:
**Q6a. Each rule against INDV_ITEM_CONTB, every 2024 committee with the figure  (0 s)**

| rule | committees | within_1pct | over | under | fec_itemized | picked_line | abs_error_outside_1pct |
|---|---|---|---|---|---|---|---|
| R1 latest, paper included | 13,673 | 13,432 | 14 | 227 | 15,590,924,658.72 | 15,587,448,052.25 | 13,867,197.65 |
| R2 latest electronic | 13,673 | 13,391 | 6 | 276 | 15,590,924,658.72 | 15,585,788,971.34 | 15,327,354.18 |
| R2b latest electronic by coverage end, not chain | 13,673 | 13,400 | 3 | 270 | 15,590,924,658.72 | 15,589,062,759.83 | 11,586,591.59 |
| R3 latest with itemized rows or line | 13,673 | 13,376 | 73 | 224 | 15,590,924,658.72 | 15,591,768,990.91 | 17,667,997.30 |
| R4 the filings bulk rows name | 13,673 | 13,282 | 8 | 383 | 15,590,924,658.72 | 15,567,606,805.84 | 23,600,222.68 |

**Q6b. The DSCC's June 2024 (1804570) and the NRCC's September (1833804) under each rule  (0 s)**

| rule | name | item | picked_line | minus_fec | verdict | picks_the_report |
|---|---|---|---|---|---|---|
| R1 latest, paper included | DSCC | 110,889,568.26 | 110,889,568.26 | 0.00 | within 1% | True |
| R2 latest electronic | DSCC | 110,889,568.26 | 110,889,568.26 | 0.00 | within 1% | True |
| R2b latest electronic by coverage end, not chain | DSCC | 110,889,568.26 | 110,889,568.26 | 0.00 | within 1% | True |
| R3 latest with itemized rows or line | DSCC | 110,889,568.26 | 110,889,568.26 | 0.00 | within 1% | True |
| R4 the filings bulk rows name | DSCC | 110,889,568.26 | 104,970,591.09 | -5,918,977.17 | under | False |
| R1 latest, paper included | NRCC | 44,264,299.05 | 49,042,932.07 | 4,778,633.02 | over | True |
| R2 latest electronic | NRCC | 44,264,299.05 | 49,042,932.07 | 4,778,633.02 | over | True |
| R2b latest electronic by coverage end, not chain | NRCC | 44,264,299.05 | 49,042,932.07 | 4,778,633.02 | over | True |
| R3 latest with itemized rows or line | NRCC | 44,264,299.05 | 49,042,932.07 | 4,778,633.02 | over | True |
| R4 the filings bulk rows name | NRCC | 44,264,299.05 | 44,264,299.05 | 0.00 | within 1% | False |

**Q6c. Electronic covers' chains: filings per chain, and chains whose filings differ in coverage  (0 s)**

| chains | filings | amendments | amends_a_filing_not_in_window | chains_with_two_coverage_ends | paper_covers |
|---|---|---|---|---|---|
| 113,778 | 131,368 | 17,581 | 5 | 39 | 1,776 |

<details><summary><code>q6d.py</code></summary>

```python
con.execute("""
CREATE OR REPLACE TABLE residue AS
WITH off AS (SELECT * FROM score WHERE verdict <> 'within 1%'),
unnamed AS (SELECT p.rule, p.committee_id, sum(c.line_itemized) AS line, count(*) AS n FROM picks p JOIN cov c USING (filing)
            WHERE NOT EXISTS (SELECT 1 FROM named WHERE named.filing = p.filing) GROUP BY ALL),
passed AS (SELECT r.rule, n.committee_id, sum(c.line_itemized) AS line, count(*) AS n FROM (SELECT DISTINCT rule FROM picks) r
           CROSS JOIN named n JOIN cov c ON c.filing = n.filing AND c.committee_id = n.committee_id
           WHERE NOT EXISTS (SELECT 1 FROM picks p WHERE p.rule = r.rule AND p.filing = n.filing) GROUP BY ALL)
SELECT off.*, off.picked_line - off.item AS minus_fec, u.line AS unnamed_line, u.n AS unnamed_filings, pa.line AS passed_line, pa.n AS passed_filings,
    CASE WHEN off.filings = 0 THEN 'no cover of the cycle in the window'
         WHEN off.verdict = 'over' AND abs(off.picked_line - off.item - coalesce(u.line, 0)) <= greatest(0.01 * abs(off.item), 1)
             THEN 'FEC lacks a report the filings hold'
         WHEN off.verdict = 'under' AND abs(off.item - off.picked_line - coalesce(pa.line, 0)) <= greatest(0.01 * abs(off.item), 1)
             THEN 'FEC adds a filing the rule passes over'
         WHEN off.committee_id IN (SELECT committee_id FROM neither) THEN 'a paper filing neither archive holds (Q1g)'
         ELSE 'other' END AS cause
FROM off LEFT JOIN unnamed u USING (rule, committee_id) LEFT JOIN passed pa USING (rule, committee_id)""")
show("Q6d. Committees outside 1%, by cause", """
SELECT rule, cause, count(*) AS committees, sum(abs(minus_fec)) AS abs_dollars FROM residue GROUP BY ALL ORDER BY 1, 3 DESC""")
show("Q6e. R1's 'other' committees, the 15 largest", """
SELECT committee_id, name, cmte_tp, item, picked_line, minus_fec, filings, unnamed_line, passed_line FROM residue
WHERE rule LIKE 'R1%' AND cause = 'other' ORDER BY abs(minus_fec) DESC LIMIT 15""")
show("Q6f. Where R1 and R2b pick differently: superseded filings (a chain with two coverage ends) and paper", """
WITH a AS (SELECT filing FROM picks WHERE rule LIKE 'R1%'), b AS (SELECT filing FROM picks WHERE rule LIKE 'R2b%')
SELECT 'R1 only' AS side, count(*) AS filings, sum(line_itemized) AS line FROM cov WHERE filing IN (SELECT * FROM a EXCEPT SELECT * FROM b)
UNION ALL SELECT 'R2b only', count(*), sum(line_itemized) FROM cov WHERE filing IN (SELECT * FROM b EXCEPT SELECT * FROM a)""")
```

</details>

Output, run 2026-12-17T15:22:20Z:
**Q6d. Committees outside 1%, by cause  (0 s)**

| rule | cause | committees | abs_dollars |
|---|---|---|---|
| R1 latest, paper included | a paper filing neither archive holds (Q1g) | 144 | 4,024,772.32 |
| R1 latest, paper included | no cover of the cycle in the window | 38 | 200,586.39 |
| R1 latest, paper included | other | 31 | 190,935.31 |
| R1 latest, paper included | FEC adds a filing the rule passes over | 21 | 4,421,333.13 |
| R1 latest, paper included | FEC lacks a report the filings hold | 7 | 5,029,570.50 |
| R2 latest electronic | no cover of the cycle in the window | 226 | 3,003,430.47 |
| R2 latest electronic | FEC adds a filing the rule passes over | 25 | 4,208,541.44 |
| R2 latest electronic | a paper filing neither archive holds (Q1g) | 18 | 3,003,784.96 |
| R2 latest electronic | other | 8 | 99,476.81 |
| R2 latest electronic | FEC lacks a report the filings hold | 5 | 5,012,120.50 |
| R2b latest electronic by coverage end, not chain | no cover of the cycle in the window | 226 | 3,003,430.47 |
| R2b latest electronic by coverage end, not chain | FEC adds a filing the rule passes over | 20 | 701,920.94 |
| R2b latest electronic by coverage end, not chain | a paper filing neither archive holds (Q1g) | 18 | 3,003,784.96 |
| R2b latest electronic by coverage end, not chain | other | 7 | 98,821.77 |
| R2b latest electronic by coverage end, not chain | FEC lacks a report the filings hold | 2 | 4,778,633.45 |
| R3 latest with itemized rows or line | a paper filing neither archive holds (Q1g) | 115 | 3,843,883.94 |
| R3 latest with itemized rows or line | no cover of the cycle in the window | 78 | 410,535.37 |
| R3 latest with itemized rows or line | FEC lacks a report the filings hold | 59 | 8,439,459.07 |
| R3 latest with itemized rows or line | other | 27 | 809,300.48 |
| R3 latest with itemized rows or line | FEC adds a filing the rule passes over | 18 | 4,164,818.44 |
| R4 the filings bulk rows name | other | 166 | 19,024,406.93 |
| R4 the filings bulk rows name | a paper filing neither archive holds (Q1g) | 121 | 3,886,685.14 |
| R4 the filings bulk rows name | no cover of the cycle in the window | 103 | 689,130.18 |
| R4 the filings bulk rows name | FEC lacks a report the filings hold | 1 | 0.43 |

**Q6e. R1's 'other' committees, the 15 largest  (0 s)**

| committee_id | name | cmte_tp | item | picked_line | minus_fec | filings | unnamed_line | passed_line |
|---|---|---|---|---|---|---|---|---|
| C00001313 | REPUBLICAN PARTY OF MINNESOTA - FEDERAL | Y | 1,865,156.96 | 1,949,006.96 | 83,850.00 | 24 |  |  |
| C00523217 | MASSACHUSETTS BLUE PAC OF BLUE CROSS BLUE SHIELD OF MASSACHUSETTS | N | 38,261.65 | 76,523.30 | 38,261.65 | 14 |  |  |
| C00830356 | WAYNE A POPE FOR PRESIDENT | P | 10,891.00 | 0.00 | -10,891.00 | 2 | 0.00 |  |
| C00835330 | CENTRAL ORANGE COUNTY DEMOCRATIC CLUB | N | 11,193.92 | 2,560.00 | -8,633.92 | 6 | 0.00 |  |
| C00074393 | INLANDBOATMEN'S UNION POLITICAL ACTION COMMITTEE-(IBU-PAC) | Q | 7,800.30 | 1,412.50 | -6,387.80 | 2 | 581.40 |  |
| C00805697 | JASMINE SHERMAN FOR PRESIDENT | P | 14,795.00 | 8,760.92 | -6,034.08 | 4 | 8,760.92 |  |
| C00884718 | AMERICANS FOR AMERICA | O | 6,000.00 | 0.00 | -6,000.00 | 1 | 0.00 |  |
| C00761791 | NORTHUMBERLAND COUNTY REPUBLICAN COMMITTEE | X | 5,590.24 | 0.00 | -5,590.24 | 1 |  |  |
| C00836734 | STANDARDBRED BREEDERS ASSOCIATION OF PA | N | 5,500.00 | 500.00 | -5,000.00 | 3 | 0.00 |  |
| C00840561 | FRIENDS OF ERIC WHALEN | H | 5,009.61 | 9.61 | -5,000.00 | 3 | 9.61 |  |
| C00323758 | INDEPENDENT HEALTH ASSOCIATION INC POLITICAL ALLIANCE | N | 3,281.38 | 0.00 | -3,281.38 | 3 | 0.00 |  |
| C00302687 | POWERS, PYLES, SUTTER & VERVILLE PC PAC | N | 7,500.05 | 4,285.75 | -3,214.30 | 11 | 0.00 |  |
| C00856609 | JOHN ZARBANO FOR CONGRESS | H | 33,740.00 | 30,810.00 | -2,930.00 | 6 | 5,635.00 | 2,550.00 |
| C00881466 | ERATH COUNTY REPUBLICAN PARTY | X | 1,416.00 | 0.00 | -1,416.00 | 1 |  |  |
| C00881409 | LAURI SHILLINGS FOR CONGRESS | H | 923.00 | 0.00 | -923.00 | 1 |  |  |

**Q6f. Where R1 and R2b pick differently: superseded filings (a chain with two coverage ends) and paper  (0 s)**

| side | filings | line |
|---|---|---|
| R1 only | 1,777 | 2,199,979.65 |
| R2b only | 54 | 3,814,687.23 |

FEC's most-recent flag (`/v1/filings/`, 100 file numbers a call), on 200 filings the rules R1–R3
disagree on (its first lines are Q9's paper count):

Output, run 2026-12-17:
paper 2024 filings (API): 33547 None | of them F3X: 2968
calls 22 | rule-disagreement filings sent 200 returned 200

**Q6g. FEC's most-recent flag on the filings the rules disagree on, by which rules pick each  (0 s)**

| picked_by | filings | most_recent_true | most_recent_false |
|---|---|---|---|
| R1  R2  R2b | 198 | 198 | 0 |
| R3  | 2 | 0 | 2 |

- **R1 scores best**, and the chain is the right period: R2b, which takes the latest filing per
  coverage end, scores a little closer in dollars only because it counts a **superseded filing**
  (an amendment that changed the coverage) beside its amendment, as FEC's own figure does; the
  glossary's rule is to count the amendment alone. R3 is over at 73 committees, where passing over
  an amendment with an empty itemized line counts an earlier version of the same report. R4 loses the reports the bulk files lack: the
  DSCC's June 2024.
Then every electronic filing R1 and R2b disagree on, in one call:

<details><summary><code>api3.py</code></summary>

```python
import json, os, urllib.request, urllib.error
K = os.environ["FEC_API_KEY"]
calls = 0
def get(path):
    global calls
    calls += 1
    req = urllib.request.Request("https://api.open.fec.gov/v1" + path, headers={"X-Api-Key": K})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": e.code}
# Every electronic filing exactly one of R1 and R2b picks (Q6f's difference), at most 19 calls.
con.execute("""CREATE OR REPLACE TABLE r1r2b AS
    WITH a AS (SELECT DISTINCT filing FROM picks WHERE rule LIKE 'R1%'), b AS (SELECT DISTINCT filing FROM picks WHERE rule LIKE 'R2b%')
    SELECT filing, 'R1 only' AS picked_by FROM a WHERE filing NOT IN (SELECT filing FROM b)
    UNION ALL SELECT filing, 'R2b only' FROM b WHERE filing NOT IN (SELECT filing FROM a)""")
diff = [r[0] for r in con.execute("SELECT filing FROM r1r2b JOIN cov USING (filing) WHERE cov.medium = 'electronic' ORDER BY filing").fetchall()]
print("electronic filings R1 and R2b disagree on:", len(diff))
diff = diff[:1900]
flags = []
for i in range(0, len(diff), 100):
    q = "&".join(f"file_number={n}" for n in diff[i:i + 100])
    d = get(f"/filings/?per_page=100&{q}")
    flags += [(x["file_number"], x.get("most_recent")) for x in d.get("results", [])]
con.execute("CREATE OR REPLACE TABLE api_q6h (filing BIGINT, most_recent BOOLEAN)")
if flags:
    con.executemany("INSERT INTO api_q6h VALUES (?, ?)", flags)
print("calls", calls, "| sent", len(diff), "| returned", len(flags))
show("Q6h. FEC's most-recent flag on every electronic filing R1 and R2b disagree on", """
SELECT r.picked_by, count(*) AS filings, count(a.filing) AS api_returned,
    count(*) FILTER (WHERE a.most_recent) AS most_recent_true, count(*) FILTER (WHERE NOT a.most_recent) AS most_recent_false
FROM r1r2b r JOIN cov USING (filing) LEFT JOIN api_q6h a USING (filing) WHERE cov.medium = 'electronic' GROUP BY 1 ORDER BY 1""")
```

</details>

Output, run 2026-12-17T15:48:13Z:
electronic filings R1 and R2b disagree on: 60
calls 1 | sent 60 | returned 59

**Q6h. FEC's most-recent flag on every electronic filing R1 and R2b disagree on  (0 s)**

| picked_by | filings | api_returned | most_recent_true | most_recent_false |
|---|---|---|---|---|
| R1 only | 6 | 5 | 0 | 5 |
| R2b only | 54 | 54 | 51 | 3 |

- **The DSCC's June 2024** (1804570) is in FEC's figure and the archive, and missing from the bulk
  files: every rule but R4 finds it. **The NRCC's September 2024** (1833804) is in the archive and
  the bulk files lack it, as FEC's figure does: every rule but R4 puts the NRCC $4,778,633 over
  FEC, and is right.
- **Where R1 still loses:** 144 committees ($4.0M) hold a paper filing neither archive has,
  readable at docquery's `/paper/posted/`; 38 ($0.2M) have no cover of the cycle in the window; 21
  ($4.4M) are FEC adding a filing R1 passes over; 7 ($5.0M) are FEC lacking a report; 31 ($0.2M)
  are other, the Republican Party of Minnesota ($83,850 over) the largest. FEC's API marks all 198
  filings R1, R2 and R2b agree on `most_recent`, and neither filing only R3 picks (Q6g).
- **R1 against R2b, filing by filing (Q6h).** FEC marks 51 of the 54 filings only R2b picks as most
  recent: they are superseded filings, an original whose amendment changed its coverage, which
  FEC counts beside the amendment and the glossary does not. It marks none of the 5 it returned of
  the 6 only R1 picks: each is a chain of one, a report that the committee later filed again as
  a new filing (an N or T form) for the same coverage end, without naming it, so R1 counts both. That is a gap in R1 as measured
  ($233,487 on the six). The rule NEU-3153 builds takes R1, then, where two chains of one committee
  share a coverage end, the later chain alone.

**Decision line: R1, the latest filing of each amendment chain, paper included.**

## Q7. The bulk files' gaps (2024)

<details><summary><code>q7.py</code></summary>

```python
CONDUITS = "('C00401224', 'C00694323')"
con.execute("CREATE OR REPLACE TABLE counted AS SELECT committee_id, filing FROM picks WHERE rule LIKE 'R1%'")
con.execute(f"""CREATE OR REPLACE TABLE gap AS
SELECT c.committee_id, coalesce(cm.CMTE_TP, '?') AS cmte_tp, c.committee_id IN {CONDUITS} AS conduit, j.*
FROM j JOIN counted c USING (filing) LEFT JOIN cm ON cm.CMTE_ID = c.committee_id
WHERE j.line IN ('SA11AI', 'SA11A1', 'SA17A') AND NOT j.memo""")
con.execute("""CREATE OR REPLACE TABLE gap_filing AS SELECT filing, any_value(committee_id) AS committee_id, any_value(cmte_tp) AS cmte_tp, any_value(conduit) AS conduit,
    count(*) FILTER (WHERE NOT matched) AS missing_rows, sum(amount) FILTER (WHERE NOT matched) AS missing_amount,
    bool_or(matched) OR filing IN (SELECT FILE_NUM FROM bulkfiles) AS in_bulk FROM gap GROUP BY filing""")
show("Q7a. Missing rows and reports on the itemized line, counted filings (R1), by committee type, conduits apart", """
SELECT CASE WHEN conduit THEN 'conduit' ELSE cmte_tp END AS type,
    sum(missing_rows) FILTER (WHERE in_bulk) AS missing_rows, sum(missing_amount) FILTER (WHERE in_bulk) AS missing_rows_amount,
    count(*) FILTER (WHERE NOT in_bulk AND missing_rows > 0) AS missing_reports, sum(missing_rows) FILTER (WHERE NOT in_bulk) AS missing_report_rows,
    sum(missing_amount) FILTER (WHERE NOT in_bulk) AS missing_reports_amount, count(DISTINCT committee_id) FILTER (WHERE missing_rows > 0) AS committees
FROM gap_filing GROUP BY 1 ORDER BY coalesce(missing_rows_amount, 0) + coalesce(missing_reports_amount, 0) DESC""")
show("Q7b. Cents: filed amount against bulk's on matched itemized-line rows, sign errors apart", """
SELECT CASE WHEN conduit THEN 'conduit' ELSE 'not conduit' END AS side,
    sum(amount - bulk_amount) FILTER (WHERE bulk_amount <> -amount OR amount = 0) AS net_filed_minus_bulk,
    sum(abs(amount - bulk_amount)) FILTER (WHERE bulk_amount <> -amount OR amount = 0) AS gross,
    count(*) FILTER (WHERE bulk_amount = -amount AND amount <> 0) AS sign_errors, sum(amount - bulk_amount) FILTER (WHERE bulk_amount = -amount AND amount <> 0) AS sign_error_dollars
FROM gap WHERE matched GROUP BY 1""")
show("Q7c. The 20 committees with the largest gaps (missing rows + missing reports), conduits apart", """
SELECT g.committee_id, cs.name, g.cmte_tp, sum(missing_rows) AS missing_rows, sum(missing_amount) AS missing_amount,
    count(*) FILTER (WHERE NOT in_bulk AND missing_rows > 0) AS missing_reports, cs.item AS fec_itemized
FROM gap_filing g LEFT JOIN cs USING (committee_id) WHERE NOT g.conduit GROUP BY ALL HAVING sum(missing_amount) > 0 ORDER BY missing_amount DESC LIMIT 20""")
show("Q7d. Committees within 1% of FEC's itemized figure: the bulk rows matched, and with the missing rows and reports recovered", """
WITH per AS (SELECT committee_id, sum(bulk_amount) FILTER (WHERE matched) AS bulk, sum(amount) AS filed FROM gap GROUP BY 1)
SELECT count(*) AS committees, count(*) FILTER (WHERE abs(coalesce(bulk, 0) - cs.item) <= 0.01 * abs(cs.item)) AS within_bulk_only,
    count(*) FILTER (WHERE abs(coalesce(filed, 0) - cs.item) <= 0.01 * abs(cs.item)) AS within_recovered
FROM cs LEFT JOIN per USING (committee_id) WHERE cs.item IS NOT NULL AND cs.committee_id NOT IN ('C00401224', 'C00694323')""")
```

</details>

Output, run 2026-12-17T15:19:14Z:
**Q7a. Missing rows and reports on the itemized line, counted filings (R1), by committee type, conduits apart  (0 s)**

| type | missing_rows | missing_rows_amount | missing_reports | missing_report_rows | missing_reports_amount | committees |
|---|---|---|---|---|---|---|
| conduit | 166,658,008 | 3,157,758,354.56 | 0 |  |  | 2 |
| P | 264,578 | 11,618,610.25 | 8 | 19 | 384,157,449.24 | 24 |
| O | 163,183 | 146,932,792.68 | 28 | 165 | 11,462,647.66 | 176 |
| Y | 221,069 | 24,790,346.02 | 21 | 758,768 | 90,852,002.84 | 143 |
| N | 828,517 | 47,360,813.71 | 71 | 274 | 318,146.84 | 497 |
| S | 290,245 | 10,893,015.97 | 13 | 175,307 | 21,619,320.59 | 197 |
| Q | 319,032 | 23,339,369.84 | 146 | 3,338 | 1,152,368.18 | 644 |
| H | 237,006 | 22,004,539.83 | 69 | 1,348 | 264,234.49 | 1,034 |
| W | 134,100 | 3,879,668.78 | 0 |  |  | 56 |
| V | 125,935 | 1,721,627.91 | 18 | 27 | 73,153.11 | 119 |
| X | 1,099 | 464,769.23 | 22 | 121 | 31,278.57 | 45 |
| U | 1 | 100,000.00 | 0 |  |  | 1 |
| ? | 0 |  | 0 |  |  | 0 |

**Q7b. Cents: filed amount against bulk's on matched itemized-line rows, sign errors apart  (1 s)**

| side | net_filed_minus_bulk | gross | sign_errors | sign_error_dollars |
|---|---|---|---|---|
| conduit | 448,544.65 | 448,544.65 | 0 |  |
| not conduit | 4,633,628.19 | 4,712,343.25 | 35 | 166,470.00 |

**Q7c. The 20 committees with the largest gaps (missing rows + missing reports), conduits apart  (0 s)**

| committee_id | name | cmte_tp | missing_rows | missing_amount | missing_reports | fec_itemized |
|---|---|---|---|---|---|---|
| C00796938 |  | P | 6 | 384,000,000.00 | 2 |  |
| C00000935 | DCCC | Y | 650,250 | 80,308,862.12 | 16 | 105,517,956.48 |
| C00835959 | FAIRSHAKE | O | 9 | 68,400,000.01 | 0 | 217,419,084.11 |
| C00879510 | AMERICA PAC | O | 16 | 52,614,974.17 | 1 | 261,527,010.67 |
| C00744946 | HARRIS VICTORY FUND | N | 547,896 | 24,348,084.54 | 0 | 960,001,941.87 |
| C00431056 | BOB CASEY FOR SENATE INC | S | 163,571 | 19,095,670.97 | 8 | 27,196,589.50 |
| C00703975 | HARRIS FOR PRESIDENT | P | 263,875 | 11,446,374.40 | 0 | 401,731,729.00 |
| C00042366 | DSCC | Y | 89,151 | 7,555,425.02 | 1 | 110,889,568.26 |
| C00867937 | TRUMP 47 COMMITTEE, INC. | N | 166 | 6,842,289.20 | 0 | 353,833,003.60 |
| C00075820 | NRCC | Y | 97,033 | 6,699,780.22 | 1 | 44,264,299.05 |
| C00797670 | AMERICAN ISRAEL PUBLIC AFFAIRS COMMITTEE POLITICAL ACTION COMMITTEE | Q | 17,587 | 5,617,312.12 | 0 | 54,806,260.30 |
| C00165688 | NORTH CAROLINA DEMOCRATIC PARTY - FEDERAL | Y | 13,991 | 5,473,500.47 | 0 | 5,473,500.47 |
| C00441949 | JSTREETPAC | Q | 10,438 | 4,738,254.26 | 0 | 14,517,521.13 |
| C00834077 | NEVER BACK DOWN INC. | O | 26 | 3,861,894.08 | 0 | 144,589,273.45 |
| C00883520 | TURNOUT FOR AMERICA | O | 5 | 3,825,000.00 | 0 | 42,425,448.38 |
| C00888172 | MAHA ALLIANCE | O | 3 | 3,225,000.00 | 0 | 6,289,392.19 |
| C00483883 | RETIRED AMERICANS PAC | O | 127,961 | 3,014,808.68 | 0 | 3,014,808.68 |
| C00379735 | COLE FOR CONGRESS | H | 2,850 | 2,753,247.66 | 0 | 2,753,247.66 |
| C00825851 | MAKE AMERICA GREAT AGAIN INC. | O | 10 | 2,668,000.00 | 0 | 383,797,149.98 |
| C00869016 | HOGAN FOR MARYLAND INC. | S | 11,978 | 2,531,725.77 | 4 | 4,729,854.29 |

**Q7d. Committees within 1% of FEC's itemized figure: the bulk rows matched, and with the missing rows and reports recovered  (1 s)**

| committees | within_bulk_only | within_recovered |
|---|---|---|
| 13,671 | 11,571 | 13,385 |

Over R1's counted covers, the itemized line's rows the bulk files lack, conduits apart: **2,584,765
rows ($293.1M) in reports the bulk files hold, and 394 reports ($125.9M) they lack whole.** Two
more "reports", $384M at C00796938 with no committee summary, are impossible and left out. The
largest gaps are partnership gifts (Fairshake's $68.4M, America PAC's $52.6M), the DCCC ($80.3M in
650,250 rows and 16 reports), campaigns and their joint fundraising committees (Harris Victory Fund
$24.3M, Bob Casey's Senate campaign $19.1M, Harris for President $11.4M), and the DSCC ($7.6M)
and NRCC ($6.7M). **Cents:** $4.63M net, $4.71M gross, sign errors apart (35 rows, $166,470).
**Recovered,** 13,385 committees fall within 1% of FEC's itemized figure, against 11,571 on the
bulk rows alone (Q7d).

## Q8. The filed line and the memo parent (2024)

<details><summary><code>q8.py</code></summary>

```python
import re
from fundlens.fec import lines
try:
    lines.register(con)
except duckdb.CatalogException:
    pass  # already in spike.duckdb from an earlier run
sql = open("/app/sql/silver/04_contribution.sql").read()
body = sql[sql.index("CREATE TEMP TABLE memo_line AS"):sql.index("DROP TABLE attribution_shaped;")]
for stmt in [s for s in body.split(";") if s.strip()]:
    con.execute(stmt.replace("CREATE TEMP TABLE", "CREATE OR REPLACE TEMP TABLE"))
con.execute("CREATE OR REPLACE TABLE orphan AS SELECT * FROM orphaned_attribution")
con.execute("""CREATE OR REPLACE TABLE fl AS
SELECT i.CMTE_ID, i.FILE_NUM, i.TRAN_ID, i.TRANSACTION_TP, i.TRANSACTION_AMT, s.amount, s.line, cm.CMTE_TP,
    fec_line(i.TRANSACTION_TP, cm.CMTE_TP, i.MEMO_TEXT, i.TRAN_ID) AS fec_line,
    s.line IN ('SA11AI', 'SA11A1', 'SA17A') AS filed_itemized
FROM indiv i JOIN sa24 s ON s.filing = i.FILE_NUM AND s.tran_id = i.TRAN_ID LEFT JOIN cm ON cm.CMTE_ID = i.CMTE_ID
WHERE i.MEMO_CD IS DISTINCT FROM 'X' AND i.FILE_NUM IN (SELECT filing FROM counted)""")
show("Q8a. indiv rows of counted filings (R1), not memo lines: filed line against fec_line, by direction", """
SELECT CASE WHEN TRANSACTION_TP = '24T' THEN 'a 24T: an earmark at its conduit, placed nowhere by design (ADR-0004)'
            WHEN filed_itemized AND fec_line = '11(a)(i)' THEN 'both 11(a)(i)'
            WHEN filed_itemized THEN 'filed 11(a)(i), fec_line elsewhere'
            WHEN fec_line = '11(a)(i)' THEN 'fec_line 11(a)(i), filed elsewhere'
            ELSE 'both elsewhere' END AS direction,
    count(*) AS rows, count(DISTINCT CMTE_ID) AS committees, sum(amount) AS filed_amount
FROM fl GROUP BY 1 ORDER BY 2 DESC""")
show("Q8b. The disagreeing pairs, filed line by fec_line, the 20 largest by dollars", """
SELECT line AS filed_line, coalesce(fec_line, '(none)') AS fec_line, count(*) AS rows, count(DISTINCT CMTE_ID) AS committees, sum(amount) AS filed_amount
FROM fl WHERE TRANSACTION_TP <> '24T' AND filed_itemized <> (fec_line IS NOT DISTINCT FROM '11(a)(i)') GROUP BY ALL ORDER BY abs(sum(amount)) DESC LIMIT 20""")
show("Q8c. The 20 committees with the most dollars where the two disagree, each direction", """
SELECT fl.CMTE_ID AS committee_id, cs.name, fl.CMTE_TP,
    sum(amount) FILTER (WHERE filed_itemized AND fec_line IS DISTINCT FROM '11(a)(i)') AS filed_11ai_fec_line_not,
    sum(amount) FILTER (WHERE NOT filed_itemized AND fec_line = '11(a)(i)') AS fec_line_11ai_filed_not, cs.item AS fec_itemized
FROM fl LEFT JOIN cs ON cs.committee_id = fl.CMTE_ID WHERE TRANSACTION_TP <> '24T' AND filed_itemized <> (fec_line IS NOT DISTINCT FROM '11(a)(i)')
GROUP BY ALL ORDER BY coalesce(abs(filed_11ai_fec_line_not), 0) + coalesce(abs(fec_line_11ai_filed_not), 0) DESC LIMIT 20""")
show("Q8d. DemocracyFirst PAC's filing 1748864: rows whose fec_line is not the line filed (Form 3X lines)", """
SELECT FILE_NUM, TRAN_ID, TRANSACTION_TP, CMTE_TP, line AS filed_line, fec_line, amount FROM fl WHERE FILE_NUM = 1748864
AND coalesce(fec_line, '') <> CASE line WHEN 'SA11AI' THEN '11(a)(i)' WHEN 'SA11B' THEN '11(b) party committees' WHEN 'SA11C' THEN '11(c) other committees'
    WHEN 'SA12' THEN '12 transfers' WHEN 'SA13' THEN '13 loans' WHEN 'SA14' THEN '14 other receipts' WHEN 'SA15' THEN '15 other receipts'
    WHEN 'SA16' THEN '16 other receipts' WHEN 'SA17' THEN (CASE WHEN fec_line = 'non-contribution account' THEN fec_line ELSE '17 other receipts' END) END""")
con.execute("""CREATE OR REPLACE TABLE orphan_parent AS
WITH o AS (SELECT i.SUB_ID, i.CMTE_ID, i.FILE_NUM, i.TRAN_ID, i.TRANSACTION_AMT FROM indiv i SEMI JOIN orphan USING (SUB_ID)),
r AS (SELECT o.*, s.back_ref, s.back_ref_sched, s.line, s.filing IS NOT NULL AS raw_found FROM o LEFT JOIN sa24 s ON s.filing = o.FILE_NUM AND s.tran_id = o.TRAN_ID),
p AS (SELECT r.*, ps.tran_id IS NOT NULL AS parent_found, ps.memo AS parent_memo, ps.line AS parent_line, ps.amount AS parent_amount,
             EXISTS (SELECT 1 FROM bulk_sa b WHERE b.FILE_NUM = r.FILE_NUM AND b.TRAN_ID = r.back_ref) AS parent_in_bulk
      FROM r LEFT JOIN sa24 ps ON ps.filing = r.FILE_NUM AND ps.tran_id = r.back_ref)
SELECT *, CASE WHEN NOT raw_found THEN 'no raw row (filing not read)'
               WHEN back_ref IS NULL OR trim(back_ref) = '' THEN 'no BACK_REF_TRAN_ID'
               WHEN parent_in_bulk THEN 'parent in bulk'
               WHEN NOT parent_found THEN 'parent not on the filing''s Schedule A'
               WHEN parent_memo THEN 'parent a memo line bulk omits'
               ELSE 'parent a non-memo row bulk omits' END AS parent_is
FROM p""")
show("Q8e. The orphan rule's memo lines (04_contribution.sql), by what BACK_REF_TRAN_ID says of the parent", """
SELECT parent_is, count(*) AS lines, sum(TRANSACTION_AMT) AS amount, count(DISTINCT CMTE_ID) AS committees FROM orphan_parent GROUP BY 1 ORDER BY 3 DESC""")
show("Q8f. Republican Leadership Fund (C00838169) and John Huffman for Congress (C00858654)", """
SELECT CMTE_ID AS committee_id, parent_is, count(*) AS lines, sum(TRANSACTION_AMT) AS amount, any_value(parent_line) AS parent_line FROM orphan_parent
WHERE CMTE_ID IN ('C00838169', 'C00858654') GROUP BY ALL ORDER BY 1""")
show("Q8g. Memo lines bulk holds whose raw parent bulk omits, beyond the rule's: individuals' and organizations' gifts the rule leaves uncounted", """
WITH m AS (SELECT i.SUB_ID, i.CMTE_ID, i.TRANSACTION_AMT, s.back_ref FROM indiv i JOIN sa24 s ON s.filing = i.FILE_NUM AND s.tran_id = i.TRAN_ID
           WHERE i.MEMO_CD = 'X' AND i.FILE_NUM IN (SELECT filing FROM counted) AND s.back_ref IS NOT NULL AND trim(s.back_ref) <> ''
             AND i.SUB_ID NOT IN (SELECT SUB_ID FROM orphan))
SELECT ps.line AS parent_line, ps.memo AS parent_memo, count(*) AS lines, count(DISTINCT m.CMTE_ID) AS committees, sum(m.TRANSACTION_AMT) AS amount
FROM m JOIN indiv i2 USING (SUB_ID) JOIN sa24 ps ON ps.filing = i2.FILE_NUM AND ps.tran_id = m.back_ref
WHERE NOT EXISTS (SELECT 1 FROM bulk_sa b WHERE b.FILE_NUM = i2.FILE_NUM AND b.TRAN_ID = m.back_ref)
GROUP BY ALL ORDER BY amount DESC LIMIT 12""")
```

</details>

Output, run 2026-12-17T15:20:46Z:
**Q8a. indiv rows of counted filings (R1), not memo lines: filed line against fec_line, by direction  (1 s)**

| direction | rows | committees | filed_amount |
|---|---|---|---|
| both 11(a)(i) | 47,866,594 | 8,338 | 9,762,422,424.10 |
| a 24T: an earmark at its conduit, placed nowhere by design (ADR-0004) | 6,597,012 | 73 | 2,245,994,648.72 |
| both elsewhere | 679,525 | 1,684 | 2,544,309,937.08 |
| fec_line 11(a)(i), filed elsewhere | 12,767 | 305 | 223,287,509.26 |
| filed 11(a)(i), fec_line elsewhere | 4,986 | 204 | 18,885,133.08 |

**Q8b. The disagreeing pairs, filed line by fec_line, the 20 largest by dollars  (0 s)**

| filed_line | fec_line | rows | committees | filed_amount |
|---|---|---|---|---|
| SA11C | 11(a)(i) | 1,022 | 200 | 166,145,494.20 |
| SA17 | 11(a)(i) | 6,414 | 79 | 48,052,040.14 |
| SA17A | 11(d) candidate | 58 | 17 | 15,340,144.52 |
| SA12 | 11(a)(i) | 4 | 2 | 4,000,607.95 |
| SA13 | 11(a)(i) | 10 | 7 | 2,368,009.17 |
| SA11AI | non-contribution account | 3,953 | 20 | 1,898,508.37 |
| SASL1A | 11(a)(i) | 275 | 14 | 1,564,182.59 |
| SA15 | 11(a)(i) | 1,581 | 26 | 933,586.26 |
| SA11AI | 11(d) candidate | 552 | 145 | 702,935.41 |
| SA11AI | 11(c) other committees | 14 | 7 | 508,550.00 |
| SA11AI | 15 other receipts | 124 | 2 | 141,958.00 |
| SA11AI | 16 other receipts | 161 | 2 | 135,169.37 |
| SA21 | 11(a)(i) | 3,432 | 1 | 118,897.53 |
| SA11AI | 17 other receipts | 65 | 5 | 88,308.00 |
| SA13B | 11(a)(i) | 1 | 1 | 50,000.00 |
| SA11AI | party account 32 | 4 | 1 | 41,300.00 |
| SA11AI | party account 31 | 3 | 2 | -28,700.00 |
| SA11D | 11(a)(i) | 23 | 9 | 27,671.54 |
| SA13A | 11(a)(i) | 1 | 1 | 25,000.00 |
| SA11AI | 14 other receipts | 6 | 1 | 14,200.00 |

**Q8c. The 20 committees with the most dollars where the two disagree, each direction  (0 s)**

| committee_id | name | CMTE_TP | filed_11ai_fec_line_not | fec_line_11ai_filed_not | fec_itemized |
|---|---|---|---|---|---|
| C00754051 | WORKERS VOTE | O |  | 25,083,116.14 | 1,754,905.50 |
| C00835959 | FAIRSHAKE | O |  | 25,000,000.00 | 217,419,084.11 |
| C00831388 |  |  | 15,180,000.00 |  |  |
| C00484642 | SMP | O |  | 14,816,795.46 | 271,162,045.21 |
| C00609388 | BLACKPAC | O |  | 13,267,900.54 | 15,478,531.00 |
| C00756569 | WORKER POWER PAC | O |  | 8,498,146.49 | 2,859,882.70 |
| C00831404 | WITH HONOR FUND II, INC. | O |  | 7,029,051.61 | 4,478,237.24 |
| C00688655 | EVERYTOWN FOR GUN SAFETY VICTORY FUND (EVERYTOWN VICTORY FUND) | O |  | 6,740,313.15 | 15,428,691.91 |
| C00876482 | RETIRE CAREER POLITICIANS | O |  | 6,550,000.00 | 11,866,400.00 |
| C00724203 | SOMOS PAC | O |  | 6,245,063.75 | 14,422,413.33 |
| C00620971 | FOR OUR FUTURE | O |  | 6,197,840.00 | 2,147,547.69 |
| C00490375 | NATIONAL NURSES UNITED FOR PATIENT PROTECTION | O |  | 5,520,000.00 | 0.00 |
| C00492520 | AMERICA VOTES ACTION FUND | O |  | 5,185,500.00 | 14,574,409.00 |
| C00860155 | MONTANA OUTDOOR VALUES ACTION FUND | O |  | 5,097,000.00 | 171,916.45 |
| C00627372 | UNITE HERE PAC | O |  | 5,000,000.00 | 0.00 |
| C00486845 | LCV VICTORY FUND | O |  | 4,583,176.88 | 74,160,347.71 |
| C00887182 | PLANNED PARENTHOOD VOTES NORTH CAROLINA | O |  | 4,230,341.91 | 0.00 |
| C00882381 | PEOPLE POWER PENNSYLVANIA | O |  | 4,179,000.00 | 570,000.00 |
| C00746107 | PROGRESSNOW AZ - FEDERAL | O |  | 3,657,200.01 | 258,029.88 |
| C00473918 | WOMEN VOTE | O |  | 2,847,140.66 | 14,592,864.58 |

**Q8d. DemocracyFirst PAC's filing 1748864: rows whose fec_line is not the line filed (Form 3X lines)  (0 s)**

| FILE_NUM | TRAN_ID | TRANSACTION_TP | CMTE_TP | filed_line | fec_line | amount |
|---|---|---|---|---|---|---|
| 1748864 | 10284089 | 10 | Q | SA17 | 15 other receipts | 50,000.00 |
| 1748864 | 10455622 | 10 | Q | SA17 | 15 other receipts | 7,496.89 |

**Q8e. The orphan rule's memo lines (04_contribution.sql), by what BACK_REF_TRAN_ID says of the parent  (0 s)**

| parent_is | lines | amount | committees |
|---|---|---|---|
| parent a non-memo row bulk omits | 831 | 77,349,988.00 | 162 |
| no BACK_REF_TRAN_ID | 57 | 49,568,012.00 | 27 |
| parent a memo line bulk omits | 113 | 761,141.00 | 38 |
| parent in bulk | 40 | 56,498.00 | 15 |

**Q8f. Republican Leadership Fund (C00838169) and John Huffman for Congress (C00858654)  (0 s)**

| committee_id | parent_is | lines | amount | parent_line |
|---|---|---|---|---|
| C00838169 | parent a memo line bulk omits | 1 | 50,000.00 | SA11AI |
| C00858654 | parent a memo line bulk omits | 2 | 3,200.00 | SA11AI |

**Q8g. Memo lines bulk holds whose raw parent bulk omits, beyond the rule's: individuals' and organizations' gifts the rule leaves uncounted  (6 s)**

| parent_line | parent_memo | lines | committees | amount |
|---|---|---|---|---|
| SA11AI | False | 8,815 | 768 | 28,825,040.00 |
| SA17 | False | 126 | 16 | 6,945,184.00 |
| SA11AI | True | 2,577 | 138 | 3,570,676.00 |
| SA17 | True | 28 | 1 | 1,816,458.00 |
| SA11C | False | 307 | 23 | 291,496.00 |
| SA17A | True | 4,694 | 6 | 284,834.00 |
| SA12 | True | 137 | 27 | 160,611.00 |
| SA15 | False | 1,291 | 6 | 136,692.00 |
| SA17A | False | 36 | 9 | 46,561.00 |

- **Filed line against `fec_line`,** on `indiv`'s non-memo rows of counted filings: 12,767 rows
  ($223.3M) at 305 committees that `fec_line` puts on 11(a)(i) were filed elsewhere, mostly line
  11(c) (other committees, $166.1M) and 17 ($48.1M); 4,986 rows ($18.9M) at 204 committees went the
  other way: 17,753 rows, $242.2M. A conduit's `24T` is placed nowhere by design and sits apart.
- **DemocracyFirst PAC's filing 1748864:** its two rows ($50,000 and $7,496.89), memo `REFUNDED
  EXPENSE`, were filed on line 17; `fec_line` puts them on 15 (`returned_cost`). Neither line is
  counted, so the itemized total does not move.
- **The orphan rule's 1,041 memo lines, by their raw parent:** 831 ($77.3M) have a non-memo parent
  the bulk files omit, so counting them is right in sum but credits the members, not the firm; 113
  ($761,141) have a parent that is itself a memo line the bulk files omit; 57 ($49.6M) name no
  parent; 40 ($56,498) have their parent in the bulk files, where the rule double-counts. The
  Republican Leadership Fund's $50,000 and John Huffman's two lines ($3,200) are attributions of a
  memo line the bulk files omit.
- **Beyond the rule:** 8,815 memo lines ($28.8M) at 768 committees have a non-memo 11(a)(i)
  parent the bulk files omit and the rule does not count (Q8g).

## Q9. Paper

<details><summary><code>q9.py</code></summary>

```python
import glob, zipfile
# The district on each paper cover (Form 3's field 11; '00' is a Senate race), read from the zips' covers.
covers = []
for z in sorted(glob.glob(f"{S}/zips/paper/*.zip")):
    with zipfile.ZipFile(z) as zf:
        for n in zf.namelist():
            with zf.open(n) as f:
                head = f.read(4096).split(b"\n")
            cover = next((l for l in head[1:] if l.strip()), b"").decode("latin-1").split("\x1c")
            form = cover[0].strip('" ').upper()
            if form.startswith("F3") and not form.startswith(("F3X", "F3P", "F3L", "F3S", "F3Z")) and len(cover) > 11:
                covers.append((int(n.rsplit("/", 1)[-1].split(".")[0]), cover[9].strip('" '), cover[10].strip('" ')))
con.execute("CREATE OR REPLACE TABLE paper_f3 (filing BIGINT, state VARCHAR, district VARCHAR)")
con.executemany("INSERT INTO paper_f3 VALUES (?, ?, ?)", covers)
con.execute(f"""CREATE OR REPLACE TABLE pf AS
SELECT f.filing, f.day, f.version, regexp_replace(upper(f.form), '[NAT]$', '') AS family, f.committee_id, f.cvg_through,
    CAST(left(coalesce(CASE WHEN regexp_matches(f.cvg_through, '^[0-9]{{8}}$') THEN f.cvg_through END, f.day), 4) AS INT) AS yr,
    p.district = '00' AS senate
FROM read_parquet('{S}/out/paper/*/filing.parquet', union_by_name = true) f LEFT JOIN paper_f3 p USING (filing)
QUALIFY row_number() OVER (PARTITION BY f.filing ORDER BY f.day) = 1""")
con.execute("ALTER TABLE pf ADD COLUMN cycle INT; UPDATE pf SET cycle = yr + yr % 2")
con.execute(f"""CREATE OR REPLACE TABLE pc AS SELECT c.* EXCLUDE (day) FROM read_parquet('{S}/out/paper/*/census.parquet', union_by_name = true) c
SEMI JOIN pf ON pf.filing = c.filing AND pf.day = c.day""")
show("Q9a. The paper archive by cycle: filings, Senate campaigns' reports apart, and their Schedule A", """
SELECT cycle, count(*) AS filings, count(*) FILTER (WHERE family = 'F3' AND senate) AS senate_f3, count(*) FILTER (WHERE family = 'F3' AND NOT coalesce(senate, false)) AS other_f3,
    count(*) FILTER (WHERE family = 'F3X') AS f3x, count(*) FILTER (WHERE family NOT IN ('F3', 'F3X')) AS other_forms,
    sum(c.sa_rows) AS sa_rows, sum(c.sa_amount) AS sa_amount, sum(c.sa_amount) FILTER (WHERE family = 'F3' AND senate) AS senate_sa_amount
FROM pf LEFT JOIN (SELECT filing, sum(rows) FILTER (WHERE sheet = 'SA') AS sa_rows, sum(amount) FILTER (WHERE sheet = 'SA') AS sa_amount FROM pc GROUP BY 1) c USING (filing)
WHERE cycle >= 2000 GROUP BY 1 ORDER BY 1""")
show("Q9b. Paper by schedule, all cycles, Senate campaigns apart", """
SELECT c.sheet, coalesce(pf.family = 'F3' AND pf.senate, false) AS senate, count(DISTINCT c.filing) AS filings, sum(c.rows) AS rows, sum(c.amount) AS amount, sum(c.bad_amounts) AS bad_amounts
FROM pc c JOIN pf USING (filing) WHERE c.sheet IN ('SA', 'SB', 'SC', 'SC1', 'SC2', 'SD', 'SE', 'F56', 'F57', 'F65', 'F76', 'F92', 'F93', 'SF', 'SH4')
GROUP BY ALL ORDER BY 1, 2""")
show("Q9c. Senate campaigns' Schedules C and D on paper, by cycle (2002-2018): rows, and dollars (C original amounts; D balances, summed over reports)", """
SELECT pf.cycle, count(DISTINCT pf.committee_id) AS campaigns, sum(c.rows) FILTER (WHERE c.sheet = 'SC') AS sc_rows, sum(c.amount) FILTER (WHERE c.sheet = 'SC') AS sc_amount,
    sum(c.rows) FILTER (WHERE c.sheet = 'SD') AS sd_rows, sum(c.amount) FILTER (WHERE c.sheet = 'SD') AS sd_balances_summed
FROM pc c JOIN pf USING (filing) WHERE pf.family = 'F3' AND pf.senate AND pf.cycle BETWEEN 2002 AND 2018 GROUP BY 1 ORDER BY 1""")
show("Q9d. The adopted parser on paper: versions, records with no column list, dollar fields that do not cast", """
SELECT version, count(DISTINCT filing) AS filings, sum(rows) AS records, sum(rows) FILTER (WHERE sheet IS NULL AND form_type <> '(TEXT LINE)') AS unmapped, sum(bad_amounts) AS bad_amounts
FROM pc GROUP BY 1 ORDER BY 1""")
```

</details>

Output, run 2026-12-17T15:30:14Z:
**Q9a. The paper archive by cycle: filings, Senate campaigns' reports apart, and their Schedule A  (0 s)**

| cycle | filings | senate_f3 | other_f3 | f3x | other_forms | sa_rows | sa_amount | senate_sa_amount |
|---|---|---|---|---|---|---|---|---|
| 2000 | 6 | 0 | 1 | 5 | 0 | 10 | 9,950.00 |  |
| 2002 | 18 | 1 | 8 | 9 | 0 | 787 | 549,651.00 |  |
| 2004 | 134 | 30 | 74 | 30 | 0 | 29,167 | 33,385,610.00 | 7,137,212.00 |
| 2006 | 14,860 | 873 | 3,731 | 10,215 | 41 | 983,203 | 1,293,976,983.37 | 200,975,857.15 |
| 2008 | 19,683 | 1,606 | 3,796 | 12,318 | 1,963 | 1,106,220 | 984,990,067.34 | 355,079,193.37 |
| 2010 | 19,083 | 2,298 | 4,448 | 10,327 | 2,009 | 1,693,165 | 2,499,662,333.05 | 1,797,968,142.09 |
| 2012 | 18,935 | 2,403 | 4,499 | 10,543 | 1,490 | 1,762,547 | 5,324,248,757.93 | 4,485,790,947.33 |
| 2014 | 16,546 | 2,410 | 3,690 | 8,603 | 1,843 | 2,211,950 | 2,220,158,418.65 | 1,663,847,835.24 |
| 2016 | 16,591 | 2,149 | 3,247 | 7,620 | 3,575 | 3,016,089 | 1,492,361,201.38 | 691,084,861.27 |
| 2018 | 15,513 | 1,408 | 2,887 | 6,109 | 5,109 | 2,781,553 | 1,147,377,058.84 | 391,418,882.07 |
| 2020 | 1,515 | 18 | 216 | 642 | 639 | 1,465 | 954,846.85 | 14,685.40 |
| 2022 | 316 | 0 | 39 | 262 | 15 | 899 | 427,683.61 |  |
| 2024 | 1,800 | 0 | 247 | 1,460 | 93 | 3,492 | 1,914,687.54 |  |
| 2026 | 867 | 0 | 135 | 680 | 52 | 1,413 | 715,909.80 |  |
| 2028 | 8 | 0 | 8 | 0 | 0 | 27,113 | 5,390,805.68 |  |
| 2082 | 2 | 1 | 0 | 1 | 0 |  |  |  |
| 2106 | 3 | 2 | 1 | 0 | 0 | 6 | 35.32 | 35.32 |
| 2820 | 1 | 0 | 1 | 0 | 0 | 14,354 | 2,814,179.45 |  |
| 3018 | 1 | 0 | 0 | 1 | 0 |  |  |  |
| 3118 | 1 | 0 | 0 | 0 | 1 |  |  |  |
| 7202 | 1 | 0 | 0 | 0 | 1 |  |  |  |
| 8202 | 1 | 0 | 0 | 1 | 0 |  |  |  |

**Q9b. Paper by schedule, all cycles, Senate campaigns apart  (0 s)**

| sheet | senate | filings | rows | amount | bad_amounts |
|---|---|---|---|---|---|
| F56 | False | 251 | 1,348 | 8,757,706.37 | 0 |
| F57 | False | 978 | 12,078 | 28,103,701.19 | 0 |
| F65 | False | 8,433 | 100,951 | 2,074,058,318.73 | 14 |
| F76 | False | 1,083 | 28,552 | 193,298,007.70 | 4 |
| SA | False | 39,825 | 7,877,170 | 5,419,309,716.45 | 1 |
| SA | True | 9,143 | 5,778,239 | 9,599,054,321.81 | 0 |
| SB | False | 47,767 | 1,357,309 | 4,271,882,304.38 | 856 |
| SB | True | 9,534 | 1,257,162 | 4,131,980,907.65 | 625 |
| SC | False | 9,253 | 33,855 | 4,179,248,531.55 | 72 |
| SC | True | 3,404 | 15,566 | 2,794,919,120.78 | 0 |
| SC1 | False | 351 | 606 | 1,257,381,152.86 | 0 |
| SC1 | True | 70 | 107 | 62,452,651.33 | 0 |
| SC2 | False | 542 | 613 | 4,540,556.75 | 312 |
| SC2 | True | 89 | 154 | 52,546,087.43 | 48 |
| SD | False | 7,302 | 45,753 | 340,557,028.16 | 145 |
| SD | True | 3,546 | 29,843 | 249,071,139.02 | 2 |
| SE | False | 1,056 | 9,583 | 647,140,249.43 | 0 |
| SF | False | 237 | 3,304 | 107,099,298.91 | 0 |
| SH4 | False | 996 | 4,618 | 1,798,803.02 | 0 |

**Q9c. Senate campaigns' Schedules C and D on paper, by cycle (2002-2018): rows, and dollars (C original amounts; D balances, summed over reports)  (0 s)**

| cycle | campaigns | sc_rows | sc_amount | sd_rows | sd_balances_summed |
|---|---|---|---|---|---|
| 2002 | 1 |  |  |  |  |
| 2004 | 8 |  |  | 17 | 569,636.00 |
| 2006 | 121 | 1,134 | 98,786,476.75 | 1,471 | 16,205,855.84 |
| 2008 | 185 | 1,500 | 220,451,116.00 | 2,826 | 19,171,646.30 |
| 2010 | 278 | 3,035 | 629,057,606.38 | 7,104 | 45,112,253.94 |
| 2012 | 291 | 2,746 | 922,959,771.44 | 5,079 | 39,231,395.50 |
| 2014 | 305 | 2,520 | 363,662,149.02 | 5,417 | 64,947,768.09 |
| 2016 | 278 | 2,571 | 264,282,762.28 | 4,899 | 45,808,796.45 |
| 2018 | 270 | 1,980 | 290,397,232.60 | 2,972 | 17,671,324.82 |

**Q9d. The adopted parser on paper: versions, records with no column list, dollar fields that do not cast  (0 s)**

| version | filings | records | unmapped | bad_amounts |
|---|---|---|---|---|
| P1.0 | 9,907 | 1,040,970 |  | 438 |
| P2.2 | 7,276 | 453,717 |  | 462 |
| P2.3 | 5,933 | 440,578 |  | 396 |
| P2.4 | 20,466 | 1,836,286 |  | 763 |
| P2.6 | 29,580 | 3,573,762 |  | 1 |
| P3.0 | 3,126 | 431,975 | 1 | 0 |
| P3.1 | 20,299 | 3,383,545 |  | 1 |
| P3.2 | 3,079 | 474,386 |  | 9 |
| P3.3 | 7,646 | 2,238,128 |  | 6 |
| P3.4 | 18,633 | 2,949,532 |  | 3 |
|  | 4 | 8 |  | 0 |

The paper archive is FEC's keying of paper reports, in its own formats P1.0 to P3.4, read by the
same reader with `PaperFormats.zip`'s lists. It holds 125,945 filings. Senate campaigns, who filed
on paper until 2019, hold $9.6B of its Schedule A, 2004–2018; from 2020 it holds almost nothing,
while FEC's API counts 33,547 paper filings for 2024 alone (2,968 of them Forms 3X). Its
Schedules C and D for Senate campaigns: 15,486 loan rows and 29,768 debt rows, 2006–2018 (Q9c).
Coverage years past 2026 are dates miswritten in keying. Failures: 2,079 dollar fields that do not
cast, almost all in P1.0–P2.4, and one record with no column list.

**Decision line: not now.** Its money is Senate campaigns' 2006–2018 receipts, which `indiv`
already holds from FEC's keying (Q1g finds 2024's paper filings in the bulk files); what it alone
adds is old Senate loans and debts. The paper filings fundlens is short of are 2024's, and those
are at docquery by file number, not in the archive.

## Q10. Older years

<details><summary><code>q10pick.py</code></summary>

```python
show("Q10a. Each cycle's largest electronic day zip under 500 MB, 2002 to 2022", f"""
WITH d AS (SELECT regexp_extract(key, '/([0-9]{{8}})\\.zip$', 1) AS day, size FROM '{S}/listing.parquet'
           WHERE key LIKE 'bulk-downloads/electronic/%' AND regexp_matches(key, '/[0-9]{{8}}\\.zip$') AND size < 500e6)
SELECT CAST(left(day, 4) AS INT) + CAST(left(day, 4) AS INT) % 2 AS cycle, arg_max(day, size) AS day, round(max(size) / 1e6, 1) AS mb
FROM d WHERE day BETWEEN '20010101' AND '20221231' GROUP BY 1 ORDER BY 1""")
con.execute(f"""COPY (WITH d AS (SELECT regexp_extract(key, '/([0-9]{{8}})\\.zip$', 1) AS day, size FROM '{S}/listing.parquet'
           WHERE key LIKE 'bulk-downloads/electronic/%' AND regexp_matches(key, '/[0-9]{{8}}\\.zip$') AND size < 500e6)
SELECT arg_max(day, size) AS day FROM d WHERE day BETWEEN '20010101' AND '20221231'
GROUP BY CAST(left(day, 4) AS INT) + CAST(left(day, 4) AS INT) % 2 ORDER BY 1) TO '{S}/q10days.csv' (HEADER false)""")
```

</details>

Output, run 2026-12-17T15:30:37Z:
**Q10a. Each cycle's largest electronic day zip under 500 MB, 2002 to 2022  (0 s)**

| cycle | day | mb |
|---|---|---|
| 2002 | 20020131 | 13.30 |
| 2004 | 20041020 | 25.00 |
| 2006 | 20061207 | 27.20 |
| 2008 | 20081205 | 55.80 |
| 2010 | 20090116 | 40.20 |
| 2012 | 20120920 | 88.60 |
| 2014 | 20130708 | 129.70 |
| 2016 | 20160201 | 228.80 |
| 2018 | 20170619 | 362.50 |
| 2020 | 20201217 | 470.50 |
| 2022 | 20221028 | 450.70 |

<details><summary><code>q10.py</code></summary>

```python
D = "('20020131','20041020','20061207','20081205','20090116','20120920','20130708','20160201','20170619','20201217','20221028')"
show("Q10b. Each day: versions, records mapped to a record type, dollar fields that do not parse", f"""
SELECT day, string_agg(DISTINCT version, ', ' ORDER BY version) AS versions, sum(rows) AS records,
    sum(rows) FILTER (WHERE sheet IS NULL AND form_type <> '(TEXT LINE)') AS unmapped_records,
    sum(rows) FILTER (WHERE sheet = 'SA') AS sa_rows, sum(amount) FILTER (WHERE sheet = 'SA') AS sa_dollars,
    sum(bad_amounts) AS bad_amounts
FROM read_parquet('{S}/out/electronic/*/census.parquet') WHERE day IN {D} GROUP BY 1 ORDER BY 1""")
show("Q10c. Unmapped record types on those days", f"""
SELECT day, version, form_type, sum(rows) AS rows FROM read_parquet('{S}/out/electronic/*/census.parquet')
WHERE day IN {D} AND sheet IS NULL AND form_type <> '(TEXT LINE)' GROUP BY ALL ORDER BY rows DESC LIMIT 20""")
show("Q10d. Covers on those days: report code, coverage and itemized line found", f"""
SELECT day, count(*) FILTER (WHERE form SIMILAR TO 'F3[XP]?[NAT]?') AS f3_covers,
    count(*) FILTER (WHERE form SIMILAR TO 'F3[XP]?[NAT]?' AND cvg_through IS NOT NULL) AS with_coverage,
    count(*) FILTER (WHERE form SIMILAR TO 'F3[XP]?[NAT]?' AND line_itemized IS NOT NULL) AS with_itemized_line,
    sum(line_itemized) AS itemized_line_total
FROM read_parquet('{S}/out/electronic/*/filing.parquet') WHERE day IN {D} GROUP BY 1 ORDER BY 1""")
```

</details>

Output, run 2026-12-17T15:30:37Z:
**Q10b. Each day: versions, records mapped to a record type, dollar fields that do not parse  (0 s)**

| day | versions | records | unmapped_records | sa_rows | sa_dollars | bad_amounts |
|---|---|---|---|---|---|---|
| 20020131 | 3.00, ? | 318,189 | 1,027 | 227,727 | 138,885,756.05 | 0 |
| 20041020 | 5.1 | 1,253,357 | 56 | 1,005,606 | 683,959,652.38 | 0 |
| 20061207 | 5.3, 5.30 | 1,277,167 | 239 | 818,153 | 323,211,308.70 | 0 |
| 20081205 | 6.2 | 1,163,370 |  | 1,023,214 | 559,548,693.21 | 0 |
| 20090116 | 6.2 | 795,627 |  | 755,498 | 233,275,672.52 | 0 |
| 20120920 | 8.0 | 1,943,800 |  | 1,552,576 | 485,505,207.36 | 0 |
| 20130708 | 8.0 | 2,457,918 |  | 2,382,020 | 417,587,835.58 | 0 |
| 20160201 | 8.1 | 9,426,521 |  | 5,363,736 | 127,541,210.82 | 0 |
| 20170619 | 8.2 | 13,748,299 |  | 7,625,607 | 169,161,784.22 | 0 |
| 20201217 | 8.3 | 17,302,123 |  | 9,481,179 | 299,326,999.81 | 0 |
| 20221028 | 8.4 | 12,977,999 |  | 7,374,350 | 3,510,445,158.61 | 0 |

**Q10c. Unmapped record types on those days  (0 s)**

| day | version | form_type | rows |
|---|---|---|---|
| 20020131 | ? | SA11A1 | 314 |
| 20020131 | ? | SB17 | 300 |
| 20020131 | ? | SB23 | 108 |
| 20020131 | ? | SA11C | 102 |
| 20020131 | ? | SA11AI | 26 |
| 20061207 | 5.3 | DECEMBER 7 | 20 |
| 20020131 | ? | SA11B | 18 |
| 20061207 | 5.3 | WASHINGTON | 16 |
| 20020131 | ? | SB29 | 16 |
| 20020131 | ? | SB22 | 15 |
| 20020131 | ? | SA15 | 14 |
| 20020131 | ? | SD10 | 13 |
| 20061207 | 5.3 | 999 E STREET | 10 |
| 20020131 | ? | SB21 | 8 |
| 20020131 | ? | SA17 | 8 |
| 20020131 | ? | SA20A | 7 |
| 20020131 | ? | F3N | 6 |
| 20061207 | 5.3 | ALTHOUGH ALL RECEIPTS DURING THIS PERIOD WERE CORRECTLY RECORDED | 6 |
| 20020131 | ? | F3XN | 6 |
| 20020131 | ? | SD12 | 6 |

**Q10d. Covers on those days: report code, coverage and itemized line found  (0 s)**

| day | f3_covers | with_coverage | with_itemized_line | itemized_line_total |
|---|---|---|---|---|
| 20020131 | 862 | 0 | 851 | 55,665,308.89 |
| 20041020 | 992 | 0 | 955 | 93,189,686.18 |
| 20061207 | 1,532 | 0 | 1,531 | 66,045,600.60 |
| 20081205 | 763 | 763 | 750 | 153,714,818.99 |
| 20090116 | 177 | 177 | 174 | 24,567,787.52 |
| 20120920 | 639 | 639 | 638 | 171,073,428.87 |
| 20130708 | 152 | 152 | 151 | 143,408,455.23 |
| 20160201 | 160 | 160 | 160 | 123,154,050.79 |
| 20170619 | 264 | 264 | 264 | 156,016,991.59 |
| 20201217 | 46 | 46 | 46 | 289,623,340.00 |
| 20221028 | 869 | 869 | 869 | 363,321,803.46 |

From 2008 (format 6.2) on, every record maps and every cover's coverage and itemized line is
found. 2004 and 2006 (formats 5.1 and 5.3) are comma-separated: the reader reads them once those
files are read as CSV, with 56 and 239 records unmapped (5.3's Form 99 letter lines, which hold
commas). 2002's day is 3.00 and 2.02: 6 of its 901 filings are format 2.02, whose header is a
`/* Header` block the reader does not read (1,027 records, 0.3%). Coverage dates before 6.x are
named `(Coverage From)` and `(Coverage To)`: Q10's days were read before the reader below learned
`(Coverage To)`, so Q10d shows none.
**The first cycle the reader reads at 99% of filings or better is 2002** (895 of 901), with the
comma reading this spike added to it; without it, 2008. NEU-3153's reader starts at 2008 (§ Q12).

## Q11. The box

`box.sh` and the reader were copied to the worker as files; the user ran one command in the
Terminal panel, the deploy gate first reporting nothing running.

<details><summary><code>box/box.sh</code></summary>

```sh
#!/bin/sh
# NEU-2181 Q11: fundlens's own .fec reader on the race week (2024-07-15..21) in production's worker.
# Run on the VM. Downloads 1.67 GB from FEC's public bucket into the worker's scratch volume,
# parses it with DuckDB limited as the weekly run is (4 GB here, 6 threads), prints timings, deletes everything.
set -eu
D=/data/fundlens/scratch/neu-2181
W=$(docker ps --format '{{.Names}}' | grep '^fundlens-worker-edepgc6do1ev7elxvkpmkpnv' | head -1)
echo "worker: $W"
docker exec "$W" python -m fundlens.deploy_gate || { echo "STOP: something runs in the worker"; exit 1; }
docker exec "$W" sh -c 'nproc; free -g | sed -n 2p; python -c "import duckdb; print(duckdb.__version__)"'
echo "disk before: $(docker exec "$W" df -h /data/fundlens/scratch | tail -1)"
docker exec "$W" mkdir -p $D/s
for f in reader.py fetch.py; do docker cp /tmp/neu-2181/$f "$W:$D/s/$f"; done
for f in fec_columns.parquet listing.parquet; do docker cp /tmp/neu-2181/$f "$W:$D/$f"; done
echo "download start $(date -u +%FT%TZ)"
docker exec -e SPIKE_DIR=$D "$W" python $D/s/fetch.py 2024-07-15 2024-07-21
echo "disk after download: $(docker exec "$W" df -h /data/fundlens/scratch | tail -1)"
echo "parse start $(date -u +%FT%TZ)"
docker exec -e SPIKE_DIR=$D -e MEM=4GB -e THREADS=6 "$W" python $D/s/reader.py electronic \
    20240715 20240716 20240717 20240718 20240719 20240720 20240721
echo "parse end $(date -u +%FT%TZ)"
echo "work dir: $(docker exec "$W" du -sh $D)"
docker exec "$W" rm -rf $D
rm -rf /tmp/neu-2181
echo "disk after cleanup: $(docker exec "$W" df -h /data/fundlens/scratch | tail -1)"
echo "Q11 DONE"
```

</details>

```text
worker: fundlens-worker-edepgc6do1ev7elxvkpmkpnv-20261212T185911
nothing is running in the worker; the deploy may proceed
8
2.0.1
disk before: /dev/md2        436G  244G  171G  59% /data/fundlens/scratch
download start 2026-12-17T14:04:53Z
7 zips 1665470238 bytes 7 fetched 106 s
disk after download: /dev/md2        436G  245G  169G  60% /data/fundlens/scratch
parse start 2026-12-17T14:06:40Z
{'day': '20240715', 'files': 3689, 'unzipped_gb': 0.93, 'records': 4328725, 'filings': 3689, 'latin1_lines': 0, 'unzip_s': 3.1, 'parse_s': 9.9, 'max_rss_gb': 2.49, 'cpu_s': 44.7}
{'day': '20240716', 'files': 1217, 'unzipped_gb': 4.91, 'records': 19298393, 'filings': 1217, 'latin1_lines': 0, 'unzip_s': 18.2, 'parse_s': 73.6, 'max_rss_gb': 4.27, 'cpu_s': 191.5}
{'day': '20240717', 'files': 365, 'unzipped_gb': 0.01, 'records': 59329, 'filings': 365, 'latin1_lines': 0, 'unzip_s': 0.1, 'parse_s': 0.9, 'max_rss_gb': 4.27, 'cpu_s': 1.9}
{'day': '20240718', 'files': 481, 'unzipped_gb': 0.02, 'records': 86989, 'filings': 481, 'latin1_lines': 0, 'unzip_s': 0.1, 'parse_s': 0.7, 'max_rss_gb': 4.27, 'cpu_s': 2.1}
{'day': '20240719', 'files': 1037, 'unzipped_gb': 0.12, 'records': 544075, 'filings': 1037, 'latin1_lines': 0, 'unzip_s': 0.5, 'parse_s': 1.8, 'max_rss_gb': 4.27, 'cpu_s': 7.5}
  4 lines not UTF-8 in 1 files, rewritten from Latin-1
{'day': '20240720', 'files': 392, 'unzipped_gb': 0.26, 'records': 1082174, 'filings': 392, 'latin1_lines': 4, 'unzip_s': 0.8, 'parse_s': 4.6, 'max_rss_gb': 4.27, 'cpu_s': 15.0}
  3 lines not UTF-8 in 1 files, rewritten from Latin-1
{'day': '20240721', 'files': 147, 'unzipped_gb': 2.67, 'records': 11733002, 'filings': 147, 'latin1_lines': 3, 'unzip_s': 7.5, 'parse_s': 62.9, 'max_rss_gb': 4.27, 'cpu_s': 108.1}
parse end 2026-12-17T14:09:45Z
work dir: 2.0G  /data/fundlens/scratch/neu-2181
disk after cleanup: /dev/md2        436G  244G  171G  59% /data/fundlens/scratch
Q11 DONE
```

The race week took 106 s to download (1.67 GB) and 185 s to unzip and parse (8.92 GB) on 8 CPUs
at `MEM=4GB`, `THREADS=6`, with a peak of 4.27 GB. The work directory reached 2.0 GB, and free
disk went from 171 GB to 169 GB and back. Record counts equal the Mac's.

**Projected on the box**, at its rates (15.7 MB/s down, 48 MB/s unzipped through the reader):

| Extent | Zipped | Unzipped | Download | Parse | Bronze |
| --- | --- | --- | --- | --- | --- |
| 2024 (archive days 2023–2024) | 17.2 GB | ~112 GB | ~18 min | ~39 min | 17 GB |
| The window (2023-01-01 to today) | 39.0 GB | 246.5 GB | ~41 min | ~85 min | 39 GB |
| Every cycle | 98.2 GB | ~620 GB | ~1.7 h | ~3.6 h | 98 GB |
| A week | ~0.3 GB, plus the days rewritten | ~2 GB | under 1 min | under 1 min | |

Against `docs/capacity.md`'s triggers, a one-off backfill of every cycle is 5.3 h, inside one
weekly run's 6–8 h but not on top of it, so it runs as a hand command. A weekly increment costs
about a minute.

**Storage.** Bronze is in R2, not on the box (ADR-0002: historical raw zips are never kept
locally), so the day zips cost R2 space, not the box's disk: 39 GB for the window and 98 GB for
every cycle, against about 111 GB in R2 after NEU-2180's run (bronze 45.8, silver 30.1,
resolution 35.3 GB). What the box holds is the reader's working files: one day unzipped at a time
(the largest day, 2.98 GB zipped, is about 19 GB unzipped at the window's ratio of 6.3), and the
per-day Parquet in scratch, about a third of the zipped size: about 12 GB for the window, 19 GB
more for 2008–2022. If that Parquet is kept between runs, it is steady-state disk, which
`docs/capacity.md` caps at about 300 GB before the run moves to an ephemeral runner. The box had
244 GB used of 436 GB on 2026-12-17 (Q11's `df`), so the window takes it to about 256 GB and
2008–2022 to about 275 GB. The window needs no capacity check; 2008–2022 does, for the Parquet,
not the zips. `resolve --full`'s spill, which took free disk to 1 GB on 2026-11-16 before
NEU-2325, is what that Parquet would compete with.

## Q12. The shape of an ingest

- **Bronze** keeps the day zips as downloaded (ADR-0002), one dated object per change. Extract
  lists the bucket (anonymous `list-type=2`), and downloads a day whose size or `Last-Modified`
  changed, as for bulk files. The weekly run lists and re-fetches the days whose zips changed; Q1
  shows that is mostly the last few days, plus FEC's bursts of old days.
- **Transform** reads each changed day with the reader into per-day Parquet in scratch (filing,
  census, Schedule A's join fields, the target schedules), then builds a `raw_filing` table: one
  row per filing, its chain root and whether it counts (R1).
- **Silver**, per accepted use:
  - missing rows and reports: a counted filing's Schedule A rows whose (`FILE_NUM`, `TRAN_ID`)
    no bulk row has join `contribution` as rows of their own, marked as from a raw filing;
  - cents: the filed amount replaces the bulk amount on a matched row;
  - filed line: the raw row's line replaces `fec_line` where a raw row exists;
  - memo parent: `BACK_REF_TRAN_ID` replaces the orphan rule's shape test;
  - loans, debts and bundlers: a silver table each, at their latest balance for C and D.
- **Cycles:** the 2023-on window first (2024 and 2026); 2008–2022 next, which the reader reads
  unchanged; 2002–2006 only if wanted, since they need the comma format and the old cover names.
- **Estimate per ticket, in files touched:** the catalogue and extract, about 4 (catalogue,
  extract, settings, tests); the reader and `raw_filing`, about 6 (a module, vendored lists,
  transform step, two SQL files, tests); each silver use, 2–4 (its SQL, a check, tests); each
  schedule, 8–12 (silver, gold, API, page, tests).

## Recommendation

| Schedule or use | Read? | Page question | 2024 dollars | Order |
| --- | --- | --- | --- | --- |
| Missing rows and reports (NEU-2206) | **Yes** | How much did this committee really raise from individuals? | $293.1M in 2,584,765 rows, $125.9M in 394 reports | 1 |
| Filed line (NEU-2404) | **Yes** | Which line did the committee itself put this gift on? | $242.2M on 17,753 rows | 2 |
| Memo parent (NEU-2275) | **Yes** | Who gave: the firm or its partners? | $77.3M of the rule's $127.7M, plus $28.8M it misses | 3 |
| Cents | **Yes, with the rows** | (no page of its own) | $4.6M net | with 1 |
| Loans (Schedule C) | **Yes** | Who lent this campaign money, on what terms, and what is still owed? | $1.07B original, $719M owed, 10,313 loans | 4 |
| Debts (Schedule D) | **Yes** | What does this committee owe, and to whom? | $199M at latest balance | 5 |
| Form 3L bundlers | **Yes** | Which lobbyists bundled for this candidate? | $53.2M, 502 named rows | 6 |
| Form 5 contributors | No | (`indiv` holds 98.5%) | $17.5M | |
| Form 9 contributors | No | (13 rows in 2024) | $7.5M | |
| Paper archive | No | (2006–2018 Senate receipts are in `indiv`) | | |
| Paper filings since 2019, by file number from docquery | Later | Fills R1's 144 committees | $4.0M | 7 |

## Proposed tickets

Created in Linear after the checkpoint, in P-NEU-107's M5.

1. **NEU-3152: Catalogue and extract FEC's electronic archive.** Day zips into bronze by listing, a day
   re-fetched when its size or `Last-Modified` changes; the 2023-on window first. Blocked by
   nothing.
2. **NEU-3153: Read raw filings in transform, and count one per chain.** The reader, FEC's 8.x column lists
   vendored (8.5's from FEC), per-day Parquet and a `raw_filing` table carrying R1's counted flag,
   with Q6h's tie-break for two chains of one committee and coverage end. Blocked by 1.
3. **Recover the bulk files' missing rows, reports and cents** (NEU-2206, reshaped). A counted
   filing's Schedule A row that no bulk row has joins `contribution` or `organization_receipt`,
   marked as from a raw filing, and the filed amount replaces the bulk one where both exist. Its
   measurement steps are done here (Q6, Q7). Blocked by 2.
4. **The filed line replaces `fec_line` where a raw row exists** (NEU-2404, reshaped). Silver
   `contribution` and `organization_receipt` carry the line the filer used; `fec_line` stays where
   no raw filing is read. Its measurement is Q8. Blocked by 2.
5. **The memo parent from `BACK_REF_TRAN_ID`** (NEU-2275, reshaped). A memo line counts only
   when its parent chain ends in a non-memo row the bulk files omit; the orphan rule stays where no
   raw filing is read. Q8e and Q8g size it. Blocked by 2.
6. **NEU-3154: Loans: Schedule C at its latest balance, on the committee and candidate pages.** Blocked by 2.
7. **NEU-3155: Debts: Schedule D at its latest balance, on the committee page.** Blocked by 2.
8. **NEU-3156: Form 3L's bundlers by name, on the candidate page.** Blocked by 2.
9. **NEU-3157: Paper filings since 2019 from docquery, by the file numbers the bulk files name.** Blocked by 2.
10. **NEU-3158: Backfill 2008–2022 from the archive,** once `docs/capacity.md`'s check clears about 19 GB more Parquet on the box's disk (its 57 GB of zips go to R2).
    Blocked by 2.

## Planning's facts, checked

The spike spec's §2 listed four facts as asserted, not measured, and one figure from the listing.

| Asserted at planning | Finding |
| --- | --- |
| Record types `SC`, `SC1`, `SC2`, `SD`, `F56`, `F92`, `SA3L` | **Confirmed** (Q3, Q5). `SA3L` is a Schedule A line of Form 3L, read with Schedule A's columns |
| A raw filing's number is the bulk row's `FILE_NUM`; (`FILE_NUM`, `TRAN_ID`) is unique among a filing's Schedule A rows | **Confirmed** (Q1g, Q4a): 75,986 filings joined by number; no key repeated in 321.8M raw rows |
| The daily archive holds every electronic filing docquery serves, amendments included | **Confirmed for every filing the 2024 bulk files name** (Q1g, Q1i): all 20 sampled of the 502 found in neither archive are paper; 17,581 window filings are amendments (Q6c). **Corrected for paper:** the paper archive lacks most paper filings since 2019 |
| Unzipped 2024 fits a day-at-a-time run on the Mac | **Confirmed** (Q2, Q11): the largest day, 2026-01-31 (18.35 GB unzipped), parsed in 397 s at 3.73 GB peak |
| 508 zips since 2018 modified more than three days after their date | **Corrected:** 503 (Q1c), on the listing of 2026-12-17 11:20 UTC |

## Checkpoint (2026-12-17)

Held after this document was committed (`1129f7b`), one question at a time. The user's answers:

1. **Source:** yes, raw electronic filings become a source beside the bulk files.
2. **Parser:** fundlens's own reader, with FEC's column lists vendored; no dependency.
3. **Which filing counts:** R1, the latest filing of each amendment chain, paper included.
4. **Schedules and order:** missing rows, reports and cents; the filed line; the memo parent;
   then loans, debts and Form 3L's bundlers. Not Form 5's or Form 9's contributors.
5. **Paper:** not the archive. Paper filings since 2019 later, from docquery by file number.
6. **Cycles and bronze:** bronze keeps the day zips as downloaded; the 2023-on window first,
   2008–2022 after the capacity check.
7. **Tickets:** as listed above.
