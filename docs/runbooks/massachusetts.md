# Runbook: publish Massachusetts, 2024 and 2026

How to put Massachusetts' first two cycles live (NEU-3132; state foundation spec §11): 2024 from extract to
publish, then 2026 the same way, then one dataset snapshot with both. Run it once, top to bottom, on `vm-01`, one
block at a time. Append to the [Log](#log) at the bottom; never rewrite it.

**Why one cycle at a time.** A load rebuilds all of gold from every *live* build plus the one it is given. 2026's
load holds 2024 only once 2024 is published.

**What readers see until later milestones:** receipts, without donors until [Donors](#donors) is done, without ballot
measures until [Ballot measures](#ballot-measures) is, and without spending until [Spending](#spending) is. Every page
says what is missing.

**Not in this runbook:** the weekly run, which since NEU-3133 builds the current cycle of a state that is live
([weekly.md](weekly.md#massachusetts)). Any other cycle it carries forward unchanged. Cycles before 2024 are not
covered either.

## Before you start

- NEU-3132's PR is merged and deployed to the API and the worker. Step 1 checks.
- **Not on a Sunday.** The weekly run starts at 03:00 UTC and drops a staged `gold_build`, and it takes the day's
  only dataset snapshot. Start with at least 5 hours before the next one.
- **No deploy of the worker** happens while a command runs: the gate refuses it ([weekly.md](weekly.md#facts) →
  *A refused deploy*). Redeploy by hand afterwards.
- Time: about 2 hours. Each load was 39 minutes and each comparison 10 on 2026-12-26; the snapshot is about 16.

## Facts

| What | Value |
| --- | --- |
| Host | `vm-01`, production since 2026-12-28 (NEU-3325). Containers and volumes kept the names in [weekly.md](weekly.md#facts) |
| Memory | The worker's limit is 40 GiB. **A load that peaks over 38 GiB is not published** |
| Disk | A load used 63 GiB at its lowest point on 2026-12-26 (191 → 128 GiB), with a 120 GB spill limit |
| Source | OCPF's yearly zips and its API, fetched by `extract --jurisdiction MA`. No key is needed |
| Expected counts | Below, from a rehearsal of these steps in the dev stack on 2026-12-28, on OCPF's files of that day. OCPF amends old reports, so a later run differs by a little |

## 0. Session setup

On `vm-01`, in a session that survives a dropped connection:

```bash
tmux new -s fundlens-ma
```

Paste the whole block:

```bash
mkdir -p ~/fundlens-ma && cd ~/fundlens-ma
# The worker, where every command runs. A deploy renames it: run this line again after one.
W=$(docker ps --format '{{.Names}}' | grep '^fundlens-worker-edepgc6do1ev7elxvkpmkpnv' | head -1); echo "$W"
API=$(docker ps --format '{{.Names}}' | grep '^api-lvch8zyndujjzkz16ksys8im' | head -1); echo "$API"
pg() { docker exec -i oyz6158qcyhfzgb2masioluy psql -U fundlens -d fundlens "$@"; }
# A fundlens command in the worker: results on the screen, log lines in stderr.log, whose end it shows on a failure.
f() { docker exec "$W" fundlens "$@" 2>>stderr.log; local code=$?; [ "$code" = 0 ] || tail -n 5 stderr.log; echo "exit=$code"; }
# Python in the worker, from stdin, without the log lines.
py() { docker exec -i "$W" python - "$@" 2> >(grep -v '^{' >&2); }
# Every jurisdiction's live builds, from markers/live.json.
live() { echo 'from fundlens import markers; from fundlens.r2 import R2; from fundlens.settings import get_settings; print(markers.read_all_live(R2.from_settings(get_settings())))' | py; }
# The state builds in live gold and in the rollback target.
gmeta() {
  local ma="(select string_agg(key || '=' || (value->>'build_id'), ' ' order by key) from jsonb_each(jurisdictions->'MA'))"
  pg -Atc "select 'gold', build_id, 'MA: ' || coalesce($ma, 'none') from gold.meta union all select 'gold_prev', build_id, 'MA: ' || coalesce($ma, 'none') from gold_prev.meta"
}
# The states the public API lists, with their cycles and what their pages say is not loaded.
states() { echo 'import json, urllib.request as u; r = u.Request("https://api.fundlens.org/v1/states", headers={"User-Agent": "data-extract/1.0"}); print([(s["code"], s["cycles"], s["not_loaded"]) for s in json.load(u.urlopen(r))])' | py; }
# Empty Cloudflare's cache, as a publish does last.
purge() { echo 'from fundlens.publish.cloudflare import purge_for; from fundlens.settings import get_settings; purge_for(get_settings())(); print("purged")' | py; }
free_gib() { df -BG --output=avail / | tail -1 | tr -dc '0-9'; }
# The worker's memory, the free disk and the time.
sample() { echo "$(docker stats --no-stream --format '{{.MemUsage}}' "$W" | cut -d' ' -f1) $(free_gib) $(date -u +%FT%T.%3N)"; }
# A load, sampled about every 10 s, and the step its memory peaked in: `load_ma <cycle> <build>`.
load_ma() {
  local samples="load-$1-$2.samples" sampler at
  sample > "$samples"
  ( while sleep 8; do sample; done >> "$samples" ) &
  sampler=$!
  time f load --jurisdiction MA --cycle "$1" --build-id "$2"
  kill "$sampler"
  awk 'NR == 1 { before = low = $2 }
       { gib = $1 + 0; if ($1 ~ /MiB/) gib /= 1024; if (gib > peak) peak = gib; if ($2 < low) low = $2 }
       END { printf "peak %.2f GiB: %s\nfree disk %d -> %d GiB\n", peak, (peak > 38 ? "OVER 38, STOP" : "ok"), before, low }' "$samples"
  at=$(awk '{ gib = $1 + 0; if ($1 ~ /MiB/) gib /= 1024; if (gib > peak) { peak = gib; at = $3 } } END { print at }' "$samples")
  # A step logs its memory as it ends, so the first line from then on is the step's.
  sed -nE 's/^\{"ts": "([^"+]+).*"(memory after [^"]*)".*/\1 \2/p' stderr.log |
    awk -v at="$at" '$1 >= at { $1 = ""; print "peaked at " at ":" $0; found = 1; exit }
                     END { if (!found) print "peaked at " at ": after the last step logged, so in the copy into Postgres, or in the step a failed load died in" }'
}
```

**Expected:** two container names, the worker's then the API's.

Then the receipts check, which compares three committees with OCPF's own site:

```bash
cat > check_receipts.py <<'PY'
"""Three committees' receipts, fundlens against OCPF's own site: `check_receipts.py staged|live <cycle>`."""
import json
import os
import sys
import urllib.request

where, cycle = sys.argv[1], int(sys.argv[2])
COMMITTEES = {15710: "Healey Committee", 15563: "Wu Committee", 11035: "Republican State Committee"}


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "data-extract/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def dollars(text):
    return round(float(text.replace("$", "").replace(",", "")), 2)


def reports(cpf_id, kind):
    """What the filer's page lists: kind 3 is its year-end summaries, 1 its bank reports."""
    page = get(f"https://api.ocpf.us/reports/reportList/{cpf_id}?baseReportTypeId={kind}&pageSize=200")
    return [r for r in page["items"] if not r["isAmended"]]


def ocpf(cpf_id):
    """The year-end report of each year of the cycle, or its bank reports while it has none."""
    year_ends, banks = reports(cpf_id, 3), reports(cpf_id, 1)
    parts = []
    for year in (cycle - 1, cycle):
        closed = [dollars(r["receiptTotal"]) for r in year_ends if r["reportYear"] == year]
        months = [dollars(r["creditTotal"]) for r in banks if r["reportYear"] == year and r["creditTotal"]]
        parts.append((year, "year-end", sum(closed)) if closed else (year, f"{len(months)} bank", sum(months)))
    return parts


def fundlens(cpf_id):
    if where == "live":
        page = get(f"https://api.fundlens.org/v1/committees/MA-{cpf_id}")
        return next(c["reported"]["receipts"] for c in page["cycles"] if c["cycle"] == cycle)
    import psycopg

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        [(receipts,)] = conn.execute(
            "SELECT reported_receipts FROM gold_build.committee_cycle WHERE committee_id = %s AND cycle = %s",
            (f"MA-{cpf_id}", cycle),
        ).fetchall()
    return float(receipts)


same = True
for cpf_id, name in COMMITTEES.items():
    parts = ocpf(cpf_id)
    theirs, ours = round(sum(amount for *_, amount in parts), 2), round(fundlens(cpf_id), 2)
    same &= theirs == ours
    detail = " + ".join(f"{year} {kind} {amount:,.2f}" for year, kind, amount in parts)
    print(f"{'MATCH' if theirs == ours else 'DIFFERS'} MA-{cpf_id} {name}: fundlens {ours:,.2f}, OCPF {theirs:,.2f} ({detail})")
sys.exit(not same)
PY
```

**Expected:** no output.

## 1. Preflight

```bash
for c in "$W" "$API"; do docker exec "$c" python -c 'from fundlens.states import STATES; print("coverage note deployed" if "ballot_measure" in STATES["MA"].kinds else "OLD CODE")'; done
docker exec "$W" printenv OTEL_RESOURCE_ATTRIBUTES
docker inspect -f '{{.HostConfig.Memory}}' "$W"
docker exec "$W" printenv DUCKDB_MEMORY_LIMIT DUCKDB_MAX_TEMP_DIRECTORY_SIZE
f health
docker exec "$W" python -m fundlens.deploy_gate
echo "$(free_gib) GiB free"
live
gmeta
date -u
```

**Expected:** `coverage note deployed` twice; a line ending in `service.version=<sha>`, the SHA step 5
records; `42949672960`; `32GB` and `120GB`; `postgres: ok`, `r2: ok`, `exit=0`; `nothing is running in the worker;
the deploy may proceed`; at least `150 GiB free`; `live` with `US` alone, 24 cycles; `gmeta` with `MA: none` on both
lines; and a day that is not Sunday.

If it prints `OLD CODE`:

1. Coolify → `fundlens-worker` (first line) or `fundlens` (second line) → *Redeploy*.
2. Wait for the deployment to finish.
3. Run step 0's `W=` and `API=` lines again.
4. Run this step again.

## 2. 2024

### 2.1 Extract, build, check

```bash
B24=$(date -u +%Y%m%dT%H%M%SZ); echo "B24=$B24" | tee -a builds.txt
f extract --jurisdiction MA --cycle 2024 --build-id "$B24"
f seats --jurisdiction MA --cycle 2024 --report --build-id "$B24" | grep -v '^unmatched: '
f transform --jurisdiction MA --cycle 2024 --build-id "$B24"
f resolve --jurisdiction MA --cycle 2024
```

**Expected:** `exit=0` four times. `resolve` prints what [D2](#d2-resolve-both-cycles) says, on `$B24`. **Never go on
without it:** the load takes a build that was not resolved, and publishes it without donors. (The first run, on
2026-12-28, had no `resolve`: the joins had not been checked.)

- `extract`: 17 lines, none saying `failed`. `reports_2023` has 42,475 reports, `reports_2024` 42,835.
- `seats`: `H: 163 races (3 special)`, `S: 41 races (1 special)`, 305 races in all, then `194 unmatched filings
  recorded` (people who filed for an office with no race that cycle) and a count per office.
- `transform`: 2,552 committees, 1,680 candidates, 812,682 contributions, 6,762 transfers, 6,571 organization
  receipts, 2,550 reported totals. Since NEU-3139 also 5 ballot measures, 9 committees on them and 6 payments by
  others.

If a line of `extract` says `failed`, OCPF did not answer for that file, though the step ends `exit=0`. Run all four
commands again before going on.

If the shell is lost at any later point:

1. Paste step 0's first block again.
2. Run `. ./builds.txt`, which sets `$B24` and `$B26` again.

### 2.2 Load, staged

```bash
load_ma 2024 "$B24"
```

**Expected:** about 39 minutes. `cycle: 25 rows`, `loaded build … into gold_build`, `exit=0`, then `peak … GiB: ok`
(35.8 on 2026-12-26), the free disk, and `peaked at …: memory after <step>`, the step it peaked in (NEU-3493).

**`OVER 38, STOP`:** do not publish. Nothing is live and the next load replaces `gold_build`. Open a ticket to
reduce that step's memory, record the peak and the step in the Log, and stop.

### 2.3 Compare, before publishing

```bash
time f compare-gold | tee compare-2024.txt
grep -c ': equal$' compare-2024.txt
```

**Expected:** about 10 minutes; every table `equal`, `exit=0`, then the number of tables: `31`, `32` since `donor_jurisdiction` (NEU-3136), or `35` since the ballot measures' (NEU-3140).

**A table that is not `equal`:** a federal figure changed. Do not publish. Keep `compare-2024.txt` and open a
ticket. Nothing is live, and nothing needs undoing.

**`exit=1` with no such table:** the comparison did not run. The lines above `exit=1` say why. A deploy of the worker
renames its container: run step 0's `W=` line again, then this step.

```bash
py staged 2024 < check_receipts.py; echo "exit=$?"
```

**Expected:** three `MATCH` lines and `exit=0`:

| Committee | 2024 receipts |
| --- | --- |
| `MA-15710` Healey Committee | 3,264,882.97 |
| `MA-15563` Wu Committee | 1,941,519.62 |
| `MA-11035` Republican State Committee | 1,059,564.65 |

`DIFFERS` with OCPF higher or lower by one report: the committee filed or amended after the extract. Its page,
`https://www.ocpf.us/filers?q=15710&section=Reports` for Healey's, shows the filing date. If that is not the
reason, do not publish.

### 2.4 Publish

```bash
f publish --jurisdiction MA --cycle 2024 --build-id "$B24"
live
gmeta
states
```

**Expected:** `published build … of MA 2024`, `previous build: none`, a Cloudflare purge that is not `skipped`,
`exit=0`; `live` with `'MA': {2024: …}` after `US`; `gmeta`'s `gold` line with 2024's build and its `gold_prev`
line with `MA: none`; then `[('MA', [2024], ['donor', 'ballot_measure', …])]`.

If the publish ends `exit=1`:

1. Run `gmeta`.
2. Run the same `f publish` line again, whether or not `gold` already has the build: a publish that stopped after its
   swap finishes the rest, and one that stopped before it starts over.

In a browser:

1. Open `https://fundlens.org/ma/2024`.
2. Check that it says `305 races`.
3. Check that the note says `Not loaded yet, so left out rather than shown as zero: donors, ballot measures,
   operating expenditures, …`.
4. Open `https://fundlens.org/ma/2024/house/3rd-suffolk` and check that it shows two candidates.
5. Open `https://fundlens.org` and check that a federal race page still loads.

Wrong on the page: [roll back](#rolling-back).

## 3. 2026

The same four steps.

### 3.1 Extract, build, check

```bash
B26=$(date -u +%Y%m%dT%H%M%SZ); echo "B26=$B26" | tee -a builds.txt
f extract --jurisdiction MA --cycle 2026 --build-id "$B26"
f seats --jurisdiction MA --cycle 2026 --report --build-id "$B26" | grep -v '^unmatched: '
f transform --jurisdiction MA --cycle 2026 --build-id "$B26"
f resolve --jurisdiction MA --cycle 2026
```

**Expected:** `exit=0` four times, `resolve` on `$B26`, as in 2.1.

- `extract`: 17 lines, none saying `failed`. `reports_2025` has 45,189 reports, `reports_2026` 43,069 and growing.
- `seats`: `H: 163 races (3 special)`, `S: 41 races (1 special)`, `statewide: 6 races`, 302 races in all, then `127
  unmatched filings recorded`.
- `transform`: 2,451 committees, 1,592 candidates, 909,889 contributions, 6,690 transfers, 7,792 organization
  receipts, 2,448 reported totals. December's bank reports arrive in January and add to these. Since NEU-3139 also 9
  ballot measures, 28 committees on them and 71 payments by others.

### 3.2 Load, staged

```bash
load_ma 2026 "$B26"
```

**Expected:** as 2.2, with `cycle: 26 rows`. This load holds both cycles, so its peak is the one to record. **`OVER
38, STOP`** means what it does in 2.2: 2024 stays live and 2026 waits for the ticket.

### 3.3 Compare, before publishing

```bash
time f compare-gold | tee compare-2026.txt
grep -c ': equal$' compare-2026.txt
py staged 2026 < check_receipts.py; echo "exit=$?"
```

**Expected:** every table `equal`, `exit=0`, `31` (`32` since NEU-3136, `35` since NEU-3140), then three `MATCH` lines and `exit=0`. On 2026-12-28, with 2026
from 11 bank reports each: Healey 10,703,099.62, Wu 3,102,739.77, Republican State Committee 2,031,544.46.

**Once [Donors](#donors) is done,** a rebuild differs in three tables and `compare-gold` ends `exit=1`: `donor`,
`donor_top_recipient` and `search_entity`, which hold state giving too. The rest are `equal`.

If anything else differs, do what 2.3 says.

### 3.4 Publish

```bash
f publish --jurisdiction MA --cycle 2026 --build-id "$B26"
live
gmeta
states
for c in 2024 2026; do py live $c < check_receipts.py; echo "exit=$?"; done
```

**Expected:** `published build … of MA 2026`, `exit=0`; `live` and `gmeta`'s `gold` line with both builds, and its
`gold_prev` line with 2024's alone; `states` with `[2026, 2024]`; then six `MATCH` lines, this time from the public API.

In a browser:

1. Open `https://fundlens.org/ma/2026`.
2. Check that it says `302 races` and has the same note as 2024's page.
3. Open `https://fundlens.org/ma/2026/statewide/governor` and check that it lists 18 candidates.
4. Open `https://fundlens.org/committee/MA-15710`.
5. Compare its reported receipts with `https://www.ocpf.us/filers?q=15710&section=Reports`.

## 4. The dataset snapshot

One is taken per day, and a second the same day does nothing. Take it now, with both cycles live:

```bash
time f dataset --snapshot
```

**Expected:** about 16 minutes; `took snapshot <today> of build <B26>`, `latest/: copied`, `exit=0`.

Then read the files as a visitor gets them:

```bash
cat > check_dataset.py <<'PY'
"""The newest snapshot's Massachusetts contributions, from the public bucket."""
import json
import tempfile
import urllib.request

import duckdb

BASE = "https://data.fundlens.org/v1/latest/"


def fetch(path):
    request = urllib.request.Request(BASE + path, headers={"User-Agent": "data-extract/1.0"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return response.read()


manifest = json.loads(fetch("manifest.json"))
state = manifest["jurisdictions"]["MA"]
print(manifest["snapshot_date"], state["cycles"])
for file in state["tables"]["contribution"]["files"]:
    with tempfile.NamedTemporaryFile(suffix=".parquet") as local:
        local.write(fetch(file["path"]))
        local.flush()
        [(rows, donors)] = duckdb.sql(
            f"SELECT count(*), count(donor_id) FROM read_parquet('{local.name}')"
        ).fetchall()
    print(f"{file['path']}: {rows} rows, {donors} with a donor_id")
PY
py < check_dataset.py
```

**Expected:** today's date and both builds, then:

```text
contribution/jurisdiction=MA/cycle=2024/part-0000.parquet: 812682 rows, 0 with a donor_id
contribution/jurisdiction=MA/cycle=2026/part-0000.parquet: 909889 rows, 0 with a donor_id
```

with the row counts 2.1 and 3.1 printed.

## 5. Record the run

1. Add two rows, each with step 1's SHA, to [capacity.md](../capacity.md#gold-load-with-jurisdictions) → *Gold load with jurisdictions*, from
   2.2 and 3.2: time, aggregates and copy seconds, peak memory, free disk.
2. Add two rows to its *Gold comparison*, from 2.3 and 3.3.
3. Add an entry to the [Log](#log): the deployed SHA, both build ids, the six receipts figures from 3.4 beside
   OCPF's, the snapshot's date and time, and anything that did not go as written.
4. Commit them as one docs PR.

## Donors

Joins Massachusetts' givers to donors and publishes them (NEU-3138; state foundation spec §8). Run it once, after the
[join check](#the-join-check) has passed and its threshold is deployed as Massachusetts' `join_threshold`. From then on
the weekly run resolves the current cycle itself, and restamps the older ones (below). **One sitting of about 3 hours**,
D1 to D5, on the day the threshold is merged: **not on a Sunday**, and finished before Saturday 22:00 UTC. A Sunday's
run would resolve and publish on its own what this has not checked. If the publish cannot finish that day, [turn the
schedule off](weekly.md#facts) (*The schedule*) before Sunday 03:00 UTC. Reverting the merge instead is enough only
before D2, which writes donor_ids onto the live builds: after it, any load publishes them.

**It cannot be fully undone.** Rolling back takes the donors off the site, but the keys stay in `app.crosswalk` under
the donor_ids they were given. No federal gift changes donor.

**Not every gift gets a donor.** Where the join guard ([The join check](#the-join-check)) refuses a key, its
Massachusetts gifts carry no `donor_id`. A key the crosswalk already held keeps its donor there and on federal gifts. A
new key that is refused is not in the crosswalk: each run links it and judges it again.

**Older cycles are restamped weekly** (NEU-3451). A donor can come to fail the guard, or to pass it, long after a cycle
was resolved. So the weekly run, once it has resolved the current cycle, gives every other live cycle's gifts the
donor_ids that the crosswalk and the guard have now, and prints how many changed donor. It links nothing: a new key
refused in an older cycle stays without a donor until that cycle is resolved by hand, or another cycle's resolve puts
the key in the crosswalk.

**What gold counts:** a gift with no donor counts under its contributor key, in a candidate's contributor count and gift
sizes alike (`sql/gold/01_candidate_cycle.sql`). So a person the guard refused under two spellings is two contributors.
Such a gift is in no donor's total and no top-donor list. A cycle has neither figure until one of its gifts has a donor.

### D1. Preflight

After step 0:

```bash
docker exec "$W" python -c 'from fundlens.states import STATES; print("join threshold", STATES["MA"].join_threshold)'
docker exec "$W" python -m fundlens.deploy_gate
echo "$(free_gib) GiB free"
live
gmeta
date -u
```

**Expected:** the threshold in the [Log](#log), 0.95, not `None`; `nothing is running in the worker; the deploy may
proceed`; at least `150 GiB free`; `live` with `'MA': {2024: …, 2026: …}`; `gmeta`'s `gold` line with the same two
builds; not a Sunday.

Then the trial of 2026, for its counts: 2024 had one and a check, 2026 neither. Before D2, since after it the
keys that joined are exact, and the counts no longer say what linkage did:

```bash
f resolve --jurisdiction MA --cycle 2026 --trial
```

**Expected:** the lines of [The trial of donors](#the-trial-of-donors), with `state threshold 0.95`, and `exit=0`. No
`RESOLVE_STATE_THRESHOLD`: the trial uses the deployed one. Record the keys and dollars joined and refused.

**Stop and ask Tom** if no key joined, exactly or linked, or if the refused keys are more than half of those that would
have joined: refused ÷ (joined + refused), exact and linked together. 2024's was 31.8%.

### D2. Resolve both cycles

```bash
f resolve --jurisdiction MA --cycle 2024
f resolve --jurisdiction MA --cycle 2026
```

**Expected:** for each, `MA <cycle>: build …`, the build `live` has for it; `state threshold …`, D1's; `… new
contributor keys of …`; `join guard: … new keys refused a donor`; `crosswalk: … new donors, 0 keys re-pointed, 0
redirects`; `exit=0`.

- A build that is not `live`'s: a later one was transformed and never published. Stop: D3 would load the live one,
  without donors.
- `warning: … keys that stood were re-pointed`: an override or a verdict is new since the last federal run, or a key
  came back to the working file and its cluster no longer keeps its id. Stop, and count what it touches: the retired
  donors that live gold holds, and their dollars. Their federal gifts keep the old ids until the next
  [`resolve --full`](weekly.md#re-resolving-with---full). For a few, go on, and record them in the Log (2026-12-31: 17
  keys, 2 donors in gold).
- `exit=1`, or a lost shell: run the same line again. It forgets what the dead run left and starts over.

The live site does not change yet, but a gift's row in the API may already carry its donor_id.

### D3. Load and compare

One load reads both cycles:

```bash
B26=$(pg -Atc "select jurisdictions->'MA'->'2026'->>'build_id' from gold.meta"); echo "$B26"
load_ma 2026 "$B26"
time f compare-gold | tee compare-donors.txt
grep -v ': equal$' compare-donors.txt
for c in 2024 2026; do py staged $c < check_receipts.py; echo "exit=$?"; done
```

**Expected:** `loaded build …`, `peak … GiB: ok`; then `compare-gold` with `exit=1`, since exactly three tables
differ: `donor`, `donor_top_recipient` and `search_entity`, the ones a donor's federal and state giving share. If D2
printed redirects, `donor_redirect` differs too, by exactly that many rows only in `gold_build`. Then six `MATCH`
lines, except where a committee filed since the extract (2.3).

Then one Massachusetts candidate of 2024, the one with the most contributors, from the staged gold:

```bash
pg -c "select c.candidate_id, c.contributor_count, c.total_individual, sum(s.amount) as buckets, sum(s.donors) as in_buckets, count(*) as n from gold_build.candidate_cycle c join gold_build.candidate_gift_size s using (candidate_id, cycle) where c.candidate_id like 'MA-%' and c.cycle = 2024 and s.bucket <> 'unitemized' group by 1, 2, 3 order by 2 desc limit 1"
```

**Expected:** one row, with a `contributor_count`; `buckets` equal to `total_individual`; `in_buckets` equal to
`contributor_count`; `n` 5. No row means gold still calls the cycle unresolved: do not publish, and do what follows.

**Any other table that is not `equal`:** a federal figure changed.

1. Do not publish.
2. [Turn the schedule off](weekly.md#facts) (*The schedule*). D2 wrote the donor_ids onto the live builds, so the next
   weekly run would load and publish them.
3. Keep `compare-donors.txt` and open a ticket. The schedule stays off until it is fixed.

**`OVER 38, STOP`** means what it does in 2.2, and the schedule goes off here too.

### D4. Publish

```bash
f publish --jurisdiction MA --cycle 2026 --build-id "$B26"
gmeta
states
pg -c "select jurisdiction, count(*) as donors, sum(amount) from gold.donor_jurisdiction group by 1 order by 1"
pg -Atc "select 'https://fundlens.org/donor/' || donor_id from gold.donor_jurisdiction group by 1, donor_id having count(*) = 2 order by min(amount) desc limit 3"
```

**Expected:** `published build … of MA 2026`, `exit=0`; `states` without `donor` in what is not loaded; a row for `MA`
beside `US`; three donor pages.

If the publish ends `exit=1`, run the same line again:

- `published build …`: done.
- `no loaded build for MA 2026`: the swap had happened, and only what follows it failed. Run `purge`, which prints
  `purged`, and go on. D5 takes the crosswalk's snapshot again.

In a private browser window, since the build ids have not changed and a window that has been there may keep its old
pages:

1. Open the first of the three pages.
2. Check that it splits the total between federal and Massachusetts, and lists gifts of both.
3. Open `https://fundlens.org/ma/2026/statewide/governor` and check that it has top donors.
4. Open the governor's page from there, `https://fundlens.org/candidate/MA-15710`, and check that 2026 has gift sizes.
5. Open `https://fundlens.org/ma/2024` and check that the note no longer lists donors as not loaded.

No page shows the contributor count, so read the governor's from the API:

```bash
echo 'import json, urllib.request as u; r = u.Request("https://api.fundlens.org/v1/candidates/MA-15710", headers={"User-Agent": "data-extract/1.0"}); print([(c["cycle"], c["contributor_count"], sum(s["donors"] or 0 for s in c["gift_sizes"])) for c in json.load(u.urlopen(r))["cycles"]])' | py
```

**Expected:** 2024 and 2026, each with a contributor count and the same number again, its gift sizes' donors.

The methodology page gets its Massachusetts figure after D5, with the PR that records the run: check it there then.

Wrong on the page: [take the donors off](#the-donors-are-wrong).

### D5. The weekly command, by hand, and the snapshot

The same day, straight after D4. About 1 h 30 min. It pushes the monitors, as a Sunday does.

A snapshot is taken once a UTC day. If one was taken today before D4, by hand or by a run, this would print `already
took snapshot`, and the public files would be from before the publish. Only then, wait for the next UTC day that is not
a Sunday.

```bash
time docker exec "$W" opentelemetry-instrument fundlens run --scheduled --dataset --cycle 2026 2>&1 | tee weekly-donors.txt; echo "exit=${PIPESTATUS[0]}"
grep -v '^{' weekly-donors.txt | grep -E '^MA|^warning|returning|state threshold|published build|snapshot'
py < check_dataset.py | awk '/^contribution/ { split($1, p, "/"); rows[p[3]] += $2; donors[p[3]] += $4; next } { print } END { for (c in rows) print c, rows[c], "rows,", donors[c], "with a donor_id" }'
```

**Expected:** `MA 2026: build …` with `state threshold …` and a line of `… new contributor keys of …`; `MA 2024:
restamped build …, … of … contributions changed donor`; no `MA: failed`;
`published build …` twice; `took snapshot <today>`; `exit=0`; then a line each for 2024 and 2026 whose second number is
above 0 and under the first: the rest are gifts the join guard refused a donor. The files are now one per bucket, 256 a
cycle at most.

Then record the run in the [Log](#log), counts only, and D3's load in [capacity.md](../capacity.md).

## Ballot measures

Puts the ballot measure tables (NEU-3139; state foundation spec §7) in both live cycles and in the dataset. A build has
them only if it was transformed after NEU-3139 was deployed, and from 2027 the weekly run builds neither cycle, so both
are rebuilt by hand. **One sitting of about 2 h 30 min**, not on a Sunday.

1. Do step 0, then D1 without its trial.
2. Do 2.1, 2.2 and 2.3. Expect 3.3's comparison once donors are done, not 2.3's: `donor`, `donor_top_recipient` and
   `search_entity` differ and nothing else does.
3. Do 2.4's first block.
4. Do 3.1, 3.2, 3.3 and 3.4's first block.
5. Do step 4. If today's snapshot was taken already, do it on the next day that is not a Sunday.

After step 4 of these, `states` no longer has `ballot_measure` in what is not loaded: a state has it once every live
cycle's build does. Each cycle's own pages stop listing ballot measures as not loaded at its publish.

After step 5, read the snapshot's tables:

```bash
echo 'import json, urllib.request as u; r = u.Request("https://data.fundlens.org/v1/latest/manifest.json", headers={"User-Agent": "data-extract/1.0"}); m = json.load(u.urlopen(r)); print(m["snapshot_date"], {t: v["rows"] for t, v in m["jurisdictions"]["MA"]["tables"].items() if t.startswith("ballot")}, any(t.startswith("ballot") for t in m["tables"]))' | py
```

**Expected:** today's date, `{'ballot_measure': 14, 'ballot_measure_committee': 37, 'ballot_measure_spending': 77}`, or a
little more of the last two, and `False`.

**`ChecksFailed` naming `silver_ballot_measure_committee_receipts.sql`:** a committee's counted receipts are not the
figure OCPF gives, at the same cash on hand. Nothing was uploaded and the live build stays. Run `extract` and `transform`
once more, since OCPF may have changed between the two. If it fails again, open a ticket.

## Ballot measure totals

Puts gold's three ballot measure tables (NEU-3140) live. Gold is built whole from the live silver, so nothing is
extracted, transformed or resolved: one load and one publish of the 2026 build that is live already. **About 45
minutes**, not on a Sunday, and **before the API that reads the tables is merged**.

1. Do step 0.
2. Check that the worker has the new models:

   ```bash
   docker exec "$W" ls sql/gold/32_ballot_measure.sql && docker exec "$W" python -m fundlens.deploy_gate
   ```

   **Expected:** the path, and `nothing is running in the worker; the deploy may proceed`.
3. Load 2026's live build again:

   ```bash
   B26=$(pg -Atc "select jurisdictions->'MA'->'2026'->>'build_id' from gold.meta"); echo "B26=$B26"
   load_ma 2026 "$B26"
   ```

   **Expected:** about 23 minutes. `ballot_measure_committee: 37 rows`, `ballot_measure: 14 rows`, `exit=0`, and `peak …
   GiB: ok`. **`OVER 38, STOP`** means what it does in 2.2.
4. Compare it with what is live:

   ```bash
   time f compare-gold | tee compare-measures.txt
   grep -v ': equal$' compare-measures.txt
   ```

   **Expected:** about 11 minutes; `exit=1`, since live gold has no such tables: three lines, one per ballot measure
   table, each `only in gold_build`. Every other table, 32 of them, is `equal`. **If another differs,** do what 2.3 says.
5. Read the totals:

   ```bash
   pg -c "select measure_id, raised_support, raised_oppose, in_kind_support, in_kind_oppose, spending_support, spending_oppose from gold_build.ballot_measure order by cycle, number"
   ```

   **Expected:** 14 rows. 2024's question 2 has 950000.00 raised for and 5318258.02 against, and 15600360.49 in kind for.
6. Publish:

   ```bash
   f publish --jurisdiction MA --cycle 2026 --build-id "$B26"
   gmeta
   ```

   **Expected:** `published build … of MA 2026`, `exit=0`, and both lines of `gmeta` with the same builds of `MA`.

7. Merge the API's PR. Once the API's container runs the merge commit, clear the edge, which can keep a cycle's
   answer without its measures for a week, and read a measure:

   ```bash
   purge
   curl -s https://api.fundlens.org/v1/states/MA/measures/2024/2 | jq '.support.raised, .oppose.raised, (.oppose.top_donors | length)'
   curl -s https://api.fundlens.org/v1/states/MA/cycles/2024 | jq '.ballot_measures | length'
   ```

   **Expected:** `purged`; 950000, 5318258.02 and a count over 0; then 5.

Then record the run in the [Log](#log), and the load in [capacity.md](../capacity.md).

**A rollback after this** puts back a gold without the tables. Once the API reads them, its state cycle and ballot
measure routes would then answer 500 until the next publish.

## Ballot measure givers with no donor

Puts the kind `contributor` in `ballot_measure_top_donor` (NEU-3458; state foundation spec §7): a person's gifts that
have no donor. As for the [totals](#ballot-measure-totals), one load and one publish of the 2026 build that is live
already. **About 45 minutes**, not on a Sunday, and **before the API that serves the kind is merged**. Until then the
API leaves those rows out, so its lists skip their ranks.

1. Do step 0.
2. Check that the worker has the new model:

   ```bash
   docker exec "$W" grep -c contributor_key sql/gold/ddl/ballot_measure_top_donor.sql && docker exec "$W" python -m fundlens.deploy_gate
   ```

   **Expected:** `1`, and `nothing is running in the worker; the deploy may proceed`.
3. Load 2026's live build again:

   ```bash
   B26=$(pg -Atc "select jurisdictions->'MA'->'2026'->>'build_id' from gold.meta"); echo "B26=$B26"
   load_ma 2026 "$B26"
   ```

   **Expected:** about 23 minutes. `ballot_measure_top_donor: 1379 rows` on the builds of 2026-12-31, `exit=0`, and
   `peak … GiB: ok`. **`OVER 38, STOP`** means what it does in 2.2.
4. Compare it with what is live. `compare-gold` leaves a state's rows out, so the second command compares the other
   kinds' rows, by what each gave:

   ```bash
   time f compare-gold | tee compare-contributors.txt
   pg -Atc "select count(*) from (select measure_id, side, kind, donor_id, organization_key, committee_id, name, amount from gold_build.ballot_measure_top_donor where kind <> 'contributor' except select measure_id, side, kind, donor_id, organization_key, committee_id, name, amount from gold.ballot_measure_top_donor) as new"
   ```

   **Expected:** about 11 minutes; every table `equal`, 35 of them, the top donors' with the new `contributor_key` not
   compared, and `exit=0`; then `0`: the kind only pushes others down or out of a list. **If a table differs,** do what 2.3 says.
5. Read the largest gift that was missing:

   ```bash
   pg -c "select rank, kind, name, amount from gold_build.ballot_measure_top_donor where measure_id = 'MA-2024-question-2' and side = 'oppose' order by rank limit 3"
   ```

   **Expected:** rank 1 is a `contributor` with 2500000.00.
6. Publish:

   ```bash
   f publish --jurisdiction MA --cycle 2026 --build-id "$B26"
   gmeta
   ```

   **Expected:** `published build … of MA 2026`, `exit=0`, and both lines of `gmeta` with the same builds of `MA`.
7. Merge the API's PR. Once the API's container runs the merge commit, clear the edge and read the measure:

   ```bash
   purge
   curl -s https://api.fundlens.org/v1/states/MA/measures/2024/2 | jq -c '.oppose.top_donors[0]'
   ```

   **Expected:** `purged`; then rank 1, kind `contributor` and 2500000.

Then record the run in the [Log](#log), and the load in [capacity.md](../capacity.md).

## Ballot measure pages

The site's pages (NEU-3141) read what is live already, so nothing is loaded or published. The API's answer for a
committee gains its `ballot_measures`, and the edge can keep an older answer for a week, whose page then lacks the
section. Once the API's container runs the merge commit, do step 0, then clear the edge and read a committee:

```bash
purge
curl -s https://api.fundlens.org/v1/committees/MA-95507 | jq -c '[.cycles[] | {cycle, ballot_measures}]'
```

**Expected:** `purged`; then 2026 with none, and 2024 with question 2, `support`.

## Spending

Puts Massachusetts' operating expenditures (NEU-3143, NEU-3144; state foundation spec §9) in both live cycles and in the
dataset. A build has them only if it was transformed after NEU-3143 was deployed, and the weekly run builds neither
cycle, so both are rebuilt by hand, after NEU-3144's PR is deployed to the API and the worker. **One sitting of about
2 h 30 min**, not on a Sunday.

**If the worker still has the code from before NEU-3144,** the load leaves the spending out and everything else looks
right. Step 2 checks.

1. Do step 0.
2. Check that the worker has the new models:

   ```bash
   docker exec "$W" grep -c jurisdiction sql/gold/ddl/payee_top_payer.sql && docker exec "$W" python -c 'from fundlens import paths; print("held out:", sorted(paths.STATE_HELD_OUT))'
   ```

   **Expected:** `2`, and `held out: []`.
3. Do D1 without its trial.
4. Paste the spending check, [below](#the-spending-check).
5. Do 2.1 and 2.2. `transform` also prints `operating_expenditure`, about 131,000 rows.
6. Compare 2024 with what is live:

   ```bash
   time f compare-gold | tee compare-spending-2024.txt
   grep -v ': equal' compare-spending-2024.txt
   pg -Atc "select count(*) from gold.payee old left join gold_build.payee new using (payee_id) where exists (select from gold.payee_cycle c where c.payee_id = old.payee_id and c.jurisdiction = 'US') and (new.payee_id is null or new.display_name <> old.display_name or (old.city is not null and new.city is distinct from old.city) or (old.state is not null and new.state is distinct from old.state))"
   py staged 2024 < check_spending.py; echo "exit=$?"
   ```

   **Expected:** about 11 minutes; `exit=1`, since four tables differ:

   - `payee`, by about 42,000 rows more in `gold_build`: the payees Massachusetts alone paid. The rows only in `gold` are
     federal payees it paid too, each with a greater total, and some with a city or state they lacked.
   - `search_entity`, by those payees, and by donors.
   - `donor` and `donor_top_recipient`, as every rebuild since [Donors](#donors).

   Every other table is `equal`, `payee_top_payer` with its new `jurisdiction` not compared. Then `0`: no federal payee
   lost its page, its name or its place. Then the three `MATCH` lines below. **If anything else differs,** do what 2.3 says.
7. Do 2.4's first block.
8. Do 3.1 and 3.2. `transform` prints about 141,000 rows of `operating_expenditure`.
9. Compare 2026 the same way:

   ```bash
   time f compare-gold | tee compare-spending-2026.txt
   grep -v ': equal' compare-spending-2026.txt
   pg -Atc "select count(*) from gold.payee old left join gold_build.payee new using (payee_id) where exists (select from gold.payee_cycle c where c.payee_id = old.payee_id and c.jurisdiction = 'US') and (new.payee_id is null or new.display_name <> old.display_name)"
   py staged 2026 < check_spending.py; echo "exit=$?"
   ```

   **Expected:** the same four tables, then `0`, then three `MATCH` lines. This query leaves out the place: one that
   2024's payments filled in can change with 2026's.
10. Do 3.4's first block. **Expected:** as there, and `states` no longer has `operating_expenditure` in what is not loaded.
11. Read the check again, from the public API:

    ```bash
    for c in 2024 2026; do py live $c < check_spending.py; echo "exit=$?"; done
    ```

    **Expected:** six `MATCH` lines. A committee's counted spending and its payments not counted add up to the spending
    OCPF's site gives. These were the figures in the dev stack on 2027-01-02:

    | Cycle | Committee | Counted, as its page shows | Not counted | OCPF |
    | --- | --- | --- | --- | --- |
    | 2024 | `MA-15710` Healey Committee | 1,561,996.48 | 1,200,000.00 | 2,761,996.48 |
    | 2024 | `MA-15563` Wu Committee | 864,948.52 | 1,000,000.00 | 1,864,948.52 |
    | 2024 | `MA-11035` Republican State Committee | 1,149,906.12 | 7,232.87 | 1,157,138.99 |
    | 2026 | `MA-15710` Healey Committee | 9,753,300.75 | 1,383,445.59 | 11,136,746.34 |
    | 2026 | `MA-15563` Wu Committee | 2,322,962.34 | 0.00 | 2,322,962.34 |
    | 2026 | `MA-11035` Republican State Committee | 2,054,333.25 | 0.00 | 2,054,333.25 |

    `DIFFERS` by one report: see 2.3. 2026 grows with December's bank reports.
12. In a browser, open `https://fundlens.org/committee/MA-15563` and check that *Spending* has a total of `$2,322,962` or
    a little more, a chart of categories, top payees, and the sentence that independent expenditures are not counted.
13. Do step 4. If today's snapshot was taken already, do it on the next day that is not a Sunday. Then read its tables:

    ```bash
    echo 'import json, urllib.request as u; r = u.Request("https://data.fundlens.org/v1/latest/manifest.json", headers={"User-Agent": "data-extract/1.0"}); m = json.load(u.urlopen(r)); print(m["snapshot_date"], [f["path"] for f in m["jurisdictions"]["MA"]["tables"]["operating_expenditure"]["files"]])' | py
    ```

    **Expected:** today's date, and a path under `operating_expenditure/jurisdiction=MA/cycle=2024/` and one under
    `…/cycle=2026/`.

Then record the run in the [Log](#log), with step 11's figures, and both loads in [capacity.md](../capacity.md).

**A rollback after this** takes off 2026's spending alone: `gold_prev` is step 7's gold, which has 2024's. 2026's pages
say again that it is not loaded, and so does `states`, since not every cycle has it.

### The spending check

It compares three committees' spending with OCPF's own site. Paste it in step 4:

```bash
cat > check_spending.py <<'PY'
"""Three committees' spending, fundlens against OCPF's own site: `check_spending.py staged|live <cycle>`."""
import json
import os
import sys
import urllib.request

import duckdb
import psycopg

from fundlens import paths
from fundlens.settings import get_settings

where, cycle = sys.argv[1], int(sys.argv[2])
COMMITTEES = {15710: "Healey Committee", 15563: "Wu Committee", 11035: "Republican State Committee"}
schema = {"staged": "gold_build", "live": "gold"}[where]


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "data-extract/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def dollars(text):
    return round(float(text.replace("$", "").replace(",", "")), 2)


def reports(cpf_id, kind):
    """What the filer's page lists: kind 3 is its year-end summaries, 1 its bank reports."""
    page = get(f"https://api.ocpf.us/reports/reportList/{cpf_id}?baseReportTypeId={kind}&pageSize=200")
    return [r for r in page["items"] if not r["isAmended"]]


def ocpf(cpf_id):
    """The year-end report of each year of the cycle, or its bank reports while it has none."""
    year_ends, banks = reports(cpf_id, 3), reports(cpf_id, 1)
    total = 0.0
    for year in (cycle - 1, cycle):
        closed = [r for r in year_ends if r["reportYear"] == year]
        months = [r for r in banks if r["reportYear"] == year and r["expenditureTotal"]]
        total += sum(dollars(r["expenditureTotal"]) for r in closed or months)
    return round(total, 2)


with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    [(build,)] = conn.execute(
        f"SELECT jurisdictions->'MA'->%s->>'build_id' FROM {schema}.meta", (str(cycle),)
    ).fetchall()
    totals = dict(
        conn.execute(
            f"SELECT committee_id, total_operating_expenditures FROM {schema}.committee_cycle"
            " WHERE cycle = %s AND committee_id = ANY(%s)",
            (cycle, [f"MA-{cpf_id}" for cpf_id in COMMITTEES]),
        ).fetchall()
    )
if where == "live":
    for committee_id in totals:
        page = get(f"https://api.fundlens.org/v1/committees/{committee_id}")
        totals[committee_id] = next(
            c["total_operating_expenditures"] for c in page["cycles"] if c["cycle"] == cycle
        )
silver = paths.local_path(
    get_settings().data_dir, paths.silver_partition("operating_expenditure", cycle, build, "MA")
)
uncounted = dict(
    duckdb.sql(
        f"SELECT committee_id, sum(amount) FROM read_parquet('{silver}/*.parquet')"
        " WHERE NOT counted GROUP BY committee_id"
    ).fetchall()
)
same = True
for cpf_id, name in COMMITTEES.items():
    counted = float(totals[f"MA-{cpf_id}"])
    apart = float(uncounted.get(f"MA-{cpf_id}", 0))
    theirs, ours = ocpf(cpf_id), round(counted + apart, 2)
    same &= theirs == ours
    print(
        f"{'MATCH' if theirs == ours else 'DIFFERS'} MA-{cpf_id} {name}: fundlens {counted:,.2f}"
        f" + {apart:,.2f} not counted = {ours:,.2f}, OCPF {theirs:,.2f}"
    )
sys.exit(not same)
PY
```

**Expected:** no output.

## The trial of donors

Which federal donors Massachusetts' contributors would join (NEU-3134; state foundation spec §8). It changes nothing
the site, the dataset or the weekly run reads, so it can be run again at any time but one: **not on a Sunday**, since
the weekly run cannot open the working file while the trial copies it. It needs a transformed build of the cycle,
free disk for a copy of the working file (about 14 GB), and no deploy of the worker while it runs.

After step 0:

```bash
docker exec -e RESOLVE_STATE_THRESHOLD=0.95 "$W" fundlens resolve --jurisdiction MA --cycle 2024 --trial 2>>stderr.log; echo "exit=$?"
```

The threshold is given for a state that has no `join_threshold` yet: it must be the one the check is to pass at.
Massachusetts has had 0.95 since NEU-3138, and a trial uses it when none is given.

**Expected:** `trial of MA 2024: build …`; the keys joined exactly, linked and joining no donor; `join guard: … exact
and … linked joins refused; … keys of new donors with several middle initials`; `dollars: …`, the same groups by what
they gave; `state threshold 0.95`; `wrote resolution/trial/jurisdiction=MA/cycle=2024/…` twice; the seconds and peak
memory; `exit=0`. The join guard's two lines are what the rule costs. It prints counts only. `join.parquet` names
people: never copy a row of it into git, a PR or Linear.

`a resolve stopped before its crosswalk was written`: the last weekly resolve did not finish. Finish it first
([weekly.md](weekly.md)).

To try another state threshold, which the command's output then names (raising it is not the answer to a failed
[join check](#the-join-check)):

```bash
docker exec -e RESOLVE_STATE_THRESHOLD=0.99 "$W" fundlens resolve --jurisdiction MA --cycle 2024 --trial 2>>stderr.log
```

Each run replaces the cycle's last trial. The setting is a trial's alone: the donors that are published are resolved at the
`join_threshold` in `src/fundlens/states/__init__.py`, which is also what a trial uses when the setting is unset.

## The join check

Whether the trial's joins can be trusted (NEU-3135, NEU-3138; state foundation spec §8, ADR-0017): 200 joined pairs
and 200 near misses of the last trial, each labelled by two models, with a third settling what they do not agree on. At
least 95% of the joined pairs must be one person. The joins are those the **join guard** lets through (NEU-3450). A key
joins a donor only when both hold, and one that fails carries no donor at all:

- the donor's keys, with the joining key, hold at most one distinct middle initial;
- a key the crosswalk did not hold has the first name, last name and ZIP5 of a key the donor already had.

A new sample leaves out every Massachusetts key that an earlier sample of the cycle holds, so it never measures the same
joins again. Nobody labels anything by hand. It changes nothing the site, the dataset or the weekly run reads. **Not on
a Sunday**, as for the trial, and best on the day of the trial: the first run reads the donors as the working file has
them then. The models are billed, for 1,200 short requests at most; a pair a model has labelled is never put to it
again. It prints counts only: the labels name people and stay in the private bucket.

After step 0, and only as [the one run left](#the-one-run-left) says:

```bash
f validate --jurisdiction MA --cycle 2024 --seed 3
```

**Expected:** `sample …: 200 joined pairs (… exact, … linked) of … joined keys, 200 near misses of …`; `… keys left out:
an earlier sample holds them`; a line of counts for each of the three models; `the first two agreed on … of 400 pairs;
the third settled …`; `precision … of 200 joined pairs, 95% interval … to …`; then `passed` and `exit=0`, or `failed`
and `exit=1`.

- `… requests to … failed` or `every request of a batch failed`: run it again. It asks only for what it has no label for.
- `… replies of … were no verdict: not scored`: run it again. The same a second time: use another model in its place,
  `JOIN_CHECK_FIRST_MODEL`, `JOIN_CHECK_SECOND_MODEL` or `JOIN_CHECK_THIRD_MODEL`. `docker exec -e
  JOIN_CHECK_THIRD_MODEL=<model> "$W" fundlens validate --jurisdiction MA --cycle 2024 --seed 3` sets one for one run.

Passed or failed, add an entry to the [Log](#log), counts only: the sample's id, seed and size, the threshold, the
three models, how many pairs the first two agreed on, the precision and its interval.

If it passed, the threshold becomes the state's `join_threshold`, and [Donors](#donors) publishes the joins.

If it failed, stop: Massachusetts stays live without donors. Do not raise the state threshold and try again. In 2024
that was already not enough at the highest there is, 1, where only exact joins are left ([Log](#log), 2026-12-29).
Nor try other rules or seeds until one sample passes: that would not show that the joins are good.

### The one run left

The join guard was found by reading the two samples that failed. Of their 47 joins labelled two people, 39 went to a
donor whose keys hold more than one middle initial. A sample cannot confirm a rule found by reading it, so the guard gets
one fresh sample, and only one. **It was used on 2026-12-31, and passed** ([Log](#log)); do not run it again:

1. Check that the worker runs a commit with the join guard (NEU-3450).
2. Run [the trial](#the-trial-of-donors) at 0.95.
3. Run the check above with `--seed 3`, **once**. Running that line again because a request failed or a reply was no
   verdict is the same run: it reads the same sample back. A new seed, or a new trial, is not.
4. Add the [Log](#log) entry, with the trial's keys and dollars joined and refused.

**Fewer than 200 joined pairs:** record the number, and score it as it is. Do not loosen the guard.

**If it passed:** 0.95 becomes Massachusetts' `join_threshold` (NEU-3138), and [Donors](#donors) publishes the joins.

**If it failed:** stop. No second rule and no seed 4. Tom decides whether to publish Massachusetts' donors on their own,
not joined to federal ones.

## Rolling back

`publish --rollback` swaps all of gold, federal and state, with the publish before it. It takes no `--jurisdiction`.
`gmeta` says what it would go to: read it first.

### The publish just made is wrong

`gmeta`'s `gold_prev` line is the state you want: no Massachusetts after 2.4, 2024 alone after 3.4.

```bash
gmeta
f publish --rollback
gmeta
live
states
```

**Expected:** `rolled back: build … is live`, `build … is now gold_prev`, `exit=0`; `gmeta`'s two lines swapped;
`live` without the cycle rolled back; then `[]` after 2.4, or 2024 alone after 3.4.

**If it ends `exit=1`, do not run it again yet:** a rollback that already swapped would swap the bad build back in.

1. Run `gmeta`, and compare it with the one printed before the rollback.
2. If the two lines swapped, the rollback happened and only the purge failed. Run `purge`, which prints `purged`.
3. Run `live`. If it still names the cycle rolled back, stop and ask for help before the next load.
4. If the lines did not swap, nothing changed. Run the block again.

**Forward again:** run the same block a second time. A second rollback returns to the bad publish; it never goes
one further back.

### The donors are wrong

After [D4](#d4-publish), and before anything else publishes. Both of `gmeta`'s lines name the same builds, so it cannot
tell the two apart: count the state's donors instead.

1. [Turn the schedule off](weekly.md#facts) (*The schedule*). The live builds' silver has the donor_ids, so any later
   load brings the donors back.
2. Count, roll back, and count again:

   ```bash
   madonors() { for s in gold gold_prev; do pg -Atc "select '$s', count(*) from $s.donor_jurisdiction where jurisdiction = 'MA'"; done; }
   madonors
   f publish --rollback
   madonors
   states
   ```

   **Expected:** `gold` with donors and `gold_prev` with 0; `rolled back: …`, `exit=0`; the two swapped; `states` with
   `donor` among what is not loaded.
3. Open a ticket. The schedule stays off until it is fixed.

**If the rollback ends `exit=1`,** run `madonors` before anything else. `gold` with 0: it happened, so run `purge`. `gold`
with donors: it did not, so run the rollback again.

A gift's row in the API keeps its donor_id, which it reads from the silver.

### Take Massachusetts out altogether

The weekly run then leaves it out too: it builds only a state with a live build. Pause `fundlens/state-ma` in Kuma, or it
goes down 7.5 days after its last push.

For when `gold_prev` also holds Massachusetts: both cycles must go, or a weekly run has published since. Take the
state out of `live.json`, then load and publish the current federal cycle from the build already live. About an
hour. Not across a Sunday 03:00 UTC.

Once `live.json` is changed, finish the procedure: the site still shows the state, but any later load leaves it out.

```bash
echo 'from fundlens import markers; from fundlens.r2 import R2; from fundlens.settings import get_settings; markers.write_live(R2.from_settings(get_settings()), {}, "MA")' | py
live
read -r FC FB <<< "$(pg -AtF ' ' -c "select key, value->>'build_id' from gold.meta, jsonb_each(cycles) order by key::int desc limit 1")"; echo "$FC $FB"
f load --cycle "$FC" --build-id "$FB"
f compare-gold
```

**Expected:** `live` with `US` alone; the current federal cycle and its build, the same as `live` has for it; a load
of `cycle: 24 rows` (25 once 2028 is built); then every table `equal` and `exit=0`. Only then:

```bash
f publish --cycle "$FC" --build-id "$FB"
states
```

**Expected:** `published build … of …`, `exit=0`, then `[]`. Check the site in a private window: when `$FB` was already
the live gold build, its `ETag` does not change, so a browser that has been there can keep the old answer until the
next weekly run.

This publish also deletes the current federal cycle's older silver builds from R2, last week's among them. Rolling it
back does not need them.

The silver builds stay in R2. To put the state back before anything else publishes, `f publish --rollback`; later,
load and publish 2024's and 2026's builds again, from 2.2 with `. ./builds.txt`.

### The dataset

A rollback does not touch the public bucket. The next snapshot, by hand on another day or with Sunday's run, is
taken from what is live then. Dated snapshots already taken keep their Massachusetts files.

## Log

Append; never rewrite.

### 2026-12-28 — Runbook written, and rehearsed in the dev stack (NEU-3132)

Steps 2 to 4 and both rollbacks were run in the dev stack, on OCPF's real files of the day beside a small federal
fixture. That is where the expected counts come from. Times, memory and disk could not be rehearsed there: the
figures quoted are production's of 2026-12-26 (NEU-3129, [capacity.md](../capacity.md#gold-load-with-jurisdictions)).
Nothing has been run in production yet.

All six receipts figures matched OCPF's site to the cent. 2026's total from individuals, $121.7M against 2024's
$64.5M, is real: it is a governor's year, and two candidates' own money is over $25M of it.

### 2026-12-28 — Both cycles published (NEU-3132)

Steps 0 to 4 on `vm-01`, 20:11 to 22:13 UTC, with the worker and the API on `3d9b258`. Massachusetts 2024 and 2026 are
live, and nothing had to be rolled back.

| | 2024 | 2026 |
| --- | --- | --- |
| Build | `20261228T201259Z` | `20261228T205820Z` |
| Contributions | 812,682 | 909,889 |
| Races | 305 | 302 |
| Unmatched filings | 194 | 127 |
| Load | 19m46s | 20m28s |
| Peak memory | 32.58 GiB | 32.35 GiB |
| Free disk | 754 → 677 GiB | 752 → 674 GiB |
| `compare-gold`, before the publish | 8m36s, 31 of 31 equal | 8m28s, 31 of 31 equal |

Every count was the rehearsal's. The three committees' receipts, the same from the public API and from OCPF's site:

| Committee | 2024 | 2026, to 2026-11-30 |
| --- | --- | --- |
| `MA-15710` Healey Committee | 3,264,882.97 | 10,703,099.62 |
| `MA-15563` Wu Committee | 1,941,519.62 | 3,102,739.77 |
| `MA-11035` Republican State Committee | 1,059,564.65 | 2,031,544.46 |

`/ma`, `/ma/2024`, `/ma/2026`, a race of each cycle and the Healey Committee's page loaded, each saying that donors,
ballot measures and spending are not loaded yet. Federal race pages loaded as before.

The snapshot of 2026-12-28 took 12m08s and removed 2026-11-29's. Read back from `data.fundlens.org`, `contribution` has
812,682 rows for 2024 and 909,889 for 2026, none with a `donor_id`.

Loads took about half what they had on the old host, so the run was about 2 hours with the waits between steps.

### 2026-12-29 — The join check of 2024 failed twice (NEU-3138, recorded by NEU-3438)

On `vm-01`, scored at 21:12 and 21:51 UTC, on build `20261228T201259Z` and model `20261220T220707Z`. **Massachusetts'
donors are not published:** its `join_threshold` is unset, and nothing the site, the dataset or the weekly run reads
has changed. No person checked any label.

| | First check | Second check: exact joins only |
| --- | --- | --- |
| State threshold | 0.95 | 1 |
| Sample | `cf3fedece0af`, seed 1 | `6ab02009169a`, seed 2 |
| Size | 200 joined pairs (63 exact, 137 linked), 200 near misses | 200 joined pairs (all exact), 200 near misses |
| Joined pairs: same person, different, unsure | 154, 35, 11 | 184, 12, 4 |
| **Precision** (95% interval) | **77.0%** (70.7 to 82.3) | **92.0%** (87.4 to 95.0) |
| The first two models agreed on | 305 of 400 pairs, 76.3% | 361 of 400 pairs, 90.3% |
| Result, at 95% needed | failed | failed |

The models were the same for both: `deepseek-ai/DeepSeek-V4-Flash`, then `Qwen/Qwen3-235B-A22B-Instruct-2507`, with
`zai-org/GLM-5.3` settling. The second was set for these runs with `JOIN_CHECK_SECOND_MODEL`, because the default of
the day, `Qwen/Qwen3.8-Max`, hung.

- **The second check never printed a score.** The command was run three times and exited 1 each time, and GLM-5.3 never
  answered for one near miss. The figures were counted from the stored labels by the check's own rules. The pair without
  a label is not a joined one, so it cannot change the precision.
- **A higher threshold does not fix the first.** Of its joined pairs, the 168 that were exact or scored 0.999 or more
  were 84.5% the same person (78.3 to 89.2).
- **The wrong joins clustered on donors with many keys.** In the first sample, 38 of the 56 joins to a donor of more
  than 40 keys were the same person, 67.9%, against 116 of the other 144, 80.6%. The federal donors may be over-merged.
  That is unproven.

What must land before the next run is in [The join check](#the-join-check).

### 2026-12-31 — The join check of 2024 passed with the join guard (NEU-3450)

On `vm-01`, on commit `bb0cb7e`, build `20261228T201259Z` and model `20261220T220707Z`. The guard was merged before the
sample was drawn. Nothing the site, the dataset or the weekly run reads has changed. No person checked any label.

**The trial**, at a state threshold of 0.95, on 2026-12-30: 214,842 contributor keys, 250 s, a peak of 27.96 GiB.

| | Keys | Dollars |
| --- | --- | --- |
| Joined: exact | 20,253 | $12,169,984 |
| Joined: linked | 33,364 | $15,929,052 |
| Refused: exact | 1,978 | $5,703,148 |
| Refused: linked | 22,975 | $8,878,268 |
| Joining no donor | 136,272 | $21,861,966 |

The guard refuses 8.9% of the exact joins and 40.8% of the linked ones, with 34.2% of the dollars that would have
joined. A further 91 keys, among those joining no donor, are of new donors with several middle initials.

**The check:**

| | Seed 3 |
| --- | --- |
| State threshold | 0.95 |
| Sample | `7083e97ecb34`, seed 3 |
| Size | 200 joined pairs (96 exact, 104 linked) of 53,288 joined keys, 200 near misses of 885 |
| Left out | 488 keys that an earlier sample holds; 43 whose donor has no record to compare |
| Joined pairs: same person, different, unsure | 195, 2, 3 |
| **Precision** (95% interval) | **97.5%** (94.3 to 98.9) |
| The first two models agreed on | 296 of 400 pairs, 74.0% |
| Result, at 95% needed | **passed** |

The models were `deepseek-ai/DeepSeek-V4-Flash`, then `Qwen/Qwen3-235B-A22B-Instruct-2507`, with `zai-org/GLM-5.3`
settling 104 pairs.

- **The command was run twice, on one sample.** The first time, one request to GLM-5.3 timed out, and it exited 1
  without a score. The second asked for that label alone.
- **The interval starts below 95%.** The pass mark is on the precision itself, so it passed, but a true figure a little
  under 95% is not ruled out.
- **Some joins are missed.** 43 of the 200 near misses were labelled the same person.

Next, in NEU-3138: 0.95 becomes Massachusetts' `join_threshold`, and [Donors](#donors) publishes the joins, once what it
says to settle first is settled.

### 2026-12-31 — Massachusetts' donors published (NEU-3138)

On `vm-01`, on commit `e6179d5` (PR #397), model `20261220T220707Z`, builds `20261228T201259Z` of 2024 and
`20261229T004723Z` of 2026, at a state threshold of 0.95.

**D1, the trial of 2026:** 245,288 contributor keys, 231 s, a peak of 30.98 GiB. 2026 had no sample of its own.

| | Keys | Dollars |
| --- | --- | --- |
| Joined: exact | 32,017 | $30,939,851 |
| Joined: linked | 39,056 | $21,838,501 |
| Refused: exact | 2,629 | $5,902,265 |
| Refused: linked | 25,773 | $35,074,941 |
| Joining no donor | 145,813 | $27,961,701 |

The guard refuses 28.6% of the keys that would have joined, with 43.7% of their dollars.

**D2, the resolves:**

| | 2024 | 2026 |
| --- | --- | --- |
| New keys, of all | 192,611 of 214,842 | 155,489 of 245,288 |
| Returning to the working file | 47 | 32 |
| Joined donors that stood | 56,346 | 75,298 |
| Refused a donor | 22,975 | 34,669 |
| New donors | 99,342 | 72,328 |
| Keys re-pointed, redirects | 6, 6 | 11, 9 |
| Time | 7m55s | 7m01s |

- **17 keys were re-pointed where 0 was expected,** so the run stopped until Tom said to go on. They came from 15
  donors, each now redirected. Two are in gold, with 13 federal gifts, $670.59, from 2016 to 2022. Those gifts stay on
  the retired donors' pages until the next `resolve --full`. Which of the possible causes it was is not established.

**D3, the load:** 22m49s, a peak of 34.51 GiB, 799 → 718 GiB free. `compare-gold` took 11m01s.

| Table | Only in `gold_build` | Only in `gold` |
| --- | --- | --- |
| `donor` | 231,790 | 60,097 |
| `donor_top_recipient` | 515,261 | 165,261 |
| `search_entity` | 231,794 | 60,102 |
| `donor_redirect` | 15 | 0 |

- **`donor_redirect` was not on the list of tables that may differ.** Its 15 rows are D2's redirects. It was published
  after checking that every donor's federal amount and count per cycle were the same in both, and that no live donor was
  missing.
- **No donor's name changed.** 1,199 donors already in gold gained an employer, occupation or address that no federal
  gift gives. Two totals fell, by $75 and $3: Massachusetts refunds.
- All six receipts matched OCPF's. The 2024 candidate with the most contributors had 5,969, and its gift sizes added up to
  it and to its total.

**D4, the publish:** 2m31s, live at 03:17 UTC. `gold.donor_jurisdiction` holds 231,803 donors and $129,184,632 for `MA`,
beside 14,281,939 and $64,947,716,927 for `US`. The donor, race, candidate and state pages showed what D4 expects, and the
API gave the governor 22,475 contributors in 2026 and 5,969 in 2024, the same as their gift sizes' donors.

**D5, the weekly command by hand:** 77m52s, `exit=0`, build `20261231T031823Z` of 2026 and of MA 2026, both published.

- **Massachusetts was resolved at 0.95** in 367 s: 34,974 new keys of 245,626, 34,731 of them refused a donor, 147 new
  donors, 0 keys re-pointed. A refused key is judged again every week, so about this many are new each Sunday.
- **Snapshot 2026-12-31** was taken of it. 2024 has 812,682 contributions, 749,603 with a `donor_id`, and 2026 has
  911,360, 801,564 with one. So 7.8% and 12.0% of the gifts have none.

### 2026-12-31 — Massachusetts' ballot measures built (NEU-3139)

On `vm-01`, on commit `5c4bc95` (PR #400), builds `20261231T181851Z` of 2024 and `20261231T190348Z` of 2026. *Ballot
measures*, steps 1 to 4, ran as one script that stops before a publish if a check fails. It never stopped, and took 1h30m.

| | 2024 | 2026 |
| --- | --- | --- |
| Measures | 5 | 9 |
| Links to a committee | 9 | 28 |
| Payments by others than committees | 6, $34,430.07 | 71, $185,004.01 |
| New keys, of all | 22,709 of 214,842 | 35,057 of 246,013 |
| Refused a donor | 22,419 | 34,802 |
| New donors | 3 | 180 |
| Keys re-pointed, redirects | 0, 0 | 0, 0 |
| Load, and its peak | 23m56s, 32.76 GiB | 23m03s, 33.25 GiB |

`compare-gold` found 29 of 32 tables equal each time. The rest are the three that a new resolve changes:

| Table | 2024, only in `gold_build` | only in `gold` | 2026, only in `gold_build` | only in `gold` |
| --- | --- | --- | --- | --- |
| `donor` | 176 | 173 | 989 | 809 |
| `donor_top_recipient` | 475 | 267 | 2,233 | 1,901 |
| `search_entity` | 175 | 172 | 990 | 810 |

- **All six receipts matched OCPF's,** 2024's from the two year-end reports, and 2026's from 2025's year-end and
  November's bank report.
- **`/v1/states` lists `ballot_measure` as loaded** since the second publish, by 19:49 UTC. No page shows a measure until
  NEU-3140.
- **Snapshot 2026-12-31 was deleted and retaken,** by Tom's call, rather than taken the next day as step 5 says. The
  weekly command by hand had taken it that morning, of build `20261231T031823Z`. `v1/2026-12-31/` had no manifest from
  20:17 to 20:26 UTC, and `latest/` stayed up. The new one, of build `20261231T190348Z`, took 12m28s and holds 14
  measures, 37 links and 77 payments, all under Massachusetts and none in the federal tables.

### 2026-12-31 — Ballot measure totals live (NEU-3140)

*Ballot measure totals*, steps 1 to 6, on `139dc66`: 2026's live build (`20261231T190348Z`) loaded again and published.
Load 22m35s, peak 32.58 GiB, free disk 726 → 646 GiB. `compare-gold` took 10m19s: the 32 tables equal, and the three
ballot measure tables `only in gold_build`. They hold 14 measures, 37 committees and 1,309 top donors (832 people, 447
organizations, 30 committees). Question 2 of 2024 has the expected figures. The publish pruned one silver build of
2026, the one before the live one: the build it replaced was the same one, so none older was kept.

### 2027-01-01 — Ballot measure givers with no donor live (NEU-3458)

*Ballot measure givers with no donor*, steps 1 to 6, on `88a2871`: 2026's live build (`20261231T190348Z`) loaded again
and published. Load 24m40s, peak 32.36 GiB, free disk 753 → 690 GiB. `compare-gold` took 10m23s: the 35 tables equal,
the top donors' without the new `contributor_key`, and no other kind's rows changed. The top donors went from 1,309 to
1,379: 204 people with no donor, $11,846,219.84 in all, came in, and 122 of the 832 donors and 12 of the 447
organizations fell below their list's 100. First against question 2 of 2024 is now the gift of $2,500,000. The publish
pruned no silver build.

### 2027-01-01 — A ballot measure's totals checked against OCPF (NEU-3141)

2024's question 2, as live on `https://api.fundlens.org/v1/states/MA/measures/2024/2`, against the committees' figures
that the state website's API gives (`https://api.ocpf.us/reports/ballotQuestions/byQuestion/2024`), 2023 and
2024 added up. OCPF also lists 2025, which is in the 2026 cycle: $4,000.00 in kind for 95507 and $49.00 raised by 95518.
All four are equal to the cent.

| Side | Committee | | OCPF 2023 | OCPF 2024 | fundlens |
| --- | --- | --- | --- | --- | --- |
| For | 95507 | Raised | 0.00 | 950,000.00 | 950,000.00 |
| For | 95507 | In kind | 1,102,713.61 | 14,497,646.88 | 15,600,360.49 |
| Against | 95518 | Raised | no report | 5,318,258.02 | 5,318,258.02 |
| Against | 95518 | In kind | no report | 93,763.81 | 93,763.81 |

Both cycles' builds already held the measures, and both already listed them as loaded, so the pages needed no rebuild
and no publish.

### 2027-01-02 — Spending live for 2024, and 2026 held (NEU-3144)

*Spending* on `vm-01`, 04:29 to 05:59 UTC, on `286ac10` (PR #411), as one script for each cycle that stops before the
publish if a check fails. **2024 is live with its spending. 2026's load peaked at 38.94 GiB, over 38, so it was not
published,** and its pages still say that spending is not loaded. NEU-3493 brings the peak down and publishes it.

| | 2024 | 2026 |
| --- | --- | --- |
| Build | `20270102T042940Z` | `20270102T051513Z`, loaded, not published |
| Payments in `operating_expenditure` | 130,861 | 141,473 |
| New keys, of all | 22,418 of 214,842 | 34,926 of 246,159 |
| Refused a donor | 22,418 | 34,830 |
| New donors | 0 | 69 |
| Keys re-pointed, redirects | 0, 0 | 0, 0 |
| Load, and its peak | 23m33s, 35.46 GiB | 22m40s, **38.94 GiB** |

`compare-gold` found 31 of 35 tables equal each time, and no federal payee lost its page or its name. In 2024 none
changed place either. The other four:

| Table | 2024, only in `gold_build` | only in `gold` | 2026, only in `gold_build` | only in `gold` |
| --- | --- | --- | --- | --- |
| `donor` | 1 | 1 | 237 | 168 |
| `donor_top_recipient` | 1 | 1 | 647 | 515 |
| `payee` | 42,163 | 3,490 | 44,529 | 10,938 |
| `search_entity` | 42,163 | 3,490 | 44,764 | 11,104 |

The spending check, 2024 from the public API and 2026 from `gold_build`. All six match OCPF's site to the cent, and so
did the six receipts:

| Cycle | Committee | Counted | Not counted | OCPF |
| --- | --- | --- | --- | --- |
| 2024 | `MA-15710` Healey Committee | 1,561,996.48 | 1,200,000.00 | 2,761,996.48 |
| 2024 | `MA-15563` Wu Committee | 864,948.52 | 1,000,000.00 | 1,864,948.52 |
| 2024 | `MA-11035` Republican State Committee | 1,149,906.12 | 7,232.87 | 1,157,138.99 |
| 2026 | `MA-15710` Healey Committee | 9,753,300.75 | 1,383,445.59 | 11,136,746.34 |
| 2026 | `MA-15563` Wu Committee | 2,322,962.34 | 0.00 | 2,322,962.34 |
| 2026 | `MA-11035` Republican State Committee | 2,054,333.25 | 0.00 | 2,054,333.25 |

- **The peak is one sample,** about 11 s into the last check, `gold_top_donor_not_self_funding.sql`, which reads no
  spending. The same stage of the six other loads with samples kept peaked between 31.9 and 34.5 GiB. The cause is not
  established.
- **One payee's total is below zero:** $775 in federal payments, and −$6,000 in Massachusetts, a payment reversed.
- **Payment numbers split payees** (NEU-3492). The Wu Committee's top payees of 2024 list one payroll firm many times,
  as `GUSTO NET <number>`. 480 of the 2,020 committees with such a list have a name that ends in a number in it.
- **No snapshot was taken.** The weekly run of 2027-01-03 takes the first with 2024's spending.

### 2027-01-02 — Spending live for 2026 (NEU-3493)

*Spending* for 2026 on `vm-01`, 07:07 to 07:50 UTC, on `04de57e` (PR #413), with the same script as the night before.
**2026 is live with its spending, and its load peaked at 32.83 GiB.** `/v1/states` no longer lists
`operating_expenditure` as not loaded.

| | 2026 |
| --- | --- |
| Build | `20270102T070716Z` |
| New keys, of all | 34,830 of 246,159, all refused a donor |
| New donors, keys re-pointed, redirects | 0, 0, 0 |
| Load, and its peak | 22m24s, 32.83 GiB, in `gold race_top_donor` |

- **The peak moved off the check.** `gold_top_donor_not_self_funding.sql` runs a cycle at a time since PR #413, and the
  worker stayed under 23 GiB through it. What the 38.94 GiB sample was is still not established.
- **`compare-gold`** found the same four tables differing as in the entry above, by the same row counts, and no federal
  payee lost its page or its name.
- **The checks:** 2026's three committees match OCPF's site to the cent, in spending, read from the public API, and in
  receipts, read from `gold_build`. The spending figures are those of the table above.
- The Wu Committee's page shows $2,322,962 of spending for 2026.
- **No snapshot was taken.** The weekly run of 2027-01-03 takes the first with both cycles' spending.
