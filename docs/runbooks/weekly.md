# Runbook: the weekly run

How fundlens rebuilds its current cycle every Sunday without anyone watching, and what to do when it doesn't
(NEU-2063; spec §5.1, §5.5, §5.6, §10.3, §10.5; deploy-hardening spec §4.7–§4.11). Prefect starts the run in the
worker every Sunday at 03:00 UTC ([Facts](#facts)). Steps 1–8 were done once, top to bottom, in November 2026: a
hand run of the current cycle, a rollback and roll forward, the task that started the run then, the two Kuma
monitors resumed, a forced failure through the task, and the first two Sundays checked. They are the record of that
setup and are not run again (2026-12-04, NEU-2724: that task was a Coolify scheduled task in `pipeline`, which has
since left). The sections after them are procedures, used when they are needed: [reading a run's output](#reading-a-runs-output), [a run missed](#a-run-missed),
[rolling back](#rolling-back) and [re-resolving with `--full`](#re-resolving-with---full). Append to the
[Log](#log) at the bottom; never rewrite it.

**Not in this runbook:** the dataset snapshot. Since 2026-11-18 the weekly run is `fundlens run --scheduled --dataset`,
which takes `fundlens dataset --snapshot` (NEU-2064) once every step has finished; its launch, and the check of the
first Sunday that publishes one, are [dataset-launch.md](dataset-launch.md) (NEU-2067). The cycles before the
current one are built once, by [backfill.md](backfill.md), and rebuilt only by
[re-resolving with `--full`](#re-resolving-with---full).

## Before you start

- NEU-2061 (`run`, `--scheduled`) and NEU-2062 (incremental resolution) are merged and deployed. Step 1.1
  checks.
- The backfill is done ([backfill.md](backfill.md), NEU-2060): every cycle from 1980 to 2026 is live with donors,
  and `/data/fundlens/resolution/resolve.duckdb` is the working file the next incremental resolution reads.
- The laptop is on the tailnet, `ssh hetzner-01` works, `~/projects/fundlens` is a clone of this repo, `gh` and `jq`
  are installed, and you can sign in to Coolify, Kuma (`https://kuma.tail1afe5a.ts.net`), Bugsink
  (`https://bugsink.neuroticsasquat.ch`) and Discord `#alerts`.

## Facts

| What | Value |
| --- | --- |
| Host | `music-box-dancer` (tailnet `hetzner-01`) |
| The API's resource | `fundlens`, UUID `lvch8zyndujjzkz16ksys8im` ([coolify-setup.md](coolify-setup.md) Log): a Docker Compose resource from `docker-compose.prod.yml`, with `api` alone since 2026-12-04 (NEU-2724, Log). Nothing of the pipeline runs in it. It created the four volumes the worker mounts, which keep its UUID in their names. `fl api` names `api`'s container |
| The worker | `fundlens-worker`, UUID `edepgc6do1ev7elxvkpmkpnv`, a Docker Compose resource of its own in project `fundlens` since 2026-12-03 (NEU-2720), from `docker-compose.worker.yml`: the same image as the API's, the four volumes `bronze`, `silver`, `scratch` and `resolution` (the `lvch8zyndujjzkz16ksys8im_*` volumes the API's resource created, declared `external`), `mem_limit: 40g`. Its process is a Prefect worker on pool `fundlens-jobs`, which registers deployment `fundlens-weekly/scheduled` at every start, its schedule active since the cutover (2026-12-04, NEU-2723). **The weekly run and every hand command run in it,** as `docker exec "$W" …` (session setup), where the deploy gate sees it. Its pre-deployment command is the gate, `python -m fundlens.deploy_gate`. Auto Deploy is on, with the same watch paths as the API's resource |
| The two environments | The worker's Coolify environment was copied from `pipeline`'s on 2026-12-03, plus `PREFECT_API_URL` (`http://prefect-server:4200/api`) and `PREFECT_API_AUTH_STRING` (vault item `prefect-server`). Every variable only the pipeline reads (`CLOUDFLARE_*`, `DEEPINFRA_API_KEY`, `ADJUDICATE_MODEL`, `KUMA_PUSH_*`, `DUCKDB_*`, `DATASET_COPY_WORKERS`) is read by the worker alone: since `pipeline` left, nothing in the API's resource reads one, and since 2026-12-04 none is in the API's Coolify UI. Keep it so: Coolify passes every UI entry of a resource to each of its containers, whether its compose file names the variable or not, and an entry deleted from the UI stays in the containers until the resource is redeployed (Log, 2026-12-04). The rest, `DATABASE_URL`, the `R2_*`, `LOG_LEVEL`, `SENTRY_DSN` and `OTEL_EXPORTER_OTLP_ENDPOINT`, are read by `api` too. **A value changed in one resource's Coolify UI that the other also reads must be changed in the other's,** `DATABASE_URL` most of all. [Checking the two environments agree](#checking-the-two-environments-agree) compares them without printing a value |
| A refused deploy | While anything runs in the worker (a hand command, an open shell, a flow run), the deploy gate exits 1 and Coolify's deployment of `fundlens-worker` reads **failed**. Its log holds one `deploy refused: pid <n> is running: <command>` line per process, Coolify posts the failed deployment to `#alerts`, and the old container keeps running: `docker ps` shows it under its old deploy timestamp. Coolify does not retry. **Redeploy by hand** once the run ends: `docker exec "$W" python -m fundlens.deploy_gate; echo "exit=$?"` prints `nothing is running in the worker; the deploy may proceed` and `exit=0`, then Coolify → `fundlens-worker` → *Redeploy*, and run the `W=` line of step 0 again: a deploy renames the container. The next merge that deploys carries the change too. Until then the worker runs an older image than the API: step 1.1 reads the worker's commit |
| The database | `fundlens-db`, a Coolify PostgreSQL resource of its own since 2026-12-03, `postgres:18`. Its container is named by its UUID, `oyz6158qcyhfzgb2masioluy`, with no deploy timestamp, so `pg()` below names it as a literal. Its tuning (`shared_buffers` and three more, and a 1 GB `/dev/shm`) is set in the Coolify UI, not in git: [database-move.md](database-move.md) Facts is where it is written down |
| The schedule | The Prefect deployment `fundlens-weekly/scheduled` on the shared Prefect server (ops `docs/runbooks/prefect-server.md`), pool `fundlens-jobs`, since 2026-12-04 (NEU-2723). Its flow runs `/usr/local/bin/opentelemetry-instrument /usr/local/bin/fundlens run --scheduled --dataset` in the worker, `0 3 * * 0`, with a 6 h timeout (21600 s), and maps the command's exit code to the flow run's state (deploy-hardening spec §4.7). Its one source is the table in `orchestration/flows/deployments.py`, which the worker registers at every start, so a toggle in the Prefect UI lasts only until the worker next starts. **To turn it off,** set `FUNDLENS_SCHEDULES_ACTIVE` to `false` in the worker's Coolify UI and redeploy the worker; empty it and redeploy to turn it back on. The entry exists because `docker-compose.worker.yml` names it (NEU-2724); a redeploy is refused while anything runs in the worker. The Coolify task `fundlens weekly` that ran it until then was disabled on 2026-12-04 (NEU-2723); there is no way back to it since `pipeline` left (Log) |
| Schedule's timezone | **UTC**, the table's cron: Sunday 03:00 UTC, 04:00 on the VM's own clock (CET) or 05:00 in CEST (ops `docs/runbooks/uptime-kuma-monitors.md`, *Schedules*) |
| A late start | A run the scheduler created that starts more than 30 min after 03:00 UTC (a worker down at 03:00 and back later) runs nothing and ends `Cancelled`, named `Missed` (`orchestration/flows/late.py`). `fundlens/weekly` then goes silent and fires at about 15:00 UTC: [A run missed](#a-run-missed). A hand run started with *Run* in the Prefect UI is never missed |
| The cycle it builds | `run` picks it: the next even year from today's, 2026 until 2027-01-01, then 2028 (spec §5.6). From the first Sunday of 2027 the weekly run builds 2028 and 2026 is no longer rebuilt |
| `--scheduled` | The deployment's flag. It is the only thing that makes `run` push `fundlens/weekly`, so hand runs, reruns and resumes neither reset the deadman nor alert as a failed Sunday. It is also what makes `run` build each live state ([Massachusetts](#massachusetts)). A hand run started with *Run* on the deployment in the Prefect UI passes it too, the deployment's command being the same, and so does a hand resume of a failed Sunday, so the monitor recovers ([A run missed](#a-run-missed)) |
| Resolution | Incremental: the cycle's new contributor keys against the live model and the working file (spec §6.10). A scheduled run never starts `resolve --full` by itself. With no live model or working file it stops with exit 1, unless also given `--yes` |
| Push monitors | `fundlens/weekly` (pushed by `run --scheduled` and `crash-test`) and `fundlens/publish` (pushed by every `publish`, scheduled or not, and by `publish --rollback`). Both at 648000 s (7 d + 12 h), retries 0, `Discord #alerts`. Paused by [coolify-setup.md](coolify-setup.md) §12 until step 5. Since NEU-3133 also `fundlens/state-ma` (`KUMA_PUSH_STATE_MA`), with the same settings, pushed by `run --scheduled` alone: [Massachusetts](#massachusetts) |
| Why 7 d + 12 h for both | A Sunday's push lands when the run ends, and that varies. A 7 d interval would alert on any Sunday that ended later than the one before. The 12 h grace means a Sunday that never finished alerts at about 15:00 UTC the same day |
| A run's output | The worker's container log, `docker logs "$W"`, and SigNoz → *Logs*, service `fundlens-pipeline`: the flow's command inherits the worker's stdout and stderr. Prefect holds the flow run's state and a few lines of its own (the command, its exit code and duration), never the output. A deploy of the worker replaces its container and its log with it; SigNoz keeps it ([Reading a run's output](#reading-a-runs-output)) |
| How long a run takes | About 45 min plus the incremental resolution: 2026's extract, seats and transform (7 + 5 + 981 s) and the load and publish of every cycle (1,402 + 157 s), `capacity.md`. Step 2 measures the incremental resolution for the first time. Then about 16 minutes for the dataset snapshot, `--dataset` (16m26s by hand on 2026-11-18, `capacity.md` → *Dataset snapshot*). Massachusetts adds a few minutes, before the load. On vm-01 with Massachusetts and the snapshot, the whole run took 67m27s (2026-12-29, Log) |
| The electronic-filing archive | The extract step first runs `fundlens extract-archive` over 2023-01-01 to today (NEU-3152; every-FEC-dollar spec §3.1): one list of FEC's bucket, then the day zips whose size or `Last-Modified` differ from bronze's newest object for the day, as new dated objects under `bronze/electronic/`. A week's run fetches the last few days and any old day FEC rewrote. The first run after the merge would fetch all 1,446 window days, 39.03 GB: run `fundlens extract-archive` by hand first, in the worker, so the Sunday run only tops it up |
| The paper filings | The extract step then, once the cycle's bulk files are in and before the `extracted` marker, fetches the paper filings they name (NEU-3157; every-FEC-dollar spec §9): it reads the archive's days in bronze that transform has not yet (transform then finds them read), the cycle's `indiv`, `oth`, `pas2` and `oppexp`, and takes each `FILE_NUM` numbered after the archive's first filing that is in no day and not in `bronze/paper/`. Each is fetched by number from `docquery.fec.gov/paper/posted/` into `bronze/paper/<file number>/<date>.fec`; a number docquery has no paper filing for (a 404) is logged and tried again the next run. 502 numbers for 2024 at first, a few a week after. By hand, `fundlens extract-paper --cycle <even year>`; `FEC_DOCQUERY_URL` moves the server |
| What a merge does | Three resources, and a merge touches two at most. One that changes a path in `deploy/watch-paths.txt` deploys the API's resource, which recreates `api`, and the worker's, whose pre-deployment command is the deploy gate. One that changes none of them (runbooks, specs, `frontend/`, `tests/`) deploys nothing (NEU-2715, [coolify-setup.md](coolify-setup.md) Log). A merge never touches `fundlens-db`, a resource of its own (2026-12-03, Log). While anything runs in the worker, the weekly run or a hand command, the gate refuses the worker's deploy: the run goes on, and the worker stays on its older code until it is redeployed by hand ([A refused deploy](#facts)). So no hour is closed to merging; a merge during a run only means a redeploy by hand afterwards, and step 1.1 then shows the worker behind `api`. Dependabot's auto-merge runs daily at 11:00 UTC and on Saturdays from 13:00 to 23:30 UTC (`.github/workflows/dependencies.yml`), into its own branch, never `main` |
| The nightly backup | `backup-postgres.sh` runs at 03:00 on the VM's clock, 02:00 UTC, and dumps `fundlens-db` (container `oyz6158qcyhfzgb2masioluy`, the script's `FUNDLENS_DB_CONTAINER` since NEU-2712) without its `gold*` schemas (`--exclude-schema='gold*'`, spec §10.4: only `app` needs keeping; gold is rebuilt from silver). That dump was about 0.7 GB when NEU-2405 measured it, on the old container. A merge no longer ends it. A failed dump is retried once, 10 minutes later, before the night is marked failed (ops `backups/postgres.md`, NEU-2405). It takes no lock on a gold table, so it cannot hold up `publish`'s swap, which gives up after about 40 s of waiting for its locks (`SWAP_ATTEMPTS`, `LOCK_TIMEOUT`, `SWAP_RETRY_SECONDS`, `src/fundlens/publish/gold.py`). A script installed before NEU-2405 still dumps `gold*` and holds those locks until it ends. Step 1.3 checks which script is installed, and that it ran |

### Checking the two environments agree

After changing a value in either resource's Coolify UI, and after either resource is created again. In the session
of step 0, print each variable's name with the first 12 characters of its value's SHA-256, in `api` and in the
worker, and print the names the two containers share whose values differ. A name only one of them has is not
compared: the pipeline's own variables are the worker's alone (Facts → *The two environments*).

```bash
# VM, in tmux
envhash() { docker exec "$1" python -c "import os,hashlib; [print(k, hashlib.sha256(v.encode()).hexdigest()[:12]) for k, v in sorted(os.environ.items())]"; }
LC_ALL=C join <(envhash "$(fl api)") <(envhash "$W") | awk '$2"" != $3"" {print $1}'
```

**Expected:** these seven names, as on 2026-12-04 (Log): `COOLIFY_APP_NAME`, `COOLIFY_CONTAINER_NAME`,
`COOLIFY_FQDN`, `COOLIFY_RESOURCE_UUID`, `COOLIFY_URL` (Coolify's own, per resource), `HOSTNAME` and
`OTEL_RESOURCE_ATTRIBUTES` (each names its service, `fundlens-api` or `fundlens-pipeline`, and its commit). Nothing
is written to disk. Any other name is a value that differs: copy it from the resource that is right into the other's
Coolify UI, redeploy that resource, and check again. A pipeline-only name, such as `DUCKDB_MEMORY_LIMIT`, means the
API's Coolify UI holds that entry again, or held it at `api`'s last deploy: delete it there and redeploy the API
(Facts → *The two environments*). The output is names only; never paste a value, or the hash of a secret, anywhere.

## 0. Session setup

Every step runs on the VM, in this shell, unless it says `# laptop`.

```bash
# laptop
ssh hetzner-01
```

```bash
# VM. tmux keeps a long step running if the SSH session drops.
tmux new -s fundlens-weekly
```

In the tmux session, define the helpers. Paste the whole block:

```bash
# VM, in tmux
mkdir -p ~/fundlens-weekly && cd ~/fundlens-weekly
# Container names change on every deploy: look each one up when it is used (coolify-setup Log). `fl api`.
fl() { docker ps --format '{{.Names}}' | grep "^$1-lvch8zyndujjzkz16ksys8im" | head -1; }
# The worker, where every hand command runs (Facts). A deploy of the worker renames its container: run this
# line again after one.
W=$(docker ps --format '{{.Names}}' | grep '^fundlens-worker-edepgc6do1ev7elxvkpmkpnv' | head -1); echo "$W"
# psql in the fundlens database: the Coolify resource `fundlens-db`, whose container is named by its UUID
# (database-move.md Facts). `-i`, so a query can come from stdin (`pg < file.sql`).
pg() { docker exec -i oyz6158qcyhfzgb2masioluy psql -U fundlens -d fundlens "$@"; }
# psql in Coolify's own database.
cdb() { docker exec -i coolify-db psql -U coolify -d coolify -P pager=off "$@"; }
# A step's completion marker, or MISSING: `mk <step> <cycle> <build>`.
mk() { docker exec "$W" python -c 'import sys; from fundlens import markers; from fundlens.r2 import R2; from fundlens.settings import get_settings; m = markers.read(sys.argv[1], R2.from_settings(get_settings()), cycle=int(sys.argv[2]), build_id=sys.argv[3]); print(m.model_dump_json(indent=2) if m else "MISSING")' "$1" "$2" "$3"; }
# Each cycle's live build, from markers/live.json.
live() { docker exec "$W" python -c 'from fundlens import markers; from fundlens.r2 import R2; from fundlens.settings import get_settings; print(markers.read_live(R2.from_settings(get_settings())))'; }
# A cycle's newest builds and the markers each has: `builds <cycle>`.
builds() {
  docker exec -i "$W" python - "$1" <<'PY' 2>&1 | grep -v '^{'
import sys
from collections import defaultdict
from fundlens.r2 import R2
from fundlens.settings import get_settings
steps = defaultdict(list)
for key in R2.from_settings(get_settings()).list_keys(f"markers/cycle={sys.argv[1]}/"):
    build, step = key.split("/")[2:4]
    steps[build.removeprefix("build=")].append(step.removesuffix(".json"))
for build in sorted(steps)[-3:]:
    print(build, " ".join(sorted(steps[build])))
PY
}
# The live gold build and the rollback target, from Postgres.
gmeta() { pg -Atc "select 'gold', build_id, published_at, model_version from gold.meta union all select 'gold_prev', build_id, published_at, model_version from gold_prev.meta"; }
# Free disk on / in decimal GB, as capacity.md counts sizes.
free_gb() { df -BGB --output=avail / | tail -1 | tr -dc '0-9'; }
```

**Expected:** one line, the worker's container, `fundlens-worker-edepgc6do1ev7elxvkpmkpnv-…`. An empty line means
the worker is not running: Coolify → `fundlens-worker` shows why.

## 1. Preflight

### 1.1 The deployed code

```bash
# VM
docker exec "$W" printenv OTEL_RESOURCE_ATTRIBUTES DUCKDB_MEMORY_LIMIT
docker exec "$W" fundlens health; echo "exit=$?"
docker exec "$(fl api)" printenv OTEL_RESOURCE_ATTRIBUTES
```

```bash
# laptop
cd ~/projects/fundlens
git fetch origin
SHA=$(ssh hetzner-01 'docker exec "$(docker ps --format "{{.Names}}" | grep "^fundlens-worker-edepgc6do1ev7elxvkpmkpnv" | head -1)" printenv OTEL_RESOURCE_ATTRIBUTES' | sed 's/.*service.version=//; s/,.*//')
echo "$SHA"
git merge-base --is-ancestor 99029ab "$SHA" && echo "incremental resolution deployed"
```

**Expected:** the worker's `service.name=fundlens-pipeline,…,service.version=<sha>` and `32GB`; `postgres: ok`,
`r2: ok`, `exit=0`; `api`'s `service.name=fundlens-api,…,service.version=<sha>`; then the SHA and `incremental
resolution deployed` (`99029ab` is NEU-2062). If the line is missing: Coolify → `fundlens-worker` → *Deploy*, wait
for it to finish, run the `W=` line of step 0 again, and run this step again. Write the SHA in the Log.

The worker's SHA is the code the weekly run and a hand run run. `api`'s is the API's resource's. The two SHAs can
differ with the same code: a deploy by hand builds `main`'s tip, while a
merge deploys only when it changes a watch path. And they differ in code after a refused deploy of the worker (Facts →
*A refused deploy*): redeploy the worker before a hand run that needs the newer code.

Since the resources have their watch paths (NEU-2715, Facts → *What a merge does*), the SHA is the last commit that
changed the image, not `main`'s tip: Coolify deploys only a merge that changes a path in `deploy/watch-paths.txt`,
so one that touched only docs, `frontend/` or tests leaves the running SHA behind `main`, and `SOURCE_COMMIT`,
`service.version` and the Bugsink release with it.

### 1.2 What the next run resolves against

```bash
# VM
gmeta
live
builds 2026
docker exec "$W" python -c 'from fundlens.r2 import R2; from fundlens.resolve import runner; from fundlens.resolve.model import live_version; from fundlens.settings import get_settings; s = get_settings(); store = R2.from_settings(s); print("live model", live_version(store)); print("incremental ready" if runner.incremental_ready(store, s.data_dir) else "NOT READY")' 2>&1 | grep -v '^{'
docker exec "$W" du -sh /data/fundlens/resolution/resolve.duckdb
free_gb
```

**Expected:** `gold` with build `20261116T005426Z` and model `20261116T224205Z`, and a `gold_prev` line (the
backfill's earlier publish); `markers/live.json` naming 2026's build `20261116T013416Z`; `builds 2026` listing
that build last, with `extracted loaded published resolved transformed`; then `live model 20261116T224205Z`,
`incremental ready`, a working file of about 14G, and at least 130 GB free.

`NOT READY` means the scheduled run would stop at `resolve` with exit 1 every Sunday. Find out why before going
on: no live model, or no working file, is [re-resolving with `--full`](#re-resolving-with---full)'s case. A
newer 2026 build than the live one in `builds 2026` means someone transformed after the backfill: find out who
before step 2, because `run` refuses a build older than its cycle's newest transformed one.

### 1.3 The backup runs every night

```bash
# VM
grep -c "exclude-schema='gold\*'" /usr/local/bin/backup-postgres.sh
sudo ls -l --time-style=+%FT%T%z /var/backups/postgres/staging/oyz6158qcyhfzgb2masioluy.sql
sudo tail -20 /var/log/postgres-backup.log
```

**Expected:** `1` or more from the `grep`; last night's dump of `fundlens-db`, written after 03:00 on the VM's
clock (`+0100`); and `Backup complete` in the log. Since ops's move to Borg, the script keeps one night's dumps
in its staging directory, each named for its container, and the earlier nights as archives (ops
`backups/postgres.md`). `0` from the `grep` means the installed script
predates NEU-2405: it still dumps `gold*`, and a dump still running when the Sunday run reaches `publish` can fail
it with `LockNotAvailable` (Facts). Stop, and install the script from the ops repo's `main` (ops
`backups/postgres.md`, *Install on the VM*). With the script installed, the dump's finish time no longer matters
to `publish`. A night with no fundlens dump means `app` has no backup for that day. If it is missing, stop and
read the log's error for that night. Until 2026-12-03 a merge during the dump was the known cause (Log,
2026-11-20); a merge no longer recreates the database. Write the latest finish time in the Log.

## 2. A hand run of the current cycle

The first incremental resolution on prod, and a new 2026 build for step 3 to roll back from. A hand run, so it
pushes `fundlens/publish` but not `fundlens/weekly`: both are still paused, so `publish` ends with `kuma push (up)
failed: HTTPError: HTTP Error 404: Not Found`, the paused monitor refusing the push, not a fault.

```bash
# VM, in tmux
echo "$(date -u +%FT%TZ) start hand run" | tee -a hand-window.txt
{ time docker exec "$W" opentelemetry-instrument fundlens run; } 2>&1 | tee hand-run.log
echo "$(date -u +%FT%TZ) end hand run" | tee -a hand-window.txt
grep -E '^build |^[0-9]{4}: build|new contributor keys|^attach:|^crosswalk:|^warning:|^model |^(extract|seats|transform|resolve|load|publish).*: |loaded build|published build|previous build|^finished build|^real' hand-run.log
```

**Expected:** `build <B> of 2026` first: write `<B>` in the Log. Then resolve's incremental lines, in order:

```
2026: build <B>
<n> new contributor keys of <k>, <r> returning to the working file, <e> pairs scored at or above the match threshold
attach: …
overrides: …
adjudications: …
crosswalk: <d> new donors, 0 keys re-pointed, <r> redirects
model 20261116T224205Z: the live model, untrained
load <s> s, … 
DuckDB memory limit: 29.8 GiB
```

Then load's and publish's lines, `published build <B> of 2026` with `previous build: 20261116T013416Z` (2026's live build: `gmeta`'s `20261116T005426Z` is 2024's, the backfill's last publish), the Kuma
404, and `finished build <B> of 2026: ran extract, transform, resolve, load, publish`. About 45 minutes plus the
resolution; `real` gives the whole.

- `<r>` is the keys the crosswalk holds but the working file had lost: given a donor_id by an earlier build, dropped
  by a `resolve --full` over a build without them, and back this week (NEU-2465). Each is linked as a new key is and
  keeps its donor_id wherever its cluster keeps that id; one that cannot is counted under `keys re-pointed`. A few
  dozen is plausible.
- `<n>` is the 2026 keys the crosswalk had never given a donor_id: FEC's amendments since 2026-11-16 and the week's
  new filings. A few thousand to a few hundred thousand is plausible. All 2026 keys, about 2.6 million, means the
  working file did not hold 2026's: stop and find out why.
- **`keys re-pointed` must be 0.** Anything else prints `warning: <n> keys that stood were re-pointed by
  overrides or verdicts …`: an override or verdict new since the last full run, which only `--full` applies to
  every cycle. Go on, then do [re-resolving with `--full`](#re-resolving-with---full) before the first Sunday.
- If the run stops at `resolve` with exit 1 instead, read its message:
  [A run missed](#a-run-missed) says what each one means. The run built `<B>` up to `transform`, so resume it
  rather than starting a new one.

Then the step times, for `capacity.md`:

```bash
# VM, in tmux
B=<the build from the first line>
for s in extracted transformed resolved loaded published; do printf '%s ' "$s"; mk "$s" 2026 "$B" | jq -r '.duration_s' 2>/dev/null || echo MISSING; done | tee hand-steps.txt
docker exec "$W" du -sh /data/fundlens/resolution/resolve.duckdb
free_gb
```

**Expected:** five lines, each with seconds; the working file a little larger than in step 1.2 (DuckDB never
shrinks a file); free disk about where it was.

Then check the site:

```bash
# laptop
curl -sS https://api.fundlens.org/v1/meta | jq '{build_id, published_at, model_version, precision, recall}'
curl -sS "https://api.fundlens.org/v1/cycles?nocache=$(date +%s)" | jq -r '.[0] | [.cycle, .race_count, .contribution_count, .total_amount] | @tsv'
```

**Expected:** `build_id` `<B>`, today's `published_at`, model `20261116T224205Z` with the backfill's figures; then
2026 first, with races, contributions and a total above 0.

## 3. Roll back, and forward

Proves [rolling back](#rolling-back) on prod (the Definition of done). `gold` is now step 2's build and
`gold_prev` the backfill's:

```bash
# VM
gmeta | tee rollback-before.txt
{ time docker exec "$W" fundlens publish --rollback; } 2>&1 | tee rollback.log
gmeta
```

**Expected:** `gold` `<B>` and `gold_prev` `20261116T005426Z`; then, after about 75 s (the wait before the purge),
`rolled back: build 20261116T005426Z is live` and `build <B> is now gold_prev`, the Kuma 404; then the two lines
of `gmeta` swapped.

```bash
# laptop
curl -sS https://api.fundlens.org/v1/meta | jq -r .build_id
curl -sS "https://api.fundlens.org/v1/meta?nocache=$(date +%s)" | jq -r .build_id
```

**Expected:** `20261116T005426Z` twice: the edge was purged, and the origin agrees. The first still printing `<B>`
means the purge did not reach the edge: run it again in a minute, then read `rollback.log` for `cloudflare purge`.

Roll forward, which is the same command again:

```bash
# VM
{ time docker exec "$W" fundlens publish --rollback; } 2>&1 | tee rollforward.log
gmeta
live
```

```bash
# laptop
curl -sS https://api.fundlens.org/v1/meta | jq -r .build_id
```

**Expected:** `rolled back: build <B> is live`, `build 20261116T005426Z is now gold_prev`; `gmeta` as in
`rollback-before.txt`; `live` naming `<B>` for 2026; then `<B>`. Write both `/v1/meta` readings in the Log.

## 4. The scheduled task

> **2026-12-04 (NEU-2724):** the record of how the Coolify task was set up in November 2026, not a step to repeat.
> The task was disabled on 2026-12-04 (NEU-2723), and `pipeline`, its container, has left. The schedule is now the
> Prefect deployment `fundlens-weekly/scheduled`: [Facts](#facts) → *The schedule*.

1. Coolify → `fundlens` → `production` → the resource → *Scheduled Tasks* → *+ Add*:

   | Field | Value |
   | --- | --- |
   | Name | `fundlens weekly` |
   | Command | `opentelemetry-instrument fundlens run --scheduled` |
   | Frequency | `0 3 * * 0` |
   | Timeout (seconds) | `21600` (6 h: room for a slow incremental resolution on top of the run's 45 minutes, and still inside the monitors' 12 h grace) |
   | Container name | `pipeline` |

   *Save*. If the form has no *Timeout* field, or names a field differently, record it in the Log.
2. Read it back from Coolify's database:

   ```bash
   # VM
   cdb -c "SELECT to_jsonb(t) - 'id' - 'uuid' FROM scheduled_tasks t WHERE t.name = 'fundlens weekly'"
   ```

**Expected:** one row with the command, `"frequency": "0 3 * * 0"`, `"enabled": true`, the container `pipeline`,
and the timeout if the column exists. Write the row in the Log.

`opentelemetry-instrument` is on the image's `PATH`, as for every app's task (ops
`docs/runbooks/scheduled-task-telemetry.md`); without it the run reports crashes to Bugsink but sends SigNoz no
spans or logs.

## 5. Resume the monitors

In Kuma, open `fundlens/weekly` → *Resume*, then `fundlens/publish` → *Resume*. Open each one's *Edit* page and
check it still reads Heartbeat Interval `648000`, Retries `0`, Notifications `Discord #alerts`. Leave the interval
alone: 7 d + 12 h is the point (Facts).

**Check:** both are listed without *Paused*. A resumed push monitor waits one interval for its first push; step 6
sends them both.

## 6. A forced failure, through the task

> **2026-12-04 (NEU-2724):** the record of a check done once, through the Coolify task in `pipeline`. Neither exists
> now. The same crash through the Prefect deployment would need a deployment that runs `crash-test`; there is none.

The path a real Sunday crash takes: Coolify runs the command in `pipeline`, it crashes, `fundlens/weekly` goes down,
Bugsink gets the event tagged with the step, and both post to `#alerts`.

1. Bugsink → `fundlens`: if the `` RuntimeError: deliberate crash from `fundlens crash-test` `` issue from
   [coolify-setup.md](coolify-setup.md) §11 is open or muted, *Resolve* it. Only a new, regressed or unmuted issue
   posts to Discord.
2. Coolify → the resource → *Scheduled Tasks* → *+ Add*: Name `crash-test (NEU-2063)`, Command
   `opentelemetry-instrument fundlens crash-test`, Frequency `* * * * *`, Container name `pipeline`. *Save*.
3. Wait for one execution, then **delete the task at once**:

   ```bash
   # VM
   cdb -c "SELECT e.status, e.created_at, e.message FROM scheduled_task_executions e JOIN scheduled_tasks t ON t.id = e.scheduled_task_id WHERE t.name = 'crash-test (NEU-2063)' ORDER BY e.created_at DESC LIMIT 3"
   ```

   **Expected:** one row, `failed`, its message ending in the traceback and `RuntimeError: deliberate crash from
   `fundlens crash-test``. Then delete the task in Coolify. Every further minute adds a Bugsink event to the same
   issue and nothing to Discord, so it is noise without proof.

**Expected, within a minute of the execution:**

- Bugsink → `fundlens`: the issue regressed (or new), its newest event with tag `pipeline_mode=crash-test`, release
  `<sha>` (step 1.1), environment `production`.
- Discord `#alerts`: Bugsink's post for the issue, and Kuma's for `fundlens/weekly` going **down** with
  `crash-test: RuntimeError: deliberate crash from `fundlens crash-test``.

Write the execution's time, the Bugsink event's link and both Discord posts' times in the Log.

Put both monitors up, so neither waits out an interval with nothing pushed:

```bash
# VM
docker exec "$W" fundlens crash-test --recover; echo "exit=$?"
docker exec "$W" python -c "import os, urllib.request as u; print(u.urlopen(os.environ['KUMA_PUSH_PUBLISH'].split('?')[0] + '?status=up&msg=NEU-2063').read())"
```

**Expected:** `exit=0` and `fundlens/weekly` back **up** in Kuma, Kuma posting the recovery to `#alerts`; then
`b'{"ok":true}'` and `fundlens/publish` **up**. Then resolve the crash-test issue in Bugsink again, so a later
crash reads as new.

## 7. The ops monitor list

> **2026-12-04 (NEU-2724):** the record of the ops PR of NEU-2063. The two rows naming the Coolify task are
> rewritten for the Prefect deployment and the worker by ops NEU-2725.

`uptime-kuma-monitors.md` in the ops repo is the written copy of every monitor, and its fundlens rows still say
*none yet (NEU-2063)*. In the ops repo, on a branch, replace its `### fundlens` table with:

```markdown
| Monitor | Pinged by | Schedule | Interval | Env var |
| --- | --- | --- | --- | --- |
| `fundlens/weekly` | Coolify task `fundlens weekly` (`fundlens run --scheduled`), on `pipeline` | `0 3 * * 0` | 7.5 d (648000 s) | `KUMA_PUSH_WEEKLY` |
| `fundlens/publish` | the `publish` step of `fundlens weekly`, and every `fundlens publish` by hand | `0 3 * * 0` | 7.5 d (648000 s) | `KUMA_PUSH_PUBLISH` |

`fundlens/weekly` is pushed only by `run --scheduled` (and `fundlens crash-test`), so a hand run never resets it.
Procedures: fundlens `docs/runbooks/weekly.md`.
```

Commit it as `docs(kuma): fundlens monitors are pushed by the weekly task (NEU-2063)`, open the PR, link it from
NEU-2063, and merge it.

## 8. The first two Sundays

> **2026-12-04 (NEU-2724):** the record of the Coolify task's first Sundays (Log, 2026-12-02). A Sunday under Prefect
> is read as [Reading a run's output](#reading-a-runs-output) says.

On each of the two Sundays after step 4, once the run has had time to finish (from about 05:00 UTC), or on the
Monday:

```bash
# VM
cdb -c "SELECT e.id, e.status, e.created_at, e.updated_at - e.created_at AS took FROM scheduled_task_executions e JOIN scheduled_tasks t ON t.id = e.scheduled_task_id WHERE t.name = 'fundlens weekly' ORDER BY e.created_at DESC LIMIT 3"
```

**Expected:** a row for the Sunday, `success`, created at 03:00 UTC. Then its output
([Reading a run's output](#reading-a-runs-output)), the Sunday's build, and its step times:

```bash
# VM
cdb -At -c "SELECT e.message FROM scheduled_task_executions e WHERE e.id = <id>" | tee sunday-$(date -u +%F).log | grep -E '^build |new contributor keys|^crosswalk:|^warning:|published build|^finished build'
B=<the build from the first line>
for s in extracted transformed resolved loaded published; do printf '%s ' "$s"; mk "$s" 2026 "$B" | jq -r '.duration_s' 2>/dev/null || echo MISSING; done
gmeta
free_gb
```

**Expected:** `build <B> of 2026`; the incremental lines with `0 keys re-pointed` and no `warning:`;
`published build <B> of 2026`; `finished build <B> of 2026: ran extract, transform, resolve, load, publish`; five
step times; `gold` at `<B>`; free disk where it was. Then in Kuma, both monitors **up**, each with an ok push at
the run's end (*weekly* `run: ok`, *publish* `publish: ok`). Then `/v1/meta`:

```bash
# laptop
curl -sS https://api.fundlens.org/v1/meta | jq '{build_id, published_at}'
```

**Expected:** `<B>` and the Sunday's `published_at`.

Anything else is [A run missed](#a-run-missed). A failed Sunday doesn't count toward the two: the two must be
consecutive and unattended.

After the second, record them, in one PR, `docs(weekly): record the first two scheduled runs (NEU-2063)`:

1. **`capacity.md` → Per cycle:** a row for each Sunday and one for step 2's hand run: cycle 2026, the date, the
   build, the deployed SHA, the step times from the markers (seats is `—`: it writes no marker), and in the Notes
   resolve's `duration_s` (the table has no resolve column), `<n>` new keys, and the `crosswalk:` line.
2. **`capacity.md` → Triggers:** the weekly run's measured length beside the estimate in its *Weekly run* row.
3. **This runbook → Log:** an entry per Sunday.

Merge it on a weekday: a merge then redeployed `pipeline`.

---

## Reading a run's output

A run is in two places. Prefect has the flow run: its state, when it started and ended, and the flow's own lines
(the command, `weekly exited <code> after <s> s`, `Finished in state …`). The worker's container log has the
command's output, every line `fundlens` prints, because the flow's command inherits the worker's stdout and stderr;
SigNoz has the same, under service `fundlens-pipeline`. Prefect never holds the output (deploy-hardening spec
§4.7). fundlens's output carries no secrets: the Kuma push URL is never logged (`src/fundlens/heartbeat.py`).

**The flow runs:** Prefect UI → *Runs*, flow `fundlens-weekly`. Or, in the session of step 0:

```bash
# VM, in tmux. The newest runs: the next three scheduled first, then the ones that ran.
docker exec "$W" /opt/prefect-venv/bin/prefect flow-run ls --flow-name fundlens-weekly --limit 8
```

**One run's output,** from its start time:

```bash
# VM, in tmux. S is the run's start, in UTC, as Prefect shows it.
S=2026-12-06T03:00:00Z
docker logs --since "$S" "$W" 2>&1 | grep -v '^{' | tee "run-${S%%T*}.log" | less
```

The container log is the container's: a deploy of the worker replaces it, and the old one's log goes with it. For a
run before the newest deploy, use SigNoz → *Logs*, service `fundlens-pipeline`, from the run's start to its end.

How to read it:

- The first line is `build <B> of <cycle>`: the build a resume names.
- A step skipped because its marker exists prints `<step>: skipped, done already`.
- A crash is a `step <name> failed` log line, then a traceback ending in the exception. The Bugsink event
  carries `pipeline_mode=<name>`, the step that crashed.
- The last line of a run that finished is `finished build <B> of <cycle>: ran …`, and the flow then logs
  `weekly exited 0 after <s> s`.
- Logs are JSON lines with the stdout lines between them. `grep -v '^{'` keeps only the latter. The worker's own
  Prefect lines (`| INFO | prefect…`) sit between them too.

While a run is going, its state is `Running`. Read its progress from the markers (`builds 2026`), from the log as
above, or from SigNoz.

What a flow run's state means:

| State | Means |
| --- | --- |
| `Completed` | The command exited 0: every step finished, and `run` pushed `fundlens/weekly` up |
| `Failed` | The command exited 1 (a step crashed or stopped; `run` pushed down) or 2 (a usage error: the table is wrong) |
| `Failed`, named `Timed out` | The flow's 6 h timeout stopped the command, and the flow pushed `fundlens/weekly` down |
| `Failed`, named `Killed` | The command died by a signal (an out-of-memory kill, most likely), and the flow pushed down |
| `Crashed` | The worker stopped mid-run (a host reboot, a deploy forced past the gate). Told to stop, the flow first pushes `fundlens/weekly` down with `weekly: stopped with the flow's process`. Killed outright (SIGKILL), nothing is pushed, and `fundlens/weekly` fires at about 15:00 UTC. Prefect's server marks the run `Crashed` after 540 s without a heartbeat |
| `Cancelled`, named `Missed` | The scheduler's run started more than 30 min late and ran nothing (Facts → *A late start*) |

## A run missed

`#alerts` has a `fundlens/weekly` **down** (a step failed and said so, or the flow pushed it down), or
`fundlens/weekly` timed out (no run finished in 7 d + 12 h), or the Sunday's flow run is not `Completed`. Work down
the list:

1. **What ran.** The newest flow runs ([Reading a run's output](#reading-a-runs-output)), and the state of the
   Sunday's. No run for the Sunday, or one still `Scheduled` or `Late` after 03:30 UTC, means the worker was not taking
   work: `docker ps` for `$W`, and the worker's log for its start (`registered fundlens-weekly/scheduled (…),
   schedule active: True`, or `unchanged` in place of `registered`); `schedule active: False` means `FUNDLENS_SCHEDULES_ACTIVE=false` is set on it (Facts →
   *The schedule*). `Cancelled`, named `Missed`, means the worker came back too late: nothing ran. `Running` long
   after 03:00 UTC means it is still going or hung: `docker top "$W"` shows a `fundlens run` if it is going.
   `Crashed` means the worker's container went away mid-run: `docker ps` shows when the new one started.
2. **Which build, and how far it got.** The output's first line, or, if there is none, `builds 2026`: the newest
   build and the markers it has.
3. **Why it stopped,** from the output's end and Bugsink. Then the row below.
4. **Resume it** once the cause is fixed: the same build, with `--scheduled`, so `fundlens/weekly` recovers. A resume
   skips each step whose marker exists:

   ```bash
   # VM, in tmux
   { time docker exec "$W" opentelemetry-instrument fundlens run --build-id <B> --scheduled; } 2>&1 | tee resume-<B>.log
   ```

   **Expected:** `build <B> of 2026`, the remaining steps' output, `<step>: skipped, done already` for the rest,
   `finished build <B> of 2026: ran …`, and in Kuma `fundlens/weekly` **up**.
5. **Log it:** the date, the build, the cause, the fix and the resume, in this runbook's Log.

| The run stopped with | Means | Do |
| --- | --- | --- |
| A traceback, exit 1, a Bugsink event `pipeline_mode=<step>` | `<step>` crashed | Fix the cause (a ticket if it is code, then merge and deploy), then step 4. FEC serving a truncated file (NEU-2321) is fixed by waiting for FEC and resuming |
| `no live model and working file to resolve against, and a scheduled run does not start resolve --full by itself` | The working file or the live model is gone | Find out why first: `ls -l /data/fundlens/resolution/` in the worker, and step 1.2's check. Then [re-resolve with `--full`](#re-resolving-with---full) steps 1–4, then step 4 here without `--yes`. Not `--yes` while a state is live: it resolves in full, then only the current cycle of the state again, so the state's build fails at its restamp and its live builds are published again under old donor_ids |
| `the working file was resolved with model <V>, but the live model is <L>: finish that run with fundlens resolve --full --model <V>` | A `resolve --full` stopped part way after saving its model | Finish it as the message says ([re-resolving with `--full`](#re-resolving-with---full) step 3's `--model` rerun), then its steps 4 and the resume here |
| `the working file holds <n> keys of other cycles … that app.crosswalk does not`, or `the working file's clusters are not the crosswalk's donors (…)`, each ending `run fundlens resolve --full` | The working file and the crosswalk disagree | Only a person resolves in full over it: [re-resolving with `--full`](#re-resolving-with---full) steps 1–4, then step 4 here. `--yes` does not override this |
| `no live model to resolve with`, `no working file to resolve against` or `the working file holds no clusters to resolve against` | Run by hand without `--scheduled`, which resolves in full by itself when it can: these come from `resolve` alone | As the row for the scheduled run's message above |
| `build <B> of 2026 is older than its newest transformed build, <N>: resume <N> with --build-id <N>, or start a new build` | Someone transformed a newer build of the cycle since this one started | Don't resume `<B>`. Find out who made `<N>` and whether it is meant to go live; then resume `<N>`, or run a new build (`run --scheduled`, with no `--build-id`) |
| `too many open files` (Bugsink, often opening a Parquet), then `IOException: Cannot open file "…/scratch/load-<C>-<B>/<table>.csv": No such file or directory` in `load` | Most likely the container's open-file soft limit: a load opens every cycle's live silver build plus DuckDB's spill files. 2024's load died this way under Docker's default 1,024 and passed with 65536 (NEU-2147's run, `reported-totals-run.md` Log), so `docker-compose.worker.yml` sets `nofile` to 65536 on the worker, and `docker-compose.prod.yml` on `api`, whose DuckDB reads the same silver (NEU-2399) | `docker exec "$W" sh -c 'ulimit -Sn'; docker exec "$(fl api)" sh -c 'ulimit -Sn'`: the resume runs in the worker. `1024`: that container's deploy lacks the limit. Coolify → `fundlens-worker` or the `fundlens` resource → *Deploy*, check it again, and if it still prints `1024`, a ticket: Coolify dropped `ulimits`. Once it prints `65536`, step 4 (it resumes at `load`). `65536` already: something else ran out of files, so a ticket, and step 4 once it is fixed |
| `LockNotAvailable` in `publish` | A session held a `gold_prev` table (the swap drops them) or `gold_build.meta` (it updates it) for the swap's 40 s. Not the nightly backup, which leaves out `gold*` since NEU-2405 (Facts), unless the VM's `/usr/local/bin/backup-postgres.sh` predates that change | `ps -o pid,lstart,args -C pg_dump` on the VM, and `grep -c exclude-schema /usr/local/bin/backup-postgres.sh` (0: reinstall it from the ops repo). Then step 4 (it resumes at `publish`) |
| Nothing in the output: a `Crashed`, or a `Failed` named `Timed out` or `Killed` | The worker went away mid-run, or the flow's 6 h timeout stopped the command, or it died by a signal | A worker that went away: step 4. The timeout: read SigNoz's logs for the step it was in before resuming, and log how long it had run. A signal: `dmesg -T \| grep -i oom` on the VM for an out-of-memory kill, then step 4 |
| Nothing at all: `Cancelled`, named `Missed`, or no run | The scheduler's run started too late, or never started | No build was made: run a new one, `docker exec "$W" opentelemetry-instrument fundlens run --scheduled --dataset`, or press *Run* on `fundlens-weekly/scheduled` in the Prefect UI, after fixing why the worker was down |
| `build <B> of <C> is having its donor ids rewritten: snapshot it once fundlens resolve has finished`, or `no crosswalk snapshot for the live build <B>`, exit 1 after `finished build` | `--dataset`'s snapshot: a resolve was still rewriting the live build, or its publish never took the crosswalk snapshot | The build is live; only the snapshot is missing. Once the resolve has finished (or after `fundlens publish --cycle <C> --build-id <B>` for the crosswalk), run `fundlens dataset --snapshot` |

A `warning: <n> keys that stood were re-pointed` line in a run that finished is not a miss: the run published.
Schedule [re-resolving with `--full`](#re-resolving-with---full) before the next Sunday.

## Massachusetts

`run --scheduled` builds the current cycle of each state that has a live build, once the federal steps through
resolve are done (NEU-3133; state foundation spec §3.5): extract, seats, transform and, since NEU-3138, resolve, under the run's own build id.
Its other live cycles are then restamped (NEU-3451): not built or linked again, but given the donor_ids that the
crosswalk and the join guard have now. The output has a line for each, `MA 2024: restamped build <B>, <n> of <m>
contributions changed donor`. An `<n>` of 0 means the cycle was current. A gift's row in the API reads the silver, so it
changes donor at the restamp, and the totals at the publish. A rollback does not undo a restamp.
Then one load, one publish and one snapshot carry both. A state's first build, a cycle that is not the current one,
and taking a state out are by hand: [massachusetts.md](massachusetts.md).

**A state's failure is its own.** The run goes on with the state's live build, federal is published, and the exit code
is 0, so `fundlens/weekly` is up and the Prefect run is `Completed`. Only `fundlens/state-ma`, Bugsink (tag
`jurisdiction=MA`) and one line of the output say so: `MA: failed, so its live build stays: <why>`.

What `fundlens/state-ma` says:

| It is | Means |
| --- | --- |
| Up, `MA: published build <B> of <cycle>` | This run's Massachusetts build is live |
| **Down**, `MA: <error>` | The build failed. The site shows the last good one. Federal is not affected |
| **Down**, `MA: published build <B> of <cycle>, but <n> responses not kept: <files>` | The build is live, but OCPF's website API did not answer for those files, so it was built from their last good copies |
| **Down** by timeout, no message | No Massachusetts build was published in 7 d + 12 h and none said why: the federal run failed or never started, or the state has no live build |

### When `fundlens/state-ma` goes down

1. If `fundlens/weekly` is down too, do [A run missed](#a-run-missed) first.
2. Read the monitor's message, then the Bugsink event with tag `jurisdiction=MA`.
3. Find the message in the table below and do what it says.
4. Then wait: the next Sunday builds from scratch, and pushes the monitor up when it publishes.
5. If readers cannot wait for Sunday, publish Massachusetts alone, under a build id of its own. Not on a Sunday.
   About an hour, nearly all of it the load:

   ```bash
   # VM, in tmux
   docker exec "$W" sh -c 'B=$(date -u +%Y%m%dT%H%M%SZ); A="--jurisdiction MA --cycle <C> --build-id $B"; fundlens extract $A && fundlens seats $A --report && fundlens transform $A && fundlens resolve --jurisdiction MA --cycle <C> && fundlens load $A && fundlens publish $A' 2>&1 | tee ma-<C>.log
   ```

   **Expected:** `published build … of MA <C>`. The monitor stays **down** until the next Sunday's run publishes: only
   `run --scheduled` pushes it.

Don't rerun the Sunday's build with `--from load` for this. It would publish the same build id again, so a returning
browser keeps the old pages, and `gold_prev` would no longer hold last week's Massachusetts to roll back to.

| The message has | Means | Do |
| --- | --- | --- |
| `URLError`, `HTTPError`, `DownloadError` | OCPF's bulk files did not answer or came cut short, after five tries | Open `https://ocpf2.blob.core.windows.net/downloads/data2/ocpf-filers.zip`. If it downloads, step 4 or 5. If not, wait |
| `HTTPError: HTTP Error 404`, in January | OCPF has not published the new year's `ocpf-<year>-reports.zip` yet (2027's was not there on 2026-12-28) | Wait. Each Sunday tries again |
| `BadFile` | OCPF changed a file: a member or column is missing | A ticket: `src/fundlens/states/ma/catalogue.py` |
| `responses not kept` | The undocumented website API failed or changed shape. Bugsink says how, per file | Nothing for one Sunday. Two in a row: a ticket, `src/fundlens/states/ma/catalogue.py` |
| `the load failed with its new build` | The build passed its own checks and broke the load it shares with federal, which was then run again without it. That Sunday's run took a second load longer | A ticket, with the rest of the message |
| `contributor keys with a donor_id in MA <C> are not in the working file` | `<C>` could not be restamped: a `resolve --full` ran, and `<C>` was not resolved again after it | Run the loop at the end of [re-resolving with `--full`](#re-resolving-with---full) step 3, over every live cycle (for the current one it names the build that failed, which is fine), then step 4 or 5 |
| `the donor_id rewrite of silver … for build <B> of MA <C> died part way`, which fails the federal run too | A restamp was cut off, and the run could not put the build back: R2 was down, or its local copy is gone | `docker exec "$W" fundlens resolve --jurisdiction MA --cycle <C>`, then [resume the run](#a-run-missed). If that says to transform first, do |
| `NoBaseline` | Its donors could not be resolved: the working file and the crosswalk disagree. The federal resolve just before it found no such thing | A ticket, with the message |
| `ChecksFailed` | The build broke a check, named in the message, and nothing was uploaded | A ticket. Never publish past it. For `silver_ballot_measure_committee_receipts.sql`, [try once more first](massachusetts.md#ballot-measures) |
| `SupersededBuild` | Someone transformed a newer Massachusetts build since this run started | Find out who made it. The next Sunday's build is newer than both |

**From the first Sunday of 2027 the weekly run builds 2028,** for Massachusetts as for federal, and 2026 stays as last
published. December's bank reports and the year-end reports of 2026 arrive after that: build 2026 once more by hand,
[massachusetts.md](massachusetts.md) step 3, its `resolve` included.

### The monitor

Made once, before the first run that pushes it:

1. Open Kuma (`https://kuma.tail1afe5a.ts.net`).
2. *Add New Monitor*.
3. Monitor Type: `Push`.
4. Friendly Name: `fundlens/state-ma`.
5. Heartbeat Interval: `648000`.
6. Retries: `0`.
7. Notifications: `Discord #alerts`.
8. Copy the Push URL.
9. *Save*.
10. Open Coolify → `fundlens-worker` → *Environment Variables*.
11. Set `KUMA_PUSH_STATE_MA` to the push URL.
12. *Redeploy* the worker, and wait for it to finish.

**Expected:** `docker exec "$W" sh -c 'test -n "$KUMA_PUSH_STATE_MA" && echo set'` prints `set` (run the `W=` line of
step 0 again first).

## A Massachusetts special election

OCPF lists who runs in a special, and they stand in it with no work by hand. It does not say who then
runs in the regular election for the same seat, so add those by hand once the regular primary's
results are out (September of the even year). Nothing warns of a missing row: the regular race just lacks
the candidate and their money. Most special winners need one (all eight of 2024's and 2026's did).

1. Open `https://electionstats.state.ma.us` and find the seat's regular primaries and general election.
2. For each candidate of the special listed in one, add a row to
   `src/fundlens/states/ma/special_and_regular_candidates.csv`: the cycle, their CPF ID, the office and
   district code as OCPF has them, and `electionstats <the election's id>`.
3. Open a PR. The next build puts them in the regular race.

## Rolling back

When a publish put something wrong live (a gold check missed it, a page shows wrong figures) and the build before
it was right. `publish --rollback` swaps `gold_prev` back in as `gold`, rewrites `markers/live.json` from it, waits
75 s for the API's build-id cache, and purges Cloudflare. It writes no marker and prunes nothing. A second
rollback swaps forward again.

```bash
# VM
gmeta
{ time docker exec "$W" fundlens publish --rollback; } 2>&1 | tee rollback-$(date -u +%F).log
gmeta
live
```

```bash
# laptop
curl -sS https://api.fundlens.org/v1/meta | jq '{build_id, published_at, model_version}'
curl -sS "https://api.fundlens.org/v1/meta?nocache=$(date +%s)" | jq -r .build_id
```

**Expected:** `gmeta`'s two lines swapped, `rolled back: build <prev> is live`, `build <bad> is now gold_prev`;
`live` naming `<prev>` for its cycle; then `<prev>` from the edge and from the origin. A `nothing to roll back to:
gold_prev holds no build` means there is no earlier gold to go to.

What it leaves behind:

- **The next run rebuilds the bad build's cycle from scratch and the others from their live builds.** A load reads
  `markers/live.json`, which now names `<prev>`. Fix the cause before Sunday, or turn the schedule off (Facts →
  *The schedule*), and back on once it is fixed.
- **The next publish drops the bad build:** it replaces `gold_prev`. Until then, `publish --rollback` returns to
  it.
- **Rolling back past a `--full`** puts the earlier donor_ids live only until the next load. `resolve --full`
  rewrote every cycle's silver in place under its build (spec §6.6), so any later load builds gold with the new
  donor_ids again. Undoing a `--full` is another `--full`, with the change that caused it reverted.

## Re-resolving with `--full`

**When:** the resolution model or normalization changes (a comparison level, a threshold, a name or address rule in
`src/fundlens/resolve/normalize.py`, `nicknames.csv` or `aliases.yaml`); an incremental run printed `warning: … keys
that stood were re-pointed`, from an override or a verdict new since the last full run; or the working file is lost
or no longer matches the crosswalk ([A run missed](#a-run-missed)). Incremental resolution never changes a
donor_id it gave, so none of these reaches the cycles already built without it.

**What it does:** retrains the model on every cycle's contributor keys, re-clusters them, gives each cluster its
persistent donor_id, writes the donor_ids onto every cycle's newest transformed build and makes the model live.
Then one load and publish of the current cycle rebuilds all of gold from every cycle's live build, now with the new
donor_ids. Historical cycles are not extracted or transformed again.

**How long:** about 2h30m, from `capacity.md`: `resolve --full` over every cycle took 7,147 s (Resolution,
2026-11-16), `validate` about 4 min, and the load and publish of every cycle 1,402 + 157 s (Per cycle,
2026-11-17). Its peak memory was 32.60 GiB of the 40 GiB container, and free disk fell by about 130 GB while it
ran.

1. **Pick the time, and freeze merges.** Not within 4 h of Sunday 03:00 UTC: two pipeline runs at once don't fit
   the box. Otherwise turn the schedule off (Facts → *The schedule*) and turn it on at step 6. Then:

   ```bash
   # laptop
   gh workflow disable dependencies --repo neuroticsasquat-ch/fundlens
   gh pr list --repo neuroticsasquat-ch/fundlens --state open
   ```

   **Expected:** no output from the first; the open PRs, none of which merges until step 6. The run is in the worker, so a merge no
   longer kills it, but the gate would refuse the worker's deploy (Facts → *A refused deploy*) and the API's would
   go ahead, leaving the two on different code until step 6.
2. **What it will read.** Every cycle's newest transformed build must be its live build:

   ```bash
   # VM, in tmux
   docker exec -i "$W" python - <<'PY' 2>&1 | grep -v '^{' | tee resolve-inputs.txt
   from fundlens import markers
   from fundlens.r2 import R2
   from fundlens.resolve.runner import transformed_builds
   from fundlens.settings import get_settings

   store = R2.from_settings(get_settings())
   live = markers.read_live(store)
   for cycle, build in transformed_builds(store).items():
       print(cycle, build, "live" if live.get(cycle) == build else f"NOT LIVE (live: {live.get(cycle)})")
   PY
   free_gb
   ```

   **Expected:** a line per cycle, 1980 to the current cycle, each `live`, and at least 130 GB free (the run
   deletes the old working file first, which frees about 14 GB more). A `NOT LIVE` line means resolution would
   write donor_ids onto a build that step 5 would not load: stop, and find where that build came from. The one
   exception is the current cycle's build of a run that stopped at `resolve`, from [A run missed](#a-run-missed):
   that is the build step 5 resumes.
3. **Resolve.** First start a disk guard in its own tmux window (`Ctrl-b c`; the helpers are not defined
   there). It restarts the worker, which stops the run, if free disk falls under 60 GB, then exits:

   ```bash
   # VM, a new tmux window
   cd ~/fundlens-weekly
   while true; do
     f=$(df -BGB --output=avail / | tail -1 | tr -dc '0-9')
     if [ "$f" -lt 60 ]; then
       p=$(docker ps --format '{{.Names}}' | grep '^fundlens-worker-edepgc6do1ev7elxvkpmkpnv' | head -1)
       echo "$(date -u +%FT%TZ) free=${f}GB < 60: docker restart $p" | tee -a guard.txt
       docker restart "$p" 2>&1 | tee -a guard.txt
       break
     fi
     sleep 10
   done
   ```

   Then, back in window 0 (`Ctrl-b 0`):

   ```bash
   # VM, in tmux
   export M=$(date -u +%Y%m%dT%H%M%SZ)
   echo "$M" | tee model-version.txt
   { time docker exec "$W" opentelemetry-instrument fundlens resolve --full --build-id "$M"; } 2>&1 | tee resolve-full.log
   grep -v '^{' resolve-full.log | tail -14
   ```

   **Expected:** a `<cycle>: build <build>` line per cycle, matching `resolve-inputs.txt`; then `<k> contributor
   keys in <c> clusters`, `recluster:`, `overrides:`, `adjudications:`, `crosswalk:`, `model <M>: trained, wrote
   resolution/model/<M>.json`, the phase times, `DuckDB memory limit: 29.8 GiB`, and `real` about 2 h. Most
   donor_ids are kept by the crosswalk's rules; `crosswalk:` gives the new donors, the re-pointed keys and the
   redirects. If it fails after its `resolve model:` log line, the model is saved: rerun with `--model "$M"` in
   place of `--build-id "$M"`, which skips the 14 min of training. If it fails before, rerun the same command.
   [backfill.md](backfill.md) step 5.2 has the failures seen at this scale.

   The run ends by compacting the working file, its `compact` phase (NEU-2406): Splink's dropped tables leave
   most of the file free, and DuckDB never shrinks a file by itself. Check that it did:

   ```bash
   # VM, in tmux
   docker exec "$W" du -sh /data/fundlens/resolution/resolve.duckdb
   grep -o 'resolve: [a-z]* the working file[^"]*' resolve-full.log
   ```

   **Expected:** about 14G, and `resolve: compacted the working file from <about 100> GiB to <about 14> GiB`.
   `resolve: left the working file uncompacted at <n> GiB, the copy failed: <error>` means the copy did not fit
   (most likely the disk): the run still finished and the working file is valid, only large. Go on, and file a
   ticket with the error and `free_gb`'s output.

   **Then each live Massachusetts cycle again.** `--full` reads federal cycles alone, so its new working file has none
   of the state's keys, and their silver has the old donor_ids. Skip this and step 5 publishes gifts under donors
   that may have been merged away:

   ```bash
   # VM, in tmux
   for c in 2024 2026; do docker exec "$W" fundlens resolve --jurisdiction MA --cycle "$c" 2>&1 | grep -v '^{'; echo "exit=${PIPESTATUS[0]}"; done | tee resolve-ma.log
   ```

   **Expected:** for each, `MA <c>: build <its live build>`, nearly all of its keys `returning to the working file`,
   `crosswalk: … 0 keys re-pointed …` and `exit=0`. Add a cycle to the list once it is live: the
   weekly Massachusetts build fails while one is left out.

   **If either says `warning: … keys that stood were re-pointed`:** a donor the new model split kept its id on the
   state's side, so a key of another cycle, perhaps a federal one, has a new id its silver does not. The loop alone
   does not repair that. Run `resolve --full --model "$M"` (the command above, with `--model` for `--build-id`), then
   this loop once more, about 2 h. A second warning: stop before step 5, and open a ticket.
4. **Validate 2024,** so `/v1/meta` and the methodology page keep resolution's quality figures under the new
   model ([refreshing-dime.md](refreshing-dime.md) §5):

   ```bash
   # VM, in tmux
   time docker exec "$W" fundlens validate --cycle 2024 | tee validate.txt
   ```

   **Expected:** the precision and recall table and `model <M>, DIME v4.0, build <2024's live build>`. If overall
   precision falls by more than 0.02 from `/v1/meta`'s, stop before step 5 and file a ticket with both sets of
   figures: the live gold still holds the old donor_ids, so nothing is lost by waiting.

   Coming from [A run missed](#a-run-missed)? Stop here and resume the Sunday's build there (its step 4): its load
   and publish are step 5's.
5. **Load and publish every cycle,** resuming the current cycle's live build from `load`:

   ```bash
   # VM, in tmux
   C=2026
   B=$(docker exec "$W" python -c 'import sys; from fundlens import markers; from fundlens.r2 import R2; from fundlens.settings import get_settings; print(markers.read_live(R2.from_settings(get_settings()))[int(sys.argv[1])])' "$C" | tail -1)
   echo "$B" | grep -Ex '[0-9]{8}T[0-9]{6}Z' || echo "NO BUILD: stop"
   { time docker exec "$W" opentelemetry-instrument fundlens run --cycle "$C" --build-id "$B" --from load; } 2>&1 | tee reload.log
   grep -E 'quality:|resolution:|loaded build|published build|previous build|^finished build|^real' reload.log
   ```

   **Expected:** the build ID (`NO BUILD: stop` means the cycle has no live build: stop, and read `live`); load's lines with `quality: precision …` at step 4's figures and `loaded build <B> into
   gold_build …`; `published build <B> of 2026`, `previous build: <B>` (only gold changes, not the build);
   `extract: skipped, done already`, `transform: skipped, done already`, `resolve: skipped, done already`;
   `finished build <B> of 2026: ran load, publish`. About 26 min. A hand run, so `fundlens/weekly` is not pushed,
   and `fundlens/publish` is.
6. **Verify and restore.**

   ```bash
   # laptop
   curl -sS https://api.fundlens.org/v1/meta | jq '{build_id, model_version, precision, recall, published_at}'
   gh workflow enable dependencies --repo neuroticsasquat-ch/fundlens
   ```

   **Expected:** model `<M>` with step 4's figures and today's `published_at`. Turn the schedule back on if step 1
   turned it off, and stop the guard. Record the run in `capacity.md` (a Resolution row, and a Per cycle row for
   step 5), and in this runbook's Log.

## Log

<!-- Append entries below; never rewrite one. -->

### 2026-11-17 — Runbook written (NEU-2063)

Written from `main` at `be3084f` (NEU-2062 merged). Found while writing, against the ticket's Solution:

- **`resolve --full --yes` is not a command.** `resolve` has no `--yes`. The flag is `run`'s, with `--scheduled`
  only, and lets a scheduled run fall back to `resolve --full` when there is nothing to resolve against. The hand
  procedure is `resolve --full`, then `validate`, then `run --from load` ([Re-resolving with
  `--full`](#re-resolving-with---full)); `run --scheduled --yes` is the resume of a Sunday that stopped for a lost
  working file ([A run missed](#a-run-missed)).
- **"`load`/`publish` for every cycle" is one load and one publish.** A load rebuilds all of gold from every cycle's
  live build, so one `run --from load` of the current cycle puts every cycle's new donor_ids live, as the backfill's
  step 6 did.
- **"Sunday 03:00 box time" is 03:00 UTC.** Coolify's scheduled tasks run on UTC; the VM's own clock is CET. Spec
  §5.6 now says UTC.
- **The nightly backup can block `publish`.** It dumps `gold*` too, at 02:00 UTC, and `publish` gives up on its swap
  after about 40 s of waiting for its locks. Step 1.3 checks that the dump ends in time.
- **A hand run comes before the task** (step 2). The first incremental resolution on prod then runs with someone
  watching, not on the first Sunday, and it gives step 3 a build to roll back from.

**Pending:** steps 1–8.

### 2026-11-20 — Merges and the nightly backup (NEU-2405)

- **A merge recreates `fundlens-postgres`, not just `pipeline`.** Merges at 02:01, 02:15 and 02:35 UTC killed the
  fundlens dumps of 2026-11-19 and 2026-11-20, so the last good one was 2026-11-18's. An `app`-only dump taken by
  hand on 2026-11-20 at 23:00 UTC covers the gap: `/var/backups/postgres/fundlens-app-manual-20261120T2300Z.dump`,
  715 MB. Facts now name the 02:00–02:30 UTC window. The 02:35 merge killed a 3.6 GB dump, `gold*` included, that
  was still running; the window assumes the 0.7 GB one below. If step 1.3's dumps finish after 03:30 on the VM's
  clock, widen it.
- **The dump leaves out `gold*` and retries once** (ops `backups/backup-postgres.sh`), so it shrinks from 3.6 GB to
  about 0.7 GB and no longer locks the gold tables. Step 1.3 now checks that this script is installed and ran, not
  that the dump ended before `publish`.
- **`resolve.duckdb` was compacted** from 101.6 GiB (360,262 of 416,215 blocks free) to 13.5 GiB. Step 1.2 expects
  about 14G.

### 2026-11-22 — A Sunday stopped at transform, resumed (NEU-2454)

- **Build `20261122T030019Z` stopped at `transform`:** `silver_reported_total_repeat.sql: ('C00830356', 2)`, nothing
  uploaded. `committee_summary_2026.csv` lists WAYNE A POPE FOR PRESIDENT twice, both rows with a blank `CAND_ID`,
  over different periods (2025-01-01 and 2026-07-15, both to 2026-10-15): not the per-candidate repeat the check
  allowed for.
- **Fixed by NEU-2454 (`fc14e04`):** `reported_total` keeps the row covering the cycle to date, and the check fails
  only when rows over that period differ (every-FEC-dollar spec §4.1).
- **Resumed by hand** with `run --build-id 20261122T030019Z --scheduled --dataset` once `pipeline` ran `fc14e04`:
  `real 71m19s`, published 04:49:49 UTC, snapshot `v1/2026-11-22/` (6,345 objects in 449 s). The snapshot's
  `Connection pool is full` warnings are its 16 copies at a time on a 16-connection pool, and harmless.

### 2026-11-29 — A Sunday stopped at transform (NEU-2572)

- **Build `20261129T030021Z` stopped at `transform`** after 18m01s (execution 4864):
  `silver_leadership_pac_committee.sql: ('C00908145', 'NEZARUS, NEZARUS')`, nothing uploaded. FEC's 2026 leadership
  file listed a committee that neither that week's `cm` nor the week before's held. In the open cycle FEC refreshes
  the two files apart, so this recurs.
- **Fixed by NEU-2572 (`8206ec2`, merged 03:33 UTC):** `14_leadership_pac.sql` keeps only the rows whose committee is
  a committee of the cycle and logs the ones it drops; the check stays as the model's guard.
- **The build went on by hand** the same morning: its snapshot `v1/2026-11-29/` was taken at 04:46 UTC, then retaken
  by the every-FEC-dollar backfill, whose load and publish of every cycle took it live (`capacity.md`, *Per cycle*
  and *Dataset snapshot*, NEU-2180).

### 2026-12-02 — Neither Sunday counted; a hand run stands in (NEU-2063)

- **Step 8 found both Sundays `failed`:** execution 4544 (2026-11-22) and 4864 (2026-11-29), each stopped in
  `transform` on that week's FEC files (the two entries above). The task itself started on time both Sundays, at
  03:00:14 and 03:00:15 UTC, with nobody there.
- **A hand run on that week's files passed:** `run --scheduled --dataset` on `6c884d0`, build `20261202T193339Z`:
  0 new contributor keys of 2,912,654, 0 keys re-pointed, no `warning:`, published 20:29:24 UTC, and `/v1/meta` on
  it. Step times are in `capacity.md`, *Per cycle*.
- **By Tom's call it stands in for step 8's two unattended Sundays,** and NEU-2063's Definition of done says so. The
  task keeps running every Sunday; a failure is [A run missed](#a-run-missed).
- **A merge killed its snapshot.** PR #287 merged at 20:38:04 UTC, during the snapshot, and the redeploy killed the
  run before the snapshot's manifest and before its `fundlens/weekly` push. Facts now name hand runs and resumes in
  the merge rule. The first resume, `run --build-id 20261202T193339Z --scheduled --dataset`, took the snapshot again
  and failed in the latest pass: one server-side copy hit botocore's 60 s read timeout, so `fundlens/weekly` went
  down. The second copied `latest/` and finished (`capacity.md`, *Dataset snapshot*). If the read timeout comes
  back, it is a ticket: the bulk copies need a longer one.
- **Free disk is 136 GB** after the run, so step 1.2's 130 GB stands. The 115 GB found on 2026-11-17 was before
  NEU-2405 compacted the working file.

### 2026-12-03 — The database is `fundlens-db`, and a merge no longer touches it (NEU-2713)

- **The database left the compose resource.** Since the switch of 2026-12-03 ([database-move.md](database-move.md),
  step 5) it is the Coolify PostgreSQL resource `fundlens-db`, container `oyz6158qcyhfzgb2masioluy`. NEU-2713's PR
  removes the `fundlens-postgres` service from `docker-compose.prod.yml`, so from its deploy a merge recreates `api`
  and `pipeline` only (database-move.md, step 6.2, checks that on the box).
- **Facts lose the 02:00 to 02:30 UTC no-merge window,** which existed because a merge ended the nightly dump
  (2026-11-20, above). The other two rules stand until the worker and the cutover (deploy-hardening spec §4.1): no
  merge on Sunday from 03:00 UTC until the run ends, and none during a hand run or resume.
- **`pg()` names the container by its UUID,** a literal, and takes `-i`. Facts gain a row for the database, which
  points at database-move.md for the tuning: it is set in the Coolify UI now, not in git.
- **The nightly backup dumps `fundlens-db`** (ops NEU-2712). Step 1.3 now lists last night's dump in the script's
  staging directory, where ops's Borg backup keeps it. That path is from ops `backups/postgres.md`; it has not
  been run from this runbook yet.

### 2026-12-03 — A merge deploys only when it changes the image (NEU-2715)

- **The resource gets watch paths,** the lines of `deploy/watch-paths.txt` (deploy-hardening spec §4.5), pasted by
  hand after NEU-2715 merges; a test holds the file to the Dockerfile's `COPY` sources. From then a merge of only
  runbooks, specs, `frontend/` or tests no longer recreates `api` and `pipeline`; Facts → *What a merge does* says
  so. The setting is recorded in [coolify-setup.md](coolify-setup.md) Log.
- **Step 1.1's SHA is then the last deployed commit,** which can be behind `main`'s tip.

### 2026-12-03 — Hand runs go in the worker (NEU-2720)

- **The worker is a resource of its own,** `fundlens-worker`, UUID `edepgc6do1ev7elxvkpmkpnv`, from
  `docker-compose.worker.yml` (deploy-hardening spec §4.4). Facts gain it, the two environments, and a refused
  deploy; *What a merge does* now names both resources.
- **Every hand command runs in it.** Session setup defines `W`, the worker's container, and every hand command that
  `fl` sent to `pipeline` is now `docker exec "$W" …`. `fl` stays, for `api`. The other runbooks still run
  (`adding-an-override.md`, `adjudicating.md`, `refreshing-dime.md`, `every-fec-dollar-backfill.md`) changed the
  same way.
- **The order of the stand-up,** NEU-2720's hand steps after this entry's PR: the resource created with Auto Deploy off (so no merge deploys it before its environment is in), `pipeline`'s environment
  copied with the two Prefect variables, a first deploy with no pre-deployment command, the checks, then the gate
  as the pre-deployment command and Auto Deploy on. Until the gate is set, a worker deploy ends a hand command in
  it, as a deploy of `pipeline` did.
- **Step 1.1 reads the worker's commit,** the code a hand run runs, and `api`'s beside it: a refused deploy leaves
  the worker behind.
- **The Sunday window stays.** The task still runs in `pipeline`, ungated, until the cutover (spec §4.10).
  [A run missed](#a-run-missed) looks for the task's process in `pipeline` by name, and the
  [re-resolving](#re-resolving-with---full) disk guard restarts the worker, where that run now is.
- **[Checking the two environments agree](#checking-the-two-environments-agree)** is new: a value changed in one
  resource's Coolify UI must be changed in the other's.

### 2026-12-04 — The worker stood up behind its gate (NEU-2720)

- **`fundlens-worker` runs `99ece76`,** healthy, with the deploy gate as its pre-deployment command and Auto Deploy
  on. Its four mounts are `pipeline`'s volumes, named as they were.
- **The environment check's real diff** named Coolify's `SERVICE_FQDN_*`, `SERVICE_NAME_*` and `SERVICE_URL_*` too,
  beside `COOLIFY_*`, and no `SOURCE_COMMIT`, which neither container has at run time. [Checking the two environments
  agree](#checking-the-two-environments-agree) now lists them. No application setting differed.
- **The gate refused a redeploy** pressed during a hand `fundlens validate --cycle 2024`: Coolify's deployment read
  `failed` with `deploy refused: pid 157 is running: /usr/local/bin/python /usr/local/bin/fundlens validate --cycle
  2024`, the old container kept running, and `validate` finished. A redeploy with nothing running went through.
  The evidence is on NEU-2720.

### 2026-12-04 — The latest pass's read timeout came back (NEU-2781)

- **The first Prefect-started run failed in the snapshot's latest pass** (NEU-2722): flow run `spicy-agama`, build
  `20261204T045835Z`, published at 05:54:39 UTC and took `v1/2026-12-04/`, then exited 1 at 06:18:09 UTC after
  4,783 s. One server-side copy into `v1/latest/` hit botocore's 60 s read timeout (the pool warnings at 06:16:08 and
  06:17:08 fit the client's three attempts), so `fundlens/weekly` went down and `latest/` kept 2026-12-02. A hand
  resume failed the same way on `v1/latest/contribution/cycle=2020/bucket-12-part-0000.parquet`. The worker was not
  the cause: the 2026-12-02 resume, in `pipeline`, failed the same way (Log, above).
- **The R2 client now waits 300 s for an answer** (`READ_TIMEOUT_SECONDS` in `src/fundlens/r2.py`, NEU-2781). R2
  answers a server-side copy only once it has copied it, and with 16 copies in flight that outlasted 60 s.
- **The build's `latest/` is retaken after the deploy,** by NEU-2722's hand resume.

### 2026-12-04 — The first runs Prefect started, and the deploy gate during one (NEU-2722)

- **Both runs are hand runs, started with *Run* on `fundlens-weekly/scheduled`.** Its command carries `--scheduled`,
  so each reported to `fundlens/weekly`, as the 2026-12-02 hand run did.
- **The deploy gate refused a redeploy during a flow run.** Redeploy was pressed on `fundlens-worker` under a minute
  into the first run. At 04:59:17 UTC Coolify's deployment read `failed`, with `deploy refused: pid 3821 is running:
  /opt/prefect-venv/bin/python -m prefect.engine` and `deploy refused: pid 3836 is running: /usr/local/bin/python
  /usr/local/bin/fundlens run --scheduled --dataset`. The old container kept running, and the run went on to publish.
- **The first run failed after its publish, and the gate was not the cause.** Flow run `spicy-agama`
  (`f4ca68c8-3b2f-4d2b-a972-970bab8352e7`), 04:58:30 to 06:18:12 UTC on `99ece76`, published build
  `20261204T045835Z` at 05:54:39 UTC, 55 minutes after the refusal, and took `v1/2026-12-04/`. It then failed in
  the latest pass on R2's read timeout, as the 2026-12-02 hand run had in `pipeline` (NEU-2781, the entry above).
  After the first resume failed, a second, on `98250d6`, copied `latest/` in `real` 7m49.453s.
- **The second run completed.** Flow run `voracious-mongrel` (`12bf7b32-46bc-4a06-868b-b30bee19d1e9`), started with
  *Run* at 08:18:46 UTC on `98250d6`, logged `build 20261204T081851Z of 2026`, then `finished build 20261204T081851Z
  of 2026: ran extract, transform, resolve, load, publish`, then `weekly exited 0 after 3876 s` and `Finished in
  state Completed()` at 09:23:22 UTC. The API's ETag, which it reads from `gold.meta`, names the build. Kuma's
  `fundlens/weekly` and `fundlens/publish` went green at 09:23 UTC.
- **So the refusal and the `Completed` end are two runs', not one's.** Nobody pressed Redeploy during the second
  run. The first run's own evidence stands in: it published 55 minutes after the refusal, and its failure repeated
  with no redeploy at all.
- **A day's snapshot is taken once.** The second run logged `already took snapshot 2026-12-04 of build
  20261204T045835Z` and `latest/: already the newest`. `data.fundlens.org/v1/latest/manifest.json` reads
  `2026-12-04` and `20261204T045835Z`, the first run's build. `20261204T081851Z` reaches the dataset in Sunday's
  run.
- **3,876 s is the Coolify task's time, give or take two minutes,** with no snapshot copied. The Sunday of 2026-11-29
  took 3,739 s before its snapshot, a sum of its steps' markers (capacity.md Triggers), which leaves out the
  process's own start and finish. So capacity.md gains no Per cycle row.
- **A websocket traceback mid-run is Prefect's own.** At 09:13:07 UTC the worker logged
  `FlowRunSuspendingObserver websocket failed … keepalive ping timeout`, two chained tracebacks, and
  `reconnected to the events stream` a second later. It does not fail the run.
- **Nothing was switched over.** At 07:28:57 UTC, before the second run, the deployment read `'active': False`
  and `coolify-db` read `fundlens weekly|t`. The cutover is NEU-2723.

### 2026-12-04 — `pipeline` leaves, and the runbook follows the run into the worker (NEU-2724)

- **The schedule is Prefect's.** NEU-2723 registered `fundlens-weekly/scheduled` active on 2026-12-04, its first
  scheduled run due Sunday 2026-12-06 at 03:00 UTC, and disabled the Coolify task `fundlens weekly` before its merge.
  Facts → *Scheduled task* became *The schedule*, with a way to turn it off (`FUNDLENS_SCHEDULES_ACTIVE=false` and a
  redeploy of the worker), and gained *A late start*.
- **The off switch reaches the worker from this PR's deploy on.** No compose file named `FUNDLENS_SCHEDULES_ACTIVE`,
  and Coolify passes a UI entry to a container only when its compose file names it, so before NEU-2724 the switch
  that `orchestration/flows/register.py` reads could not be set from Coolify. `docker-compose.worker.yml` now names
  it, seeded empty. It has not been turned off and on yet.
- **`pipeline` left the API's resource.** NEU-2724's PR removes the service from `docker-compose.prod.yml`, and the
  declarations of `bronze`, `scratch` and `resolution` with it. `silver` stays, for `api`. The volumes themselves stay
  on the box: the worker mounts all four as external volumes. So there is no going back to the Coolify task: it was
  disabled, and its container is gone. A Sunday that fails is [A run missed](#a-run-missed), in the worker.
- **No no-merge window remains.** The Sunday window existed because a merge killed the task's `docker exec` in
  `pipeline`. Every run is now in the worker, whose deploy the gate refuses while anything runs in it. Facts →
  *What a merge does* is rewritten for the three resources and a refused deploy.
- **A run's output is `docker logs` on the worker and SigNoz,** not `coolify-db`. [Reading a run's
  output](#reading-a-runs-output) and [A run missed](#a-run-missed) are rewritten for Prefect's flow runs and their
  states, and [rolling back](#rolling-back) and [re-resolving](#re-resolving-with---full) turn the schedule off
  instead of the task. Steps 4, 6, 7 and 8 carry a note that they are the record of the Coolify task's setup.
- **[Checking the two environments agree](#checking-the-two-environments-agree) compares the worker with `api`,**
  over the names both containers have. It has not been run in this form; its expected names are reasoned from the
  earlier diff against `pipeline`, not seen.

### 2026-12-04 — Coolify passes every UI entry to every container (NEU-2724)

- **The bullet *The off switch reaches the worker from this PR's deploy on* above is wrong** about how Coolify
  passes a UI entry. The first run of the environment check against `api`, after NEU-2724's deploy, named
  `ADJUDICATE_MODEL`, `DATASET_COPY_WORKERS` and `DUCKDB_MEMORY_LIMIT` beside the expected names. `api`, started
  at 19:07:03 UTC by that deploy, held all nine pipeline-only variables, six of them set, though
  `docker-compose.prod.yml` then named none of them. So Coolify passes every entry in a resource's UI to each of
  its containers, named in the compose file or not. Before NEU-2724, `FUNDLENS_SCHEDULES_ACTIVE` could have been
  added to the worker's UI by hand and would have reached the flow; naming it in `docker-compose.worker.yml` only
  seeds the entry, so the switch is in the UI to be found. The compose file's comment says so now.
- **An entry deleted from the UI stays in the containers until the resource is redeployed.** The nine were
  deleted from the API's UI at about 19:25 UTC, and `api` still had them until the API was redeployed at
  19:33 UTC. Only `DUCKDB_THREADS` is one `api` reads, at the worker's value, so nothing ran differently.
- **The check, run again after that redeploy, printed seven names:** `COOLIFY_APP_NAME`, `COOLIFY_CONTAINER_NAME`,
  `COOLIFY_FQDN`, `COOLIFY_RESOURCE_UUID`, `COOLIFY_URL`, `HOSTNAME` and `OTEL_RESOURCE_ATTRIBUTES`. [Checking
  the two environments agree](#checking-the-two-environments-agree) now lists them as its expected output, and
  Facts → *The two environments* says the API's UI holds no pipeline-only entry. The evidence is on NEU-2724.

### 2026-12-28 — The weekly run builds Massachusetts (NEU-3133)

- **`run --scheduled` builds each live state** and reports it to `fundlens/state-ma`: [Massachusetts](#massachusetts).
- **Rehearsed in the dev stack,** with OCPF's real files of 2024 and the FEC fixture. A healthy run published both
  under one build id. The next, with `OCPF_BULK_URL` at an address that does not resolve, published federal, kept
  Massachusetts' build of the run before, exited 0 and pushed only `fundlens/state-ma` **down**
  (`MA: URLError: <urlopen error [Errno -2] Name or service not known>`).
- **OCPF's API refuses a year not begun** for the ballot flags alone (`400`, `The year must be between 1971 and 2026`,
  asked for 2027 and 2028), so extract no longer asks for them. Otherwise every Sunday of 2027 would have pushed the
  monitor down.
- **Not yet run in production,** and the monitor is not made yet.

### 2026-12-29 — Two weekly runs in production with Massachusetts (NEU-3421)

Both by hand on vm-01, with `run --scheduled --cycle 2026`.

- **With `OCPF_BULK_URL` broken: 57m19s,** without `--dataset`, so that the healthy run took the day's snapshot. It
  published `20261228T234509Z` of 2026 and exited 0. Massachusetts stayed on `20261228T205820Z`.
- **Only `fundlens/state-ma` went down,** with `MA: URLError: <urlopen error [Errno -2] Name or service not known>`, a
  post in `#alerts` and a Bugsink event tagged `jurisdiction=MA`. `fundlens/weekly` and `fundlens/publish` stayed up.
- **Healthy: 67m27s,** with `--dataset`. It published `20261229T004723Z` of 2026 and of MA 2026, took snapshot
  2026-12-29 of it and exited 0. `fundlens/state-ma` came back up.
