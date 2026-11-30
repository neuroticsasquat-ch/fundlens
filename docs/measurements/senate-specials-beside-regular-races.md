# Senate specials held beside a regular race: whose filings stand in the special

Measured for [NEU-2319](https://linear.app/neuroticsasquatch/issue/NEU-2319) (milestone M4
Backfill and independent expenditures). NEU-2060's backfill found 2018's Minnesota and
Mississippi specials with no candidate and $0, their candidates in the regular race beside them:
`cn` doesn't say which race a filing is for, both races file for the cycle's year, and
`02_candidate.sql` sent every filing for a seat to its regular race. This document lists, from
FEC's election results, the filings of each of `specials.csv`'s seven specials held beside a
regular race, and fixes the file NEU-2319 ships: `src/fundlens/fec/seats/special_candidates.csv`.
[1980–2016 (NEU-2608)](#19802016-neu-2608) does the same for the specials of 1986–2014, and
[Specials no FEC results file lists (NEU-2611)](#specials-no-fec-results-file-lists-neu-2611) for
the three of them FEC's results leave out, from the states' own results.

| What | Value |
| --- | --- |
| Run | 2026-11-15, 01:06–01:20 UTC, in the local `app` container (`uv run --no-project --with openpyxl`) |
| Code | `main` at `0bfd09198c11cb2f347a86e35604ec5d1451423c` |
| `federalelections2018.xlsx` | `https://www.fec.gov/documents/2706/federalelections2018.xlsx`, sheet `2018 US Senate Results by State`, SHA-256 `f2c42311862b4927…` |
| `federalelections2020.xlsx` | `https://www.fec.gov/documents/4228/federalelections2020.xlsx`, sheet `12. US Senate Results by State`, SHA-256 `5073b6d2c76c86c9…` |
| `federalelections2022.xlsx` | `https://www.fec.gov/documents/5676/federalelections2022.xlsx`, sheet `7. US Senate Results by State`, SHA-256 `cdb258ea23803e50…` |
| `2024congressgecands.xlsx` | `https://www.fec.gov/documents/5548/2024congressgecands.xlsx`, sheets `CA SEN Spec Gen Ballot 2024`, `CA General Ballot 2024` and `NE General Ballot 2024`, SHA-256 `b142427552dd9f5b…` |
| `cn` | `https://www.fec.gov/files/bulk-downloads/<cycle>/cn<yy>.zip` for 2018, 2020, 2022, 2024, downloaded 2026-11-15T01:08Z (SHA-256 `fba6302a…`, `f0229bb4…`, `5e939648…`, `abe6afcc…`) |
| `weball` | `…/<cycle>/weball<yy>.zip`, FEC's candidate summary, for each filing's total receipts (`TTL_RECEIPTS`), downloaded 2026-11-15T01:08Z (`1a0dbf7a…`, `82f381f3…`, `b9e09a03…`, `0550d343…`) |

## Headline

- **FEC's results list each special's candidates apart from the regular race's, with their FEC
  id.** 2018–2022's `Federal Elections` sheets mark a special's rows `S-UNEXPIRED TERM` and the
  regular race's `S-FULL TERM`. 2024 has no `Federal Elections` yet, only the general-election
  ballots, where the specials are their own sheet (California) or an `UNEXPIRED TERM` block
  (Nebraska).
- **54 filings stand in a special, $275,395,869 of receipts**: 2018 MN 11 ($15,929,518), 2018 MS
  4 ($13,708,430), 2020 GA 21 ($227,139,325), 2022 OK 16 ($12,459,136), 2024 NE 2 ($6,159,461).
  Before NEU-2319 all of it counted in the regular race.
- **Every candidate of both California specials ran in the regular race too**, under one id and
  one committee: 2022's 10 (Padilla, Meuser, Bradley, Elist, Ursich, O'Dowd, Hall, Bradford,
  Parker, Ratliff; $21,315,974) and 2024's 2 (Schiff and Garvey, $68,505,330). Their money can't
  be split, so they stand in the regular race, the full term, and are listed with `race` `regular`.
  Those two specials have no candidate, by design.
- **2 results rows are turned down**, both 2018 MN write-ins: Stephen A. Emery's id `S8MN00339`
  is in no `cn` (his filing is `S8MN00669`, in the regular race), and the row for Mike Kuitu gives
  `S8MN00438`, Al Franken's, which `cn` files for 2020. As in NEU-2293, a row is used only after
  name checks.

## Method

For each of the seven specials:

1. Read the state's Senate rows from the results: the special's (`S-UNEXPIRED TERM`, or 2024's
   special sheet and `UNEXPIRED TERM` block) and the regular race's.
2. Keep a special's row only when its id is a `cn` filing that stands this cycle
   (`transform.seats.stands`: the cycle's year or the odd year before it) for the Senate in that
   state, and the results' surname, accents folded, is in the `cn` name.
3. A kept id the results list in the regular race too is `race` `regular`; any other is
   `special`. `note` is the results' name and row.

The script is under [Reproducing](#reproducing).

## Filings in neither race's results

A standing Senate filing for one of these seats that the results list in neither race (one that
filed but did not reach the ballot) stays in the regular race, as before. There are 118, holding
$41,531,428, nearly all of it 2024's, whose ballots list only the general election's candidates:

| Special | Filings | Receipts | Largest |
| --- | ---: | ---: | --- |
| 2018 MN | 4 | $0 | |
| 2018 MS | 1 | $75,313 | Jason Shelton `S8MS00303`, $75,313 |
| 2020 GA | 10 | $177,817 | Edward Terry `S0GA00419`, $140,274 |
| 2022 CA | 27 | $478,699 | Chris Theodore `S2CA01193`, $233,250 |
| 2022 OK | 1 | $0 | |
| 2024 CA | 68 | $40,724,860 | Katie Porter `S4CA00522`, $32,527,821; Barbara Lee `S4CA00589`, $5,809,488 |
| 2024 NE | 7 | $74,739 | John Weaver `S4NE00215`, $56,974 |

Porter and Lee ran in both of 2024's California primaries, so would stand in the regular race
anyway. Weaver lost the special's Republican primary to Pete Ricketts, so belongs in the special;
he and the rest of 2024's special-primary candidates can be added when FEC publishes
`Federal Elections 2024`.

## Reproducing

From the repo root, with the files above under `data/neu2319/` (`cn<yy>/cn.txt` and
`weball<yy>/weball<yy>.txt` unzipped), in the `app` container:

```
uv run --no-project --with openpyxl python data/neu2319/measure.py data/neu2319 > out.csv
```

Each `out.csv` row with `decision` `special` or `both: …` is a `special_candidates.csv` row
(`race` `special` or `regular`).

```python
"""NEU-2319: the filings of each Senate special held beside a regular race, from FEC's results.

Run in the app container from the repo root:
    uv run --no-project --with openpyxl python data/neu2319/measure.py data/neu2319
"""

import csv
import sys
import unicodedata
from pathlib import Path

import openpyxl

DIR = Path(sys.argv[1])

# (cycle, state) -> the results workbook and sheets the special and the regular race are in.
RESULTS = {
    2018: ("federalelections2018.xlsx", "2018 US Senate Results by State"),
    2020: ("federalelections2020.xlsx", "12. US Senate Results by State"),
    2022: ("federalelections2022.xlsx", "7. US Senate Results by State"),
}
BALLOTS_2024 = "2024congressgecands.xlsx"
SPECIALS = [(2018, "MN"), (2018, "MS"), (2020, "GA"), (2022, "CA"), (2022, "OK"), (2024, "CA"), (2024, "NE")]


def text(cell: object) -> str:
    return "" if cell is None else str(cell).replace("\xa0", " ").strip()


def fold(name: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c)
    ).upper()


def results_rows(cycle: int, state: str):
    """(term, id, "Surname, Given", source) for each candidate row of `state`'s Senate races."""
    if cycle in RESULTS:
        name, sheet = RESULTS[cycle]
        ws = openpyxl.load_workbook(DIR / name, read_only=True)[sheet]
        for n, row in enumerate(ws.iter_rows(values_only=True), start=1):
            cells = [text(c) for c in row]
            if cells[1] != state or not cells[4].startswith("S"):
                continue
            district = cells[3].upper()
            term = "special" if "UNEXPIRED" in district else "regular" if "FULL" in district else None
            if term:
                yield term, cells[4], cells[8], f"{name} row {n}"
        return
    wb = openpyxl.load_workbook(DIR / BALLOTS_2024, read_only=True)
    sheets = [f"{state} General Ballot 2024"]
    if state == "CA":
        sheets.insert(0, "CA SEN Spec Gen Ballot 2024")
    for sheet in sheets:
        term = "special" if "Spec" in sheet else "regular"
        for n, row in enumerate(wb[sheet].iter_rows(values_only=True), start=1):
            cells = [text(c) for c in row]
            if cells[0] == state and cells[3].startswith("S"):
                yield term, cells[3], cells[7], f"{BALLOTS_2024} sheet '{sheet}' row {n}"
            elif cells[2].upper() == "UNEXPIRED TERM":
                term = "special"
            elif cells[2].upper() == "FULL TERM":
                term = "regular"


def read_cn(cycle: int) -> dict[str, list[str]]:
    with open(DIR / f"cn{cycle % 100:02d}" / "cn.txt", encoding="latin-1") as f:
        return {r[0]: r for r in csv.reader(f, delimiter="|", quoting=csv.QUOTE_NONE) if r}


def read_receipts(cycle: int) -> dict[str, float]:
    yy = f"{cycle % 100:02d}"
    with open(DIR / f"weball{yy}" / f"weball{yy}.txt", encoding="latin-1") as f:
        return {r[0]: float(r[5] or 0) for r in csv.reader(f, delimiter="|", quoting=csv.QUOTE_NONE) if r}


out = csv.writer(sys.stdout)
out.writerow(["cycle", "state", "candidate_id", "results_name", "cn_name", "decision", "receipts", "source"])
for cycle, state in SPECIALS:
    cn, receipts = read_cn(cycle), read_receipts(cycle)
    rows = list(results_rows(cycle, state))
    regular = {cid for term, cid, _, _ in rows if term == "regular"}
    seen: set[str] = set()
    for term, cid, results_name, source in rows:
        surname = results_name.split(",")[0]
        if term != "special" or cid in seen:
            continue
        seen.add(cid)
        filing = cn.get(cid)
        if filing is None:
            decision = "turned down: not in cn"
        elif not (filing[5] == "S" and filing[4] == state and filing[3] in {str(cycle - 1), str(cycle)}):
            decision = f"turned down: cn files {filing[5]} {filing[4]} {filing[3]}"
        elif fold(surname) not in fold(filing[1]):
            decision = f"turned down: surname {surname} not in cn name"
        elif cid in regular:
            decision = "both: stands in the regular race"
        else:
            decision = "special"
        out.writerow([cycle, state, cid, results_name, filing[1] if filing else "", decision,
                      f"{receipts.get(cid, 0):.2f}", source])
```

## 1980–2016 (NEU-2608)

Measured for [NEU-2608](https://linear.app/neuroticsasquatch/issue/NEU-2608): the Senate specials
of 1980–2016 held beside a regular race in the same state, which had no race, so their candidates
stood in the regular one (1994 TN listed Thompson and Cooper with Frist and Sasser). NEU-2607 added
the ones held in a state with no regular race.

| What | Value |
| --- | --- |
| Run | 2026-11-30, in the local `app` container (`uv run --with xlrd --with openpyxl`) |
| Code | `main` at `b672a5a`, with NEU-2607's `senate_filings.csv` |
| `cn`, `weball` | `https://www.fec.gov/files/bulk-downloads/<cycle>/<file><yy>.zip`, downloaded 2026-11-30, as in [senate-filings-outside-their-cycle.md](senate-filings-outside-their-cycle.md#files) |
| `federalelections86.pdf` | `https://www.fec.gov/documents/1549/federalelections86.pdf`, SHA-256 `ab45e00e590d9bd7…` (general election only) |
| `federalelections92.pdf` | `https://www.fec.gov/documents/1552/federalelections92.pdf`, SHA-256 `4fb5f46d47043dbf…` (general election only, for Congress) |
| `federalelections94.pdf` | `https://www.fec.gov/documents/1553/federalelections94.pdf`, SHA-256 `4d2180f426e628f9…` (primary and general) |
| `FederalElections96_1996Senate.xlsx` | `https://www.fec.gov/documents/1722/FederalElections96_1996Senate.xlsx`, SHA-256 `b594cb520e75d874…` |
| `2008congresults.xls` | `https://www.fec.gov/documents/1659/2008congresults.xls`, sheet `2008 House and Senate Results`, SHA-256 `b8790d68b0000fae…` |
| `results10.xls` | `https://www.fec.gov/documents/1677/results10.xls`, sheet `2010 US House & Senate Results`, SHA-256 `582285297d949b5f…` |
| `results14.xls` | `https://www.fec.gov/documents/1705/results14.xls`, sheet `2014 US Senate Results by State`, SHA-256 `62fa46fc365cc54c…` |

### Which specials

senate.gov's list of special elections no longer exists. The list comes from three sources:
senate.gov's appointed senators (each appointee's seat had a special, or a regular race for it),
the cycles' Senate classes (`senate_classes.csv`), and FEC's candidate summary (`weball`), whose
`SPEC_ELECTION` column gives a result for some specials. That makes 16 specials held beside a
regular race, from 1986 to 2014:

| Cycle | State | Seat | Held | Beside | In `specials.csv` |
| --- | --- | --- | --- | --- | --- |
| 1986 | NC | East's (class 3) | 1986-11-04 | the same seat's regular race | yes |
| 1992 | CA | Wilson's (class 1) | 1992-11-03 | class 3 | yes |
| 1992 | ND | Burdick's (class 1) | 1992-12-04 | class 3 | yes |
| 1992 | PA | Heinz's (class 1) | 1991-11-05 | class 3 | NEU-2611 |
| 1994 | TN | Gore's (class 2) | 1994-11-08 | class 1 | yes |
| 1994 | TX | Bentsen's (class 1) | 1993-06-05 | the same seat's regular race | yes |
| 1996 | KS | Dole's (class 3) | 1996-11-05 | class 2 | yes |
| 1996 | OR | Packwood's (class 3) | 1996-01-30 | class 2 | yes |
| 2008 | MS | Lott's (class 1) | 2008-11-04 | class 2 | yes |
| 2008 | WY | Thomas's (class 1) | 2008-11-04 | class 2 | yes |
| 2010 | IL | Obama's (class 3) | 2010-11-02 | the same seat's regular race | yes |
| 2010 | NY | Clinton's (class 1) | 2010-11-02 | class 3 | yes |
| 2014 | MA | Kerry's (class 2) | 2013-06-25 | the same seat's regular race | NEU-2611 |
| 2014 | NJ | Lautenberg's (class 2) | 2013-10-16 | the same seat's regular race | NEU-2611 |
| 2014 | OK | Coburn's (class 3) | 2014-11-04 | class 2 | yes |
| 2014 | SC | DeMint's (class 3) | 2014-11-04 | class 2 | yes |

**Three were left out, for NEU-2611:** 1991 PA, 2013 MA and 2013 NJ, which
[NEU-2611](#specials-no-fec-results-file-lists-neu-2611) adds. No FEC results file lists
them. FEC's publications cover each even year's own elections, and the House Clerk's 1992 volume
is an image-only PDF; its 2014 volume has no 2013 specials. `weball14` gives a special result only
to Markey and Booker, who ran in both races. A special in `specials.csv` with no
`special_candidates.csv` row and a regular race with candidates fails
`silver_candidate_special.sql`, so a special can only be added with its filings. `cn` also files
Wofford, the 1991 special's winner, for 1994, so his 1992 filing ($3,982,806) stands in no race:
NEU-2611 lists him in `senate_filings.csv` as well.

### Method

As above (NEU-2319): read each special's and its regular race's rows, keep a special's row only
when it is a `cn` filing standing this cycle for the state (`stands`, or NEU-2607's
`senate_filings.csv`) whose surname, accents folded, is in the `cn` name, and make it `regular`
if the regular race's rows list it too. The sources differ by year:

- **2008, 2010, 2014:** the workbooks mark the special `S - UNEXPIRED TERM` (2010's New York
  `SUN`, its regular race `SFULL`) and give FEC ids, as 2018–2022's do.
- **1996 KS:** the 1996 Senate workbook has a Kansas `UNEXPIRED TERM` block, without FEC ids, so
  each row is matched to a standing filing by surname.
- **1986 NC, 1992 CA, 1994 TN:** PDF only, without FEC ids. Their pages' extracted text is
  transcribed into the script (page 11, 42 and 25) and matched by surname. 1994's text garbles
  one given name (`Schneller, Ib1`); the one standing Schneller is `cn`'s DON. 1986's and 1992's
  list only the general election, so a special's primary losers are in neither race's results.
- **1992 ND, 1994 TX (held 1993), 1996 OR:** no publication lists them (1992 ND was held in December, 1993 TX
  in the odd year, 1996 OR in January, and the 1996 workbook has only Oregon's regular race).
  `weball`'s `SPEC_ELECTION` gives each of their candidates' result, and its primary, runoff and
  general columns the regular race's, so a filing with both ran in both.

### Results

97 rows: 79 filings stand in a special, $89,546,710 of receipts; 18 ran in both races, so stand in
the regular race, $63,244,100 that can't be split:

| Special | `special` | Receipts | `regular` (both races) | Receipts | Turned down |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1986 NC | 0 | $0 | 2 (Sanford, Broyhill) | $9,383,888 | 0 |
| 1992 CA | 5 | $15,083,121 | 0 | $0 | 2 |
| 1992 ND | 2 | $2,033,535 | 0 | $0 | 0 |
| 1994 TN | 10 | $7,909,005 | 0 | $0 | 0 |
| 1994 TX | 13 | $8,572,549 | 4 (Hutchison, Fisher, Hopkins, Henson) | $19,980,054 | 0 |
| 1996 KS | 6 | $4,344,406 | 0 | $0 | 0 |
| 1996 OR | 11 | $5,352,860 | 1 (Gordon Smith) | $9,389,580 | 0 |
| 2008 MS | 2 | $8,928,819 | 0 | $0 | 0 |
| 2008 WY | 3 | $2,803,221 | 0 | $0 | 0 |
| 2010 IL | 1 | $0 | 11 (Kirk, Giannoulias, …) | $24,490,578 | 0 |
| 2010 NY | 9 | $21,055,903 | 0 | $0 | 0 |
| 2014 OK | 11 | $6,558,085 | 0 | $0 | 0 |
| 2014 SC | 6 | $6,905,206 | 0 | $0 | 0 |

- **Two specials keep $0 by design.** 1986 NC's two candidates, and 2010 IL's eleven but one, ran
  in both races under one committee, as 2022's and 2024's California specials' did. 1986 NC's
  special has no candidate. 2010 IL's has one, Ina Pinkney, a $0 write-in.
- **The two rows turned down** are 1992 CA's Paul Meeuwenberg and Joe R. Swanson, as no
  standing filing matched either surname. NEU-2611 found Meeuwenberg was not a write-in but the
  American Independent nominee, whom `cn` spells MEEUVENBERG (`S2CA00542`, $0), and lists him;
  Swanson, a write-in, has no filing.
- **One name differs:** 2010 NY's `Huff, Joseph` is `cn`'s HUFF, LUMIES J II, the only Huff
  standing, with $0.
- **Filings in neither race's results** stay in the regular race, as before: 42 with receipts,
  $26,443,999. Most are the regular race's primary losers. 1992 CA's include its special-primary
  losers, as 1992's publication lists only the general election (Gray Davis $3,566,921, William
  Dannemeyer $3,544,232):
  [NEU-2611](#specials-no-fec-results-file-lists-neu-2611) places them from California's own results.
- **Checked against the real `cn`.** `sql/silver/02_candidate.sql`, `silver_candidate_special.sql`
  and `silver_candidate_race.sql` were run in DuckDB over each affected cycle's `cn` (and `cm`,
  `ccl`), with these seat files, the runner's `special_candidate` and `senate_filing` tables, and
  `unmatched` as `--report` computes it. Both checks pass in all seven cycles. 1994's TN special
  holds Thompson, Cooper and eight more, and its regular race Frist and Sasser but neither of
  them; 2008's MS special holds Wicker and Musgrove, and its regular race Cochran; 1986's NC
  special is empty, as above.

### Reproducing

The results files above go in `/tmp/n2608` in the `app` container, and the bulk files in
`/tmp/n2607` (the download script of
[senate-filings-outside-their-cycle.md](senate-filings-outside-their-cycle.md#reproducing)). Then,
from the repo root:

```bash
docker compose exec -T app uv run --with xlrd --with openpyxl python - < p2608.py > p2608.csv
```

Each `p2608.csv` row with `decision` `special` or `both: …` is a `special_candidates.csv` row
(`race` `special` or `regular`), whose `note` is `results_name: source`.

```python
"""NEU-2608: the filings of each 1980-2016 Senate special held beside a regular race, from FEC's
results. Matches each results row to a `cn` filing standing in the cycle (by FEC id where the
results give one, by surname where they don't) and decides, as NEU-2319 did, whether the filing
stands in the special (`special`), ran in both races (`regular`), or is turned down. Then lists
the standing filings for the seat in neither race's results. Reads FEC's public files only.

Run in the app container, from the repo root:
    uv run --with xlrd --with openpyxl python - < p2608.py
with `cn<yy>.zip`/`weball<yy>.zip` in /tmp/n2607 and the results files in /tmp/n2608 (both
downloaded by the scripts in the two measurement documents)."""

import csv
import io
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

import openpyxl
import xlrd

from fundlens.fec.files import CATALOGUE
from fundlens.transform import seats

BULK = Path("/tmp/n2607")
RESULTS = Path("/tmp/n2608")
WEBALL_RESULTS = ("SPEC_ELECTION", "PRIM_ELECTION", "RUN_ELECTION", "GEN_ELECTION")

# The PDFs' rows, transcribed from their extracted text (no FEC ids): (term, name), and the page.
PDF = {
    (1986, "NC"): ("federalelections86.pdf", 11, [
        ("regular", "Sanford, Terry"), ("regular", "Broyhill, James T."),
        ("special", "Sanford, Terry"), ("special", "Broyhill, James T."),
    ]),
    (1992, "CA"): ("federalelections92.pdf", 42, [
        ("regular", "Boxer, Barbara"), ("regular", "Herschensohn, Bruce"),
        ("regular", "McCready, Jerome"), ("regular", "Torres, Genevieve"),
        ("regular", "Genis, June R."), ("regular", "Britton, Joel"),
        ("regular", "Cortese, John"), ("regular", "Bell, Robert L."),
        ("special", "Feinstein, Dianne"), ("special", "Seymour, John"),
        ("special", "Horne, Gerald"), ("special", "Meeuwenberg, Paul"),
        ("special", "Boddie, Richard B."), ("special", "Swanson, Joe R."),
        ("special", "Carroll, Jerry Leon"),
    ]),
    (1994, "TN"): ("federalelections94.pdf", 25, [
        ("regular", "Frist, Bill"), ("regular", "Corker, Bob"), ("regular", "Wilson, Steve"),
        ("regular", "Sterling, Harold"), ("regular", "Bush, Byron"),
        ("regular", "Benedict, Andrew"), ("regular", "Sasser, Jim"),
        ("regular", "Hooker, John Jay"), ("regular", "Johnson, Charles F."),
        ("regular", "Kienlen, Philip L."),
        ("special", "Thompson, Fred"), ("special", "Baker, John"), ("special", "Cooper, Jim"),
        ("special", "Hancock, Charles N."), ("special", "Moore, Charles M."),
        ("special", "Lytle, Terry L."), ("special", "Martin, Kerry"), ("special", "Walls, Jon"),
        ("special", "Lumpkin, Hobart R."), ("special", "Schneller, Don"),
    ]),
}
XLS = {
    (2008, "MS"): ("2008congresults.xls", "2008 House and Senate Results"),
    (2008, "WY"): ("2008congresults.xls", "2008 House and Senate Results"),
    (2010, "IL"): ("results10.xls", "2010 US House & Senate Results"),
    (2010, "NY"): ("results10.xls", "2010 US House & Senate Results"),
    (2014, "OK"): ("results14.xls", "2014 US Senate Results by State"),
    (2014, "SC"): ("results14.xls", "2014 US Senate Results by State"),
}
XLSX_1996 = "FederalElections96_1996Senate.xlsx"  # Kansas
WEBALL = {(1992, "ND"), (1994, "TX"), (1996, "OR")}
SPECIALS = sorted([*PDF, *XLS, (1996, "KS"), *WEBALL])


def fold(name: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c)).upper()


def bulk(name: str, cycle: int) -> list[dict[str, str]]:
    cols = CATALOGUE[name].header()
    with zipfile.ZipFile(BULK / f"{name}{cycle % 100:02d}.zip") as z:
        [m] = z.namelist()
        text = z.read(m).decode("latin-1")
    rows = csv.reader(io.StringIO(text), delimiter="|", quoting=csv.QUOTE_NONE)
    return [dict(zip(cols, r)) for r in rows if r]


def results_rows(cycle: int, state: str, weball: dict[str, dict[str, str]]):
    """(term, candidate_id or None, results name, source) for each row of the state's two races."""
    if (cycle, state) in PDF:
        name, page, rows = PDF[(cycle, state)]
        for term, who in rows:
            yield term, None, who, f"{name} page {page}"
    elif (cycle, state) in XLS:
        name, sheet = XLS[(cycle, state)]
        book = xlrd.open_workbook(str(RESULTS / name))
        sh = book.sheet_by_name(sheet)
        for n in range(sh.nrows):
            cells = [str(v).strip() for v in sh.row_values(n)]
            if cells[2] != state and cells[1] != state:
                continue
            if not cells[4].startswith("S"):
                continue
            district = cells[3].upper()
            # 2010 writes New York's as `SUN` and `SFULL`.
            term = "special" if "UNEXPIRED" in district or district == "SUN" else "regular" if "FULL" in district else None
            if term:
                yield term, cells[4], cells[8], f"{name} row {n + 1}"
    elif (cycle, state) == (1996, "KS"):
        ws = openpyxl.load_workbook(RESULTS / XLSX_1996, read_only=True).worksheets[0]
        term = None
        for n, row in enumerate(ws.iter_rows(values_only=True), start=1):
            cells = ["" if c is None else str(c).strip() for c in row]
            first = cells[0]
            if first.startswith("KANSAS"):
                term = "regular"
            elif term and first == "UNEXPIRED TERM":
                term = "special"
            elif term and first.startswith("KENTUCKY"):
                break
            elif term and "," in first and not first.startswith("Total"):
                who = re.sub(r"\s{2,}\S+$", "", first)  # the party, in the same cell
                yield term, None, who, f"{XLSX_1996} row {n}"
    else:  # weball's result columns: the special's and the cycle's own elections
        for cid, w in weball.items():
            if not (cid.startswith("S") and cid[2:4] == state):
                continue
            spec = w["SPEC_ELECTION"].strip().upper()
            regular = [k for k in WEBALL_RESULTS[1:] if w[k].strip()]
            yy = f"{cycle % 100:02d}"
            if spec:
                yield "special", cid, w["CAND_NAME"], f"weball{yy}.zip SPEC_ELECTION={spec}"
            if regular:
                cols = " ".join(f"{k}={w[k].strip().upper()}" for k in regular)
                yield "regular", cid, w["CAND_NAME"], f"weball{yy}.zip {cols}"


def standing(cycle: int, state: str, cn: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    listed = seats.senate_filings(cycle)
    return {
        c["CAND_ID"]: c
        for c in cn
        if c["CAND_OFFICE"] == "S" and c["CAND_OFFICE_ST"] == state
        and (seats.stands(cycle, year=c["CAND_ELECTION_YR"], office="S", incumbent_challenger_open=c["CAND_ICI"]) or c["CAND_ID"] in listed)
    }


def by_name(who: str, filings: dict[str, dict[str, str]]) -> tuple[str | None, str]:
    surname, _, given = (part.strip() for part in who.partition(","))
    hits = [cid for cid, c in filings.items() if fold(c["CAND_NAME"]).split(",")[0].strip() == fold(surname)]
    if len(hits) > 1 and given:
        hits = [cid for cid in hits if fold(given.split()[0]) in fold(filings[cid]["CAND_NAME"])]
    if len(hits) == 1:
        return hits[0], ""
    return None, f"{len(hits)} standing filings named {surname}"


out = csv.writer(sys.stdout)
out.writerow(["cycle", "state", "candidate_id", "results_name", "cn_name", "decision", "receipts", "source"])
summary = []
for cycle, state in SPECIALS:
    cn = bulk("cn", cycle)
    weball = {w["CAND_ID"]: w for w in bulk("weball", cycle)}
    filings = standing(cycle, state, cn)
    cn_by_id = {c["CAND_ID"]: c for c in cn}
    rows = []
    for term, cid, who, source in results_rows(cycle, state, weball):
        why = ""
        if cid is None:
            cid, why = by_name(who, filings)
        rows.append((term, cid, who, source, why))
    regular = {cid for term, cid, *_ in rows if term == "regular" and cid}
    in_results = {cid for _, cid, *_ in rows if cid}
    seen: set[str] = set()
    special_money = 0.0
    for term, cid, who, source, why in rows:
        if term != "special" or (cid and cid in seen):
            continue
        if cid:
            seen.add(cid)
        filing = cn_by_id.get(cid or "")
        receipts = float((weball.get(cid or "") or {}).get("TTL_RECEIPTS") or 0)
        if cid is None:
            decision = f"turned down: {why}"
        elif filing is None:
            decision = "turned down: not in cn"
        elif cid not in filings:
            decision = f"turned down: cn files {filing['CAND_OFFICE']} {filing['CAND_OFFICE_ST']} {filing['CAND_ELECTION_YR']}"
        elif fold(who.split(",")[0].strip()) not in fold(filing["CAND_NAME"]):
            decision = f"turned down: surname {who.split(',')[0]} not in cn name"
        elif cid in regular:
            decision = "both: stands in the regular race"
        else:
            decision = "special"
            special_money += receipts
        out.writerow([cycle, state, cid or "", who, filing["CAND_NAME"] if filing else "", decision, f"{receipts:.2f}", source])
    neither = [cid for cid in filings if cid not in in_results]
    neither_money = sum(float((weball.get(c) or {}).get("TTL_RECEIPTS") or 0) for c in neither)
    for cid in sorted(neither, key=lambda c: -float((weball.get(c) or {}).get("TTL_RECEIPTS") or 0)):
        r = float((weball.get(cid) or {}).get("TTL_RECEIPTS") or 0)
        if r > 0:
            out.writerow([cycle, state, cid, "", filings[cid]["CAND_NAME"], "neither race's results", f"{r:.2f}", ""])
    summary.append((cycle, state, sum(1 for t, *_ in rows if t == "special"), special_money, len(neither), neither_money))

print()
print("cycle,state,special_rows,special_receipts,filings_in_neither,neither_receipts")
for cycle, state, n, money, k, kmoney in summary:
    print(f"{cycle},{state},{n},{money:.0f},{k},{kmoney:.0f}")
```

## Specials no FEC results file lists (NEU-2611)

Measured for [NEU-2611](https://linear.app/neuroticsasquatch/issue/NEU-2611): the three Senate
specials beside a regular race that NEU-2608 left out, as no FEC results file lists them (1991
PA, 2013 MA, 2013 NJ), and 1992 California's special primary, whose losers FEC's
general-election-only publication leaves out. Each special's candidates come from the state's
official results.

| What | Value |
| --- | --- |
| Run | 2026-11-30, in the local `app` container (`uv run --with xlrd`) |
| Code | `main` at `3db0948`, with this ticket's seat files |
| `cn`, `weball`, `results14.xls` | as NEU-2608's, above |
| 1991 PA | *The Pennsylvania Manual*, 1993 (vol. 111), p. 7-21, the Department of State's returns, as Wilkes University's Pennsylvania election statistics transcribe them: `https://staffweb.wilkes.edu/harold.cox/sen/PaSen1991.html`, SHA-256 `846a592232e7e0c7…` |
| 1992 CA | California Secretary of State, *Statement of Vote, Primary Election June 2, 1992*: `https://elections.cdn.sos.ca.gov/sov/1992-primary/sov-complete.pdf`, SHA-256 `f342953fcd07c32a…` (a scan; its pages' text is OCR) |
| 2013 MA | Massachusetts Secretary of the Commonwealth, election statistics: `https://electionstats.state.ma.us/elections/download/<id>/precincts_include:0/` for 124762 (Special Democratic Primary, 2013-04-30, SHA-256 `2597d1a7671c6acc…`), 124763 (Special Republican Primary, `1379e8139753d1f7…`), 124797 (Special General Election, 2013-06-25, `ba21eeefbb931b1b…`) |
| 2013 NJ | New Jersey Division of Elections, official results: `https://www.nj.gov/state/elections/assets/pdf/election-results/2013/2013-official-special-primary-results-us-senate.pdf` (2013-08-13, SHA-256 `5549b329290e7212…`) and `…/2013-official-special-general-results-us-senate-1028.pdf` (2013-10-16, `226415f6ad978cb7…`), one candidate a page |

### Sources

- **1991 PA.** Pennsylvania's Department of State publishes returns online from 2000 only, so the
  1991 return is the *Pennsylvania Manual*'s, read through Wilkes University's transcription (the
  Manual itself was not read), and the rows cite that page's statewide row, `PaSen1991.html row
  1`. Its two columns, Thornburgh 1,521,986 and Wofford 1,860,760, sum
  to the total vote, 3,382,746, so no one else was on the ballot. Party committees nominated
  both, so there was no primary.
- **1992 CA.** The Statement of Vote lists the short-term primary by party: Democrats on page 60
  (Alioto, Davis, Feinstein, Kearns), Republicans on page 63 (Allen, Dannemeyer, Seymour,
  Trinity), the American Independent, Libertarian and Peace and Freedom parties on page 66
  (Meeuwenberg, Boddie, Horne, Mangia). The full-term primary's pages 51, 54 and 57 are the
  regular race's rows, with FEC's general election (NEU-2608's page 42 rows). No one ran in both.
- **2013 MA.** The primaries were Markey and Lynch, and Gomez, Sullivan and Winslow; the general,
  Markey, Gomez and Heos. Markey ran in 2014's regular race too (`results14.xls` row 172).
- **2013 NJ.** The primaries were Booker, Pallone, Holt and Oliver, and Lonegan and Eck; the
  general, Booker, Lonegan and six independents. Booker, Sabas and LaVergne are in 2014's
  regular race too (`results14.xls` rows 288, 299 and 298).

### Method

As NEU-2608 did for FEC's PDF publications: the script below transcribes each special's rows,
keeps a row only when its surname, accents folded, names exactly one `cn` filing for the state
standing in the cycle (`stands`, `senate_filings.csv`, and Wofford), narrowed by the first given
name when two match, and makes a filing `regular` when the regular race's rows list it too (FEC's
`results14.xls` for 2014, `weball92`'s result columns for 1992 PA, the Statement of Vote and
FEC's publication for 1992 CA). One surname differs: `cn` spells Meeuwenberg MEEUVENBERG, the
only standing American Independent filing of the race, so the script maps it.

`cn92` files Wofford (`S2PA00083`) for 1994, so `stands` leaves him out of 1992.
`senate_filings.csv` lists him for 1992 (its `source` the Pennsylvania return's row, as
`weball92` gives him no result), so his 1992 filing, $3,982,806, stands in a race: the special.

### Results

28 rows: 24 filings stand in a special, $33,460,356 of receipts; 4 ran in both races, so stand in
the regular race, $32,233,973:

| Special | `special` | Receipts | `regular` (both races) | Receipts | Turned down |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1992 PA (held 1991) | 2 (Wofford, Thornburgh) | $7,936,345 | 0 | $0 | 0 |
| 1992 CA's primary | 8 (Davis, Dannemeyer, …) | $7,681,118 | 0 | $0 | 0 |
| 2014 MA (held 2013) | 5 (Gomez, Lynch, …) | $8,362,423 | 1 (Markey) | $13,862,824 | 0 |
| 2014 NJ (held 2013) | 9 (Lonegan, Pallone, Holt, …) | $9,480,470 | 3 (Booker, Sabas, LaVergne) | $18,371,149 | 0 |

- **No state results row is turned down.** Each names one standing filing. The table counts
  those rows only: the script also reads FEC's page 42 rows for 1992 CA, so prints its write-in
  Joe R. Swanson as turned down, as NEU-2608 found (`cn` has no Swanson).
- **1992 CA's special now holds 13 filings**: NEU-2608's five from FEC's general election and the
  primary's eight. Gray Davis ($3,566,921) and William Dannemeyer ($3,544,232) no longer stand in
  the regular race.
- **Filings in neither race's results** stay in the regular race: 1992 CA's Robert Matsui
  ($575,258) and Khalil Ladjevardi ($577); 2014 MA's Frank
  Addivinola ($148,100), John Kerry ($53,044), J. Mark Inman ($20,550) and Bruce Skarin ($9,749);
  2014 NJ's Jerry Watson ($10,741) and Frank Lautenberg ($4,793); and 20 more with $0, among them
  1991 PA's three would-be candidates `cn` files for 1991 (Housel, Rybak, White). Addivinola, whom
  `cn` files for 2014, is in neither Massachusetts' 2013 results nor FEC's 2014 ones.
- **Checked against the real `cn`.** `sql/silver/02_candidate.sql` and the checks
  `silver_candidate_special.sql`, `silver_candidate_race.sql` and `silver_candidate_key.sql` were
  run in DuckDB over 1992's and 2014's `cn` (and `cm`, `ccl` where published), with these seat
  files, the runner's `special_candidate` and `senate_filing` tables, and `unmatched` as
  `--report` computes it. All three pass in both cycles. `1992-S-PA-00-special` holds Thornburgh
  and Wofford, and `1992-S-PA-00` Specter and 14 more but neither of them; `2014-S-MA-00-special`
  holds Gomez, Heos, Lynch, Sullivan and Winslow; `2014-S-NJ-00-special` Lonegan and eight more;
  `1992-S-CA-00-special` Davis and Dannemeyer among its 13.

### Reproducing

With NEU-2608's files in `/tmp/n2607` and `/tmp/n2608` (above), from the repo root:

```bash
docker compose exec -T app uv run --with xlrd python - < p2611.py > p2611.csv
```

Each `p2611.csv` row with `decision` `special` or `both: …` is a `special_candidates.csv` row
(`race` `special` or `regular`) whose `note` is `results_name: source`, but for the five 1992 CA
filings NEU-2608 listed already, whose rows keep FEC's page 42.

```python
"""NEU-2611: the filings of the Senate specials held beside a regular race that no FEC results file
lists (1991 PA, 2013 MA, 2013 NJ) and of 1992 California's special primary, from the states'
official results. Matches each results row to a `cn` filing standing in the cycle by surname, as
NEU-2608 did for FEC's PDF publications, and decides whether the filing stands in the special
(`special`), ran in both races (`regular`), or is turned down. Then lists the standing filings
for the seat in neither race's results. Reads public files only.

Run in the app container, from the repo root:
    uv run --with xlrd python - < p2611.py
with `cn<yy>.zip`/`weball<yy>.zip` in /tmp/n2607 and `results14.xls` in /tmp/n2608 (NEU-2608's
measurement downloads them). The states' results are transcribed below, so need no download."""

import csv
import io
import sys
import unicodedata
import zipfile
from pathlib import Path

import xlrd

from fundlens.fec.files import CATALOGUE
from fundlens.transform import seats

BULK = Path("/tmp/n2607")
RESULTS = Path("/tmp/n2608")
WEBALL_REGULAR = ("PRIM_ELECTION", "RUN_ELECTION", "GEN_ELECTION")

PA = "PaSen1991.html"  # Wilkes University's transcription of the Pennsylvania Manual, 1993, p. 7-21
SOV = "sov-complete.pdf"
FEC92 = "federalelections92.pdf"
MA = "electionstats.state.ma.us"
NJ_PRIMARY = "2013-official-special-primary-results-us-senate.pdf"
NJ_GENERAL = "2013-official-special-general-results-us-senate-1028.pdf"

# Each special's rows, transcribed: (term, name, source).
STATE = {
    # 1991-11-05. Party committees nominated, so there was no primary.
    (1992, "PA"): [
        ("special", "Thornburgh, Dick", f"{PA} row 1"),
        ("special", "Wofford, Harris", f"{PA} row 1"),
    ],
    # 1992-06-02 primary, short term (pages 60, 63, 66) and full term (51, 54, 57); the
    # 1992-11-03 general from FEC's publication (NEU-2608).
    (1992, "CA"): [
        *(("special", n, f"{SOV} page 60") for n in (
            "Alioto, Joseph M.", "Davis, Gray", "Feinstein, Dianne", "Kearns, David")),
        *(("special", n, f"{SOV} page 63") for n in (
            "Allen, William B.", "Dannemeyer, William E.", "Seymour, John", "Trinity, Jim")),
        *(("special", n, f"{SOV} page 66") for n in (
            "Meeuwenberg, Paul", "Boddie, Richard B.", "Horne, Gerald", "Mangia, Jaime")),
        *(("special", n, f"{FEC92} page 42") for n in (
            "Feinstein, Dianne", "Seymour, John", "Horne, Gerald", "Meeuwenberg, Paul",
            "Boddie, Richard B.", "Swanson, Joe R.", "Carroll, Jerry Leon")),
        *(("regular", n, f"{SOV} page 51") for n in (
            "Boxer, Barbara", "Greene, Charles", "Levine, Mel", "McCarthy, Leo")),
        *(("regular", n, f"{SOV} page 54") for n in (
            "Bono, Sonny", "Brown, John M.", "Campbell, Tom", "Herschensohn, Bruce",
            "Justice, Alexander Swift Eagle", "Spring, John W.", "Yonker, Isaac Park")),
        *(("regular", n, f"{SOV} page 57") for n in (
            "McCready, Jerome", "Genis, June R.", "Lee, Shirley", "Torres, Genevieve")),
        *(("regular", n, f"{FEC92} page 42") for n in (
            "Boxer, Barbara", "Herschensohn, Bruce", "McCready, Jerome", "Torres, Genevieve",
            "Genis, June R.", "Britton, Joel", "Cortese, John", "Bell, Robert L.")),
    ],
    # 2013-04-30 primaries (elections 124762, 124763), 2013-06-25 general (124797).
    (2014, "MA"): [
        *(("special", n, f"{MA} election 124762") for n in ("Markey, Edward J.", "Lynch, Stephen F.")),
        *(("special", n, f"{MA} election 124763") for n in (
            "Gomez, Gabriel E.", "Sullivan, Michael J.", "Winslow, Daniel B.")),
        *(("special", n, f"{MA} election 124797") for n in (
            "Markey, Edward J.", "Gomez, Gabriel E.", "Heos, Richard A.")),
    ],
    # 2013-08-13 primary (one candidate a page), 2013-10-16 general (likewise).
    (2014, "NJ"): [
        *(("special", n, f"{NJ_PRIMARY} page {p}") for p, n in enumerate((
            "Booker, Cory", "Lonegan, Steven M.", "Pallone, Frank Jr.", "Holt, Rush",
            "Eck, Alieta", "Oliver, Sheila Y."), start=1)),
        *(("special", n, f"{NJ_GENERAL} page {p}") for p, n in enumerate((
            "Booker, Cory", "Lonegan, Steven M.", "Stackhouse, Edward C. Jr.",
            "DePasquale, Robert", "Meissner, Stuart David", "Olivera, Pablo",
            "Sabas, Antonio Nico", "LaVergne, Eugene Martin"), start=1)),
    ],
}
# A results surname `cn` spells otherwise: the one standing filing of that party and race.
ALIAS = {(1992, "CA", "MEEUWENBERG"): "MEEUVENBERG"}


def fold(name: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c)).upper()


def bulk(name: str, cycle: int) -> list[dict[str, str]]:
    cols = CATALOGUE[name].header()
    with zipfile.ZipFile(BULK / f"{name}{cycle % 100:02d}.zip") as z:
        [m] = z.namelist()
        text = z.read(m).decode("latin-1")
    rows = csv.reader(io.StringIO(text), delimiter="|", quoting=csv.QUOTE_NONE)
    return [dict(zip(cols, r)) for r in rows if r]


def regular_rows(cycle: int, state: str, weball: dict[str, dict[str, str]]):
    """(candidate_id, results name, source) for the regular race's rows FEC's results give ids for."""
    if cycle == 2014:
        sh = xlrd.open_workbook(str(RESULTS / "results14.xls")).sheet_by_name("2014 US Senate Results by State")
        for n in range(sh.nrows):
            cells = [str(v).strip() for v in sh.row_values(n)]
            if cells[1] == state and cells[4].startswith("S"):
                yield cells[4], cells[8], f"results14.xls row {n + 1}"
    elif (cycle, state) == (1992, "PA"):
        for cid, w in weball.items():
            if cid.startswith("S") and cid[2:4] == state and any(w[k].strip() for k in WEBALL_REGULAR):
                cols = " ".join(f"{k}={w[k].strip()}" for k in WEBALL_REGULAR if w[k].strip())
                yield cid, w["CAND_NAME"], f"weball92.zip {cols}"


def standing(cycle: int, state: str, cn: list[dict[str, str]], listed: frozenset[str]) -> dict[str, dict[str, str]]:
    return {
        c["CAND_ID"]: c
        for c in cn
        if c["CAND_OFFICE"] == "S" and c["CAND_OFFICE_ST"] == state
        and (seats.stands(cycle, year=c["CAND_ELECTION_YR"], office="S", incumbent_challenger_open=c["CAND_ICI"]) or c["CAND_ID"] in listed)
    }


def surname(cycle: int, state: str, who: str) -> str:
    s = fold(who.split(",")[0].strip())
    return ALIAS.get((cycle, state, s), s)


def by_name(cycle: int, state: str, who: str, filings: dict[str, dict[str, str]]) -> tuple[str | None, str]:
    s = surname(cycle, state, who)
    given = who.partition(",")[2].strip()
    hits = [cid for cid, c in filings.items() if fold(c["CAND_NAME"]).split(",")[0].strip() == s]
    if len(hits) > 1 and given:
        hits = [cid for cid in hits if fold(given.split()[0]) in fold(filings[cid]["CAND_NAME"])]
    if len(hits) == 1:
        return hits[0], ""
    return None, f"{len(hits)} standing filings named {who.split(',')[0]}"


# Wofford: `cn92` files him for 1994; NEU-2611 lists him in `senate_filings.csv` for 1992.
LISTED = {1992: frozenset({"S2PA00083"})}

out = csv.writer(sys.stdout)
out.writerow(["cycle", "state", "candidate_id", "results_name", "cn_name", "decision", "receipts", "source"])
summary = []
for cycle, state in sorted(STATE):
    cn = bulk("cn", cycle)
    weball = {w["CAND_ID"]: w for w in bulk("weball", cycle)}
    filings = standing(cycle, state, cn, seats.senate_filings(cycle) | LISTED.get(cycle, frozenset()))
    cn_by_id = {c["CAND_ID"]: c for c in cn}
    rows = []
    for term, who, source in STATE[(cycle, state)]:
        cid, why = by_name(cycle, state, who, filings)
        rows.append((term, cid, who, source, why))
    for cid, who, source in regular_rows(cycle, state, weball):
        rows.append(("regular", cid, who, source, ""))
    regular = {cid for term, cid, *_ in rows if term == "regular" and cid}
    in_results = {cid for _, cid, *_ in rows if cid}
    seen: set[str] = set()
    special_money = both_money = 0.0
    for term, cid, who, source, why in rows:
        if term != "special" or (cid and cid in seen):
            continue
        if cid:
            seen.add(cid)
        filing = cn_by_id.get(cid or "")
        receipts = float((weball.get(cid or "") or {}).get("TTL_RECEIPTS") or 0)
        if cid is None:
            decision = f"turned down: {why}"
        elif cid in regular:
            decision = "both: stands in the regular race"
            both_money += receipts
        else:
            decision = "special"
            special_money += receipts
        out.writerow([cycle, state, cid or "", who, filing["CAND_NAME"] if filing else "", decision, f"{receipts:.2f}", source])
    neither = [cid for cid in filings if cid not in in_results]
    neither_money = sum(float((weball.get(c) or {}).get("TTL_RECEIPTS") or 0) for c in neither)
    for cid in sorted(neither, key=lambda c: -float((weball.get(c) or {}).get("TTL_RECEIPTS") or 0)):
        r = float((weball.get(cid) or {}).get("TTL_RECEIPTS") or 0)
        out.writerow([cycle, state, cid, "", filings[cid]["CAND_NAME"], "neither race's results", f"{r:.2f}", ""])
    summary.append((cycle, state, special_money, both_money, len(neither), neither_money))

print()
print("cycle,state,special_receipts,both_receipts,filings_in_neither,neither_receipts")
for cycle, state, money, both, k, kmoney in summary:
    print(f"{cycle},{state},{money:.0f},{both:.0f},{k},{kmoney:.0f}")
```
