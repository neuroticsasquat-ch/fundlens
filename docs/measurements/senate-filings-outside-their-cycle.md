# Senate filings of 1980–2016 that stand in no race

Measured for [NEU-2607](https://linear.app/neuroticsasquatch/issue/NEU-2607) (v1 spec §4 `candidate.race_id`,
§5.2). NEU-2589's tie-break credits a committee linked principal to a member's House and Senate ids to the one
standing in a race. Three Senate campaigns' $3.03M stayed in a House race because their Senate id stood in none:
Neumann 1998 (WI-01), Inhofe 1994 (OK-01) and Saiki 1990 (HI-01). The causes differ:

- **No race existed.** 1994 OK and 1990 HI were Senate specials in a state with no regular Senate race that
  cycle, and `specials.csv` held only 2018–2026's.
- **The race existed, but the filing didn't stand in it.** `cn` files Neumann, Feingold's 1998 opponent, for 2000,
  and `stands` takes a Senate filing only for the cycle or the odd year before it.

This document finds both shapes in every cycle from 1980 to 2016 and fixes what NEU-2607 ships: ten rows of
`src/fundlens/fec/seats/specials.csv`, and `src/fundlens/fec/seats/senate_filings.csv`.

| What | Value |
| --- | --- |
| Run | 2026-11-30, in the local `app` container (`uv run --with xlrd --with openpyxl --with pypdf`) |
| Code | `main` at `1b9f8d3`, with NEU-2607's `specials.csv` rows (A matches filings against the regular races only, as `--report` did before them) |
| `cn`, `cm`, `weball` | `https://www.fec.gov/files/bulk-downloads/<cycle>/<file><yy>.zip`, 1980–2016, downloaded 2026-11-30; SHA-256 under [Files](#files) |
| `ccl` | the same, 2000–2016 (FEC publishes none before 2000, spec §4) |
| `results14.xls` | `https://www.fec.gov/documents/1705/results14.xls`, sheet `2014 US Senate Results by State`, SHA-256 `62fa46fc365cc54c…` |
| `federalelections2016.xlsx` | `https://www.fec.gov/documents/1890/federalelections2016.xlsx`, sheet `2016 US Senate Results by State`, SHA-256 `b4a1d1383602bc38…` |
| `FederalElections98_SenateResults.pdf` | `https://www.fec.gov/documents/1727/FederalElections98_SenateResults.pdf`, SHA-256 `4b4d55bf36c5422c…` |
| Appointed senators | `https://www.senate.gov/senators/AppointedSenators.htm`, read 2026-11-30 (senate.gov's special-elections pages no longer exist) |

## Headline

- **Ten Senate specials of 1980–2016 were held in a state with no regular Senate race, and had no race.** They hold
  112 filings and $119,667,574 of receipts. They are now in `specials.csv`:

  | Cycle | State | Seat | Filings | Receipts | Largest by receipts, and its `weball` result |
  | --- | --- | --- | --- | --- | --- |
  | 1984 | WA | Jackson's (class 1), held 1983-11-08 | 34 | $3,257,301 | Evans `S4WA00029`: special R, runoff W |
  | 1990 | HI | Matsunaga's (class 1) | 6 | $4,543,238 | Saiki `S0HI00092`: primary W, general L |
  | 1990 | IN | Quayle's (class 3) | 3 | $5,166,571 | Coats `S0IN00053`: primary W, general W |
  | 1994 | OK | Boren's (class 2) | 5 | $4,157,327 | Inhofe `S4OK00083`: primary W, general W |
  | 2000 | GA | Coverdell's (class 3) | 10 | $4,809,802 | Miller `S0GA00039`: primary W, general W |
  | 2002 | MO | Carnahan's (class 1) | 9 | $21,022,433 | Jean Carnahan `S0MO00159`: primary W, general L |
  | 2010 | DE | Biden's (class 2) | 11 | $15,142,020 | O'Donnell `S6DE00131`: primary W, general L |
  | 2010 | MA | Kennedy's (class 1), held 2010-01-19 | 9 | $44,414,273 | Brown `S0MA00109`: special W |
  | 2010 | WV | Byrd's (class 1) | 15 | $7,624,814 | Manchin `S0WV00090`: special W |
  | 2014 | HI | Inouye's (class 3) | 10 | $9,529,795 | Schatz `S4HI00136` (2014's `weball` has no results) |

- **22 Senate filings ran in their cycle's race, but `cn` files them for another year: $48,737,421 of receipts.**
  Neumann is one. Seven are 1986's open-seat winners, filed for their next election in 1992: McCain, Wirth, Graham,
  Breaux, Mikulski, Bond and Reid, $25.3M between them. So are Denton (1980), Trible (1982), Hatfield (1990),
  Thompson and Sessions (1996). They are now in `senate_filings.csv`.
- **No rule picks them out, so they are listed.** 1,751 Senate filings of 1980–2016 have a principal committee with
  receipts in a state whose seat is up that cycle, and are filed for another year: $603,092,549. `weball` gives
  1,729 of them no result in the cycle's race: they raised money for another election, such as the state's other
  senator raising for their own, or a candidate raising early for a later race (their mix was not measured).
  Neither the year nor `CAND_ICI` separates the 22 from
  them: Neumann is `C` filed for the cycle after (as a challenger to the other seat would be), Hatfield is `I` filed
  six years on, and Hustace (1994 HI) is filed for 1992, two years *before*. Only an election result does.

## A. Specials with no race

A Senate filing for a special in a state with no regular Senate race that cycle matches no seat, so
`fundlens seats --report` records it in `app.unmatched_filing` (`transform/seats.py`). Section A reproduces
that report for every cycle of 1980–2016 from `cn` and the code's own `read_filings` and `unmatched`, matching
against the regular races only. Groups of more than one filing are the ten specials and one more:

- **2010 TX**, 10 filings and $5,430,769 (John Sharp, Florence Shapiro, Michael Williams, …), filed for a special
  for Hutchison's seat she said she would resign. It was never held: she served out the term. It is not a special.

Every other group is a single filing, most with no receipts, and none is a special. All but one are filed for a
cycle their state's seats aren't up: McConnell in 1982 (he ran in 1984), Holmes in 1984 OH, Feinstein in 1996
($1,736,330; she ran in 1994 and 2000), Allard in 2006. The exception is David Young (2014 IA, $1,998,190), whose
Senate filing names district `03`: he left the Senate primary for the House race in IA-03, and a Senate filing
with a district names no seat.

Cross-checks for the ten:

- senate.gov's appointed senators list an appointee who held each seat until its special: Evans (WA, elected
  1983-11-08), Akaka (HI) and Coats (IN, both elected 1990-11-06), Miller (GA, 2000), Jean Carnahan (MO,
  defeated 2002), Kaufman (DE), Kirk (MA) and Goodwin (WV, none sought election), and Schatz (HI, elected
  2014-11-04).
- 1994 OK had no appointee: Boren resigned after the election. `weball94` gives Inhofe `GEN_ELECTION=W`.
- `senate_classes.csv` holds the seat's class for each state, and the class up that cycle is the other one, so
  `_special_races` accepts each row and no state gets a second Senate race.

After the change, each of these filings matches its state's only Senate seat that cycle, the special, so the
report no longer records it and `02_candidate.sql` stands it there (`only_race`).

## B. Senate filings filed for another year

`cn` gives each candidate only their latest election year (NEU-2283). NEU-2283 stands a House incumbent filed
for the next election; a Senate filing filed for another year still stands in no race. Section B lists every Senate
filing that:

1. is in the cycle's `cn` for a state with a Senate race that cycle (regular or special),
2. is filed for a year `stands` doesn't take (not the cycle or the odd year before it),
3. has a principal committee: in `ccl` with designation `P` from 2000, and before 2000 a `cm` committee of
   designation `P` naming the candidate, or `cn`'s `CAND_PCC`,
4. has receipts in the cycle (`weball`'s `TTL_RECEIPTS` > 0). `weball` totals the candidate's authorized
   committees, not the principal committee alone, so a filing whose receipts are all another committee's counts
   too. The 22 listed below each have a principal committee and a result, so the difference doesn't reach them.

| Cycle | Filings | Receipts |
| --- | --- | --- |
| 1980 | 79 | $5,607,258 |
| 1982 | 96 | $11,295,691 |
| 1984 | 79 | $15,244,759 |
| 1986 | 86 | $42,266,771 |
| 1988 | 88 | $20,530,226 |
| 1990 | 95 | $19,619,707 |
| 1992 | 88 | $21,232,298 |
| 1994 | 120 | $23,986,984 |
| 1996 | 116 | $38,806,864 |
| 1998 | 125 | $32,184,548 |
| 2000 | 90 | $31,007,085 |
| 2002 | 96 | $27,767,804 |
| 2004 | 78 | $47,545,819 |
| 2006 | 71 | $55,136,835 |
| 2008 | 89 | $42,143,664 |
| 2010 | 85 | $39,333,929 |
| 2012 | 90 | $38,159,039 |
| 2014 | 91 | $46,746,898 |
| 2016 | 89 | $44,476,370 |
| **All** | **1,751** | **$603,092,549** |

**Which of them ran in the cycle's race.** `weball`, FEC's candidate summary, carries each candidate's result in
the cycle's special, primary, runoff and general election (`SPEC_ELECTION`, `PRIM_ELECTION`, `RUN_ELECTION`,
`GEN_ELECTION`: W, L or R). Section C shows the columns are complete for 1980–2012, with 32 to 35 general-election
winners every cycle, and empty for 2014 and 2016. 22 of the 1,751 have a result:

| Cycle | Filing | `cn` year | `CAND_ICI` | Result | Receipts |
| --- | --- | --- | --- | --- | --- |
| 1980 | `S0AL00016` Denton (AL) | 1986 | – | primary W, general W | $648,167 |
| 1982 | `S2VA00035` Trible (VA) | 1988 | O | general W | $2,228,862 |
| 1986 | `S6AZ00019` McCain (AZ) | 1992 | O | primary W, general W | $2,557,886 |
| 1986 | `S6CO00051` Wirth (CO) | 1992 | O | primary W, general W | $3,819,308 |
| 1986 | `S6FL00020` Graham (FL) | 1992 | C | primary W, general W | $6,215,911 |
| 1986 | `S6LA00037` Breaux (LA) | 1992 | O | primary R, runoff W, general W | $3,000,614 |
| 1986 | `S6MD00140` Mikulski (MD) | 1992 | O | primary W, general W | $2,161,018 |
| 1986 | `S6MO00289` Bond (MO) | 1992 | O | primary W, general W | $5,464,030 |
| 1986 | `S6NV00028` Reid (NV) | 1992 | O | primary W, general W | $2,089,246 |
| 1988 | `S6WI00111` Taylor (WI) | 1986 | O | primary L | $5,072 |
| 1990 | `S8OR00017` Hatfield (OR) | 1996 | I | primary W, general W | $2,200,139 |
| 1992 | `S2MO00254` Krueger (MO) | 1993 | C | primary L | $6,000 |
| 1994 | `S8HI00012` Hustace (HI) | 1992 | C | primary W, general L | $29,815 |
| 1996 | `S2IL00044` Koppie (IL) | 1992 | O | general L | $46,010 |
| 1996 | `S4TN00138` Thompson (TN) | 2002 | I | primary W, general W | $4,265,575 |
| 1996 | `S6AL00195` Sessions (AL) | 2002 | O | primary R, runoff W, general W | $3,930,042 |
| 1996 | `S6NC00183` Sanders (NC) | 1998 | C | primary L | $3,274,637 |
| 1998 | `S8IN00056` Rusthoven (IN) | 2000 | O | primary L | $430,896 |
| 1998 | `S8WI00158` Neumann (WI) | 2000 | C | primary W, general L | $4,409,528 |
| 2000 | `S0MD00200` Vaughn (MD) | 2002 | C | primary L | $349 |
| 2000 | `S0MN00153` Yanisch (MN) | 2002 | C | primary L | $1,945,416 |
| 2000 | `S0TN00060` Taylor-Shelby (TN) | 2002 | C | primary L | $8,900 |

None of the 22 is in a state with two Senate races that cycle, so each stands in its state's one race.

**2014 and 2016**, whose `weball` has no results, are checked against FEC's results workbooks by FEC id. None of
2014's 91 is in `2014 US Senate Results by State`. Of 2016's 89, only Bernie Sanders (`S4VT00033`, filed for
2018) is in `2016 US Senate Results by State`: 86 write-in votes in Leahy's race. He did not run, and is not listed.

**A sample against the results publication.** `FederalElections98_SenateResults.pdf` lists Neumann in Wisconsin's
primary (217,527 votes, 99.69%) and general (852,272, 48.40%), and Rusthoven in Indiana's primary (124,711,
31.57%): `weball98` agrees on both.

**Why a CSV, not a rule.** The 22 are 1.3% of the 1,751. A rule needs a field that separates them, and `cn` has
none: the year runs from two years before the cycle to six after it, and `CAND_ICI` is `I`, `O`, `C` or blank
among them as among the rest. A rule taking every Senate filing with money for a state whose seat is up would
put the other 1,729 filings, $554,355,128, in a race `weball` says they did not run in. So, as `house_districts.csv`
does for House districts (NEU-2293), `senate_filings.csv` lists the filings by FEC id, from FEC's own results
(`cycle, candidate_id, state, cn_election_year, source`; `source` is the `weball` file and the result columns).
`02_candidate.sql`, `transform.seats.read_filings` and `silver_candidate_race.sql` stand a listed filing like a
filing for the cycle's year.

## What it leaves

- **Senate specials held beside a regular race before 2018** (1992 CA, 1994 TN, …): `cn` can't tell their filings
  from the regular race's, so they need `special_candidates.csv` rows from the results (NEU-2608).
- **Filings with no result.** A filing filed for another year that ran in no primary (one that withdrew) gets no
  `weball` result, so it is not listed and stands in no race, as before.
- **The singletons A finds** stay in `app.unmatched_filing`, as every one names no seat up that cycle. Most have
  no receipts. The four with money are McConnell 1982 ($248,495), Holmes 1984 OH ($100,000), Feinstein 1996
  ($1,736,330) and Young 2014 IA ($1,998,190, the Senate filing with district `03`).
- **The House ids of Neumann, Inhofe and Saiki** are still listed in their 1998, 1994 and 1990 House races, with
  $0 once NEU-2589's tie-break moves their committees: `cn` files them there, as it does Durbin (NEU-2589).

## Effect

A rebuild of each affected cycle takes these up. Every cycle in the tables above changes. The ticket checks three
on `api.fundlens.org` after 1990, 1994 and 1998 are rebuilt:

- `S8WI00158` (Neumann) in `/v1/races/1998/senate/WI`, and `H2WI01035` at $0 in WI-01,
- `S4OK00083` (Inhofe) in `/v1/races/1994/senate/OK?special=1`, and `H6OK01102` at $0 in OK-01,
- `S0HI00092` (Saiki) and `S0HI00084` (Akaka) in `/v1/races/1990/senate/HI?special=1`, and `H6HI01030` at $0 in
  HI-01.

The other cycles that change: 1980, 1982, 1984, 1986, 1988, 1992, 1996, 2000, 2002, 2010 and 2014.

## Reproducing

Run it from the repo root with the stack up. It downloads into `/tmp/n2607` in the container.

```bash
docker compose exec -T app uv run --with xlrd --with openpyxl --with pypdf python - < p2607.py | tee p2607.txt
```

```python
"""NEU-2607: Senate filings 1980-2016 that stand in no race. A: those in a state with no Senate
race (what `fundlens seats --report` records). B: those in a state whose seat is up, with a
principal committee and receipts, that `cn` files for another election year. C: how complete
`weball`'s result columns are. D: 2014's and 2016's B filings in FEC's results, and a 1998 sample.
Reads FEC's public files only; writes nothing but its downloads. `p2607.py`."""


import csv
import hashlib
import io
import re
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

import openpyxl
import pypdf
import xlrd

from fundlens.fec.files import CATALOGUE
from fundlens.transform import seats

D = Path("/tmp/n2607")
D.mkdir(exist_ok=True)
CYCLES = range(1980, 2018, 2)
RESULTS = ("SPEC_ELECTION", "PRIM_ELECTION", "RUN_ELECTION", "GEN_ELECTION")


def fetch(name: str, url: str) -> Path:
    path = D / name
    if not path.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "fundlens-measurement"})
        path.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    return path


def rows(name: str, cycle: int) -> list[dict[str, str]]:
    if name == "ccl" and cycle < 2000:
        return []
    yy = f"{cycle % 100:02d}"
    path = fetch(f"{name}{yy}.zip", f"https://www.fec.gov/files/bulk-downloads/{cycle}/{name}{yy}.zip")
    cols = CATALOGUE[name].header()
    with zipfile.ZipFile(path) as z:
        [member] = z.namelist()
        text = z.read(member).decode("latin-1")
    reader = csv.reader(io.StringIO(text), delimiter="|", quoting=csv.QUOTE_NONE)
    return [dict(zip(cols, r)) for r in reader if r]


def money(w: dict[str, str] | None) -> float:
    return float(w["TTL_RECEIPTS"] or 0) if w else 0.0


def results(w: dict[str, str] | None) -> str:
    return " ".join(f"{k}={w[k].strip()}" for k in RESULTS if w and w[k].strip())


print("== A: Senate filings standing in a state with no regular Senate race (the report before NEU-2607)")
for cycle in CYCLES:
    races = seats.races_for(cycle)
    special = {r.state for r in races if r.office == "S" and r.is_special}
    regular = [r for r in races if not r.is_special]
    cn = {r["CAND_ID"]: r for r in rows("cn", cycle)}
    cn_zip = (D / f"cn{cycle % 100:02d}.zip").read_bytes()
    wb = {r["CAND_ID"]: r for r in rows("weball", cycle)}
    by_state: dict[str, list[str]] = defaultdict(list)
    for f in seats.unmatched(seats.read_filings(cn_zip, cycle), regular):
        if f.office == "S":
            by_state[f.state].append(f.candidate_id)
    for state, ids in sorted(by_state.items()):
        top = max(ids, key=lambda i: money(wb.get(i)))
        print(
            f"{cycle} {state}{' (special)' if state in special else ''}: {len(ids)} filings,"
            f" ${sum(money(wb.get(i)) for i in ids):,.0f};"
            f" most: {top} {cn[top]['CAND_NAME']} {results(wb.get(top))}"
        )

print("== B: Senate filings with money for a seat up, filed for another year")
total: dict[int, list[float]] = defaultdict(lambda: [0, 0.0])
ran: list[tuple[int, dict[str, str], dict[str, str]]] = []
later: dict[int, list[str]] = defaultdict(list)
for cycle in CYCLES:
    senate = {r.state for r in seats.races_for(cycle) if r.office == "S"}
    cn = rows("cn", cycle)
    wb = {r["CAND_ID"]: r for r in rows("weball", cycle)}
    ccl = rows("ccl", cycle)
    if ccl:
        principal = {r["CAND_ID"] for r in ccl if r["CMTE_DSGN"] == "P"}
    else:  # before 2000: `cm` names a candidate's principal committee, or `cn`'s CAND_PCC
        principal = {r["CAND_ID"] for r in rows("cm", cycle) if r["CMTE_DSGN"] == "P"}
        principal |= {r["CAND_ID"] for r in cn if r["CAND_PCC"].strip()}
    for c in cn:
        if c["CAND_OFFICE"] != "S" or c["CAND_OFFICE_ST"] not in senate:
            continue
        year = c["CAND_ELECTION_YR"]
        if seats.stands(cycle, year=year, office="S", incumbent_challenger_open=c["CAND_ICI"]):
            continue
        w = wb.get(c["CAND_ID"])
        if c["CAND_ID"] not in principal or money(w) <= 0:
            continue
        total[cycle][0] += 1
        total[cycle][1] += money(w)
        later[cycle].append(c["CAND_ID"])
        if results(w):
            ran.append((cycle, c, w))
for cycle, (n, receipts) in sorted(total.items()):
    print(f"{cycle}: {n:.0f} filings, ${receipts:,.0f}")
print(f"all: {sum(n for n, _ in total.values()):.0f} filings, ${sum(r for _, r in total.values()):,.0f}")
print("-- of them, with a result in this cycle's race in weball (senate_filings.csv)")
for cycle, c, w in ran:
    print(
        f"{cycle},{c['CAND_ID']},{c['CAND_OFFICE_ST']},{c['CAND_ELECTION_YR']},"
        f"weball{cycle % 100:02d}.zip {results(w)}  # {c['CAND_NAME']} ici={c['CAND_ICI'] or '-'} ${money(w):,.0f}"
    )
print(f"{len(ran)} filings, ${sum(money(w) for _, _, w in ran):,.0f}")

print("== files (SHA-256, first 16)")
for path in sorted(D.glob("*.zip")):
    print(path.name, hashlib.sha256(path.read_bytes()).hexdigest()[:16])

print("== C: weball's result columns, Senate rows")
for cycle in CYCLES:
    s = [r for r in rows("weball", cycle) if r["CAND_ID"].startswith("S")]
    print(
        f"{cycle}: {len(s)} rows, {sum(1 for r in s if results(r))} with a result,"
        f" {sum(1 for r in s if r['GEN_ELECTION'].strip() == 'W')} general winners"
    )

print("== D: FEC's results")
ID = re.compile(r"\bS\d[A-Z]{2}\d{5}\b")
r14 = fetch("results14.xls", "https://www.fec.gov/documents/1705/results14.xls")
r16 = fetch("federalelections2016.xlsx", "https://www.fec.gov/documents/1890/federalelections2016.xlsx")
r98 = fetch(
    "FederalElections98_SenateResults.pdf",
    "https://www.fec.gov/documents/1727/FederalElections98_SenateResults.pdf",
)
for path in (r14, r16, r98):
    print(path.name, hashlib.sha256(path.read_bytes()).hexdigest()[:16])
ids14: set[str] = set()
for sh in xlrd.open_workbook(str(r14)).sheets():
    if sh.name == "2014 US Senate Results by State":
        for r in range(sh.nrows):
            ids14 |= {m for v in sh.row_values(r) for m in ID.findall(str(v))}
ids16: set[str] = set()
sheet = openpyxl.load_workbook(r16, read_only=True)["2016 US Senate Results by State"]
for row in sheet.iter_rows(values_only=True):
    ids16 |= {m for v in row for m in ID.findall(str(v))}
print("2014's B filings in the 2014 results:", sorted(set(later[2014]) & ids14))
print("2016's B filings in the 2016 results:", sorted(set(later[2016]) & ids16))
text = "\n".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(r98.read_bytes())).pages)
for name in ("Neumann, Mark", "Rusthoven, Peter"):
    print("1998 Senate results:", [line.strip() for line in text.splitlines() if name in line])
```

## Files

SHA-256, first 16 hex digits, of the files downloaded 2026-11-30:

`ccl00.zip` `a3a324668d9abd78…`, `ccl02.zip` `914d768800a5f31b…`, `ccl04.zip` `ffdb1e565c48d0b3…`, `ccl06.zip` `4d926f93e072bf2c…`, `ccl08.zip` `790dfe93e3f1b24d…`, `ccl10.zip` `21125a4a9afd3fd6…`, `ccl12.zip` `bc316993055dc395…`, `ccl14.zip` `e63f6e9464df4c93…`, `ccl16.zip` `c021139395be2ffa…`, `cm00.zip` `acce1603ab673bae…`, `cm02.zip` `50648982b50ea41f…`, `cm04.zip` `fa9a949a38f41201…`, `cm06.zip` `a9a69ee5ec9b2d31…`, `cm08.zip` `2e7086520562ce16…`, `cm10.zip` `43934ec9a6032224…`, `cm12.zip` `c794d114c2d8010a…`, `cm14.zip` `1d48ebb75c530d3a…`, `cm16.zip` `484c9c1f90557dfb…`, `cm80.zip` `5a51d65f44188127…`, `cm82.zip` `8e58a3e2ab74cd1f…`, `cm84.zip` `d21c284a282631e1…`, `cm86.zip` `3f57937b40f5485b…`, `cm88.zip` `09aae6c5e7d4a0ce…`, `cm90.zip` `b07bdd062f751f4e…`, `cm92.zip` `2bf601f6c0eaff1a…`, `cm94.zip` `4126c9e24301a1b0…`, `cm96.zip` `4678cf5ca9a78fc4…`, `cm98.zip` `d72c70a4aa1a7dd5…`, `cn00.zip` `b51443134d48bb65…`, `cn02.zip` `0a7a253ba6e86deb…`, `cn04.zip` `be73bea8405b7d60…`, `cn06.zip` `85d9dcb04b0fd1fe…`, `cn08.zip` `ae93d4f986b28ca3…`, `cn10.zip` `01b05f26fc40b456…`, `cn12.zip` `53a07683cbc0bf9c…`, `cn14.zip` `a4f3e83e77035557…`, `cn16.zip` `7dd5b2df23b83ca4…`, `cn80.zip` `521af75c1d561d26…`, `cn82.zip` `c29c0270160aea0d…`, `cn84.zip` `3896c893b9eb8086…`, `cn86.zip` `938273207fc7bc57…`, `cn88.zip` `20bec0b1860ea818…`, `cn90.zip` `1da343c71a28fe32…`, `cn92.zip` `95624748b105b21e…`, `cn94.zip` `80c2e577e5d9170a…`, `cn96.zip` `f9f3ee9a3ced3aaf…`, `cn98.zip` `03b1fa4069defaf0…`, `weball00.zip` `0e9f225fbc9bfb85…`, `weball02.zip` `4a6f581bdfdda4b3…`, `weball04.zip` `92d96a7744f03a6f…`, `weball06.zip` `9adcde3dbd797239…`, `weball08.zip` `6377091883af6868…`, `weball10.zip` `8faeeab033620186…`, `weball12.zip` `d6668d323be845cc…`, `weball14.zip` `6d9ee32dedfddee1…`, `weball16.zip` `c04ca716ba04f4b9…`, `weball80.zip` `a582070425fce9fd…`, `weball82.zip` `e7b0dd6ed4aebaee…`, `weball84.zip` `16469633ad8e0adf…`, `weball86.zip` `8f04974dfedbdcd2…`, `weball88.zip` `07dbf8d60bd22465…`, `weball90.zip` `849ed0a86f09c767…`, `weball92.zip` `9cc2024061dd2e4e…`, `weball94.zip` `b714b16f44e08734…`, `weball96.zip` `23cb1ab061e7ea25…`, `weball98.zip` `0641f54b6b088fc9…`.
