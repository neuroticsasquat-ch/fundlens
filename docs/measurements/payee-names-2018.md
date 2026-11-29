# Payee names in 2018 `oppexp`: the payee person rule

Measured for [NEU-2541](https://linear.app/neuroticsasquatch/issue/NEU-2541) (every-FEC-dollar spec
[§5.4](../specs/fundlens-every-fec-dollar-project-spec.md#54-payees)). From 2006 to 2018 FEC's
`ENTITY_TP` is blank on part of the spending dollars, and the name decides whether a payee row is a
person's. NEU-2180's backfill measured 2018's silver on 2026-11-27 with the contributor classifier
(`is_organization_name`, rule V8 of [organization-money-2024.md](organization-money-2024.md) Q5) and
failed runbook §3's by-eye gate: 345 keys lost their payee page, the largest all firms written with
a comma and a suffix V8's strict list leaves out (`CHAIN BRIDGE BANK, N.A.`, `VERDOLINO & LOWEY,
P.C.`, `DEMOCRACY ENGINE, INC. PAC`). This measures the payee classifier NEU-2541 adds,
`is_payee_organization_name`, on the same silver. Nothing is written: it reads one build's silver.

| What | Value |
| --- | --- |
| Run | 2026-11-27, between two backfill cycles, by hand over SSH on `music-box-dancer`; output in `~/fundlens-efd-backfill/2018-held-20261127T014447Z/payees2541.txt` (the first list) and `payees2541-final.txt` |
| Silver | 2018's held build `20261127T014447Z`, built with the contributor classifier and not published (section A: all 1,254,329 payee rows agree with it) |
| Code | The deployed `main`, before NEU-2541: the script used its own copy of the PR's rule, as its first line said |

## How to re-run

Run it only when no pipeline step is running: it shares `pipeline`'s DuckDB limits. Do not merge to
`main` while it runs. From the laptop, copy the script below to the VM as a file (a long paste
mangles in tmux), then run it in the backfill's tmux session, whose `py` helper is runbook §0's:

```bash
# laptop: the script below, saved as payees2541.py
scp payees2541.py hetzner-01:~/fundlens-efd-backfill/payees2541.py
```

```bash
# VM, in tmux, in ~/fundlens-efd-backfill
B=$(cat 2018-held-*/build-id.txt); echo "$B"
py payees2541.py 2018 "$B" | tee 2018-held-$B/payees2541.txt
```

It prints sections A to I:

- **A.** How many rows' `payee_is_person` agrees with each rule: which one the build used.
- **B.** Payee dollars with `ENTITY_TP` filed and blank.
- **C.** On filed rows, each rule against `ENTITY_TP`: `persons_read_as_organizations` (the share of
  IND/CAN dollars a rule would give a page) and `organizations_read_as_persons`. NEU-2541's bar: the
  payee rule's first figure is at most 1.00, and its second is no higher than the contributor rule's
  (it cannot be: the payee rule calls every name the contributor rule does an organization's).
- **D.** Each suffix on its own, over the names only it moves: filed person and organization rows
  and dollars, and blank dollars. A suffix with a low `org_pct` reads people as firms.
- **E.** The 25 largest filed IND/CAN names the payee rule reads as an organization's.
- **F.** Keys with blank-type person rows, and how many lose their page, under each rule.
- **G.** The 25 largest keys with blank-type rows the payee rule still reads as a person's.
  NEU-2541's bar, as amended on 2026-11-27: no firm whose name ends in a payee suffix among them with
  `loses_page` true. A suffix rule reaches no other.
- **H.** The 25 largest keys the payee rule moves to an organization's: read them for a person.
- **I.** Pages the payee rule gives back and takes away.

The page rule here weighs 2018's dollars alone, as `payshare.py` did; gold weighs every cycle, so
it is the upper bound.

```python
"""The payee person rule on one build's silver (every-FEC-dollar spec §5.4, NEU-2541): the
contributor classifier (`is_organization_name`, which builds before NEU-2541 used) against the payee
classifier (`is_payee_organization_name`), on the rows whose ENTITY_TP is filed and on the page rule
over this cycle's dollars. Reads silver only; writes nothing. `payees2541.py <cycle> <build>`."""

import sys

from duckdb.func import FunctionNullHandling

from fundlens import paths
from fundlens.load import gold
from fundlens.r2 import R2
from fundlens.resolve import normalize
from fundlens.settings import get_settings
from fundlens.transform import runner

try:
    from fundlens.resolve.normalize import payee_suffix  # pyright: ignore

    RULE = "the deployed code's"
except ImportError:
    # The deployed code predates NEU-2541: its rule, as the PR writes it.
    RULE = "this script's copy of NEU-2541's"
    PAYEE_SUFFIXES = frozenset(
        {"PC", "PA", "NA", "PAC", "PLC", "CO", "COMPANY", "ASSOCIATES", "GROUP", "LNC", "LLN"}
    )
    FOLLOWERS = frozenset({"PAC", "DBA"})

    def payee_suffix(raw):
        if raw is None:
            return None
        tokens = normalize._name_tokens(raw)
        ends = [tokens[-1]] if tokens else []
        ends += [tokens[i - 1] for i in range(1, len(tokens)) if tokens[i] in FOLLOWERS]
        for end in ends:
            if end in normalize.STRICT_LEGAL_SUFFIXES or end in PAYEE_SUFFIXES:
                return end
        return None


cycle, build = int(sys.argv[1]), sys.argv[2]
settings = get_settings()
store = R2.from_settings(settings)


def parquet(table):
    """The build's partition of a silver table, downloaded first where the volume lacks it."""
    prefix = paths.silver_partition(table, cycle, build)
    keys = [key for key in store.list_keys(prefix + "/") if key.endswith(".parquet")]
    if not keys:
        sys.exit(f"no {table} parquet under {prefix}/")
    for key in keys:
        local = paths.local_path(settings.data_dir, key)
        if not local.exists():
            store.download_to(key, local)
    files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
    return f"read_parquet({runner.literal(files)}, hive_partitioning = false)"


con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
normalize.register(con)
con.create_function(  # pyright: ignore
    "payee_suffix", payee_suffix, ["VARCHAR"], "VARCHAR", null_handling=FunctionNullHandling.SPECIAL
)
print(f"{cycle} build {build}; payee rule: {RULE}; suffixes and words before PAC/DBA as listed")

# The payee rows (spec §5.4): counted, a key, not an in-kind outlay. A key has a name.
con.execute(
    f"CREATE TEMP TABLE oe AS SELECT payee_key, payee_name, entity_type, payee_is_person, amount"
    f" FROM {parquet('operating_expenditure')} WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind"
)
con.execute(
    "CREATE TEMP TABLE cls AS SELECT payee_name, is_organization_name(payee_name) AS old_org,"
    " payee_suffix(payee_name) AS suffix FROM (SELECT DISTINCT payee_name FROM oe)"
)
con.execute(
    "CREATE TEMP TABLE r AS SELECT oe.*, cls.old_org, cls.suffix, cls.old_org OR cls.suffix IS NOT NULL AS new_org,"
    " coalesce(entity_type IN ('IND', 'CAN') OR (entity_type IS NULL AND NOT cls.old_org), false) AS old_person,"
    " coalesce(entity_type IN ('IND', 'CAN') OR (entity_type IS NULL AND NOT (cls.old_org OR cls.suffix IS NOT NULL)),"
    " false) AS new_person FROM oe JOIN cls USING (payee_name)"
)
no_page = gold.payee_no_page()
con.execute("CREATE TEMP TABLE no_page AS SELECT unnest($1::VARCHAR[]) AS payee_key", [no_page])

print("A. Which rule the build's payee_is_person is: rows agreeing with each")
con.sql(
    "SELECT count(*) AS rows, count(*) FILTER (WHERE payee_is_person = old_person) AS as_contributor_rule,"
    " count(*) FILTER (WHERE payee_is_person = new_person) AS as_payee_rule FROM r"
).show(max_rows=100)

print("B. Payee dollars by ENTITY_TP: filed or blank")
con.sql(
    "SELECT entity_type IS NOT NULL AS filed, count(*) AS rows, sum(amount) AS amount,"
    " round(100 * sum(amount) / sum(sum(amount)) OVER (), 2) AS pct FROM r GROUP BY ALL ORDER BY ALL"
).show(max_rows=100)

print("C. Filed rows: each rule against ENTITY_TP, as a share of each side's dollars (gate: <= 1.00, not rising)")
con.sql(
    "SELECT rule, round(100 * coalesce(sum(amount) FILTER (WHERE org AND person_tp), 0) / sum(amount) FILTER (WHERE person_tp), 2)"
    " AS persons_read_as_organizations, round(100 * coalesce(sum(amount) FILTER (WHERE NOT org AND NOT person_tp), 0)"
    " / sum(amount) FILTER (WHERE NOT person_tp), 2) AS organizations_read_as_persons"
    " FROM (SELECT amount, entity_type IN ('IND', 'CAN') AS person_tp, unnest(['contributor', 'payee']) AS rule,"
    " unnest([old_org, new_org]) AS org FROM r WHERE entity_type IS NOT NULL) GROUP BY rule ORDER BY rule"
).show(max_rows=100)

print("D. Each suffix, on the names the contributor rule reads as a person's and the payee rule does not")
con.sql(
    "SELECT suffix, count(*) FILTER (WHERE entity_type IN ('IND', 'CAN')) AS filed_person_rows,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IN ('IND', 'CAN')), 0) AS filed_person_dollars,"
    " count(*) FILTER (WHERE entity_type NOT IN ('IND', 'CAN')) AS filed_org_rows,"
    " coalesce(sum(amount) FILTER (WHERE entity_type NOT IN ('IND', 'CAN')), 0) AS filed_org_dollars,"
    " round(100 * filed_org_dollars / nullif(filed_org_dollars + filed_person_dollars, 0), 2) AS org_pct,"
    " count(*) FILTER (WHERE entity_type IS NULL) AS blank_rows,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL), 0) AS blank_dollars"
    " FROM r WHERE NOT old_org AND suffix IS NOT NULL GROUP BY suffix ORDER BY blank_dollars DESC, suffix"
).show(max_rows=100, max_width=300)

print("E. The 25 largest filed IND/CAN names the payee rule reads as an organization's (by eye: what it misreads)")
con.sql(
    "SELECT payee_name, entity_type, suffix, count(*) AS rows, sum(amount) AS amount FROM r"
    " WHERE NOT old_org AND new_org AND entity_type IN ('IND', 'CAN')"
    " GROUP BY ALL ORDER BY amount DESC, payee_name LIMIT 25"
).show(max_rows=100, max_width=300)

# The page rule (spec §5.4) over this cycle's dollars alone: gold weighs every cycle, so a firm with
# filed ORG rows in another cycle may keep a page this says it loses.
con.execute(
    "CREATE TEMP TABLE k AS SELECT payee_key, arg_max(payee_name, amount) AS name, sum(amount) AS total,"
    " coalesce(sum(amount) FILTER (WHERE old_person), 0) AS old_p, coalesce(sum(amount) FILTER (WHERE new_person), 0) AS new_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND old_person), 0) AS old_blank_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND new_person), 0) AS new_blank_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND NOT old_person AND NOT new_person), 0) AS blank_org,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND old_person AND NOT new_person), 0) AS flipped,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IN ('IND', 'CAN')), 0) AS filed_person,"
    " any_value(suffix) FILTER (WHERE entity_type IS NULL AND old_person AND NOT new_person) AS suffix,"
    " old_p > 0.5 * total AND old_p > 0 AS old_loses, new_p > 0.5 * total AND new_p > 0 AS new_loses"
    " FROM r ANTI JOIN no_page USING (payee_key) GROUP BY payee_key"
)

print("F. Keys with blank-type rows read as a person's, and how many lose their page, under each rule")
con.sql(
    "SELECT 'contributor' AS rule, count(*) FILTER (WHERE old_blank_p > 0) AS keys, sum(old_blank_p) AS blank_person_dollars,"
    " count(*) FILTER (WHERE old_blank_p > 0 AND old_loses) AS lose_page FROM k"
    " UNION ALL SELECT 'payee', count(*) FILTER (WHERE new_blank_p > 0), sum(new_blank_p),"
    " count(*) FILTER (WHERE new_blank_p > 0 AND new_loses) FROM k ORDER BY rule"
).show(max_rows=100)

print("G. Under the payee rule: the 25 largest keys with blank-type rows read as a person's (DoD: no firm with loses_page)")
con.sql(
    "SELECT payee_key, name, new_blank_p AS blank_person, total, new_loses AS loses_page, old_loses AS lost_before"
    " FROM k WHERE new_blank_p > 0 ORDER BY new_blank_p DESC, payee_key LIMIT 25"
).show(max_rows=100, max_width=300)

print("H. The 25 largest keys whose blank-type rows the payee rule moves to an organization's (by eye: no person)")
con.sql(
    "SELECT payee_key, name, suffix, flipped, total, filed_person, old_loses AS lost_before, new_loses AS loses_page"
    " FROM k WHERE flipped > 0 ORDER BY flipped DESC, payee_key LIMIT 25"
).show(max_rows=100, max_width=300)

print("I. Pages the payee rule gives back and takes away, on this cycle's dollars")
con.sql(
    "SELECT count(*) FILTER (WHERE old_loses AND NOT new_loses) AS pages_given_back,"
    " sum(total) FILTER (WHERE old_loses AND NOT new_loses) AS their_dollars,"
    " count(*) FILTER (WHERE new_loses AND NOT old_loses) AS pages_taken FROM k"
).show(max_rows=100)
```

## Results

Payee rows, 2018: 1,254,329 rows and $4,192,100,980.91. `ENTITY_TP` is blank on 96,542 of them,
$382,034,687.24 (9.11%), where the name decides.

**The first list** had `CPA` and `BANK` too. On the names only it moves, `CPA` was 67.18% organization dollars on
filed rows: `BLACKMAN, PERRY CPA` is $68,225 filed IND, and `HEINITZ, MARK CPA` and three more are people. `BANK`
was 0%: 25 filed IND rows ($10,618.70) and no organization's, though those 'persons' are banks a filer typed IND
(`FIRST, BANK`, `FRONTIER, BANK`). Both are out. With them the payee rule read 0.72% of person dollars as an
organization's.

**The final list** (`PC PA NA PAC PLC CO COMPANY ASSOCIATES GROUP LNC LLN`), on filed rows:

| Rule | Person dollars read as an organization's | Organization dollars read as a person's |
| --- | --- | --- |
| Contributor (`is_organization_name`, V8) | 0.70% | 0.68% |
| Payee (`is_payee_organization_name`) | 0.70% | 0.37% |

Each suffix over the names only it moves (section D):

| Suffix | Filed person $ | Filed organization $ | Organization share | Blank $ |
| --- | --- | --- | --- | --- |
| NA | 7,543 | 1,508,369 | 99.50% | 592,703 |
| PC | 0 | 2,263,154 | 100% | 488,879 |
| PAC | 0 | 91,560 | 100% | 478,202 |
| COMPANY | 0 | 834,274 | 100% | 342,270 |
| ASSOCIATES | 0 | 4,349,462 | 100% | 325,864 |
| LLN | 0 | 0 | — | 157,307 |
| GROUP | 0 | 35,235 | 100% | 64,741 |
| LNC | 0 | 0 | — | 40,271 |
| LLC, before DBA or PAC | 0 | 456,953 | 100% | 30,000 |
| PA | 0 | 584,594 | 100% | 20,300 |
| CO | 1,463 | 21,685 | 93.68% | 12,806 |
| INC, before DBA or PAC | 0 | 235,712 | 100% | 1,696 |
| PLC | 0 | 167,090 | 100% | 1,234 |

The filed IND/CAN names it reads as an organization's are six, $9,006, every one a firm or a placeholder a filer typed
as a person (`BARCLAYCARDUS, NA`, `APFEL, LEVY, ZLOTNICK & CO., -`, `SUMMARY, NA`, `FEDEX USA, NA`). Read by eye, none
of the 25 largest keys it moves to an organization's is a person's (section H): `CHAIN BRIDGE BANK N.A.`
($574,428), `DEMOCRACY ENGINE, INC. PAC`, `VERDOLINO & LOWEY, P.C.`, `FAIRBANK, MASLIN, MAULIN, METZ & ASSOCIATES`,
`IMAGE DIRECT,LLN` first.

**Pages, on 2018's dollars alone** (sections F, I):

| Rule | Keys with blank-type person rows | Their blank person $ | Of them, losing their page |
| --- | --- | --- | --- |
| Contributor | 431 | 3,681,870.65 | 345 |
| Payee | 362 | 1,125,597.42 | 309 |

The payee rule gives 36 keys their page back ($2,962,949.18) and takes none away.

**What it leaves** (section G). Of the 25 largest keys whose blank-type rows it still reads as a person's, 11 are
firms that lose their page, and no payee suffix ends any of them: a split initial (`CHAIN BRIDGE BANK, N,A`,
$55,440, beside `CHAIN BRIDGE BANK N.A.`'s own page), a name with no suffix (`LNEMARK, PRINTING` $46,078; `DEPT OF
TREASURY, IRS,` $39,171), a suffix run into the word before it (`FLANAGAN,FULKERSON&CO.LLC`), `LP`, which V8 left out
because people's names end in it (`1000 UNIVERSITY AVENUE PROPERTIES, LP`), and misspelt legal forms (`, ICN` twice,
`,LIC`, `, LLCQ`, `, LL`, `, LLX`; $9,200 to $15,371 each). Five are people (`LAFAVE, LORI,`, `ROSS, BRITTON`,
`JONES, JUSTIN C`, `THOMAS, STEVEN G`, `POSIN, JULIA JAYE`); the other nine keep their page. A suffix rule cannot
reach the rest without reading people's names as firms, so they are left: gold weighs every cycle, and a firm
with filed rows elsewhere keeps its page.

## NEU-2566: misspelt legal forms, LP and the split N,A

Measured for [NEU-2566](https://linear.app/neuroticsasquatch/issue/NEU-2566). The payee rule above leaves firms whose
suffix is misspelt or split, and section G lists them. This measures each candidate as section D measured the
suffixes: on the names only that candidate moves, with NEU-2541's rule as the baseline. A candidate is kept when filed
organization dollars are at least 98% of the filed dollars it moves, or it moves no filed person's dollar at all, as
`LNC` and `LLN` were kept. Nothing is written: it reads one build's silver.

| What | Value |
| --- | --- |
| Run | 2026-11-28, by hand over SSH on `music-box-dancer`; output in `~/fundlens-efd-backfill/payees2566.txt` |
| Silver | 2018's build `20261128T045110Z`, NEU-2180's rebuild with NEU-2541's rule (`c3536df`) |
| 2012 | Not measured: no 2012 build has `operating_expenditure` silver yet. NEU-2180's backfill builds it after 2018 |
| Code | `main` at `c3536df`. The script carries its own copy of NEU-2541's rule as the baseline, so it measures the same thing on later code |

The candidates:

- **Typos:** `ICN`, `LLCQ`, `LLX`, `LL`, `LIC`, at the last word or a word before `PAC` or `DBA`, as the payee suffixes are.
- **`LP`**, as a payee suffix only. V8 left it out because it ends people's names in `indiv`.
- **`CO` fused to a strict legal suffix** as the last word (`&CO.LLC` is `COLLC`, the period deleted before the split).
- **`N` and `A` as the last two words**, measured twice: split by a comma alone (`N,A`), and split by anything else
  (`N A`, which is mostly `N/A`).

### How to re-run

Run it only when no pipeline step is running, as above. Its arguments are `<cycle>=<build>` pairs; a build with no
`operating_expenditure` silver is reported and skipped.

```bash
# laptop: the script below, saved as payees2566.py
scp payees2566.py hetzner-01:~/fundlens-efd-backfill/payees2566.py
```

```bash
# VM, in tmux, in ~/fundlens-efd-backfill
A="2018=$(cat 2018/build-id.txt)"; [ -f 2012/build-id.txt ] && A="$A 2012=$(cat 2012/build-id.txt)"; echo "$A"
py payees2566.py $A > payees2566.txt; wc -l payees2566.txt
```

It prints sections A to J. **D** and **D'** are each candidate on the names only it moves, by cycle and over every
cycle given, with whether it is kept. **C** is NEU-2541's rule, with every candidate and with the kept ones, against
`ENTITY_TP` on filed rows. **E** and **E'** are the filed IND/CAN names and the blank-type names the candidates move,
to read by eye. **F** to **I** are the page rule as above, with the kept candidates. **J** is the ticket's named firms.

```python
"""NEU-2566's candidates for the payee classifier, each measured on the names only it moves (as
payee-names-2018.md section D measured NEU-2541's suffixes), on one or more builds' silver.
Reads silver only; writes nothing. `payees2566.py <cycle>=<build> [<cycle>=<build> ...]`.

The baseline is NEU-2541's payee rule, copied here so the script measures the same thing on any
deployed code. A candidate is kept when, over every cycle given, filed organization dollars are at
least 98% of the filed dollars it moves (or it moves no filed person dollar at all)."""

import re
import sys

from duckdb.func import FunctionNullHandling

from fundlens import paths
from fundlens.load import gold
from fundlens.r2 import R2
from fundlens.resolve import normalize
from fundlens.settings import get_settings
from fundlens.transform import runner

STRICT = normalize.STRICT_LEGAL_SUFFIXES
# NEU-2541's payee suffixes and followers, as merged in c3536df.
BASE_SUFFIXES = frozenset(
    {"PC", "PA", "NA", "PAC", "PLC", "CO", "COMPANY", "ASSOCIATES", "GROUP", "LNC", "LLN"}
)
FOLLOWERS = frozenset({"PAC", "DBA"})
# NEU-2566's candidate suffixes: typos of INC (ICN), LLC (LLCQ, LLX, LL, LIC), and LP.
CANDIDATE_SUFFIXES = ("ICN", "LLCQ", "LLX", "LL", "LIC", "LP")


def ends(tokens):
    """The words a payee suffix is read at: the last, and each before a PAC or DBA."""
    out = [tokens[-1]] if tokens else []
    out += [tokens[i - 1] for i in range(1, len(tokens)) if tokens[i] in FOLLOWERS]
    return out


def base_suffix(raw):
    if raw is None:
        return None
    for end in ends(normalize._name_tokens(raw)):  # pyright: ignore
        if end in STRICT or end in BASE_SUFFIXES:
            return end
    return None


def candidate(raw):
    """The one candidate that makes `raw` a firm's where the baseline does not, or None. Checked
    in this order: N,A at the end, split by a comma alone ('N,A'); N and A as the last two words,
    split by anything ('N/A' too); a legal form fused to CO at the end ('&CO.LLC' is COLLC); then
    each candidate suffix at an end."""
    if raw is None:
        return None
    tokens = normalize._name_tokens(raw)  # pyright: ignore
    if len(tokens) >= 3 and re.search(r"[^A-Z0-9]N\s*,\s*A\W*$", raw.upper()):
        return "N,A"
    if len(tokens) >= 3 and tokens[-2:] == ["N", "A"]:
        return "N A"
    if tokens and tokens[-1].startswith("CO") and tokens[-1][2:] in STRICT:
        return "CO+" + tokens[-1][2:]
    for end in ends(tokens):
        if end in CANDIDATE_SUFFIXES:
            return end
    return None


pairs = [arg.split("=") for arg in sys.argv[1:]]
if not pairs:
    sys.exit("usage: payees2566.py <cycle>=<build> [...]")
settings = get_settings()
store = R2.from_settings(settings)


def parquet(cycle, build):
    prefix = paths.silver_partition("operating_expenditure", cycle, build)
    keys = [key for key in store.list_keys(prefix + "/") if key.endswith(".parquet")]
    if not keys:
        return None
    for key in keys:
        local = paths.local_path(settings.data_dir, key)
        if not local.exists():
            store.download_to(key, local)
    files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
    return f"read_parquet({runner.literal(files)}, hive_partitioning = false)"


con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
normalize.register(con)
for name, fn in (("base_suffix", base_suffix), ("candidate", candidate)):
    con.create_function(  # pyright: ignore
        name, fn, ["VARCHAR"], "VARCHAR", null_handling=FunctionNullHandling.SPECIAL
    )

selects = []
for cycle_s, build in pairs:
    source = parquet(int(cycle_s), build)
    if source is None:
        print(f"{cycle_s} build {build}: no operating_expenditure silver; not measured")
        continue
    print(f"{cycle_s} build {build}: measured")
    selects.append(
        f"SELECT {int(cycle_s)} AS cycle, payee_key, payee_name, entity_type, amount FROM {source}"
        " WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind"
    )
if not selects:
    sys.exit("nothing to measure")
con.execute("CREATE TEMP TABLE oe AS " + " UNION ALL ".join(selects))
con.execute(
    "CREATE TEMP TABLE cls AS SELECT payee_name,"
    " is_organization_name(payee_name) OR base_suffix(payee_name) IS NOT NULL AS base_org,"
    " candidate(payee_name) AS cand FROM (SELECT DISTINCT payee_name FROM oe)"
)
# A candidate counts only on names the baseline reads as a person's.
con.execute("UPDATE cls SET cand = NULL WHERE base_org")
con.execute(
    "CREATE TEMP TABLE r AS SELECT oe.*, cls.base_org, cls.cand,"
    " entity_type IN ('IND', 'CAN') AS person_tp FROM oe JOIN cls USING (payee_name)"
)

print("\nA. Payee dollars by cycle, ENTITY_TP filed or blank")
con.sql(
    "SELECT cycle, entity_type IS NOT NULL AS filed, count(*) AS rows, sum(amount) AS amount,"
    " round(100 * sum(amount) / sum(sum(amount)) OVER (PARTITION BY cycle), 2) AS pct"
    " FROM r GROUP BY cycle, filed ORDER BY cycle, filed"
).show(max_rows=100)

D = (
    "count(*) FILTER (WHERE person_tp) AS filed_person_rows,"
    " coalesce(sum(amount) FILTER (WHERE person_tp), 0) AS filed_person_dollars,"
    " count(*) FILTER (WHERE NOT person_tp) AS filed_org_rows,"
    " coalesce(sum(amount) FILTER (WHERE NOT person_tp), 0) AS filed_org_dollars,"
    " round(100 * filed_org_dollars / nullif(filed_org_dollars + filed_person_dollars, 0), 2) AS org_pct,"
    " count(*) FILTER (WHERE entity_type IS NULL) AS blank_rows,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL), 0) AS blank_dollars"
)
print("\nD. Each candidate, on the names only it moves, by cycle")
con.sql(
    f"SELECT cand, cycle, {D} FROM r WHERE cand IS NOT NULL GROUP BY ALL ORDER BY cand, cycle"
).show(max_rows=100, max_width=300)
print("\nD'. Each candidate over every cycle given, and whether it is kept (org_pct >= 98, or no filed person $)")
con.execute(
    f"CREATE TEMP TABLE d AS SELECT cand, {D} FROM r WHERE cand IS NOT NULL GROUP BY cand"
)
con.execute(
    "CREATE TEMP TABLE kept AS SELECT cand FROM d WHERE filed_person_dollars = 0 OR org_pct >= 98"
)
con.sql(
    "SELECT d.*, cand IN (SELECT cand FROM kept) AS kept FROM d ORDER BY blank_dollars DESC, cand"
).show(max_rows=100, max_width=300)
for cand in ("N,A", "N A", "CO+LLC", *CANDIDATE_SUFFIXES):
    if not con.execute("SELECT count(*) FROM d WHERE cand = ?", [cand]).fetchone()[0]:  # pyright: ignore
        print(f"   {cand}: moves no name in these builds")

con.execute(
    "CREATE TEMP TABLE r2 AS SELECT *, base_org OR cand IS NOT NULL AS all_org,"
    " base_org OR coalesce(cand IN (SELECT cand FROM kept), false) AS kept_org FROM r"
)

print("\nC. Filed rows, by cycle: each rule against ENTITY_TP (gate on 2018: persons <= 1.00, organizations <= 0.37)")
con.sql(
    "SELECT cycle, rule, round(100 * coalesce(sum(amount) FILTER (WHERE org AND person_tp), 0) / sum(amount) FILTER (WHERE person_tp), 2)"
    " AS persons_read_as_organizations, round(100 * coalesce(sum(amount) FILTER (WHERE NOT org AND NOT person_tp), 0)"
    " / sum(amount) FILTER (WHERE NOT person_tp), 2) AS organizations_read_as_persons"
    " FROM (SELECT cycle, amount, person_tp, unnest(['1 NEU-2541', '2 + every candidate', '3 + kept']) AS rule,"
    " unnest([base_org, all_org, kept_org]) AS org FROM r2 WHERE entity_type IS NOT NULL) GROUP BY ALL ORDER BY ALL"
).show(max_rows=100)

print("\nE. Every filed IND/CAN name a candidate moves, the 40 largest (by eye: what it misreads)")
con.sql(
    "SELECT cand, cycle, payee_name, entity_type, count(*) AS rows, sum(amount) AS amount FROM r2"
    " WHERE cand IS NOT NULL AND person_tp GROUP BY ALL ORDER BY amount DESC, payee_name LIMIT 40"
).show(max_rows=100, max_width=300)

print("\nE'. The 40 largest blank-type names a candidate moves (by eye: no person)")
con.sql(
    "SELECT cand, cycle, payee_name, count(*) AS rows, sum(amount) AS amount FROM r2"
    " WHERE cand IS NOT NULL AND entity_type IS NULL GROUP BY ALL ORDER BY amount DESC, payee_name LIMIT 40"
).show(max_rows=100, max_width=300)

# The page rule (spec §5.4) per cycle, on that cycle's dollars alone, as payshare.py weighs it.
con.execute("CREATE TEMP TABLE no_page AS SELECT unnest($1::VARCHAR[]) AS payee_key", [gold.payee_no_page()])
con.execute(
    "CREATE TEMP TABLE k AS SELECT cycle, payee_key, arg_max(payee_name, amount) AS name, sum(amount) AS total,"
    " coalesce(sum(amount) FILTER (WHERE person_tp OR (entity_type IS NULL AND NOT base_org)), 0) AS base_p,"
    " coalesce(sum(amount) FILTER (WHERE person_tp OR (entity_type IS NULL AND NOT kept_org)), 0) AS kept_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND NOT base_org), 0) AS base_blank_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND NOT kept_org), 0) AS kept_blank_p,"
    " any_value(cand) FILTER (WHERE entity_type IS NULL AND kept_org AND NOT base_org) AS cand,"
    " base_p > 0.5 * total AND base_p > 0 AS base_loses, kept_p > 0.5 * total AND kept_p > 0 AS kept_loses"
    " FROM r2 ANTI JOIN no_page USING (payee_key) GROUP BY cycle, payee_key"
)

print("\nF. Keys with blank-type rows read as a person's, and how many lose their page, by cycle")
con.sql(
    "SELECT cycle, 'NEU-2541' AS rule, count(*) FILTER (WHERE base_blank_p > 0) AS keys, sum(base_blank_p) AS blank_person_dollars,"
    " count(*) FILTER (WHERE base_blank_p > 0 AND base_loses) AS lose_page FROM k GROUP BY cycle"
    " UNION ALL SELECT cycle, '+ kept', count(*) FILTER (WHERE kept_blank_p > 0), sum(kept_blank_p),"
    " count(*) FILTER (WHERE kept_blank_p > 0 AND kept_loses) FROM k GROUP BY cycle ORDER BY ALL"
).show(max_rows=100)

print("\nG. With the kept candidates: the 25 largest keys per cycle with blank-type rows read as a person's")
con.sql(
    "SELECT cycle, payee_key, name, kept_blank_p AS blank_person, total, kept_loses AS loses_page, base_loses AS lost_before"
    " FROM (SELECT *, row_number() OVER (PARTITION BY cycle ORDER BY kept_blank_p DESC, payee_key) AS n FROM k WHERE kept_blank_p > 0)"
    " WHERE n <= 25 ORDER BY cycle, n"
).show(max_rows=100, max_width=300)

print("\nH. The 25 largest keys per cycle the kept candidates give a page back")
con.sql(
    "SELECT cycle, payee_key, name, cand, total FROM k WHERE base_loses AND NOT kept_loses"
    " ORDER BY cycle, total DESC, payee_key"
).show(max_rows=60, max_width=300)

print("\nI. Pages the kept candidates give back and take away, by cycle")
con.sql(
    "SELECT cycle, count(*) FILTER (WHERE base_loses AND NOT kept_loses) AS pages_given_back,"
    " sum(total) FILTER (WHERE base_loses AND NOT kept_loses) AS their_dollars,"
    " count(*) FILTER (WHERE kept_loses AND NOT base_loses) AS pages_taken FROM k GROUP BY cycle ORDER BY cycle"
).show(max_rows=100)

print("\nJ. NEU-2566's named firms, 2018: loses_page before and with the kept candidates")
con.sql(
    "SELECT payee_key, name, total, base_loses, kept_loses, cand FROM k WHERE cycle = 2018 AND ("
    " name LIKE 'CHAIN BRIDGE BANK%' OR name LIKE 'CIVIS ANALYTICS%' OR name LIKE 'GORDON, AND SCHWENKMEYER%'"
    " OR name LIKE 'TRILOGY INTERACTIVE%' OR name LIKE 'BURDICK CONSULTING%' OR name LIKE 'NEW BLUE INTERACTIVE%'"
    " OR name LIKE 'JOHNSON PRO SERVICES%' OR name LIKE 'FLANAGAN%FULKERSON%' OR name LIKE '1000 UNIVERSITY AVENUE%')"
    " ORDER BY total DESC"
).show(max_rows=100, max_width=300)
```

### Results

Each candidate over the names only it moves, 2018 (section D'):

| Candidate | Filed person $ | Filed organization $ | Organization share | Blank $ | Kept |
| --- | --- | --- | --- | --- | --- |
| `N,A` (comma) | 0 | 0 | — | 55,440 | yes |
| `ICN` | 0 | 0 | — | 38,235 | yes |
| `LP` | 250 | 2,517,249 | 99.99% | 25,441 | yes |
| `CO` + `LLC` | 0 | 0 | — | 19,375 | yes |
| `LIC` | 0 | 0 | — | 12,800 | yes |
| `LLCQ` | 0 | 0 | — | 12,232 | yes |
| `LL` | 0 | 10,000 | 100% | 10,000 | yes |
| `LLX` | 0 | 0 | — | 9,200 | yes |
| `N A` (other) | 29,655 | 5,121 | 14.73% | 0 | no |

`N A` fails on the `N/A` placeholder: the filed IND names it moves are `THE PRINTERS, INC, N/A`, `OTHER, N/A`, `US
POSTAL SERVICE, N/A` and six more. The one filed IND name `LP` moves is `SED QUAERE, L.P.` ($250), a firm. Read by eye,
no blank-type name a candidate moves is a person's (section E'): the ticket's firms, `PHILADELPHIA 76ERS, L.P.`,
`BLACKSTONE ADMINISTRATIVE SERVICES, LP`, and two more spellings of `FLANAGAN, FULKERSON & CO.LLC` and of `GORDON AND
SCHWENKMERYER, ICN`. No `CO` fused to a legal form but `LLC` appears.

On filed rows (section C), NEU-2541's gate holds:

| Rule | Person dollars read as an organization's | Organization dollars read as a person's |
| --- | --- | --- |
| NEU-2541 | 0.70% | 0.37% |
| With every candidate | 0.71% | 0.29% |
| With the kept ones | 0.70% | 0.29% |

**Pages, on 2018's dollars alone** (sections F, I): keys with blank-type person rows go from 362 to 349, their
blank person dollars from $1,125,597.42 to $942,874.57, and those losing their page from 309 to 296. The kept
candidates give 13 keys their page back ($200,386.40) and take none away. Every firm the ticket names keeps its page
(section J), `CHAIN BRIDGE BANK, N,A` ($56,022) the largest.

**What it leaves** (section G). Among the 25 largest keys whose blank-type rows are still read as a person's, those
losing their page are people (`LAFAVE, LORI,`, `ROSS, BRITTON`, `JONES, JUSTIN, C.,`, `THOMAS, STEVEN G`, `POSIN,
JULIA JAYE`, `PEREZ-CUBAS, OLIVIA`, `THOMAS, STEVEN`, `BEHNKE, KATIE`), placeholders (`PEOPLE, VARIOUS`), names
with no suffix (`LNEMARK, PRINTING` $46,078, `DEPT OF TREASURY, IRS,` $39,171, `PRINTINT, J&R,,,`), and one typo
not among the candidates (`MERKLE RESPONSE SERVICE, NIC.`, $8,222). None ends in a kept candidate.


## NEU-2567: P.L.L.P. and a trailing THE

Measured for [NEU-2567](https://linear.app/neuroticsasquatch/issue/NEU-2567). NEU-2180's backfill gate on 2016 found
two firms still losing their page under NEU-2566's rule: `LOCKRIDGE, GRINDAL, NAUEN, P.L.L.P.`, whose legal form is
in neither suffix list, and `SAHL COMPANY, THE`, whose last word hides the suffix before it. This measures both as
NEU-2566's section did, with NEU-2566's rule as the baseline and the same bar: filed organization dollars at least 98%
of the filed dollars a candidate moves, or no filed person's dollar at all.

| What | Value |
| --- | --- |
| Run | 2026-11-28, by hand over SSH on `music-box-dancer`; output in `~/fundlens-efd-backfill/payees2567.txt` |
| Silver | 2018's build `20261128T045110Z` (`c3536df`) and 2016's `20261128T183350Z` (`2e0ef13`), NEU-2180's backfill |
| Code | `main` at `2e0ef13`. The script carries its own copy of NEU-2566's rule as the baseline, and reports how many names it reads differently from the deployed `is_payee_organization_name` (0 on this run) |

The candidates:

- **`PLLP`**, at the last word or a word before `PAC` or `DBA`, as a payee suffix only. The strict list leaves it out,
  and the contributor classifier reads that list too.
- **A trailing `THE`**: the word before it is read as the suffix when it is a strict legal suffix, a payee suffix or
  `PLLP`. Only a last word: `THE` inside a name begins its next part (`… COMPANY, THE ROCK GROUP`), so reading it as
  a follower, as `PAC` and `DBA` are, was not measured. It would move every name this moves, the filed `IND` rows
  below among them.

### How to re-run

Run it only when no pipeline step is running, as above.

```bash
# laptop: the script below, saved as payees2567.py
scp payees2567.py hetzner-01:~/fundlens-efd-backfill/payees2567.py
```

```bash
# VM, in tmux, in ~/fundlens-efd-backfill
py payees2567.py 2018=20261128T045110Z 2016=20261128T183350Z > payees2567.txt; wc -l payees2567.txt
```

Its sections are NEU-2566's, A to I, and **J** is this ticket's named firms.

```python
"""NEU-2567's candidates for the payee classifier, each measured on the names only it moves (as
payee-names-2018.md section D measured NEU-2541's suffixes), on one or more builds' silver.
Reads silver only; writes nothing. `payees2567.py <cycle>=<build> [<cycle>=<build> ...]`.

The baseline is NEU-2566's payee rule, copied here so the script measures the same thing on any
deployed code. A candidate is kept when, over every cycle given, filed organization dollars are at
least 98% of the filed dollars it moves (or it moves no filed person dollar at all)."""

import re
import sys

from duckdb.func import FunctionNullHandling

from fundlens import paths
from fundlens.load import gold
from fundlens.r2 import R2
from fundlens.resolve import normalize
from fundlens.settings import get_settings
from fundlens.transform import runner

STRICT = normalize.STRICT_LEGAL_SUFFIXES
# NEU-2566's payee suffixes and followers, as merged in 2e0ef13.
BASE_SUFFIXES = frozenset(
    {"PC", "PA", "NA", "PAC", "PLC", "CO", "COMPANY", "ASSOCIATES", "GROUP", "LP", "LNC", "LLN",
     "ICN", "LLCQ", "LLX", "LL", "LIC"}
)
FOLLOWERS = frozenset({"PAC", "DBA"})


def tokens_of(raw):
    """NEU-2566's payee tokenizer: a comma-split N,A at the end is NA, and CO fused to a strict
    legal suffix at the end is CO and that suffix."""
    tokens = normalize._name_tokens(raw)  # pyright: ignore
    if len(tokens) >= 3 and tokens[-2:] == ["N", "A"] and re.search(r"[^A-Z0-9]N\s*,\s*A\W*$", raw.upper()):
        tokens[-2:] = ["NA"]
    if tokens and tokens[-1].startswith("CO") and tokens[-1][2:] in STRICT:
        tokens[-1:] = ["CO", tokens[-1][2:]]
    return tokens


def ends(tokens):
    """The words a payee suffix is read at: the last, and each before a PAC or DBA."""
    out = [tokens[-1]] if tokens else []
    out += [tokens[i - 1] for i in range(1, len(tokens)) if tokens[i] in FOLLOWERS]
    return out


def base_suffix(raw):
    if raw is None:
        return None
    for end in ends(tokens_of(raw)):
        if end in STRICT or end in BASE_SUFFIXES:
            return end
    return None


def candidate(raw):
    """The one candidate that makes `raw` a firm's where the baseline does not, or None: PLLP at an
    end ('LOCKRIDGE, GRINDAL, NAUEN, P.L.L.P.'); then a trailing THE whose word before is a strict
    legal suffix, a payee suffix or PLLP ('SAHL COMPANY, THE')."""
    if raw is None:
        return None
    tokens = tokens_of(raw)
    if "PLLP" in ends(tokens):
        return "PLLP"
    if len(tokens) >= 3 and tokens[-1] == "THE":
        before = tokens[-2]
        if before in STRICT or before in BASE_SUFFIXES or before == "PLLP":
            return "THE"
    return None


pairs = [arg.split("=") for arg in sys.argv[1:]]
if not pairs:
    sys.exit("usage: payees2567.py <cycle>=<build> [...]")
settings = get_settings()
store = R2.from_settings(settings)


def parquet(cycle, build):
    prefix = paths.silver_partition("operating_expenditure", cycle, build)
    keys = [key for key in store.list_keys(prefix + "/") if key.endswith(".parquet")]
    if not keys:
        return None
    for key in keys:
        local = paths.local_path(settings.data_dir, key)
        if not local.exists():
            store.download_to(key, local)
    files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
    return f"read_parquet({runner.literal(files)}, hive_partitioning = false)"


con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
normalize.register(con)
for name, fn in (("base_suffix", base_suffix), ("candidate", candidate)):
    con.create_function(  # pyright: ignore
        name, fn, ["VARCHAR"], "VARCHAR", null_handling=FunctionNullHandling.SPECIAL
    )

selects = []
for cycle_s, build in pairs:
    source = parquet(int(cycle_s), build)
    if source is None:
        print(f"{cycle_s} build {build}: no operating_expenditure silver; not measured")
        continue
    print(f"{cycle_s} build {build}: measured")
    selects.append(
        f"SELECT {int(cycle_s)} AS cycle, payee_key, payee_name, entity_type, amount FROM {source}"
        " WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind"
    )
if not selects:
    sys.exit("nothing to measure")
con.execute("CREATE TEMP TABLE oe AS " + " UNION ALL ".join(selects))
con.execute(
    "CREATE TEMP TABLE cls AS SELECT payee_name,"
    " is_organization_name(payee_name) OR base_suffix(payee_name) IS NOT NULL AS base_org,"
    " candidate(payee_name) AS cand FROM (SELECT DISTINCT payee_name FROM oe)"
)
# The copied baseline is the deployed rule: a name they read differently is reported.
mismatch = con.execute(
    "SELECT count(*) FROM cls WHERE base_org <> is_payee_organization_name(payee_name)"
).fetchone()[0]  # pyright: ignore
print(f"baseline against the deployed is_payee_organization_name: {mismatch} names differ")
# A candidate counts only on names the baseline reads as a person's.
con.execute("UPDATE cls SET cand = NULL WHERE base_org")
con.execute(
    "CREATE TEMP TABLE r AS SELECT oe.*, cls.base_org, cls.cand,"
    " entity_type IN ('IND', 'CAN') AS person_tp FROM oe JOIN cls USING (payee_name)"
)

print("\nA. Payee dollars by cycle, ENTITY_TP filed or blank")
con.sql(
    "SELECT cycle, entity_type IS NOT NULL AS filed, count(*) AS rows, sum(amount) AS amount,"
    " round(100 * sum(amount) / sum(sum(amount)) OVER (PARTITION BY cycle), 2) AS pct"
    " FROM r GROUP BY cycle, filed ORDER BY cycle, filed"
).show(max_rows=100)

D = (
    "count(*) FILTER (WHERE person_tp) AS filed_person_rows,"
    " coalesce(sum(amount) FILTER (WHERE person_tp), 0) AS filed_person_dollars,"
    " count(*) FILTER (WHERE NOT person_tp) AS filed_org_rows,"
    " coalesce(sum(amount) FILTER (WHERE NOT person_tp), 0) AS filed_org_dollars,"
    " round(100 * filed_org_dollars / nullif(filed_org_dollars + filed_person_dollars, 0), 2) AS org_pct,"
    " count(*) FILTER (WHERE entity_type IS NULL) AS blank_rows,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL), 0) AS blank_dollars"
)
print("\nD. Each candidate, on the names only it moves, by cycle")
con.sql(
    f"SELECT cand, cycle, {D} FROM r WHERE cand IS NOT NULL GROUP BY ALL ORDER BY cand, cycle"
).show(max_rows=100, max_width=300)
print("\nD'. Each candidate over every cycle given, and whether it is kept (org_pct >= 98, or no filed person $)")
con.execute(
    f"CREATE TEMP TABLE d AS SELECT cand, {D} FROM r WHERE cand IS NOT NULL GROUP BY cand"
)
con.execute(
    "CREATE TEMP TABLE kept AS SELECT cand FROM d WHERE filed_person_dollars = 0 OR org_pct >= 98"
)
con.sql(
    "SELECT d.*, cand IN (SELECT cand FROM kept) AS kept FROM d ORDER BY blank_dollars DESC, cand"
).show(max_rows=100, max_width=300)
for cand in ("PLLP", "THE"):
    if not con.execute("SELECT count(*) FROM d WHERE cand = ?", [cand]).fetchone()[0]:  # pyright: ignore
        print(f"   {cand}: moves no name in these builds")

con.execute(
    "CREATE TEMP TABLE r2 AS SELECT *, base_org OR cand IS NOT NULL AS all_org,"
    " base_org OR coalesce(cand IN (SELECT cand FROM kept), false) AS kept_org FROM r"
)

print("\nC. Filed rows, by cycle: each rule against ENTITY_TP (gate on 2018: persons <= 1.00, organizations <= 0.37)")
con.sql(
    "SELECT cycle, rule, round(100 * coalesce(sum(amount) FILTER (WHERE org AND person_tp), 0) / sum(amount) FILTER (WHERE person_tp), 2)"
    " AS persons_read_as_organizations, round(100 * coalesce(sum(amount) FILTER (WHERE NOT org AND NOT person_tp), 0)"
    " / sum(amount) FILTER (WHERE NOT person_tp), 2) AS organizations_read_as_persons"
    " FROM (SELECT cycle, amount, person_tp, unnest(['1 NEU-2566', '2 + every candidate', '3 + kept']) AS rule,"
    " unnest([base_org, all_org, kept_org]) AS org FROM r2 WHERE entity_type IS NOT NULL) GROUP BY ALL ORDER BY ALL"
).show(max_rows=100)

print("\nE. Every filed IND/CAN name a candidate moves, the 40 largest (by eye: what it misreads)")
con.sql(
    "SELECT cand, cycle, payee_name, entity_type, count(*) AS rows, sum(amount) AS amount FROM r2"
    " WHERE cand IS NOT NULL AND person_tp GROUP BY ALL ORDER BY amount DESC, payee_name LIMIT 40"
).show(max_rows=100, max_width=300)

print("\nE'. The 40 largest blank-type names a candidate moves (by eye: no person)")
con.sql(
    "SELECT cand, cycle, payee_name, count(*) AS rows, sum(amount) AS amount FROM r2"
    " WHERE cand IS NOT NULL AND entity_type IS NULL GROUP BY ALL ORDER BY amount DESC, payee_name LIMIT 40"
).show(max_rows=100, max_width=300)

# The page rule (spec §5.4) per cycle, on that cycle's dollars alone, as payshare.py weighs it.
con.execute("CREATE TEMP TABLE no_page AS SELECT unnest($1::VARCHAR[]) AS payee_key", [gold.payee_no_page()])
con.execute(
    "CREATE TEMP TABLE k AS SELECT cycle, payee_key, arg_max(payee_name, amount) AS name, sum(amount) AS total,"
    " coalesce(sum(amount) FILTER (WHERE person_tp OR (entity_type IS NULL AND NOT base_org)), 0) AS base_p,"
    " coalesce(sum(amount) FILTER (WHERE person_tp OR (entity_type IS NULL AND NOT kept_org)), 0) AS kept_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND NOT base_org), 0) AS base_blank_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND NOT kept_org), 0) AS kept_blank_p,"
    " any_value(cand) FILTER (WHERE entity_type IS NULL AND kept_org AND NOT base_org) AS cand,"
    " base_p > 0.5 * total AND base_p > 0 AS base_loses, kept_p > 0.5 * total AND kept_p > 0 AS kept_loses"
    " FROM r2 ANTI JOIN no_page USING (payee_key) GROUP BY cycle, payee_key"
)

print("\nF. Keys with blank-type rows read as a person's, and how many lose their page, by cycle")
con.sql(
    "SELECT cycle, 'NEU-2566' AS rule, count(*) FILTER (WHERE base_blank_p > 0) AS keys, sum(base_blank_p) AS blank_person_dollars,"
    " count(*) FILTER (WHERE base_blank_p > 0 AND base_loses) AS lose_page FROM k GROUP BY cycle"
    " UNION ALL SELECT cycle, '+ kept', count(*) FILTER (WHERE kept_blank_p > 0), sum(kept_blank_p),"
    " count(*) FILTER (WHERE kept_blank_p > 0 AND kept_loses) FROM k GROUP BY cycle ORDER BY ALL"
).show(max_rows=100)

print("\nG. With the kept candidates: the 25 largest keys per cycle with blank-type rows read as a person's")
con.sql(
    "SELECT cycle, payee_key, name, kept_blank_p AS blank_person, total, kept_loses AS loses_page, base_loses AS lost_before"
    " FROM (SELECT *, row_number() OVER (PARTITION BY cycle ORDER BY kept_blank_p DESC, payee_key) AS n FROM k WHERE kept_blank_p > 0)"
    " WHERE n <= 25 ORDER BY cycle, n"
).show(max_rows=100, max_width=300)

print("\nH. The 25 largest keys per cycle the kept candidates give a page back")
con.sql(
    "SELECT cycle, payee_key, name, cand, total FROM k WHERE base_loses AND NOT kept_loses"
    " ORDER BY cycle, total DESC, payee_key"
).show(max_rows=60, max_width=300)

print("\nI. Pages the kept candidates give back and take away, by cycle")
con.sql(
    "SELECT cycle, count(*) FILTER (WHERE base_loses AND NOT kept_loses) AS pages_given_back,"
    " sum(total) FILTER (WHERE base_loses AND NOT kept_loses) AS their_dollars,"
    " count(*) FILTER (WHERE kept_loses AND NOT base_loses) AS pages_taken FROM k GROUP BY cycle ORDER BY cycle"
).show(max_rows=100)

print("\nJ. NEU-2567's named firms: loses_page before and with the kept candidates")
con.sql(
    "SELECT cycle, payee_key, name, total, base_loses, kept_loses, cand FROM k WHERE"
    " name LIKE 'LOCKRIDGE%GRINDAL%' OR name LIKE 'SAHL COMPANY%' OR name LIKE 'WELL & LIGHTHOUSE%'"
    " ORDER BY cycle, total DESC"
).show(max_rows=100, max_width=300)
```

### Results

Each candidate over the names only it moves, 2018 and 2016 (section D'):

| Candidate | Filed person $ | Filed organization $ | Organization share | Blank $ | Kept |
| --- | --- | --- | --- | --- | --- |
| `PLLP` | 0 | 0 | — | 31,314 | yes |
| trailing `THE` | 4,728 | 28,658 | 85.84% | 22,500 | no |

`PLLP` moves one name, `LOCKRIDGE, GRINDAL, NAUEN, P.L.L.P.` (2016, three blank-type rows), and no filed row in either
cycle. A trailing `THE` moves, in 2016, `SAHL COMPANY, THE`'s two blank-type rows and $13,350 of filed organization
rows; in 2018, $15,308 of filed organization rows and filed `IND` rows holding $4,728: `KEENAN GROUP INC, THE`
($4,171), `KEENAN GROUP, THE` and `BUCKEYE STAR, LLC, THE` (section E). Organization dollars are 85.84% of the filed
dollars it moves, under the 98% bar. By eye those `IND` rows are firms whose filers typed `IND`, but the bar takes
`ENTITY_TP` as filed, so `THE` is out, as `CPA` was.

On filed rows (section C), the gate holds unchanged: 2018 0.70% of person dollars read as an organization's and 0.29%
of organization dollars as a person's, with or without either candidate; 2016 1.59% and 0.35%.

**Pages, on each cycle's dollars alone** (sections F, I): `PLLP` gives 2016's `LOCKRIDGE GRINDAL NAUEN PLLP` its page
back ($33,189) and takes none, in either cycle. 2018 is unchanged: its Lockridge keys have no blank-type person rows.
`SAHL COMPANY THE` ($22,500) still loses its page; the firm's other 2016 key, `SAHL` ($27,877), keeps one. Section J,
with the kept candidate: `LOCKRIDGE GRINDAL NAUEN PLLP`, 2016, $33,188.98, `base_loses` true, `kept_loses` false,
`PLLP`. That reads the silver built before the change; a 2016 transform built with it is checked with `payshare.py`
once it is built.

**What it leaves** (section G): 2016's 25 largest keys with blank-type person rows that lose their page are people
(`GUASTELLA, COURTNEY`, `BLACKWELL, PAMELA,`, `PHILLIPS, TIM,, MR.,`, `SEMINARY, DEBORAH,`), names with no suffix
(`BB&T FINANCIAL, FSB`, `GELMAN, ROSENBERG & FREEDMAN`, `FAIRBANK, MASLIN AND MAULLIN`, `DEMOCRATIC PARTY, IDAHO,`,
`THE RITZ-CARLTON, AMELIA ISLAND`), `SAHL COMPANY, THE`, and `WELL & LIGHTHOUSE,;;C` ($60,000), a mangled `LLC` read
as a lone `C`, which is a middle initial in people's names (`JONES, JUSTIN C`). That key splits from the firm's own,
`WELL LIGHTHOUSE` ($8.27M), which keeps its page.

## NEU-2570: a split P C, a trailing THE, and a legal form inside the name

Measured for [NEU-2570](https://linear.app/neuroticsasquatch/issue/NEU-2570). NEU-2180's backfill gate on 2012 found
`SCRP MEDIA, INC. MEDIA` ($15,959,566) and smaller firms losing their page: their legal form sits inside the name,
is split by a space (`P. C.`), or comes before an inverted `THE`. This measures three candidates as NEU-2566's and
NEU-2567's sections did, with NEU-2567's rule as the baseline and the same bar: filed organization dollars at least
98% of the filed dollars a candidate moves, or no filed person's dollar at all. Over four cycles: NEU-2567 measured
the trailing `THE` on 2018 and 2016 alone and left it out at 85.84%.

| What | Value |
| --- | --- |
| Run | 2026-11-29, by hand over SSH on `music-box-dancer`; output in `~/fundlens-efd-backfill/payees2570.txt` |
| Silver | NEU-2180's backfill builds: 2018 `20261128T045110Z`, 2016 `20261128T183350Z`, 2014 `20261128T204719Z`, 2012 `20261128T215635Z` |
| Code | `main` at `80a7b6b`. The script carries its own copy of NEU-2567's rule as the baseline (0 names read differently from the deployed one) |

The candidates, checked in this order, so each name counts for the first that moves it:

- **`P C`** as the last two words, read as `PC`.
- **A trailing `THE`**: the word before it is read as the suffix when it is a strict legal suffix or a payee suffix.
- **A strict legal suffix at any word but the last** (`MID`): `INC`, `LLC`, `CORP`, `LTD`, `LLP`, `PLLC`,
  `INCORPORATED`, `CORPORATION`, `LIMITED`.

### How to re-run

Run it only when no pipeline step is running, as above.

```bash
# laptop: the script below, saved as payees2570.py
scp payees2570.py hetzner-01:~/fundlens-efd-backfill/payees2570.py
```

```bash
# VM, in tmux, in ~/fundlens-efd-backfill
py payees2570.py 2018=20261128T045110Z 2016=20261128T183350Z 2014=20261128T204719Z 2012=20261128T215635Z > payees2570.txt
```

Its sections are NEU-2566's, A to I, and **J** is this ticket's named firms.

```python
"""NEU-2570's candidates for the payee classifier, each measured on the names only it moves (as
payee-names-2018.md section D measured NEU-2541's suffixes), on one or more builds' silver.
Reads silver only; writes nothing. `payees2570.py <cycle>=<build> [<cycle>=<build> ...]`.

The baseline is NEU-2567's payee rule, copied here so the script measures the same thing on any
deployed code. A candidate is kept when, over every cycle given, filed organization dollars are at
least 98% of the filed dollars it moves (or it moves no filed person dollar at all)."""

import re
import sys

from duckdb.func import FunctionNullHandling

from fundlens import paths
from fundlens.load import gold
from fundlens.r2 import R2
from fundlens.resolve import normalize
from fundlens.settings import get_settings
from fundlens.transform import runner

STRICT = normalize.STRICT_LEGAL_SUFFIXES
# NEU-2567's payee suffixes and followers, as merged in 83c916b.
BASE_SUFFIXES = frozenset(
    {"PC", "PA", "NA", "PAC", "PLC", "CO", "COMPANY", "ASSOCIATES", "GROUP", "LP", "LNC", "LLN",
     "ICN", "LLCQ", "LLX", "LL", "LIC", "PLLP"}
)
FOLLOWERS = frozenset({"PAC", "DBA"})


def tokens_of(raw):
    """NEU-2566's payee tokenizer: a comma-split N,A at the end is NA, and CO fused to a strict
    legal suffix at the end is CO and that suffix."""
    tokens = normalize._name_tokens(raw)  # pyright: ignore
    if len(tokens) >= 3 and tokens[-2:] == ["N", "A"] and re.search(r"[^A-Z0-9]N\s*,\s*A\W*$", raw.upper()):
        tokens[-2:] = ["NA"]
    if tokens and tokens[-1].startswith("CO") and tokens[-1][2:] in STRICT:
        tokens[-1:] = ["CO", tokens[-1][2:]]
    return tokens


def ends(tokens):
    """The words a payee suffix is read at: the last, and each before a PAC or DBA."""
    out = [tokens[-1]] if tokens else []
    out += [tokens[i - 1] for i in range(1, len(tokens)) if tokens[i] in FOLLOWERS]
    return out


def base_suffix(raw):
    if raw is None:
        return None
    for end in ends(tokens_of(raw)):
        if end in STRICT or end in BASE_SUFFIXES:
            return end
    return None


def candidate(raw):
    """The one candidate that makes `raw` a firm's where the baseline does not, or None, checked in
    this order: P and C as the last two words ('LATTIMORE BLACK MORGAN & CAIN, P. C.'); a
    trailing THE whose word before is a strict legal suffix or a payee suffix ('SAHL COMPANY,
    THE'); a strict legal suffix at any word but the last ('SCRP MEDIA, INC. MEDIA', '…, LLC -
    PHOENIX')."""
    if raw is None:
        return None
    tokens = tokens_of(raw)
    if len(tokens) >= 3 and tokens[-2:] == ["P", "C"]:
        return "P C"
    if len(tokens) >= 3 and tokens[-1] == "THE":
        before = tokens[-2]
        if before in STRICT or before in BASE_SUFFIXES:
            return "THE"
    if any(t in STRICT for t in tokens[:-1]):
        return "MID"
    return None

pairs = [arg.split("=") for arg in sys.argv[1:]]
if not pairs:
    sys.exit("usage: payees2570.py <cycle>=<build> [...]")
settings = get_settings()
store = R2.from_settings(settings)


def parquet(cycle, build):
    prefix = paths.silver_partition("operating_expenditure", cycle, build)
    keys = [key for key in store.list_keys(prefix + "/") if key.endswith(".parquet")]
    if not keys:
        return None
    for key in keys:
        local = paths.local_path(settings.data_dir, key)
        if not local.exists():
            store.download_to(key, local)
    files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
    return f"read_parquet({runner.literal(files)}, hive_partitioning = false)"


con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
normalize.register(con)
for name, fn in (("base_suffix", base_suffix), ("candidate", candidate)):
    con.create_function(  # pyright: ignore
        name, fn, ["VARCHAR"], "VARCHAR", null_handling=FunctionNullHandling.SPECIAL
    )

selects = []
for cycle_s, build in pairs:
    source = parquet(int(cycle_s), build)
    if source is None:
        print(f"{cycle_s} build {build}: no operating_expenditure silver; not measured")
        continue
    print(f"{cycle_s} build {build}: measured")
    selects.append(
        f"SELECT {int(cycle_s)} AS cycle, payee_key, payee_name, entity_type, amount FROM {source}"
        " WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind"
    )
if not selects:
    sys.exit("nothing to measure")
con.execute("CREATE TEMP TABLE oe AS " + " UNION ALL ".join(selects))
con.execute(
    "CREATE TEMP TABLE cls AS SELECT payee_name,"
    " is_organization_name(payee_name) OR base_suffix(payee_name) IS NOT NULL AS base_org,"
    " candidate(payee_name) AS cand FROM (SELECT DISTINCT payee_name FROM oe)"
)
# The copied baseline is the deployed rule: a name they read differently is reported.
mismatch = con.execute(
    "SELECT count(*) FROM cls WHERE base_org <> is_payee_organization_name(payee_name)"
).fetchone()[0]  # pyright: ignore
print(f"baseline against the deployed is_payee_organization_name: {mismatch} names differ")
# A candidate counts only on names the baseline reads as a person's.
con.execute("UPDATE cls SET cand = NULL WHERE base_org")
con.execute(
    "CREATE TEMP TABLE r AS SELECT oe.*, cls.base_org, cls.cand,"
    " entity_type IN ('IND', 'CAN') AS person_tp FROM oe JOIN cls USING (payee_name)"
)

print("\nA. Payee dollars by cycle, ENTITY_TP filed or blank")
con.sql(
    "SELECT cycle, entity_type IS NOT NULL AS filed, count(*) AS rows, sum(amount) AS amount,"
    " round(100 * sum(amount) / sum(sum(amount)) OVER (PARTITION BY cycle), 2) AS pct"
    " FROM r GROUP BY cycle, filed ORDER BY cycle, filed"
).show(max_rows=100)

D = (
    "count(*) FILTER (WHERE person_tp) AS filed_person_rows,"
    " coalesce(sum(amount) FILTER (WHERE person_tp), 0) AS filed_person_dollars,"
    " count(*) FILTER (WHERE NOT person_tp) AS filed_org_rows,"
    " coalesce(sum(amount) FILTER (WHERE NOT person_tp), 0) AS filed_org_dollars,"
    " round(100 * filed_org_dollars / nullif(filed_org_dollars + filed_person_dollars, 0), 2) AS org_pct,"
    " count(*) FILTER (WHERE entity_type IS NULL) AS blank_rows,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL), 0) AS blank_dollars"
)
print("\nD. Each candidate, on the names only it moves, by cycle")
con.sql(
    f"SELECT cand, cycle, {D} FROM r WHERE cand IS NOT NULL GROUP BY ALL ORDER BY cand, cycle"
).show(max_rows=100, max_width=300)
print("\nD'. Each candidate over every cycle given, and whether it is kept (org_pct >= 98, or no filed person $)")
con.execute(
    f"CREATE TEMP TABLE d AS SELECT cand, {D} FROM r WHERE cand IS NOT NULL GROUP BY cand"
)
con.execute(
    "CREATE TEMP TABLE kept AS SELECT cand FROM d WHERE filed_person_dollars = 0 OR org_pct >= 98"
)
con.sql(
    "SELECT d.*, cand IN (SELECT cand FROM kept) AS kept FROM d ORDER BY blank_dollars DESC, cand"
).show(max_rows=100, max_width=300)
for cand in ("P C", "MID", "THE"):
    if not con.execute("SELECT count(*) FROM d WHERE cand = ?", [cand]).fetchone()[0]:  # pyright: ignore
        print(f"   {cand}: moves no name in these builds")

con.execute(
    "CREATE TEMP TABLE r2 AS SELECT *, base_org OR cand IS NOT NULL AS all_org,"
    " base_org OR coalesce(cand IN (SELECT cand FROM kept), false) AS kept_org FROM r"
)

print("\nC. Filed rows, by cycle: each rule against ENTITY_TP (gate on 2018: persons <= 1.00, organizations <= 0.37)")
con.sql(
    "SELECT cycle, rule, round(100 * coalesce(sum(amount) FILTER (WHERE org AND person_tp), 0) / sum(amount) FILTER (WHERE person_tp), 2)"
    " AS persons_read_as_organizations, round(100 * coalesce(sum(amount) FILTER (WHERE NOT org AND NOT person_tp), 0)"
    " / sum(amount) FILTER (WHERE NOT person_tp), 2) AS organizations_read_as_persons"
    " FROM (SELECT cycle, amount, person_tp, unnest(['1 NEU-2567', '2 + every candidate', '3 + kept']) AS rule,"
    " unnest([base_org, all_org, kept_org]) AS org FROM r2 WHERE entity_type IS NOT NULL) GROUP BY ALL ORDER BY ALL"
).show(max_rows=100)

print("\nE. Every filed IND/CAN name a candidate moves, the 40 largest (by eye: what it misreads)")
con.sql(
    "SELECT cand, cycle, payee_name, entity_type, count(*) AS rows, sum(amount) AS amount FROM r2"
    " WHERE cand IS NOT NULL AND person_tp GROUP BY ALL ORDER BY amount DESC, payee_name LIMIT 40"
).show(max_rows=100, max_width=300)

print("\nE'. The 40 largest blank-type names a candidate moves (by eye: no person)")
con.sql(
    "SELECT cand, cycle, payee_name, count(*) AS rows, sum(amount) AS amount FROM r2"
    " WHERE cand IS NOT NULL AND entity_type IS NULL GROUP BY ALL ORDER BY amount DESC, payee_name LIMIT 40"
).show(max_rows=100, max_width=300)

# The page rule (spec §5.4) per cycle, on that cycle's dollars alone, as payshare.py weighs it.
con.execute("CREATE TEMP TABLE no_page AS SELECT unnest($1::VARCHAR[]) AS payee_key", [gold.payee_no_page()])
con.execute(
    "CREATE TEMP TABLE k AS SELECT cycle, payee_key, arg_max(payee_name, amount) AS name, sum(amount) AS total,"
    " coalesce(sum(amount) FILTER (WHERE person_tp OR (entity_type IS NULL AND NOT base_org)), 0) AS base_p,"
    " coalesce(sum(amount) FILTER (WHERE person_tp OR (entity_type IS NULL AND NOT kept_org)), 0) AS kept_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND NOT base_org), 0) AS base_blank_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND NOT kept_org), 0) AS kept_blank_p,"
    " any_value(cand) FILTER (WHERE entity_type IS NULL AND kept_org AND NOT base_org) AS cand,"
    " base_p > 0.5 * total AND base_p > 0 AS base_loses, kept_p > 0.5 * total AND kept_p > 0 AS kept_loses"
    " FROM r2 ANTI JOIN no_page USING (payee_key) GROUP BY cycle, payee_key"
)

print("\nF. Keys with blank-type rows read as a person's, and how many lose their page, by cycle")
con.sql(
    "SELECT cycle, 'NEU-2567' AS rule, count(*) FILTER (WHERE base_blank_p > 0) AS keys, sum(base_blank_p) AS blank_person_dollars,"
    " count(*) FILTER (WHERE base_blank_p > 0 AND base_loses) AS lose_page FROM k GROUP BY cycle"
    " UNION ALL SELECT cycle, '+ kept', count(*) FILTER (WHERE kept_blank_p > 0), sum(kept_blank_p),"
    " count(*) FILTER (WHERE kept_blank_p > 0 AND kept_loses) FROM k GROUP BY cycle ORDER BY ALL"
).show(max_rows=100)

print("\nG. With the kept candidates: the 25 largest keys per cycle with blank-type rows read as a person's")
con.sql(
    "SELECT cycle, payee_key, name, kept_blank_p AS blank_person, total, kept_loses AS loses_page, base_loses AS lost_before"
    " FROM (SELECT *, row_number() OVER (PARTITION BY cycle ORDER BY kept_blank_p DESC, payee_key) AS n FROM k WHERE kept_blank_p > 0)"
    " WHERE n <= 25 ORDER BY cycle, n"
).show(max_rows=100, max_width=300)

print("\nH. The 25 largest keys per cycle the kept candidates give a page back")
con.sql(
    "SELECT cycle, payee_key, name, cand, total FROM k WHERE base_loses AND NOT kept_loses"
    " ORDER BY cycle, total DESC, payee_key"
).show(max_rows=60, max_width=300)

print("\nI. Pages the kept candidates give back and take away, by cycle")
con.sql(
    "SELECT cycle, count(*) FILTER (WHERE base_loses AND NOT kept_loses) AS pages_given_back,"
    " sum(total) FILTER (WHERE base_loses AND NOT kept_loses) AS their_dollars,"
    " count(*) FILTER (WHERE kept_loses AND NOT base_loses) AS pages_taken FROM k GROUP BY cycle ORDER BY cycle"
).show(max_rows=100)

print("\nJ. NEU-2570's named firms: loses_page before and with the kept candidates")
con.sql(
    "SELECT cycle, payee_key, name, total, base_loses, kept_loses, cand FROM k WHERE"
    " name LIKE 'SCRP MEDIA%' OR name LIKE 'CAMELBACK AT 22ND%' OR name LIKE 'HOGE, FENTON%'"
    " OR name LIKE 'OVERFLOW COMMUNICATIONS%' OR name LIKE 'LINDA E%DANIEL%' OR name LIKE 'RB SQUARED%'"
    " OR name LIKE 'GORAT%' OR name LIKE 'LATTIMORE BLACK%' OR name LIKE 'WINDING CREEK%'"
    " OR name LIKE 'SAHL COMPANY%'"
    " ORDER BY cycle, total DESC"
).show(max_rows=100, max_width=300)
```

### Results

Each candidate over the names only it moves, 2012 to 2018 (section D'):

| Candidate | Filed person $ | Filed organization $ | Organization share | Blank $ | Kept |
| --- | --- | --- | --- | --- | --- |
| `P C` | 0 | 31,817 | 100% | 24,295 | yes |
| trailing `THE` | 4,828 | 294,484 | 98.39% | 602,590 | yes |
| `MID` | 2,073,661 | 14,688,721 | 87.63% | 16,706,914 | no |

The filed `IND` rows `THE` moves are 2018's `KEENAN GROUP INC, THE` and its spellings, firms whose filers typed
`IND`; 2014 and 2012 add $265,826 of filed organization rows ending in `…, THE`, which carry it over the bar.

`MID` fails the bar, though by eye every one of the 40 largest filed `IND` names it moves is a firm typed `IND`,
often with the name rotated: `INC, ON MESSAGE` ($1,123,897), `LLC, SNDC`, `CORPORATION, ARAMARK`, `PLLC, HARRIS
BEACH`, `INC., NGP VAN,` (section E). With it, 2018's filed persons read as organizations rise from 0.70% to 1.03%,
over NEU-2541's 1.00 gate. The bar takes `ENTITY_TP` as filed, so `MID` is out, as `CPA` and NEU-2567's `THE` were:
measuring it needs a hand-labelled sample of the filed `IND` rows it moves, not `ENTITY_TP`.

On filed rows (section C), with the kept candidates: 2018 0.70% and 0.29%, unchanged; 2016 1.59% and 0.35%; 2014
0.08% and 0.82% (0.83% before); 2012 0.33% and 0.54%.

**Pages, on each cycle's dollars alone** (sections F, I): the kept candidates give 6 keys their page back and take
none: 2012 3 ($32,690), 2014 2 ($691,695, `SAHL COMPANY, THE`'s $680,000 among them), 2016 1 ($22,500), 2018 none.
Section J: `SAHL COMPANY THE`, `WINDING CREEK GROUP INC THE` and `LATTIMORE BLACK MORGAN CAIN P C` keep their page in
every cycle they appear. `SCRP MEDIA INC MEDIA` ($15,959,566, 2012), `CAMELBACK AT 22ND LLC PHOENIX`, `HOGE FENTON
JONES APPEL INC TRUST ACCOUNT`, `OVERFLOW COMMUNICATIONS LLC BOOKS`, `LINDA E DANIEL AND ASSOCIATES INC ALEXANDRIA`,
`RB SQUARED LLC D B A PFCS` and `GORATS STEAKHOUSE INC C O CB RICHARD ELLIS MEGA` still lose theirs: only `MID`
reaches them. `SCRP MEDIA`'s other 2012 key, `SCRP MEDIA` ($91,958), keeps its page.

## NEU-2571: ASSOCIATES abbreviated

Measured for [NEU-2571](https://linear.app/neuroticsasquatch/issue/NEU-2571). NEU-2180's backfill gate on 2010 found
`GREER, MARGOLIS, MITCHELL, BURNS & ASSOC` losing its page at $14,952,180, the largest after `SCRP MEDIA`: `ASSOCIATES`
is a payee suffix, its abbreviation is not. This measures three candidate payee suffixes as the sections above did,
with NEU-2570's rule as the baseline and the same bar: filed organization dollars at least 98% of the filed dollars
a candidate moves, or no filed person's dollar at all.

| What | Value |
| --- | --- |
| Run | 2026-11-29, by hand over SSH on `music-box-dancer`; output in `~/fundlens-efd-backfill/payees2571.txt` |
| Silver | NEU-2180's backfill builds: 2018 `20261128T045110Z`, 2016 `20261128T183350Z`, 2014 `20261128T204719Z`, 2012 `20261128T215635Z`, 2010 `20261129T011704Z` |
| Code | `main` at `c2cf7fe`. The baseline is the deployed `is_payee_organization_name`, called as it is |

The candidates, each read where `payee_suffix` reads a suffix (the last word, the word before a trailing `THE`, a word
before `PAC` or `DBA`): `ASSOC`, `ASSOCS` and `ASSOCIATE`.

### How to re-run

Run it only when no pipeline step is running, as above.

```bash
# laptop: the script below, saved as payees2571.py
scp payees2571.py hetzner-01:~/fundlens-efd-backfill/payees2571.py
```

```bash
# VM, in tmux, in ~/fundlens-efd-backfill
py payees2571.py 2018=20261128T045110Z 2016=20261128T183350Z 2014=20261128T204719Z 2012=20261128T215635Z 2010=20261129T011704Z > payees2571.txt
```

Its sections are NEU-2570's, without A and G, and **J** is this ticket's named firms.

```python
"""NEU-2571's candidates for the payee classifier, ASSOC, ASSOCS and ASSOCIATE as payee suffixes,
each measured on the names only it moves (as payee-names-2018.md's NEU-2566-2570 sections did), on
one or more builds' silver. Reads silver only; writes nothing.
`payees2571.py <cycle>=<build> [<cycle>=<build> ...]`.

The baseline is the deployed payee rule, NEU-2570's (`c2cf7fe`), called as it is. A candidate is
kept when, over every cycle given, filed organization dollars are at least 98% of the filed dollars
it moves (or it moves no filed person dollar at all)."""

import sys

from duckdb.func import FunctionNullHandling

from fundlens import paths
from fundlens.load import gold
from fundlens.r2 import R2
from fundlens.resolve import normalize
from fundlens.settings import get_settings
from fundlens.transform import runner

CANDIDATES = ("ASSOC", "ASSOCS", "ASSOCIATE")
FOLLOWERS = frozenset({"PAC", "DBA"})


def candidate(raw):
    """The candidate suffix that makes `raw` a firm's, read where `payee_suffix` reads a suffix:
    the last word, the word before a trailing THE, and each word before a PAC or DBA."""
    if raw is None:
        return None
    tokens = normalize._payee_name_tokens(raw)  # pyright: ignore
    ends = [tokens[-1]] if tokens else []
    if len(tokens) >= 3 and tokens[-1] == "THE":
        ends.append(tokens[-2])
    ends += [tokens[i - 1] for i in range(1, len(tokens)) if tokens[i] in FOLLOWERS]
    for end in ends:
        if end in CANDIDATES:
            return end
    return None


pairs = [arg.split("=") for arg in sys.argv[1:]]
if not pairs:
    sys.exit("usage: payees2571.py <cycle>=<build> [...]")
settings = get_settings()
store = R2.from_settings(settings)


def parquet(cycle, build):
    prefix = paths.silver_partition("operating_expenditure", cycle, build)
    keys = [key for key in store.list_keys(prefix + "/") if key.endswith(".parquet")]
    if not keys:
        return None
    for key in keys:
        local = paths.local_path(settings.data_dir, key)
        if not local.exists():
            store.download_to(key, local)
    files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
    return f"read_parquet({runner.literal(files)}, hive_partitioning = false)"


con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
normalize.register(con)
con.create_function(  # pyright: ignore
    "candidate", candidate, ["VARCHAR"], "VARCHAR", null_handling=FunctionNullHandling.SPECIAL
)

selects = []
for cycle_s, build in pairs:
    source = parquet(int(cycle_s), build)
    if source is None:
        print(f"{cycle_s} build {build}: no operating_expenditure silver; not measured")
        continue
    print(f"{cycle_s} build {build}: measured")
    selects.append(
        f"SELECT {int(cycle_s)} AS cycle, payee_key, payee_name, entity_type, amount FROM {source}"
        " WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind"
    )
if not selects:
    sys.exit("nothing to measure")
con.execute("CREATE TEMP TABLE oe AS " + " UNION ALL ".join(selects))
con.execute(
    "CREATE TEMP TABLE cls AS SELECT payee_name,"
    " is_payee_organization_name(payee_name) AS base_org,"
    " candidate(payee_name) AS cand FROM (SELECT DISTINCT payee_name FROM oe)"
)
# A candidate counts only on names the baseline reads as a person's.
con.execute("UPDATE cls SET cand = NULL WHERE base_org")
con.execute(
    "CREATE TEMP TABLE r AS SELECT oe.*, cls.base_org, cls.cand,"
    " entity_type IN ('IND', 'CAN') AS person_tp FROM oe JOIN cls USING (payee_name)"
)

D = (
    "count(*) FILTER (WHERE person_tp) AS filed_person_rows,"
    " coalesce(sum(amount) FILTER (WHERE person_tp), 0) AS filed_person_dollars,"
    " count(*) FILTER (WHERE NOT person_tp) AS filed_org_rows,"
    " coalesce(sum(amount) FILTER (WHERE NOT person_tp), 0) AS filed_org_dollars,"
    " round(100 * filed_org_dollars / nullif(filed_org_dollars + filed_person_dollars, 0), 2) AS org_pct,"
    " count(*) FILTER (WHERE entity_type IS NULL) AS blank_rows,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL), 0) AS blank_dollars"
)
print("\nD. Each candidate, on the names only it moves, by cycle")
con.sql(
    f"SELECT cand, cycle, {D} FROM r WHERE cand IS NOT NULL GROUP BY ALL ORDER BY cand, cycle"
).show(max_rows=100, max_width=300)
print("\nD'. Each candidate over every cycle given, and whether it is kept (org_pct >= 98, or no filed person $)")
con.execute(
    f"CREATE TEMP TABLE d AS SELECT cand, {D} FROM r WHERE cand IS NOT NULL GROUP BY cand"
)
con.execute(
    "CREATE TEMP TABLE kept AS SELECT cand FROM d WHERE filed_person_dollars = 0 OR org_pct >= 98"
)
con.sql(
    "SELECT d.*, cand IN (SELECT cand FROM kept) AS kept FROM d ORDER BY blank_dollars DESC, cand"
).show(max_rows=100, max_width=300)
for cand in CANDIDATES:
    if not con.execute("SELECT count(*) FROM d WHERE cand = ?", [cand]).fetchone()[0]:  # pyright: ignore
        print(f"   {cand}: moves no name in these builds")

con.execute(
    "CREATE TEMP TABLE r2 AS SELECT *, base_org OR cand IS NOT NULL AS all_org,"
    " base_org OR coalesce(cand IN (SELECT cand FROM kept), false) AS kept_org FROM r"
)

print("\nC. Filed rows, by cycle: each rule against ENTITY_TP (gate on 2018: persons <= 1.00, organizations <= 0.37)")
con.sql(
    "SELECT cycle, rule, round(100 * coalesce(sum(amount) FILTER (WHERE org AND person_tp), 0) / sum(amount) FILTER (WHERE person_tp), 2)"
    " AS persons_read_as_organizations, round(100 * coalesce(sum(amount) FILTER (WHERE NOT org AND NOT person_tp), 0)"
    " / sum(amount) FILTER (WHERE NOT person_tp), 2) AS organizations_read_as_persons"
    " FROM (SELECT cycle, amount, person_tp, unnest(['1 NEU-2570', '2 + every candidate', '3 + kept']) AS rule,"
    " unnest([base_org, all_org, kept_org]) AS org FROM r2 WHERE entity_type IS NOT NULL) GROUP BY ALL ORDER BY ALL"
).show(max_rows=100)

print("\nE. Every filed IND/CAN name a candidate moves, the 40 largest (by eye: what it misreads)")
con.sql(
    "SELECT cand, cycle, payee_name, entity_type, count(*) AS rows, sum(amount) AS amount FROM r2"
    " WHERE cand IS NOT NULL AND person_tp GROUP BY ALL ORDER BY amount DESC, payee_name LIMIT 40"
).show(max_rows=100, max_width=300)

print("\nE'. The 40 largest blank-type names a candidate moves (by eye: no person)")
con.sql(
    "SELECT cand, cycle, payee_name, count(*) AS rows, sum(amount) AS amount FROM r2"
    " WHERE cand IS NOT NULL AND entity_type IS NULL GROUP BY ALL ORDER BY amount DESC, payee_name LIMIT 40"
).show(max_rows=100, max_width=300)

# The page rule (spec §5.4) per cycle, on that cycle's dollars alone, as payshare.py weighs it.
con.execute("CREATE TEMP TABLE no_page AS SELECT unnest($1::VARCHAR[]) AS payee_key", [gold.payee_no_page()])
con.execute(
    "CREATE TEMP TABLE k AS SELECT cycle, payee_key, arg_max(payee_name, amount) AS name, sum(amount) AS total,"
    " coalesce(sum(amount) FILTER (WHERE person_tp OR (entity_type IS NULL AND NOT base_org)), 0) AS base_p,"
    " coalesce(sum(amount) FILTER (WHERE person_tp OR (entity_type IS NULL AND NOT kept_org)), 0) AS kept_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND NOT base_org), 0) AS base_blank_p,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NULL AND NOT kept_org), 0) AS kept_blank_p,"
    " any_value(cand) FILTER (WHERE entity_type IS NULL AND kept_org AND NOT base_org) AS cand,"
    " base_p > 0.5 * total AND base_p > 0 AS base_loses, kept_p > 0.5 * total AND kept_p > 0 AS kept_loses"
    " FROM r2 ANTI JOIN no_page USING (payee_key) GROUP BY cycle, payee_key"
)

print("\nF. Keys with blank-type rows read as a person's, and how many lose their page, by cycle")
con.sql(
    "SELECT cycle, 'NEU-2570' AS rule, count(*) FILTER (WHERE base_blank_p > 0) AS keys, sum(base_blank_p) AS blank_person_dollars,"
    " count(*) FILTER (WHERE base_blank_p > 0 AND base_loses) AS lose_page FROM k GROUP BY cycle"
    " UNION ALL SELECT cycle, '+ kept', count(*) FILTER (WHERE kept_blank_p > 0), sum(kept_blank_p),"
    " count(*) FILTER (WHERE kept_blank_p > 0 AND kept_loses) FROM k GROUP BY cycle ORDER BY ALL"
).show(max_rows=100)

print("\nH. The keys the kept candidates give a page back, by cycle")
con.sql(
    "SELECT cycle, payee_key, name, cand, total FROM k WHERE base_loses AND NOT kept_loses"
    " ORDER BY cycle, total DESC, payee_key"
).show(max_rows=80, max_width=300)

print("\nI. Pages the kept candidates give back and take away, by cycle")
con.sql(
    "SELECT cycle, count(*) FILTER (WHERE base_loses AND NOT kept_loses) AS pages_given_back,"
    " sum(total) FILTER (WHERE base_loses AND NOT kept_loses) AS their_dollars,"
    " count(*) FILTER (WHERE kept_loses AND NOT base_loses) AS pages_taken FROM k GROUP BY cycle ORDER BY cycle"
).show(max_rows=100)

print("\nJ. NEU-2571's named firms: loses_page before and with the kept candidates")
con.sql(
    "SELECT cycle, payee_key, name, total, base_loses, kept_loses, cand FROM k WHERE"
    " name LIKE 'GREER%MARGOLIS%' OR name LIKE 'FABRIZIO%MCLAUGHLIN%'"
    " ORDER BY cycle, total DESC"
).show(max_rows=100, max_width=300)
```

### Results

Each candidate over the names only it moves, 2010 to 2018 (section D'):

| Candidate | Filed person $ | Filed organization $ | Organization share | Blank $ | Kept |
| --- | --- | --- | --- | --- | --- |
| `ASSOC` | 800 | 2,103,677 | 99.96% | 15,081,613 | yes |
| `ASSOCS` | 0 | 25,750 | 100% | 0 | yes |
| `ASSOCIATE` | 0 | 0 | — | 0 | no: it moves no name |

The two filed `IND` rows `ASSOC` moves are associations typed `IND`: `OF MORRIS AND ESSEX, INC., MENTAL HEALTH ASSOC.`
($500, 2018) and `REPUBLICAN NATL HISP, ASSOC.` ($300, 2010) (section E). The blank-type names it moves are all firms
(section E'): `GREER, MARGOLIS, MITCHELL, BURNS & ASSOC`, `FABRIZIO, MCLAUGHLIN & ASSOC.`, `FAIRBANK, MASLIN, MAULLIN
& ASSOC`, `O'DONNELL & ASSOC,`, `TALON COMPUTER ASSOC,`, `COBB, DOEFLRE & ASSOC`.

On filed rows (section C), with the kept candidates: 2018 0.70% and 0.28% (0.29% before); 2016 1.59% and 0.34%; 2014
0.08% and 0.82%; 2012 0.33% and 0.51%; 2010 0.34% and 1.22%. No figure of persons read as organizations moves.

**Pages, on each cycle's dollars alone** (sections F, H, I): the kept candidates give 5 keys their page back
($15,056,885) and take none: 2010 2 (`GREER MARGOLIS MITCHELL BURNS ASSOC` $14,952,180, `FABRIZIO MCLAUGHLIN ASSOC`
$75,000), 2014 1 (`FABRIZIO MCLAUGHLIN ASSOC` $28,850), 2016 2 ($855), 2012 and 2018 none. Section J: the firm's
other 2010 key, `GREER MARGOLIS MITCHELL BURNS` ($15,593, written with no suffix), still loses its page.

## NEU-2580: a strict legal suffix outranks a filed IND, and 2004's untyped people

Measured for [NEU-2580](https://linear.app/neuroticsasquatch/issue/NEU-2580). NEU-2180's gate on 2004 gave
`persons_read_as_organizations` 21.33, against the bar of 5.00. Without one filer the figure is 4.83: the RNC
(`C00003418`) typed 37,720 of its 2004 spending rows `IND` ($70.0M). The classifier reads 14,519 of them ($46.7M) as a
firm's: firms (`CCA`, `CAPTEL`, `CENTRUM GBF LLC`) and staff paid under a bare surname (`SHEA`). The rule takes a
filed type as written, so 841 of those keys ($8.8M of the rows) had no page.

Two parts are measured here:

1. **A strict legal suffix outranks a filed `IND` or `CAN`.** A row whose name's last word is in
   `STRICT_LEGAL_SUFFIXES` is an organization's, whatever its type. `ENTITY_TP` is what it overrides, so it cannot be
   the truth. The bar is read by eye: no person among the largest names it moves. It is also checked against other
   filers: the share of moved dollars on keys another filer typed as an organization.
2. **People written `FIRST LAST` on 2004's untyped rows.** The classifier reads a name with no comma as a firm's, so
   such a person gets a page. A rule for them is measured first, then the list that replaces it.

| What | Value |
| --- | --- |
| Run | 2026-11-29, by hand over SSH on `music-box-dancer`; output in `~/fundlens-efd-backfill/p2580.txt` and `p2580c.txt` |
| Silver | every cycle's live build (`markers/live.json`) on 2026-11-29, 2004 `20261129T161346Z` |
| Code | `main` at `ba7f450` |

### How to re-run

Run it only when no pipeline step is running, as above. The scripts read the `pipeline` container's local silver,
downloading what is missing, so allow a few GB of `/data/fundlens`.

```bash
# laptop: the scripts below, saved under these names
scp p2580.py p2580c.py p2004d.py p2580d.py p2580e.py split2580.py cand2004p.sql hetzner-01:~/fundlens-efd-backfill/
```

```bash
# VM, in tmux, in ~/fundlens-efd-backfill
py p2580.py > p2580.txt      # part 1
py p2580c.py > p2580c.txt    # part 2's rule, rejected
```

```bash
# VM, in tmux, in ~/fundlens-efd-backfill: part 2's list
P=$(fl pipeline)
docker exec -i "$P" python - < p2004d.py > blank2004.tsv
docker cp blank2004.tsv "$P":/tmp/blank2004.tsv
docker exec -i -w /tmp "$P" python - < p2580d.py > cand2004.tsv
docker cp cand2004.tsv "$P":/tmp/cand2004.tsv
docker exec -i -w /tmp "$P" python - < p2580e.py > flag2004.tsv
docker cp cand2004.tsv "$(fl fundlens-postgres)":/tmp/cand2004.tsv
pg -At -F"$(printf '\t')" < cand2004p.sql > cand2004p.tsv
python3 split2580.py         # read_rest.txt and read_biz.txt, numbered, to read by eye
```

```python
# p2580.py
"""NEU-2580 part 1: a strict legal suffix at the end of a payee's name outranks a filed IND or CAN.
Measured on every cycle's live operating_expenditure silver (markers/live.json). Reads silver
only; writes nothing. `p2580.py`."""

from duckdb.func import FunctionNullHandling

from fundlens import markers, paths
from fundlens.load import gold
from fundlens.r2 import R2
from fundlens.resolve import normalize
from fundlens.settings import get_settings
from fundlens.transform import runner

settings = get_settings()
store = R2.from_settings(settings)


def strict_end(raw):
    if raw is None:
        return False
    tokens = normalize._name_tokens(raw)  # pyright: ignore
    return bool(tokens) and tokens[-1] in normalize.STRICT_LEGAL_SUFFIXES


con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
con.create_function("strict_end", strict_end, ["VARCHAR"], "BOOLEAN", null_handling=FunctionNullHandling.SPECIAL)  # pyright: ignore

selects = []
for cycle, build in markers.read_live(store).items():
    prefix = paths.silver_partition("operating_expenditure", cycle, build)
    keys = [k for k in store.list_keys(prefix + "/") if k.endswith(".parquet")]
    if not keys:
        continue
    for key in keys:
        local = paths.local_path(settings.data_dir, key)
        if not local.exists():
            store.download_to(key, local)
    files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
    print(f"{cycle} build {build}: measured")
    selects.append(
        f"SELECT {cycle} AS cycle, committee_id, payee_key, payee_name, entity_type, payee_is_person, amount"
        f" FROM read_parquet({runner.literal(files)}, hive_partitioning = false)"
        " WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind"
    )
con.execute("CREATE TEMP TABLE oe AS " + " UNION ALL ".join(selects))
con.execute("CREATE TEMP TABLE nm AS SELECT payee_name, strict_end(payee_name) AS strict FROM (SELECT DISTINCT payee_name FROM oe)")
con.execute(
    "CREATE TEMP TABLE r AS SELECT oe.*, nm.strict, entity_type IN ('IND','CAN') AND nm.strict AS moved,"
    " payee_is_person AND NOT (entity_type IN ('IND','CAN') AND nm.strict) AS new_person FROM oe JOIN nm USING (payee_name)"
)
# A key's rows some other filer typed as an organization (any filled type but IND and CAN).
con.execute(
    "CREATE TEMP TABLE org_by AS SELECT DISTINCT payee_key, committee_id FROM r"
    " WHERE entity_type IS NOT NULL AND entity_type NOT IN ('IND','CAN')"
)
con.execute(
    "CREATE TEMP TABLE m AS SELECT r.*, EXISTS (SELECT 1 FROM org_by o WHERE o.payee_key = r.payee_key"
    " AND o.committee_id <> r.committee_id) AS org_elsewhere FROM r WHERE moved"
)

print("\nA. Filed IND/CAN dollars the rule moves, by cycle")
con.sql(
    "SELECT r.cycle, sum(amount) FILTER (WHERE entity_type IN ('IND','CAN')) AS filed_person_dollars,"
    " count(*) FILTER (WHERE moved) AS moved_rows, coalesce(sum(amount) FILTER (WHERE moved), 0) AS moved_dollars,"
    " round(100 * moved_dollars / filed_person_dollars, 2) AS moved_pct FROM r GROUP BY ALL ORDER BY 1"
).show(max_rows=50)
print("\nB. Moved dollars whose key another filer typed as an organization, by cycle")
con.sql(
    "SELECT cycle, count(*) AS rows, sum(amount) AS dollars, round(100 * sum(amount) FILTER (WHERE org_elsewhere) / sum(amount), 2)"
    " AS org_elsewhere_pct FROM m GROUP BY ALL ORDER BY 1"
).show(max_rows=50)
con.sql(
    "SELECT 'all cycles' AS cycles, count(*) AS rows, sum(amount) AS dollars, round(100 * sum(amount) FILTER (WHERE org_elsewhere)"
    " / sum(amount), 2) AS org_elsewhere_pct FROM m"
).show()
print("\nC. The 40 largest names it moves, all cycles (by eye: no person)")
con.sql(
    "SELECT payee_name, string_agg(DISTINCT entity_type, '/') AS typed, count(DISTINCT cycle) AS cycles, count(*) AS rows,"
    " sum(amount) AS amount, bool_or(org_elsewhere) AS org_elsewhere FROM m GROUP BY payee_name ORDER BY amount DESC LIMIT 40"
).show(max_rows=50, max_width=300)
print("\nD. The 40 largest names it moves whose key no other filer typed as an organization (by eye: no person)")
con.sql(
    "SELECT payee_name, string_agg(DISTINCT entity_type, '/') AS typed, count(DISTINCT cycle) AS cycles, count(*) AS rows,"
    " sum(amount) AS amount FROM m WHERE NOT org_elsewhere GROUP BY payee_name ORDER BY amount DESC LIMIT 40"
).show(max_rows=50, max_width=300)
print("\nD'. Moved names with a comma before the suffix's part that read like 'LAST, FIRST ... LLC' (by eye)")
con.sql(
    "SELECT payee_name, string_agg(DISTINCT entity_type, '/') AS typed, count(*) AS rows, sum(amount) AS amount FROM m"
    " WHERE NOT org_elsewhere AND payee_name LIKE '%,%' GROUP BY payee_name ORDER BY amount DESC LIMIT 25"
).show(max_rows=50, max_width=300)

# The page rule (spec §5.4) over every cycle, as gold weighs it.
con.execute("CREATE TEMP TABLE no_page AS SELECT unnest($1::VARCHAR[]) AS payee_key", [gold.payee_no_page()])
con.execute(
    "CREATE TEMP TABLE k AS SELECT payee_key, arg_max(payee_name, amount) AS name, sum(amount) AS total,"
    " coalesce(sum(amount) FILTER (WHERE payee_is_person), 0) AS base_p, coalesce(sum(amount) FILTER (WHERE new_person), 0) AS new_p,"
    " base_p > 0.5 * total AND base_p > 0 AS base_loses, new_p > 0.5 * total AND new_p > 0 AS new_loses,"
    " string_agg(DISTINCT cycle::VARCHAR, ',' ORDER BY cycle::VARCHAR) FILTER (WHERE moved) AS moved_cycles"
    " FROM r ANTI JOIN no_page USING (payee_key) GROUP BY payee_key"
)
print("\nE. Pages the rule gives back and takes away, over every cycle in gold")
con.sql(
    "SELECT count(*) FILTER (WHERE base_loses AND NOT new_loses) AS pages_given_back,"
    " sum(total) FILTER (WHERE base_loses AND NOT new_loses) AS their_dollars,"
    " count(*) FILTER (WHERE new_loses AND NOT base_loses) AS pages_taken FROM k"
).show()
print("\nF. The 40 largest keys given a page back (by eye: no person)")
con.sql(
    "SELECT payee_key, name, total, moved_cycles FROM k WHERE base_loses AND NOT new_loses ORDER BY total DESC LIMIT 40"
).show(max_rows=50, max_width=300)
print("\nG. NEU-2580's named firms")
con.sql(
    "SELECT payee_key, name, total, base_loses, new_loses FROM k WHERE name LIKE 'CENTRUM GBF%' OR name LIKE 'MARKET STRATEGIES%'"
    " OR name LIKE 'SHEA' ORDER BY total DESC"
).show(max_width=300)
```

```python
# p2580c.py
"""NEU-2580 part 2 candidate: a no-comma payee name that is a given name and one more word
('JOHN MCGOVERN', 'MRS. KAREN G. LANGHAM') is a person's. Given names: resolve/nicknames.csv's.
Honorifics, generational suffixes and one-letter initials are dropped first. Measured on every
live cycle's filed rows (truth: ENTITY_TP) and on blank rows (pages). Reads silver; writes nothing."""
from duckdb.func import FunctionNullHandling

from fundlens import markers, paths
from fundlens.load import gold
from fundlens.r2 import R2
from fundlens.resolve import nicknames, normalize
from fundlens.settings import get_settings
from fundlens.transform import runner

settings = get_settings()
store = R2.from_settings(settings)
GIVEN = {name for pair in nicknames.pairs() for name in pair}
DROP = {"MR", "MRS", "MS", "DR", "MISS", "JR", "SR", "II", "III", "IV"}


def given_last(raw):
    if raw is None or "," in raw:
        return False
    if normalize.payee_suffix(raw) is not None:
        return False
    tokens = [t for t in normalize._name_tokens(raw) if t not in DROP and len(t) > 1]  # pyright: ignore
    return (
        len(tokens) == 2
        and tokens[0] in GIVEN
        and not normalize.ORGANIZATION_WORDS.intersection(tokens)
        and not any(t.isdigit() for t in tokens)
    )


con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
normalize.register(con)
con.create_function("given_last", given_last, ["VARCHAR"], "BOOLEAN", null_handling=FunctionNullHandling.SPECIAL)  # pyright: ignore
print(f"{len(GIVEN)} given names")
selects = []
for cycle, build in markers.read_live(store).items():
    prefix = paths.silver_partition("operating_expenditure", cycle, build)
    if not [k for k in store.list_keys(prefix + "/") if k.endswith(".parquet")]:
        continue
    files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
    selects.append(
        f"SELECT {cycle} AS cycle, payee_key, payee_name, entity_type, payee_is_person, amount"
        f" FROM read_parquet({runner.literal(files)}, hive_partitioning = false)"
        " WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind"
    )
con.execute("CREATE TEMP TABLE oe AS " + " UNION ALL ".join(selects))
con.execute("CREATE TEMP TABLE nm AS SELECT payee_name, given_last(payee_name) AS gl, is_payee_organization_name(payee_name) AS org FROM (SELECT DISTINCT payee_name FROM oe)")
con.execute("CREATE TEMP TABLE r AS SELECT oe.*, nm.gl, nm.org, entity_type IN ('IND','CAN') AS person_tp FROM oe JOIN nm USING (payee_name)")

print("\nA. Filed rows the rule moves (names the classifier reads as a firm's): person share, by cycle")
con.sql(
    "SELECT cycle, count(*) FILTER (WHERE person_tp) AS person_rows, coalesce(sum(amount) FILTER (WHERE person_tp), 0) AS person_dollars,"
    " count(*) FILTER (WHERE NOT person_tp) AS org_rows, coalesce(sum(amount) FILTER (WHERE NOT person_tp), 0) AS org_dollars,"
    " round(100 * person_dollars / nullif(person_dollars + org_dollars, 0), 2) AS person_pct"
    " FROM r WHERE gl AND org AND entity_type IS NOT NULL GROUP BY ALL ORDER BY 1"
).show(max_rows=50)
con.sql(
    "SELECT 'all' AS cycles, round(100 * sum(amount) FILTER (WHERE person_tp) / sum(amount), 2) AS person_pct,"
    " sum(amount) FILTER (WHERE NOT person_tp) AS org_dollars FROM r WHERE gl AND org AND entity_type IS NOT NULL"
).show()
print("\nB. The 40 largest filed-ORG names it would read as a person's (by eye: what it misreads)")
con.sql(
    "SELECT payee_name, string_agg(DISTINCT entity_type, '/') AS typed, count(DISTINCT cycle) AS cycles, count(*) AS rows, sum(amount) AS amount"
    " FROM r WHERE gl AND org AND entity_type IS NOT NULL AND NOT person_tp GROUP BY payee_name ORDER BY amount DESC LIMIT 40"
).show(max_rows=50, max_width=300)
print("\nC. Blank rows it moves, by cycle")
con.sql(
    "SELECT cycle, count(DISTINCT payee_key) AS keys, count(*) AS rows, sum(amount) AS dollars FROM r"
    " WHERE gl AND org AND entity_type IS NULL GROUP BY ALL ORDER BY 1"
).show(max_rows=50)
print("\nD. The 60 largest blank-row names it moves (by eye: no firm)")
con.sql(
    "SELECT payee_name, count(DISTINCT cycle) AS cycles, count(*) AS rows, sum(amount) AS amount FROM r"
    " WHERE gl AND org AND entity_type IS NULL GROUP BY payee_name ORDER BY amount DESC LIMIT 60"
).show(max_rows=70, max_width=300)

con.execute("CREATE TEMP TABLE no_page AS SELECT unnest($1::VARCHAR[]) AS payee_key", [gold.payee_no_page()])
con.execute(
    "CREATE TEMP TABLE k AS SELECT payee_key, arg_max(payee_name, amount) AS name, sum(amount) AS total,"
    " coalesce(sum(amount) FILTER (WHERE payee_is_person), 0) AS base_p,"
    " coalesce(sum(amount) FILTER (WHERE payee_is_person OR (entity_type IS NULL AND gl)), 0) AS new_p,"
    " base_p > 0.5 * total AND base_p > 0 AS base_loses, new_p > 0.5 * total AND new_p > 0 AS new_loses"
    " FROM r ANTI JOIN no_page USING (payee_key) GROUP BY payee_key"
)
print("\nE. Pages it takes away, over every cycle in gold")
con.sql("SELECT count(*) FILTER (WHERE new_loses AND NOT base_loses) AS pages_taken, sum(total) FILTER (WHERE new_loses AND NOT base_loses) AS their_dollars FROM k").show()
print("\nF. The 60 largest keys it takes a page from (by eye: no firm)")
con.sql("SELECT payee_key, name, total FROM k WHERE new_loses AND NOT base_loses ORDER BY total DESC LIMIT 60").show(max_rows=70, max_width=300)
```

```python
# p2004d.py
"""2004's blank-type payee rows the classifier reads as a firm's, with no comma in the name: key, name, dollars. TSV on stdout. Reads silver only."""
from fundlens import paths
from fundlens.resolve import normalize
from fundlens.settings import get_settings
from fundlens.transform import runner

settings = get_settings()
prefix = paths.silver_partition("operating_expenditure", 2004, "20261129T161346Z")
files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
normalize.register(con)
rows = con.execute(f"SELECT payee_key, arg_max(payee_name, amount), sum(amount), count(*) FROM read_parquet({runner.literal(files)}, hive_partitioning = false)"
    " WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind AND entity_type IS NULL"
    " AND is_payee_organization_name(payee_name) AND payee_name NOT LIKE '%,%' GROUP BY payee_key").fetchall()
for k, n, a, c in rows:
    print(f"{k}\t{n}\t{a}\t{c}")
```

```python
# p2580d.py
"""NEU-2580 part 2: 2004's blank-type payee keys the classifier reads as a firm's whose name has no
comma, two to five words, and a first word (after MR/MRS/MS/DR) that is a given name: 2004's
contributions' common given names ('LAST, FIRST') or resolve/nicknames.csv's. TSV on stdout:
key, name, dollars, rows. Reads silver and blank2004.tsv."""
import collections, csv, sys

from fundlens import paths
from fundlens.resolve import nicknames, normalize
from fundlens.settings import get_settings
from fundlens.transform import runner

settings = get_settings()
prefix = paths.silver_partition("contribution", 2004, "20261129T161346Z")
files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
given = collections.Counter()
for (name,) in con.execute(
    f"SELECT contributor_name FROM read_parquet({runner.literal(files)}, hive_partitioning = false)"
    " WHERE contributor_name LIKE '%,%' USING SAMPLE 3000000 ROWS"
).fetchall():
    after = [t for t in normalize._name_tokens(name.split(",", 1)[1]) if t not in {"MR", "MRS", "MS", "DR"}]  # pyright: ignore
    if after:
        given[after[0]] += 1
common = {w for w, n in given.items() if n >= 30 and len(w) > 1}
common |= {n for pair in nicknames.pairs() for n in pair}
out = csv.writer(sys.stdout, delimiter="\t")
for key, name, amount, rows in csv.reader(open("blank2004.tsv"), delimiter="\t"):
    tokens = [t for t in normalize._name_tokens(name) if t not in {"MR", "MRS", "MS", "DR", "MISS"}]  # pyright: ignore
    if 2 <= len(tokens) <= 5 and tokens[0] in common:
        out.writerow([key, name, amount, rows])
print(f"# {len(common)} given names", file=sys.stderr)
```

```python
# p2580e.py
"""NEU-2580 part 2: of the candidate keys (cand2004.tsv), those whose page comes from 2004's blank
rows: read as a person's, more than half of the key's payee dollars over every cycle in gold would
be on person rows. TSV on stdout: key, 2004 blank dollars, key total, cycles. Reads silver."""
import csv, sys

from fundlens import markers, paths
from fundlens.load import gold
from fundlens.r2 import R2
from fundlens.settings import get_settings
from fundlens.transform import runner

settings = get_settings()
store = R2.from_settings(settings)
con = runner.connect(runner.Limits.from_settings(settings), paths.scratch_dir(settings.data_dir))
selects = []
for cycle, build in markers.read_live(store).items():
    prefix = paths.silver_partition("operating_expenditure", cycle, build)
    if not [k for k in store.list_keys(prefix + "/") if k.endswith(".parquet")]:
        continue
    files = paths.local_path(settings.data_dir, prefix) / "**" / "*.parquet"
    selects.append(
        f"SELECT {cycle} AS cycle, payee_key, entity_type, payee_is_person, amount FROM read_parquet({runner.literal(files)}, hive_partitioning = false)"
        " WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind"
    )
keys = [row[0] for row in csv.reader(open("cand2004.tsv"), delimiter="\t")]
con.execute("CREATE TEMP TABLE c AS SELECT unnest($1::VARCHAR[]) AS payee_key", [keys])
con.execute("CREATE TEMP TABLE oe AS SELECT * FROM (" + " UNION ALL ".join(selects) + ") SEMI JOIN c USING (payee_key)")
rows = con.execute(
    "SELECT payee_key, coalesce(sum(amount) FILTER (WHERE cycle = 2004 AND entity_type IS NULL), 0) AS blank04, sum(amount) AS total,"
    " string_agg(DISTINCT cycle::VARCHAR, ',' ORDER BY cycle::VARCHAR) AS cycles,"
    " coalesce(sum(amount) FILTER (WHERE payee_is_person OR (cycle = 2004 AND entity_type IS NULL)), 0) > 0.5 * sum(amount) AS from_2004,"
    " coalesce(sum(amount) FILTER (WHERE entity_type IS NOT NULL AND entity_type NOT IN ('IND','CAN')), 0) AS filed_org"
    " FROM oe GROUP BY payee_key"
).fetchall()
out = csv.writer(sys.stdout, delimiter="\t")
for r in rows:
    out.writerow(r)
```

```python
# split2580.py
"""NEU-2580 part 2: the candidates (cand2004p.tsv: key, name, 2004 dollars, rows, and the key's gold
total, first and last cycle) whose page comes from 2004's untyped rows (flag2004.tsv), split into
names holding a business word, '&' or a digit (biz) and the rest, each numbered for reading by eye."""
import csv, re

BIZ = set("""THE GROUP COMPANY COMPANIES CO CONSULTING CONSULTANTS CONSULTANT ASSOCIATES ASSOC ASSOCS INC LLC CORP CORPORATION LTD LLP
HOTEL HOTELS CLUB INN RESTAURANT RESTATURANT CAFE GRILL BAR PUB TAVERN CATERING CATERERS CATERS CATERER FLORIST FLOWERS BAKERY
PRINTING PRINTERS PRINTERY PRINT PHOTOGRAPHY PHOTO PHOTOGRAPHIC STUDIO STUDIOS DESIGN DESIGNS GRAPHICS MEDIA COMMUNICATIONS COMM COMMUNICATION
MARKETING ADVERTISING STRATEGIES STRATEGY RESEARCH SERVICES SERVICE SYSTEMS SOLUTIONS ENTERPRISES PRODUCTIONS PRODUCTION EVENTS
BANK TRUST SAVINGS CREDIT INSURANCE AGENCY FINANCIAL CAPITAL PARTNERS DIRECT MAIL MAILING LIST DATA TELECOM WIRELESS
CENTER CENTRE CONVENTION COUNTRY GOLF RESORT LODGE MARKET MARKETS STORE STORES SHOP SUPPLY TRAVEL TOURS LIMOUSINE RENTAL RENT CAR MOTORS TOYOTA FORD
CHEVROLET HONDA DEALERSHIP OFFICE PRODUCTS PROMOTIONS PROMOTIONALS PUBLISHING PRESS NEWS GAZETTE TIMES POST JOURNAL HERALD WEEK MAGAZINE RADIO TV
SCHOOL UNIVERSITY COLLEGE CHURCH FOUNDATION FUND ASSOCIATION SOCIETY INSTITUTE COMMITTEE CAMPAIGN CAMPAIGNS FRIENDS ELECT FOR PARTY DEMOCRATIC REPUBLICAN
CLEANERS CLEANING LANDSCAPING CONSTRUCTION ELECTRIC PLUMBING SECURITY TECHNOLOGIES TECHNOLOGY TECH SOFTWARE COMPUTER COMPUTERS NETWORK INTERNET WEB ONLINE
EXPRESS AIRLINES AIR AVIATION CHARTER LAW LEGAL ATTORNEYS PC PA LP PLLC INCORPORATED ARTS ART THEATRE THEATER MUSIC ENTERTAINMENT SOUND LIGHTING
SPORTS SIGNS SIGN BANNERS SUPPLIES EQUIPMENT HOSPITALITY CATERED FOOD FOODS MARKETPLACE WINERY WINE WINES BREWING COFFEE PIZZA BBQ STEAKHOUSE DINER KITCHEN
HALL HOUSE PLAZA PARK PLACE CENTER ARENA STADIUM AUDITORIUM BUILDING PROPERTIES REALTY REAL ESTATE MANAGEMENT INVESTMENTS HOLDINGS INTERNATIONAL NATIONAL AMERICA AMERICAN USA US
COUNTY CITY STATE DEPARTMENT DEPT TREASURER TREASURY OF AND & CLOTHIERS TAILORS JEWELERS GIFTS AWARDS TROPHIES BOOKS BOOKSTORE""".split())
flag = {r[0]: r for r in csv.reader(open("flag2004.tsv"), delimiter="\t")}
rows = [l.rstrip("\n").split("\t") for l in open("cand2004p.tsv") if l.count("\t") >= 6]
rows = [r for r in rows if flag.get(r[0], [None] * 5)[4] == "True"]
def tokens(n): return re.sub(r"[^A-Z0-9]+", " ", re.sub(r"[.']", "", n.upper())).split()
def is_biz(r): return bool(BIZ & set(tokens(r[1]))) or "&" in r[1] or any(t.isdigit() for t in tokens(r[1]))
for part, keep in (("rest", lambda r: not is_biz(r)), ("biz", is_biz)):
    with open(f"read_{part}.txt", "w") as out:
        for i, r in enumerate([r for r in rows if keep(r)], 1):
            out.write(f"{i}\t{r[0]}\t{r[1]}\t{r[2]}\n")
```

```sql
# cand2004p.sql
-- The candidates' gold payee pages: key, name, 2004 dollars, rows, and the key's gold total.
CREATE TEMP TABLE c (payee_key text, name text, amount numeric, rows int);
\copy c FROM /tmp/cand2004.tsv
SELECT c.payee_key, c.name, c.amount, c.rows, p.total_all_cycles, p.first_cycle, p.last_cycle
FROM c JOIN gold.payee p USING (payee_key) ORDER BY c.amount DESC;
```

### Results

**Part 1 is kept.** Filed `IND` and `CAN` dollars it moves, by cycle (section A):

| Cycle | Moved rows | Moved $ | Share of filed person $ | On keys another filer typed an organization |
| --- | --- | --- | --- | --- |
| 2004 | 3,429 | 13,176,467 | 5.02% | 84.69% |
| 2006 | 381 | 749,914 | 0.31% | 52.10% |
| 2008 | 363 | 433,327 | 0.10% | 57.54% |
| 2010 | 244 | 568,571 | 0.18% | 38.05% |
| 2012 | 216 | 243,857 | 0.06% | 61.63% |
| 2014 | 118 | 127,658 | 0.05% | 67.92% |
| 2016 | 156 | 550,604 | 0.12% | 84.24% |
| 2018 | 253 | 463,590 | 0.12% | 73.51% |
| 2020 | 209 | 298,800 | 0.05% | 59.79% |
| 2022 | 241 | 239,853 | 0.05% | 47.22% |
| 2024 | 78 | 85,434 | 0.02% | 56.89% |
| 2026 | 51 | 57,898 | 0.02% | 80.76% |

Over every cycle: 5,739 rows, $16,995,972, 79.10% of it on keys another filer typed as an organization (section B).

- **The 40 largest names it moves** (section C) are firms, none a person's: `RST MARKETING ASSOC., INC.` ($1.45M),
  `SMS DIRECT, INC.`, `USA DIRECT, INC.`, `CAMPAIGN MAIL & DATA, INC.`, `CENTRUM GBF LLC`, `PATTON, BOGGS LLP`.
- **The 40 largest that no other filer typed as an organization** (sections D and D') are firms too:
  `DONNELLY MARKETING, INC.`, `HARVARD PILGRAM HEAL, HPH INC.`, `BRACEWELL AND PATTERSON,LLP`.
  - Some name a person and a legal form: `SCOTT RASMUSSEN, INC.`, `E.A.SHEEHAN, LLC`, `ELLIS, CURTIS LTD.`. Those are
    firms by the form.
  - Candidate committees appear too: `BILL SIMON FOR GOVERNOR INC`, `ALEXANDER FOR SENATE, INC`.
- **Pages, over every cycle in gold** (sections E and F): it gives 316 keys their page back ($4,326,524) and takes none.
  - The largest are `BENEZET CONSULTING` ($565,139), `MARKET STRATEGIES` ($558,443) and `CENTRUM GBF` ($474,690).
  - `SHEA`, a bare surname typed `IND`, still has none (section G).
  - A cycle gets these pages back only by being rebuilt, since the rule runs in transform.

**Part 2's rule is rejected.** The rule read a name with no comma as a person's when it is a given name and one more
word, after `MR`, `MRS`, `MS`, `DR`, `MISS`, generational suffixes and one-letter initials are dropped. The given
names are `resolve/nicknames.csv`'s 2,245.

- **On filed rows, it misreads firms** (section A): of the filed dollars it moves, 0.32% are persons' and $815.7M
  organizations'. Outside 2004 (5.81%) no cycle reaches 0.12%.
- **The largest misreads are two-word firms** (section B): `LEFT HOOK` ($172.0M), `AL MEDIA`, `AX MEDIA`, `AB DATA`,
  `WIN RED`, `KENNEDY COMMUNICATIONS`, `WASHINGTON HILTON`.
- **It would take pages from firms** (sections E and F): 1,584 pages ($14,028,040), from `HAMILTON CAMPAIGNS`
  ($4.19M), `ARNOLD AGENCY`, `MC DONALDS`, `ARIZONA BILTMORE`.
- **No stoplist rescues it:** `FORD CREDIT`, `SAUL SHORR` and `FRANKLIN TEMPLETON` each need a word of their own.

People written `FIRST LAST` are filed so almost only in 2004. On filed rows in 2006–2026 the rule finds at most 13
person rows a cycle.

**Part 2 is a list instead: 497 keys in `fec/payee_no_page.csv`** ($1,331,164 of 2004's dollars, $1,474,956 over every
cycle). How the list was built:

1. **Untyped firm-read names** (`p2004d.py`): 2004's untyped rows that the classifier reads as a firm's, with no comma
   in the name. That gives 5,971 keys.
2. **Names that start with a given name** (`p2580d.py`): those whose first word, after `MR`, `MRS`, `MS`, `DR` and
   `MISS`, is a given name, with two to five words. The given names are those seen at least 30 times after the comma
   in 2004's contributions (`LAST, FIRST`), plus `nicknames.csv`'s: 4,071 in all. That gives 1,558 keys, of which
   1,553 have a page.
3. **Pages that come from 2004** (`p2580e.py`): keys that would lose their page if 2004's untyped rows were a
   person's. That gives 763 keys, split into 224 names holding a business word, `&` or a digit, and 539 others.
4. **Read by eye.** All 763 were read.
   - The 539 others are people but for these 48, which are left off: `CARSON CREATIVE`; `LA SUPERDOME .`; `ARISTOTLE INTERL`; `LA CANTERA`; `HOPE STREET KIDS`; `SAVANNAH STEAK ATTN: COLLETTE O'QUINN`; `RITCHIE ASSET MGMT.`; `CHIN CHIN`; `LA BONNE MAISON`; `ROYAL EXCURSION`; `MAC SYTEMS`; `CRYSTAL ROCK BOTTLED WATER`; `WASHINGTON DC POSTMASTER`; `FOSTER FILMS`; `CAROLINA FIRST`; `GERALD CAMPION REGIONAL MED CTR`; `J.W. CHILDS ASSOCIATED`; `MILTON TOWNSHIP GOP`; `RANDOLPH CELLARS`; `SAN JOSE GAY PRIDE`; `GARY TAYLORS SUPERSTAR KARAOKE`; `WEST VIRGINIA ITALIAN HERITAGE FESTIVA`; `ALLEN ANDERSON PHOTOGRAPHER`; `GEORGIA INCOME TAX DIVISION`; `GREEN ISLAND PBA`; `WC/INTERFOLD`; `SUSAN FARLEY - PHOTOS`; `DEL CORONADO JEWELS`; `AD SOLUTION`; `MOSS GLASS`; `RICKY STRICKLAND PHOTOGRAPY`; `GREEN PLANTSCAPES`; `WEST PALM BEACH FOP`; `ELMIRA HEIGHTS POLICE BENEVOLENT ASSN`; `ED SMITH STENCIL .`; `LA FRONTERA PUBLICATIONS`; `JOHN SCARFI DINNER CMTE.`; `CHRISTIAN LEARN CTR`; `GARY LIETZ AUTOMOTIVE`; `ANDERSON INTERFAITH MINISTRIES`; `CLINTON HILL SOUTHWARD IMPROVEMENT ASS`; `JACKSON LIQUORS`; `MC CREADIE SALES`; `BLAIR CONCERT CHORALE`; `FRED BRAGG MEMORIAL TOURNAMENT`; `HUDSON TRAIL OUTFITTERS`; `JOHN'S HALLMARK`; `WH SMITH`.
   - A person's trade name (`ALLEN ANDERSON PHOTOGRAPHER`) is a firm's, as `JOHN SMITH CONSULTING` is.
   - Of the 224, these six are people and are listed: `MARK AND REBECCA SCHAFFER`, `NINO & LUCIA TOLLIS`,
     `MICHELLE YOUNG & JOANNA PACITTI`, `MIKE HONDA`, `CASS GELROTH & COLLIN WESTON`, `SAM HALL`.

The largest listed is `MRS JENNIFER CHAMBRIN` ($31,599). Public figures are listed as anyone else is: `JAMES CARVILLE`,
`HOWARD DEAN`, `DON BEYER`, `ADAM PUTNAM`, `HAIM SABAN`.

**Left as they are:**

- **People whose page comes from filed `ORG` rows.** 790 of the 1,553 candidates keep their page without 2004's
  untyped rows, because other filers typed them `ORG`.
  - Examples: `JOHN MCGOVERN` ($539,448 typed `ORG` in 2006–2008), `CAROLYN DWYER` ($1.10M, 2004–2024) and
    `COLLEEN BROWNE` ($969,978).
  - They are solo consultants that committees pay as businesses. ADR-0012 takes a filed type as written, so they keep
    their page, and NEU-2581 decides how people paid this way are shown.
- **People written `FIRST LAST` in 2006–2018's untyped rows.** p2580c's section C finds 201–308 such keys a cycle there.
  Their largest are firms, and their tail is not read.
- **People whose first word is no given name** in either list.
