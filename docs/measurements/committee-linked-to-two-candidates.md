# A committee linked principal to two candidate ids: which one is credited

Measured for [NEU-2589](https://linear.app/neuroticsasquatch/issue/NEU-2589) (v1 spec §4, the `linked`
rule). A committee's money is credited to one candidate. `ccl`, and before 2000 the two masters, can link
one committee principal to two ids, most often a House member's id and the Senate id of the member's run
for the Senate. The deployed rule broke that tie by the lower candidate_id, and `H` sorts before `S`: the
Friends of Dick Durbin Committee (C00148999) credited its 1996 money, $2,123,685 in contributions, to
Durbin's House id `H2IL20026`, so IL-20's 1996 race showed $3.3M (with $1,187,006 from committees) for a candidate not running in it and the
Senate race showed Durbin with $0.

The rule NEU-2589 ships breaks a tie between principal links by, in order:

1. a candidate standing in a race of the cycle,
2. the candidate the committee's `cm` row names (`CAND_ID`),
3. the lower candidate_id.

This measures it against the deployed rule on every cycle's live silver. It writes nothing.

| What | Value |
| --- | --- |
| Run | 2026-11-29, by hand in tmux on the VM (`hetzner-01`); output in `~/fundlens-efd-backfill/p2589.txt` |
| Silver | Every cycle's live build in `markers/live.json`, 1980–2026 (24 cycles; 2026's is `20261129T030021Z`) |
| Code | The deployed `main`, before NEU-2589: the script ranks the links with its own copy of each rule |

## How to re-run

Run it only when no pipeline step is running: it shares `pipeline`'s DuckDB limits. Do not merge to
`main` while it runs. From the laptop, copy the script below to the VM as a file (a long paste mangles in
tmux), then run it in the backfill's tmux session, whose `py` helper is the backfill runbook's §0:

```bash
# laptop: the script below, saved as p2589.py
scp p2589.py hetzner-01:~/fundlens-efd-backfill/p2589.py
```

```bash
# VM, in tmux, in ~/fundlens-efd-backfill
py p2589.py | tee p2589.txt
```

It reads each cycle's `candidate_committee_link`, `candidate`, `committee`, `contribution` and
`committee_transfer`, takes the links 04_contribution.sql's `linked` rule considers (principal or
authorized, a handoff's committee aside), and ranks each committee's links three ways: `old` (the
deployed rule: principal, then candidate_id), `new` (NEU-2589's) and `cm_only` (principal, then the `cm`
candidate, then candidate_id: the ticket's first rule, which section F compares). A committee whose `old`
and `new` picks differ has moved. It prints sections A to G:

- **A.** Moves by cycle and kind (the old id's office, then the new id's): committees, contribution rows
  and dollars, and receipts from other committees. **A2** totals them. **A3** checks that every
  contribution row of a moved committee carries the old id today (it should be 0).
- **B.** The 25 largest moves, by contribution dollars: read each for the campaign `cm` names.
- **C.** Every move within one office.
- **D.** Ties between principal links where `cm` names neither id. The `cm` step decides none of them. **D2** lists
  the 25 largest.
- **E.** The Durbin case.
- **F.** Where the race rule picks other than `cm` alone would.
- **G.** Moves whose new id stands in no race, and how many of them came from an id in one.

```python
"""NEU-2589: a tie between two principal links goes to a candidate standing in a race of the cycle,
then to the candidate the committee's `cm` row names, before the lower candidate_id. Measured on
every cycle's live silver (markers/live.json): the `linked` rule of 04_contribution.sql as deployed
(old), with the race and `cm` tie-break (new), and with the `cm` tie-break alone (cm_only, the
ticket's first rule, for section F). Reads silver only; writes nothing. `p2589.py`."""

import csv
from pathlib import Path

import fundlens
from fundlens import markers, paths
from fundlens.r2 import R2
from fundlens.settings import get_settings
from fundlens.transform import runner

settings = get_settings()
store = R2.from_settings(settings)
con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))


def parquet(table, cycle, build):
    """The build's partition of a silver table, downloaded first where the volume lacks it."""
    prefix = paths.silver_partition(table, cycle, build)
    keys = [k for k in store.list_keys(prefix + "/") if k.endswith(".parquet")]
    if not keys:
        return None
    for key in keys:
        local = paths.local_path(settings.data_dir, key)
        if not local.exists():
            store.download_to(key, local)
    files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
    return f"read_parquet({runner.literal(files)}, hive_partitioning = false)"


handoffs = Path(fundlens.__file__).parent / "fec" / "handoffs.csv"
with handoffs.open() as f:
    handed = [((int(r["handoff_date"][:4]) + 1) // 2 * 2, r["committee_id"]) for r in csv.DictReader(f)]

parts = {name: [] for name in ("link", "candidate", "committee", "contribution", "transfer")}
for cycle, build in markers.read_live(store).items():
    tables = {
        name: parquet(name, cycle, build)
        for name in ("candidate_committee_link", "candidate", "committee", "contribution", "committee_transfer")
    }
    if any(v is None for v in tables.values()):
        print(f"{cycle} build {build}: a table is missing, skipped")
        continue
    print(f"{cycle} build {build}: measured")
    parts["link"].append(
        f"SELECT {cycle} AS cycle, candidate_id, committee_id, designation"
        f" FROM {tables['candidate_committee_link']}"
    )
    parts["candidate"].append(
        f"SELECT {cycle} AS cycle, candidate_id, name, office, state, district, race_id,"
        f" principal_committee_id FROM {tables['candidate']}"
    )
    parts["committee"].append(
        f"SELECT {cycle} AS cycle, committee_id, name, candidate_id AS cm_candidate_id, designation"
        f" FROM {tables['committee']}"
    )
    parts["contribution"].append(
        f"SELECT {cycle} AS cycle, recipient_committee_id AS committee_id, candidate_id, amount"
        f" FROM {tables['contribution']}"
    )
    parts["transfer"].append(
        f"SELECT {cycle} AS cycle, to_committee_id AS committee_id, candidate_id, amount"
        f" FROM {tables['committee_transfer']} WHERE side = 'receipt'"
    )
for name, selects in parts.items():
    con.execute(f"CREATE TEMP TABLE {name} AS " + " UNION ALL ".join(selects))
con.execute(
    "CREATE TEMP TABLE handoff AS SELECT * FROM (VALUES "
    + ", ".join(f"({c}, '{m}')" for c, m in handed)
    + ") AS t(cycle, committee_id)"
)

# The eligible links (04's WHERE), each ranked both ways.
con.execute("""
CREATE TEMP TABLE eligible AS
SELECT
    link.cycle, link.committee_id, link.candidate_id, link.designation,
    (link.designation = 'P' OR link.committee_id = candidate.principal_committee_id) AS is_principal,
    candidate.race_id IS NOT NULL AS in_race,
    coalesce(link.candidate_id = committee.cm_candidate_id, false) AS is_named,
    committee.cm_candidate_id
FROM link
LEFT JOIN candidate USING (cycle, candidate_id)
LEFT JOIN committee ON committee.cycle = link.cycle AND committee.committee_id = link.committee_id
WHERE (link.designation IN ('P', 'A') OR link.committee_id = candidate.principal_committee_id)
    AND NOT EXISTS (
        SELECT 1 FROM handoff WHERE handoff.cycle = link.cycle AND handoff.committee_id = link.committee_id
    )
""")
con.execute("""
CREATE TEMP TABLE pick AS
WITH ranked AS (
    SELECT *,
        row_number() OVER (PARTITION BY cycle, committee_id ORDER BY is_principal DESC, candidate_id) AS old_rank,
        row_number() OVER (
            PARTITION BY cycle, committee_id
            ORDER BY is_principal DESC, in_race DESC, is_named DESC, candidate_id
        ) AS new_rank,
        row_number() OVER (
            PARTITION BY cycle, committee_id ORDER BY is_principal DESC, is_named DESC, candidate_id
        ) AS cm_rank
    FROM eligible
)
SELECT cycle, committee_id,
    any_value(candidate_id) FILTER (WHERE old_rank = 1) AS old_id,
    any_value(candidate_id) FILTER (WHERE new_rank = 1) AS new_id,
    any_value(candidate_id) FILTER (WHERE cm_rank = 1) AS cm_only_id,
    count(*) FILTER (WHERE is_principal) AS principal_links,
    count(*) AS links,
    any_value(cm_candidate_id) AS cm_id,
    bool_or(is_named AND is_principal) AS cm_among_principal
FROM ranked
GROUP BY cycle, committee_id
""")
con.execute("""
CREATE TEMP TABLE money AS
SELECT cycle, committee_id, sum(amount) AS contributions, count(*) AS rows
FROM contribution GROUP BY ALL
""")
con.execute("""
CREATE TEMP TABLE transfers AS
SELECT cycle, committee_id, sum(amount) AS transfers FROM transfer GROUP BY ALL
""")
con.execute("""
CREATE TEMP TABLE moved AS
SELECT
    pick.*,
    committee.name AS committee_name,
    o.name AS old_name, o.office || '-' || o.state || coalesce('-' || o.district, '') AS old_seat, o.race_id AS old_race,
    n.name AS new_name, n.office || '-' || n.state || coalesce('-' || n.district, '') AS new_seat, n.race_id AS new_race,
    coalesce(o.office, '?') || '>' || coalesce(n.office, '?') AS kind,
    coalesce(money.contributions, 0) AS contributions,
    coalesce(money.rows, 0) AS rows,
    coalesce(transfers.transfers, 0) AS transfers
FROM pick
LEFT JOIN committee USING (cycle, committee_id)
LEFT JOIN candidate AS o ON o.cycle = pick.cycle AND o.candidate_id = pick.old_id
LEFT JOIN candidate AS n ON n.cycle = pick.cycle AND n.candidate_id = pick.new_id
LEFT JOIN money USING (cycle, committee_id)
LEFT JOIN transfers USING (cycle, committee_id)
WHERE pick.old_id <> pick.new_id
""")


def show(title, sql):
    print(f"\n== {title}")
    con.sql(sql).show(max_rows=200, max_width=250)


show("A. Moves by cycle and kind (old office > new office): committees, contribution rows and dollars, receipts from committees",
     "SELECT cycle, kind, count(*) AS committees, sum(rows) AS rows, sum(contributions) AS contributions,"
     " sum(transfers) AS transfers FROM moved GROUP BY ALL ORDER BY cycle, kind")
show("A2. Moves in all",
     "SELECT kind, count(*) AS committees, sum(rows) AS rows, sum(contributions) AS contributions,"
     " sum(transfers) AS transfers FROM moved GROUP BY ALL ORDER BY kind")
show("A3. Check: every contribution row of a moved committee carries the old id today (mismatched rows should be 0)",
     "SELECT count(*) AS mismatched_rows FROM contribution JOIN moved USING (cycle, committee_id)"
     " WHERE contribution.candidate_id IS DISTINCT FROM moved.old_id")
show("B. The 25 largest moves, by contribution dollars: read each for the campaign `cm` names",
     "SELECT cycle, committee_id, committee_name, old_id, old_name, old_seat, new_id, new_name, new_seat,"
     " contributions, transfers FROM moved ORDER BY contributions DESC LIMIT 25")
show("C. Every move within one office (an alias pair, NEU-2127: which id is credited, the race the same?)",
     "SELECT cycle, committee_id, committee_name, old_id, old_name, old_race, new_id, new_name, new_race,"
     " contributions FROM moved WHERE kind IN ('H>H', 'S>S', 'P>P') ORDER BY contributions DESC")
show("D. Ties between principal links where `cm` names neither linked id (kept in today's order), by cycle",
     "SELECT pick.cycle, count(*) AS committees, coalesce(sum(money.contributions), 0) AS contributions,"
     " count(*) FILTER (WHERE cm_id IS NULL) AS cm_names_none"
     " FROM pick LEFT JOIN money USING (cycle, committee_id)"
     " WHERE principal_links > 1 AND NOT cm_among_principal GROUP BY ALL ORDER BY cycle")
show("D2. The 25 largest of D",
     "SELECT pick.cycle, committee_id, committee.name, old_id, cm_id, principal_links, money.contributions"
     " FROM pick LEFT JOIN money USING (cycle, committee_id) LEFT JOIN committee USING (cycle, committee_id)"
     " WHERE principal_links > 1 AND NOT cm_among_principal ORDER BY money.contributions DESC NULLS LAST LIMIT 25")
show("E. The ticket's Durbin case",
     "SELECT cycle, committee_id, committee_name, old_id, new_id, contributions FROM moved"
     " WHERE committee_id = 'C00148999'")
show("F. Where the race rule picks other than `cm` alone would: committees, dollars, by whose race",
     "SELECT pick.cycle, pick.committee_id, committee.name, pick.old_id, pick.cm_only_id, c.race_id AS cm_only_race,"
     " pick.new_id, n.race_id AS new_race, coalesce(money.contributions, 0) AS contributions"
     " FROM pick LEFT JOIN money USING (cycle, committee_id) LEFT JOIN committee USING (cycle, committee_id)"
     " LEFT JOIN candidate AS c ON c.cycle = pick.cycle AND c.candidate_id = pick.cm_only_id"
     " LEFT JOIN candidate AS n ON n.cycle = pick.cycle AND n.candidate_id = pick.new_id"
     " WHERE pick.new_id <> pick.cm_only_id ORDER BY contributions DESC")
show("G. Moves whose new id stands in no race of the cycle, by cycle (the old id's race, if any)",
     "SELECT cycle, count(*) AS committees, count(*) FILTER (WHERE old_race IS NOT NULL) AS from_a_race,"
     " sum(contributions) AS contributions FROM moved WHERE new_race IS NULL GROUP BY ALL ORDER BY cycle")
```

## Results

**Moves by cycle** (section A). Dollars are contributions to the committee; transfers are the receipts the committee itself reports from
other committees (`oth`, `side = 'receipt'`), not the givers' `pas2` rows a race page's committee total sums.

| Cycle | Kind | Committees | Contribution rows | Contributions | Transfers |
| --- | --- | ---: | ---: | ---: | ---: |
| 1980 | H>S | 3 | 1,315 | $832,931 | $955,348 |
| 1986 | H>S | 1 | 928 | $695,690 | $72,739 |
| 1988 | H>S | 4 | 3,033 | $2,420,694 | $5,500 |
| 1990 | H>S | 6 | 5,549 | $3,104,305 | $335,065 |
| 1992 | H>S | 11 | 7,967 | $4,487,453 | $54,071 |
| 1994 | H>H | 1 | 0 | $0 | $0 |
| 1994 | H>S | 12 | 3,322 | $1,886,019 | $88,000 |
| 1996 | H>S | 11 | 11,073 | $6,031,389 | $301,421 |
| 1996 | P>P | 1 | 0 | $0 | $0 |
| 1998 | H>S | 8 | 12,467 | $6,473,127 | $363,298 |
| 1998 | P>P | 1 | 0 | $0 | $0 |
| 2014 | H>S | 1 | 359 | $70,773 | $0 |
| 2016 | H>H | 1 | 224 | $487,259 | $0 |
| 2018 | ?>H | 2 | 85 | $12,203 | $0 |
| 2018 | H>H | 13 | 396 | $862,181 | $0 |
| 2018 | H>S | 1 | 88 | −$2,650 | $1,951 |
| 2020 | H>H | 9 | 12 | $48,582 | $0 |
| 2020 | H>S | 2 | 12 | $7,825 | $25,810 |
| 2020 | S>S | 1 | 0 | $0 | $0 |
| 2022 | H>H | 23 | 2,585 | $701,254 | $0 |
| 2022 | H>P | 1 | 0 | $0 | $0 |
| 2022 | H>S | 1 | 0 | $0 | $0 |
| 2022 | P>P | 7 | 0 | $0 | $0 |
| 2022 | S>S | 2 | 2 | $129,556 | $0 |
| 2024 | ?>H | 1 | 12 | $2,290 | $278 |
| 2024 | H>H | 26 | 3,350 | $2,981,620 | $99,866 |
| 2024 | H>S | 2 | 327 | −$267,711 | −$51,690 |
| 2024 | P>P | 8 | 0 | $0 | $0 |
| 2024 | S>S | 9 | 14 | $8,199 | $0 |
| 2026 | ?>H | 1 | 0 | $0 | $0 |
| 2026 | H>H | 44 | 27,225 | $9,045,727 | $934,720 |
| 2026 | H>S | 2 | 0 | $0 | $0 |
| 2026 | P>P | 14 | 1 | $5,000 | $0 |
| 2026 | S>S | 14 | 169 | $440,108 | $0 |

`?` is an old id with no `cn` row in the cycle. A negative total is a committee whose refunds in the cycle
exceed its receipts. No cycle from 2000 to 2012 has a move.

In all (A2): 244 committees, $40,463,824 in contributions and $3,186,377 in transfers. Of that, 65
committees and $25,739,845 move from a House id to a Senate id, and 117 committees and $14,126,623 move
between two House ids. Every contribution row of a moved committee carries the old id today (A3: 0
mismatched rows), so the figures are what a rebuild moves.

**The 25 largest, read by eye** (section B). Each goes to the campaign the committee ran in that cycle:

| Cycle | Committee | From | To | Contributions |
| --- | --- | --- | --- | ---: |
| 2026 | COOKE FOR CONGRESS | H2WI03130 (no race) | H4WI03169 WI-03 | $6,673,394 |
| 2024 | ANDREI FOR ARIZONA | H2AZ09043 (no race) | H4AZ01202 AZ-01 | $2,292,409 |
| 2026 | CASEY FOR CONGRESS | H0FL19221 (no race) | H6FL22248 FL-22 | $2,157,350 |
| 1996 | FRIENDS OF DICK DURBIN COMMITTEE | H2IL20026 IL-20 | S6IL00151 IL Senate | $2,123,685 |
| 1994 | FRIENDS OF ALAN WHEAT | H2MO05139 MO-05 | S4MO00060 MO Senate | $1,760,325 |
| 1998 | ENSIGN FOR SENATE | H4NV01021 NV-01 | S8NV00073 NV Senate | $1,660,144 |
| 1998 | COMMITTEE TO ELECT LINDA SMITH | H4WA03064 WA-03 | S8WA00079 WA Senate | $1,636,151 |
| 1998 | CITIZENS FOR BUNNING | H6KY04015 KY-04 | S8KY00118 KY Senate | $1,572,794 |
| 1990 | IOWANS FOR TAUKE | H8IA02019 IA-02 | S0IA00069 IA Senate | $1,398,674 |
| 1996 | TIM JOHNSON FOR SOUTH DAKOTA INC | H6SD00044 SD-00 | S6SD00051 SD Senate | $1,357,489 |
| 1998 | FRIENDS OF BLANCHE LINCOLN | H2AR01022 AR-01 | S8AR00112 AR Senate | $1,355,389 |
| 1988 | BUDDY MACKAY CAMPAIGN FUND | H2FL06034 FL-06 | S8FL00091 FL Senate | $1,280,583 |
| 1996 | REED COMMITTEE | H0RI02071 RI-02 | S6RI00163 RI Senate | $1,003,682 |
| 1992 | LES AUCOIN FOR SENATE COMMITTEE | H6OR01027 OR-01 | S2OR00028 OR Senate | $948,984 |
| 1992 | FRIENDS OF JIM MOODY | H2WI05051 WI-05 | S8WI00042 WI Senate | $907,048 |
| 1992 | OWENS FOR SENATE COMMITTEE | H6UT02010 UT-02 | S2UT00138 UT Senate | $898,534 |
| 1992 | PEOPLE FOR MRAZEK SENATORIAL CAMPAIGN COMMITTEE | H2NY03014 NY-03 | S2NY00101 NY Senate | $875,555 |
| 1996 | WAYNE ALLARD FOR UNITED STATES SENATE COMMITTEE | H0CO04049 CO-04 | S6CO00168 CO Senate | $777,788 |
| 2018 | MAURO CONGRESSIONAL CAMPAIGN TEAM | H6FL08221 (no race) | H8IA03181 IA-03 | $774,775 |
| 1996 | PAT ROBERTS FOR SENATE | H0KS01016 KS-01 | S6KS00080 KS Senate | $752,745 |
| 1990 | FRIENDS OF CLAUDINE | H8RI02041 RI-02 | S0RI00018 RI Senate | $728,478 |
| 1988 | MISSISSIPPIANS FOR WAYNE DOWDY | H2MS04019 MS-04 | S8MS00188 MS Senate | $710,476 |
| 1986 | A LOT OF PEOPLE SUPPORTING TOM DASCHLE | H8SD01014 SD-00 | S6SD00028 SD Senate | $695,690 |
| 1990 | DANIEL K AKAKA FOR U S SENATE | H6HI02046 HI-02 | S0HI00084 HI Senate | $602,995 |
| 1980 | CHRIS DODD FOR SENATE | H6CT02048 CT-02 | S0CT00037 CT Senate | $588,848 |

The Durbin case (section E) moves as the ticket asks: C00148999's $2,123,685 goes from `H2IL20026` to
`S6IL00151`.

**Moves within one office** (section C, 174 rows). Most are a candidate who registered a new id for a
later run: the committee is linked principal to both, the old id stands in no race of the cycle, and the
deployed rule credited it because it is the lower id. The money left every race page. COOKE ($6.67M),
CHERNY ($2.29M), ASKAR ($2.16M), MAURO ($774,775), STAPLEY ($487,259) and FRATTO ($461,888) lead. A few old
ids are another person's (ALIA GARCIA FOR US CONGRESS credited `FORD, JERRY`; ELECT JASON KISHINEFF,
`LIEN, DAVID`). In each the new id is the one standing in the race. Three move between two ids that both
stand in a race, so `cm` decides: AARON 4 FL 6 and AARON 4 FL (2026, both ids Aaron Baker's in FL-06,
$57,237), where the id `cm` names now holds the money and NEU-2127's alias rule makes the other its alias,
so FL-06's total is unchanged; and AMANDA CAPOBIANCO (2026, CO-01 to CO-07, $0).

**Where `cm` names neither id** (section D): 13 committees, $40,364, on which the `cm` step changes nothing: the race step, then the lower
id, decides them. The two with money: FRIENDS OF ALLEN WATERS (2024, $20,364, `cm` names `S6RI00262`, a later run's id
not linked principal in 2024) and MCQUEEN FOR CONGRESS (2024, $20,000, `cm` names `S4TX00698`). Seven of
the 13 have no `cm` row in the cycle.

**Why a race comes before `cm`** (section F). `cm` shows a committee as it stands today, so it can name an
id from a later cycle. A first run of this script on 2026-11-29, ranking by `cm` alone, moved 68 House-to-Senate
committees ($28.77M) and 121 House-to-House ones ($14.18M). Among them were committees moving money out
of the race they ran in, to an id with no race in the cycle: PERIDOT OPERATIONS INC (2024, $23,436),
CHRISTINE FOR CONGRESS (2020, $17,150), ROBERT PEOPLE FOR CONGRESS (2026, $16,084), SIVALINGAM FOR SENATE
(2022, $454). With the race rule first, those stay in their race. The reverse also happens: DWIGHT BRADY
FOR CONGRESS (2018, $12,203) and MORCKELFORCONGRESS USA (2024, $2,290), where `cm` names an id with no
race and the race rule moves the money to the id standing in one. No move takes money out of a race (section G:
`from_a_race` is 0 in every cycle).

**What it leaves.** Three Senate campaigns stay on the House id, because their Senate id stands in no race
of the cycle (`race_id` is NULL in the live silver):

| Cycle | Committee | Stays with | `cm` names | Contributions |
| --- | --- | --- | --- | ---: |
| 1998 | NEUMANN FOR US SENATE | H2WI01035 WI-01 | S8WI00158 | $1,426,182 |
| 1994 | FRIENDS OF JIM INHOFE | H6OK01102 OK-01 | S4OK00083 | $814,048 |
| 1990 | SAIKI IN '90 COMMITTEE | H6HI01030 HI-01 | S0HI00092 | $788,079 |

Each was a Senate run (Inhofe's and Saiki's were specials), so the money belongs in that Senate race,
which the candidate table does not give the Senate id. Crediting the Senate id while it stands in no race
would take $3.03M out of the House races and put it in none. The fix is the Senate id's race, which is a
separate ticket. The cause is asserted, not measured: most likely `cn`'s election year for the id is a later
run's, as NEU-2283 found for House incumbents.
