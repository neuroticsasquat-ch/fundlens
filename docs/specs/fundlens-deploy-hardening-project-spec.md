# fundlens: deploy hardening — project spec

**Linear project:** fundlens: deploy hardening (P-NEU-125) · initiative fundlens (I-16) · team NEU
**Repos:** `fundlens`, and `ops` for the tickets that carry a `**Target repo:** ops` line.
**Decisions recorded:** [ADR-0014](../adr/0014-prefect-schedules-the-weekly-run-from-a-gated-worker.md); vocabulary in `CONTEXT.md` → *Operations* (*Scheduled run*, *Hand run*, *Worker*, *Deploy gate*).
**Written:** 2026-12-02, from the `/projectit` grilling session. **Verified against:** `main` @ 6c884d0, tvbf `main` @ c27b44b, backlotter `main` @ f2c24bc and ops @ b70532b the same day. **Coolify itself was not read**: every fact about what Coolify holds comes from the runbooks, and §3.6 lists what a ticket must check on the box first.
**Ports:** tvbf's Prefect adoption (`~/projects/tvbf`: `orchestration/`, `scripts/tvbf-worker.sh`, `docker-compose.worker.yml`, ADR-0016) by way of backlotter's (`docs/specs/bl-prefect-adoption-project-spec.md`). Where this spec says "ported", tvbf's merged code is the starting point.
**Read with:** the v1 project spec (`fundlens-v1-federal-races-resolved-donors-public-dataset-project-spec.md`), which this one amends at §3.2, §5.1, §5.6, §10.1 and §10.4.

Every ticket in the project is implemented from this spec plus its milestone's shared
contracts, unless it is labelled `planit`.

## 1. Purpose

Every merge to `main` makes Coolify recreate the whole fundlens stack: `api`, `pipeline` and
`fundlens-postgres` (`docs/runbooks/weekly.md` → *Facts*, *What a merge does*). `main` took
212 merges in the 30 days to 2026-12-02. A recreate:

- **ends a running dump of the database.** Merges at 02:01, 02:15 and 02:35 UTC cost the
  nightly dumps of 2026-11-19 and 2026-11-20 (NEU-2405).
- **ends the scheduled run**, which Coolify starts by `docker exec` in `pipeline` on Sunday
  at 03:00 UTC.
- **ends any hand run** in `pipeline`: a backfill, a resume, a measurement.

What stands between a merge and those today is a rule a person has to remember: no merge
between 02:00 and 02:30 UTC, none on Sunday from 03:00 UTC until the run ends, none during a
hand run. P-NEU-107's backfills run for hours beside merges of other tickets, which is where
the rule costs most.

Separately, the one schedule fundlens has lives in the Coolify UI, where the repository
cannot see it, and a run's output lives in Coolify's own database.

The project makes a deploy unable to touch the database or end a run, and moves the schedule
into code on the shared Prefect server, as its fourth tenant.

## 2. Scope

**In scope**

- The database as a standalone Coolify PostgreSQL resource, `fundlens-db`, filled by a full
  dump and restore.
- A worker resource, `fundlens-worker`, that replaces the `pipeline` service: it carries the
  four volumes and the 40 GB limit, and every hand run moves into it.
- A deploy gate on the worker: a pre-deployment command that refuses a deploy while anything
  is running in the worker's container.
- Narrower Coolify watch paths on the API and the worker.
- One Prefect deployment, `fundlens-weekly`, on work pool `fundlens-jobs`, and the deletion
  of the Coolify scheduled task.
- The docs: ADR-0014, `CONTEXT.md`, the runbooks that are still run, the v1 spec's amended
  sections, `CLAUDE.md`, `README.md`, and four ops files.

**Done when**

- A merge that changes the image has deployed while the database's container kept its start
  time (`docker inspect -f '{{.State.StartedAt}}'` before and after).
- A deploy attempted while a run was live in the worker has been refused on the box, with
  the old worker container still running.
- A Sunday run created by Prefect's scheduler has ended `Completed` and pushed
  `fundlens/weekly` up.
- `coolify-db` holds no scheduled task for any fundlens resource, and no compose file
  declares a `pipeline` or `fundlens-postgres` service.
- A nightly dump has come from `fundlens-db`'s container, without its `gold*` schemas.
- `weekly.md` carries no no-merge window.

**Not in scope**

- A schema check at the start of `run`. A run against the wrong schema already fails loudly,
  in Bugsink and on `fundlens/weekly`; the check would only move the failure earlier.
- Prefect retries, notifications, concurrency limits, parameters, or one task per step. The
  CLI with its R2 markers stays the orchestrator (ADR-0001, ADR-0014).
- Prefect deployments for hand runs. A resume, a backfill and every other hand run stay
  `docker exec` in the worker.
- A guard against two runs at once. There is none today, and Prefect's *Run* button makes a
  second one a click easier (§4.11).
- A gate on the API. The API serves and never runs the pipeline.
- Retrying a refused deploy, or deploying the worker when it falls idle.
- Prefect in localdev (§4.12).
- Any change to the shared Prefect server, or a server of fundlens's own. Ops owns it.
- Any change to what `run` does, to the nightly backup beyond the container it names, or to
  the two Kuma monitors' intervals.
- Running Alembic on deploy. Migrations stay by hand, now in the worker.

## 3. Where things stand (2026-12-02)

### 3.1 The one resource

Coolify project `fundlens`, environment `production`, one Docker Compose resource built from
`docker-compose.prod.yml`, UUID `lvch8zyndujjzkz16ksys8im`:

| Service | What it is |
| --- | --- |
| `api` | `opentelemetry-instrument fundlens api`. Mounts `silver` read-only. `depends_on` the database being healthy. |
| `pipeline` | `sleep infinity`, `init: true`, `mem_limit: 40g`, `nofile` 65536. Mounts `bronze`, `silver`, `scratch`, `resolution`. Everything that runs the CLI is a `docker exec` into it. |
| `fundlens-postgres` | `postgres:18`, user and database `fundlens`, `shared_buffers=4GB`, `work_mem=256MB`, `maintenance_work_mem=2GB`, `max_wal_size=4GB` as `command:` flags, `shm_size: 1g`, volume `postgres` at `/var/lib/postgresql`. |

- Both services build `DATABASE_URL` from `${POSTGRES_PASSWORD}` and the literal host
  `fundlens-postgres`.
- The resource has no watch paths, no pre-deployment command, and Auto Deploy on.
- Coolify names a container `<service>-<resource uuid>-<deploy timestamp>`. The runbooks
  find one with `fl() { docker ps --format '{{.Names}}' | grep "^$1-lvch8zyndujjzkz16ksys8im" | head -1; }`.
- The image's `prod` stage runs as user `fundlens`, uid and gid 10001, which owns
  `/data/fundlens` and the volumes under it.
- Migrations are run by hand: `docker exec "$(fl pipeline)" alembic upgrade head`.

### 3.2 The schedule

One Coolify scheduled task, `fundlens weekly`, on `pipeline`:
`opentelemetry-instrument fundlens run --scheduled --dataset`, `0 3 * * 0` (UTC), timeout
21600 s (`dataset-launch.md`, read from `coolify-db` on 2026-11-18).

- `--scheduled` is what makes `run` push `fundlens/weekly`. A hand run never passes it,
  except a hand resume of a failed Sunday.
- `run` exits 0 when every step finished, 1 when a step crashed or stopped, and 2 on a usage
  error, which runs nothing and pushes nothing (`src/fundlens/cli.py`).
- `run` pushes the monitor itself, up or down, through `fundlens.heartbeat`: a Kuma push is
  `GET <url>?status=up|down&msg=…&ping=…`, and the URL, which holds the token, is never
  logged.
- A run's output is in `coolify-db`, `scheduled_task_executions.message`.
- A run takes about 45 minutes plus the incremental resolution, then about 16 minutes for
  the snapshot.
- `weekly.md` §6 added a temporary `crash-test (NEU-2063)` task. Whether it was deleted is
  not known from the repository; the cutover ticket reads `coolify-db`.

### 3.3 The backup

`backup-postgres.sh` (ops `backups/`) runs on the VM's cron at 02:00 UTC and dumps every
Postgres container. It names fundlens's twice: in `REQUIRED_CONTAINERS`
(`fundlens-postgres-lvch8zyndujjzkz16ksys8im`), where a missing container fails the night,
and in `FUNDLENS_DB_CONTAINER`, the cluster it dumps per database with
`--exclude-schema='gold*'` (about 0.7 GB against 3.6 GB with gold). It matches a container
by the prefix of its name.

### 3.4 The shared Prefect server (ops `docs/runbooks/prefect-server.md`)

- Prefect 3.9.5: the tag in ops `prefect/Dockerfile` is the version every tenant pins to. A
  worker never runs a newer Prefect than the server.
- A worker reaches it at `PREFECT_API_URL=http://prefect-server:4200/api` with
  `PREFECT_API_AUTH_STRING` set to the server's credential (vault item `prefect-server`,
  as `prefect:<password>`) and `PREFECT_API_KEY` unset. The worker's resource must be on the
  `coolify` network.
- Each app has its own work pools. A flow's name is unique across the server, so a tenant
  prefixes its pool and flow names with the app's name.
- One heartbeat automation, the server's: a flow run whose heartbeats stop for 540 s is
  marked `Crashed`. No tenant makes an automation.
- A flow's parameters never reach a shell.
- A new tenant adds its row to the runbook's *Tenants* table in the PR that adds its worker.
- The UI is at `https://prefect.tail1afe5a.ts.net`, on the tailnet only.

### 3.5 What tvbf and backlotter have built

`orchestration/` (its own `pyproject.toml` and `uv.lock`, `flows/command.py`, `late.py`,
`deployments.py`, `register.py`, `guard.py`, `jobs.py`, and tests), a worker script, a
worker compose file, a deploy gate, and the Dockerfile, Taskfile, pre-commit, CI and
Dependabot changes that carry them. `wait.py` and `batch_wait.py` hold an order between
jobs; fundlens has one job and ports neither.

Three facts from their runs govern this design:

- **Coolify runs the pre-deployment command in the running container.** The image that
  carries the gate must be deployed before the command is set (tvbf NEU-2548).
- **A failed pre-deployment command fails the deployment, and the old container keeps
  running.** Coolify posts a failed deployment to `#alerts` and never retries one.
- **Prefect 3.9.5 pins FastAPI below the version tvbf's app runs**, which is why Prefect has
  an environment of its own. Whether fundlens's FastAPI conflicts is not checked: the
  separate environment is ported either way, so the app never imports Prefect.

### 3.6 What a ticket checks on the box before it builds on it

| Unverified | Checked by | If it is false |
| --- | --- | --- |
| A standalone Coolify PostgreSQL resource runs `postgres:18`, whose image keeps its data under `/var/lib/postgresql` and not `/var/lib/postgresql/data`. | §4.2 step 1: start it, write a row, restart, read the row. | Set `PGDATA=/var/lib/postgresql/data` on the resource and repeat. If the row still does not survive, stop and bring the question back: the fallback is a compose resource of its own (ADR-0014, *Considered options*). |
| That resource takes the four tuning settings and a 1 GB `/dev/shm`. | §4.2 step 1: `SHOW shared_buffers` and its three siblings, and `df -h /dev/shm` in the container. | The settings go in the resource's custom `postgresql.conf`. With no way to set `/dev/shm`, stop and bring it back. |
| Coolify leaves an `external: true` volume's name alone in a compose resource. | §4.4: `docker inspect` the first worker container's mounts. | Stop and bring it back. |
| The four volumes are named `lvch8zyndujjzkz16ksys8im_bronze`, `_silver`, `_scratch`, `_resolution`. | §4.4: `docker volume ls` before the compose file is written. | Use the names the box gives. |
| Coolify removes a service's container when the service leaves the compose file. | §4.2 step 6, §4.10. | Stop the container by hand; the ticket records which happened. |
| Coolify's `matchPaths` treats a list of plain patterns as "deploy when any changed file matches one". | §4.5: two merges. | Read the installed version's `Application::matchPaths` and write the list it needs. |
| The idle worker's processes are `tini` and one `prefect worker start`. | §4.3: `ps` in the first idle worker. | The gate's allow list is written from what `ps` shows. |

## 4. Design

### 4.1 What runs where

| Resource | Kind | Process | Pre-deployment command | Auto Deploy |
| --- | --- | --- | --- | --- |
| `fundlens` (the API; today's resource, UUID unchanged) | Docker Compose, `docker-compose.prod.yml` | `api` only, once `pipeline` and `fundlens-postgres` have left | none | on |
| `fundlens-worker` | Docker Compose, `docker-compose.worker.yml`, the same `prod` image | a Prefect process worker on pool `fundlens-jobs`; every hand run is a `docker exec` into it | the gate (§4.3) | on |
| `fundlens-db` | Coolify PostgreSQL, `postgres:18` | Postgres | n/a | n/a: nothing deploys it |
| `prefect-server` (shared, ops') | | | | |

All three fundlens resources are in Coolify project `fundlens`, environment `production`.

The app never imports Prefect and never calls its API. A flow never imports `fundlens` and
never reads its tables or R2. They meet at a command's argument list and its exit code.

**The interim.** From the worker's first deploy until the cutover (§4.10) ends, `pipeline`
stays in the API's resource, idle, holding the Coolify task. Both containers mount the same
volumes. Hand runs go in the worker from its first day, where the gate sees them. The
Coolify task's Sunday run is in `pipeline`, ungated as today, so the Sunday no-merge window
stays in `weekly.md` until the cutover.

### 4.2 The database move

`fundlens-db`: *Projects → fundlens → production → + New → Databases → PostgreSQL*, image
`postgres:18`, user `fundlens`, initial database `fundlens`, not publicly available, **no**
Coolify scheduled backup (the VM's script is the backup). Its container's name is its UUID,
on the `coolify` network. The password is Coolify's generated one, letters and digits only,
because it goes into a URL unescaped; it is stored in the vault as `fundlens-db`.

The API only reads. Only a run writes `app` (the crosswalk, adjudications), and only `load`
and `publish` write gold. So with no run in flight the old database does not change, and the
move needs no write freeze beyond "no run".

A new runbook, `docs/runbooks/database-move.md`, holds the steps with their commands and
expected output. In order:

1. **Create and prove the resource.** Set the initial database before the first Start
   (Coolify locks the field afterwards; on prefect-db's first run it did not take, and
   `createdb -U fundlens -O fundlens fundlens` on the empty instance fixed it). Apply the
   four settings and the 1 GB `/dev/shm`. Check §3.6's first two rows. Record the UUID.
2. **Rehearse.** `pg_dump -Fc` the whole `fundlens` database from the old container (every
   schema, gold included), `pg_restore` it into `fundlens-db`, and record both wall times
   and the dump's size in `docs/capacity.md`. Then drop and recreate the database, so the
   real restore starts empty.
3. **Add the UI entry.** On the API's resource, add `DATABASE_URL` in Coolify with **today's
   value** (the old host). Nothing reads it yet. This must exist before the PR of step 4
   deploys: Coolify would otherwise seed a bare `${DATABASE_URL}` empty.
4. **The compose reads the entry.** A PR changes both services to
   `DATABASE_URL: "${DATABASE_URL}"`. Its deploy changes nothing that runs: `printenv
   DATABASE_URL` in both containers still names `fundlens-postgres`.
5. **Switch.** Away from 02:00 UTC and from Sunday 03:00 UTC, with nothing running in
   `pipeline` (`docker top`): dump, restore, compare (below), edit the UI entry to
   `postgresql://fundlens:<password>@<fundlens-db uuid>:5432/fundlens`, redeploy. The API
   is down for the seconds the redeploy takes.
6. **Remove the old service.** A PR deletes `fundlens-postgres`, the `postgres` volume, both
   `depends_on` blocks and `POSTGRES_PASSWORD` from `docker-compose.prod.yml`. After its
   deploy the old container is gone (§3.6), and the `POSTGRES_PASSWORD` UI entry is deleted.
   **Then the old volume is deleted**, by hand, as the ticket's last step, once step 5's
   checks have passed and the first dump from `fundlens-db` exists (§4.9). From then the
   only way back is the dump of step 5, which stays on the VM until the project's last
   ticket closes.

**The comparison** (step 5), old against new, pasted into the ticket:

- `select count(*)` for every table in `app`, `gold` and `gold_prev`, generated from
  `information_schema.tables`, diffed: no line differs.
- `select version_num from app.alembic_version`: equal.
- `select * from gold.meta`: equal.
- After the redeploy: `fundlens health` exits 0 in `api`; `https://api.fundlens.org/v1/…`
  for one race, one donor and one committee returns what it returned before the switch;
  `docker exec "$(fl pipeline)" fundlens publish --rollback` twice (back, then forward) to
  prove `gold_prev` came across, on a weekday.

**Roll back** before step 6: set the UI entry to the old URL and redeploy. Nothing was
written to either database in between unless a run was started, which the step forbids.

**What changes around it**

- The runbooks' `pg()` helper becomes `pg() { docker exec -i <fundlens-db uuid> psql -U fundlens -d fundlens "$@"; }`
  in every runbook that is still run (§4.13 lists them). The UUID is a literal, as the
  resource UUID is today.
- The v1 spec's §3.2, §10.1 and §10.4 are amended, dated, to name the resource.
- The tuning lives in the Coolify UI from now on, not in git. `database-move.md` records the
  four values and the `/dev/shm` size, and `weekly.md` → *Facts* points at it.
- `weekly.md` → *What a merge does* loses "`fundlens-postgres` included" and the 02:00 to
  02:30 UTC window, in the PR of step 6.

### 4.3 The deploy gate

`python -m fundlens.deploy_gate`, in `src/fundlens/deploy_gate.py`. Standard library only:
it reads no settings, opens no database connection and touches no R2.

Coolify runs it inside the running worker container, so it shares that container's process
table with the worker, every flow run and every `docker exec`.

- It lists the numeric entries of `/proc` and reads each one's `cmdline`.
- **Allowed** (not a run): process 1 (`tini`); the worker (its argument list starts with the
  `prefect worker start` command of §4.8); the gate's own process and its ancestors; the
  health probe, matched by its exact argument list (`HEALTH_PROBE_ARGV`, §4.8); and an entry
  with an empty `cmdline` (a zombie awaiting `tini`).
- **Anything else is live.** A flow run's process and the command it started, a hand
  `fundlens …`, `alembic upgrade head`, a `python - < x.py` measurement, an open shell.
- It exits **1**, logging one line for each (`deploy refused: pid <n> is running: <cmdline,
  first 200 characters>`), while any is live.
- It exits **0** otherwise, logging `nothing is running in the worker; the deploy may proceed`.
- A `cmdline` it cannot read counts as live. Any other error escapes as a traceback and a
  non-zero exit. The gate **fails closed**.
- It pushes no monitor and reports nothing to Bugsink. A refused deploy is the gate working.
- The process listing sits behind one function that takes the `/proc` root, so the tests
  build a directory tree for each case: idle, a flow run, a hand run, a probe, a zombie, an
  unreadable entry, the gate's own ancestors.

Accepted gaps (ADR-0014):

- **The gate is a check, not a lock.** A run that starts in the seconds between the check
  and the container swap is not protected. The scheduled run starts at 03:00:00 UTC on
  Sunday, so a deploy that begins at 02:59 is the case.
- **An open shell refuses deploys.** A forgotten `docker exec -it … bash` holds every worker
  deploy until it is closed. The refusal names it.
- **It sees only the worker's container.** A command run in the `api` container is not
  protected. Nothing in the runbooks runs one there.

**In Coolify, by hand** (the worker stand-up ticket):

1. The worker's first deploys have no pre-deployment command.
2. `docker exec <worker> python -m fundlens.deploy_gate; echo $?` prints the pass line and
   `0` on an idle worker. If it refuses, `ps` shows what the allow list missed (§3.6).
3. Set the pre-deployment command to `python -m fundlens.deploy_gate`, container
   `fundlens-worker`.
4. **Prove a refusal** by pressing Redeploy while a real hand command runs in the worker,
   and again, in its own ticket, during the midweek run of §4.10, whose processes are a
   flow run's. Coolify's deployment reads `failed`, its log holds `deploy refused`, and
   `docker ps` shows the old container. Paste all three into the ticket. No fake process
   is started to prove it.
5. **Prove a pass** by redeploying with nothing running.

**A refused deploy is redeployed by hand.** Coolify's `#alerts` post is the prompt. The next
merge that deploys carries the change too. Until then the worker runs an older image than
the API; `weekly.md` says so, and step 1.1 of its preflight (*The deployed code*) reads the
worker's commit.

### 4.4 The worker resource

`docker-compose.worker.yml`: one service, `fundlens-worker`, built from the `prod` target.

- Command: `tini -g -- /app/scripts/fundlens-worker.sh fundlens-jobs` (§4.8). No `init:`.
- `mem_limit: 40g` and the `nofile` limits, as `pipeline` has them.
- No ports, no Traefik labels, no `depends_on`.
- **Volumes:** the four `pipeline` mounts, at the same paths, each declared at the top level
  as `external: true` with `name:` set to the volume the API's resource created (§3.6). No
  data is copied, and the API keeps reading the same `silver`.
- **Environment:** every variable `pipeline` has in `docker-compose.prod.yml`, with the same
  expression, plus `PREFECT_API_URL` and `PREFECT_API_AUTH_STRING` (bare, set in Coolify).
  `OTEL_RESOURCE_ATTRIBUTES` keeps `service.name=fundlens-pipeline`, so SigNoz and Bugsink
  show a run where they show it today.
- **Health check:** `GET http://localhost:8080/health` with the image's Python, the argument
  list being `HEALTH_PROBE_ARGV` (§4.8), with a start period that covers the script's wait,
  the guard and the register.
- **A parity test** in the app's suite reads both compose files. Until `pipeline` is
  removed: the worker's variable names are `pipeline`'s plus the two Prefect ones, and every
  shared expression is identical. After: every variable the worker shares with `api` has
  the same expression, except `OTEL_RESOURCE_ATTRIBUTES`. It also asserts the worker's
  health check is `HEALTH_PROBE_ARGV`, and that its four mount paths are the ones
  `docker-compose.prod.yml` gave `pipeline` (a literal list in the test once `pipeline` is
  gone).
- `task prod:check`, the `prod-check` pre-commit hook and CI's `prod-check` job validate
  both compose files.

In Coolify, by hand, in project `fundlens`:

- A Docker Compose application from `neuroticsasquat-ch/fundlens`, branch `main`, compose
  file `/docker-compose.worker.yml`, named `fundlens-worker`. No domain.
- *Connect to Predefined Network* on. *Source commit availability: Available during build*.
- Watch paths as §4.5. Auto Deploy on. Pre-deployment command as §4.3, after the first deploy.
- **Its environment is `pipeline`'s, copied in Coolify's developer view, plus the two
  Prefect variables.** The compose seeds alone are wrong for production
  (`docker-compose.prod.yml`'s header: Coolify stores each `${NAME:-default}` once).
- **The ticket proves the two environments agree by value, without printing one.** Run this
  in `pipeline` and in the worker and diff the outputs:

  ```
  python -c "import os,hashlib; [print(k, hashlib.sha256(v.encode()).hexdigest()[:12]) for k, v in sorted(os.environ.items())]"
  ```

  The only lines that may differ are `HOSTNAME`, the two `PREFECT_*` variables and Coolify's
  own per-resource variables. Paste the names that differ into the ticket, never a value or
  a hash of a secret.
- **A value changed later in one resource's Coolify UI must be changed in the other's.**
  `weekly.md` → *Facts* says so, with the command above. `DATABASE_URL` is the one most
  likely to matter.
- Then, in the worker: `fundlens health` exits 0; `ls -ld /data/fundlens/*` shows the four
  mounts owned by `fundlens`; a read-only hand command that touches Postgres, R2 and silver
  succeeds (`fundlens validate` for the current cycle, or the cheapest the ticket finds).
- An ops PR adds fundlens's row to `prefect-server.md` → *Tenants* and fundlens to its
  *Upgrade* step that lists the tenants' pins.

**From this ticket on, a hand run goes in the worker.** Its PR changes the session setup of
every runbook that is still run (§4.13): `fl()` keeps the API's UUID for `api`, and a new
`W=$(docker ps --format '{{.Names}}' | grep '^fundlens-worker-<worker uuid>' | head -1)`
replaces `$(fl pipeline)` in every command.

### 4.5 Watch paths

Both resources get the same list, kept in the repository at `deploy/watch-paths.txt`, one
pattern to a line, and pasted into each resource's *Watch paths*:

```
src/**
sql/**
resolution/**
migrations/**
docs/dataset/**
orchestration/**
scripts/**
Dockerfile
.dockerignore
docker-compose.prod.yml
docker-compose.worker.yml
pyproject.toml
uv.lock
alembic.ini
README.md
```

- A positive list, not backlotter's list of negations: `docs/dataset/` is copied into the
  image and must deploy, while the rest of `docs/` must not, and a `.md` rule cannot tell
  the two apart.
- **A test keeps the list honest.** It parses the Dockerfile's `COPY` sources for the `base`
  and `prod` stages and asserts each is covered by a line of `deploy/watch-paths.txt`, and
  that both compose files are listed. A new `COPY` with no watch path fails the suite.
- A merge that touches only `docs/` (outside `docs/dataset/`), `frontend/`, `tests/`,
  `.github/`, `CLAUDE.md` or `CONTEXT.md` deploys neither resource.
- The proof is two merges: one that touches only `docs/runbooks/` and creates no deployment
  on either resource, and one that touches `src/` and deploys both.
- `SOURCE_COMMIT`, and with it `service.version` and the Bugsink release, then names the
  last commit that deployed, not `main`'s tip. `weekly.md` step 1.1 says so.
- `coolify-setup.md` gains a dated note with the setting; it is a record and is not rewritten.

### 4.6 The orchestration project and its tooling

Ported from tvbf's NEU-2551.

```
orchestration/
  pyproject.toml     # name fundlens-orchestration; requires-python >=3.13; prefect pinned to the exact tag in ops prefect/Dockerfile
  uv.lock
  flows/
    deployments.py   # the table (§4.8). Standard library only.
    command.py       # run a command, map its exit (§4.7)
    late.py          # the missed-run rule (§4.7)
    jobs.py          # the one flow
    guard.py         # the version guard (§4.8)
    register.py      # python -m flows.register --pool fundlens-jobs (§4.8)
  tests/
scripts/fundlens-worker.sh
docker-compose.worker.yml
deploy/watch-paths.txt
```

- **The image.** The `base` stage installs `tini` and runs a second sync:
  `UV_PROJECT_ENVIRONMENT=/opt/prefect-venv uv sync --locked --no-cache --no-dev --project orchestration`.
  The `dev` stage syncs it again with its dev group, so pytest stays out of `prod`. The app
  stays in the system Python, so `python` and `fundlens` are the app's, and Prefect is
  always called by its full path, `/opt/prefect-venv/bin/prefect`. The `prod` stage copies
  `orchestration/` and `scripts/`, readable by user `fundlens`. The ticket records the size
  the second environment adds, and `image:check`'s smoke test runs
  `/opt/prefect-venv/bin/prefect version` as the image's user.
- **Tasks.** `task test:flows` runs `/opt/prefect-venv/bin/python -m pytest orchestration/tests`
  in the `app` container. `task deps:lock:flows` locks `orchestration/`. `task test` does
  not collect `orchestration/tests`.
- **Lint and types.** Ruff's scope gains `orchestration/`. `task typecheck` runs a second
  pyright pass over `orchestration/` on `/opt/prefect-venv`.
- **Pre-commit.** The Python hooks' `files` patterns gain
  `^orchestration/(pyproject\.toml|uv\.lock)$`, and a `test-flows` hook runs
  `task test:flows` after the `test` hook. Hooks run in order, so one test process at a
  time still holds. `image-check`'s pattern gains `^orchestration/` and `^scripts/`.
- **CI.** `ci.yml` gains an `orchestration` job written in this repository (`uv sync` of
  the project, ruff, pyright, pytest), added to the `changes` filter and to the `ci` gate's
  `needs`. The shared `python.yml@v1` workflow is not changed.
- **Dependabot.** A second `uv` entry for `/orchestration`, on `updates/dependencies`, that
  ignores `prefect`. A Prefect upgrade follows ops' *Upgrade* procedure, server first.
- **Flow tests** use Prefect's in-process test server (`prefect_test_harness`), started
  once per session.
- `.dockerignore` already lets `orchestration/` and `scripts/` in; the ticket confirms it.

### 4.7 The command contract and the missed-run rule

Ported from tvbf's NEU-2552 and `flows/late.py`, with fundlens's command and exit codes.

The flow runs the command Coolify runs today, wrapper included:

```
/usr/local/bin/opentelemetry-instrument /usr/local/bin/fundlens run --scheduled --dataset
```

The ticket confirms both paths in the image (`command -v`).

| Exit | Flow run state | `fundlens/weekly` |
| --- | --- | --- |
| 0 | `Completed` | `run` pushed up |
| 1 | `Failed` | `run` pushed down (a crashed step, a step that stopped, a superseded build, a full resolve it would not start) |
| 2 | `Failed` | none: a usage error means the table is wrong, and a test prevents it |
| killed by the flow's timeout | `Failed(name="Timed out")` | **the flow pushes down** |
| died by a signal (negative return code) | `Failed(name="Killed")` | **the flow pushes down** |

`run_command(argv, *, job, timeout_seconds, deadman_env) -> State` in `flows/command.py`:

- Starts `argv` with `subprocess.Popen`, working directory `/app`, the worker's environment,
  in a new session. It refuses any `argv` that does not begin with the wrapper, then
  `/usr/local/bin/fundlens`.
- **`argv` is a list built in code. Nothing is ever joined into a shell string.**
- The command's stdout and stderr are inherited, so they reach the container's log
  (`docker logs` on the worker) and SigNoz, not Prefect. The flow logs the argument list,
  the exit code and the duration. **A run's output is never stored in Prefect.**
- At `timeout_seconds` it sends SIGTERM to the command's process group, waits 30 seconds,
  then SIGKILL, and pushes the monitor down with
  `weekly: killed by the flow's timeout after N s`.
- A negative return code pushes down with `weekly: died by signal N`.
- When the flow's own process is told to stop, it pushes down with
  `weekly: stopped with the flow's process`, then stops the command's process group, with a
  10 second grace.
- The push is `fundlens.heartbeat`'s protocol, re-implemented in a few lines with `httpx`:
  `GET <url>` with `status=down`, `msg` (at most 250 characters) and `ping=` replacing any
  query on the URL, a 10 second timeout, a failed push swallowed and logged **without the
  URL**. The URL is read from the environment variable the row names; unset, the push is a
  no-op.

**The missed-run rule**, called first by the flow:

- It applies only to a run the scheduler created. A run started by hand is never missed.
- If the run starts more than the row's `tolerance_minutes` (30) after its scheduled time,
  the flow logs it and returns `Cancelled(name="Missed")`. It runs no command and pushes
  nothing. `fundlens/weekly` goes silent and fires at about 15:00 UTC, as it does today
  when a Sunday never finishes, and a person runs `weekly.md` → *A run missed*.

The flow has no `retries` and takes no parameters.

A test in the app's suite loads `orchestration/flows/deployments.py` by file path and
asserts, for every row: its first argument is a command of `fundlens.cli.app`, and every
flag after it is an option of that command; `--scheduled` is among them; and its
`deadman_env` is a `Settings` alias.

### 4.8 The table, registering and the worker

**The table.** `flows/deployments.py` imports nothing outside the standard library. Pool
`fundlens-jobs`, deployment name `scheduled`, cron in UTC.

| Flow | Arguments (after `fundlens`) | Cron | Timeout | Deadman variable | Active |
| --- | --- | --- | --- | --- | --- |
| `fundlens-weekly` | `run --scheduled --dataset` | `0 3 * * 0` | 21600 s | `KUMA_PUSH_WEEKLY` | false until the cutover |

- The row carries `args`, a tuple, as backlotter's does.
- **The timeout and the cron are Coolify's values, read from `coolify-db` by the ticket
  that writes the table**, with `weekly.md` §4's query. The port moves where a number
  lives, not what it is.
- **This table is the one place in the repository the schedule is written.** The runbooks,
  `CLAUDE.md`, the README and the v1 spec name the run and point here.
- Tests assert: the row has a timeout; its flow name starts with `fundlens-`; its cron
  parses.

**Registering.** Ported from tvbf's `flows/register.py`.
`/opt/prefect-venv/bin/python -m flows.register --pool fundlens-jobs`:

- Makes sure the work pool exists (type `process`).
- Upserts every row, with code located by
  `flow.from_source(source="/app/orchestration", entrypoint="flows/jobs.py:fundlens_weekly")`.
- Sets the schedule's `active` explicitly, so the table wins over a toggle made in the UI.
  With `FUNDLENS_SCHEDULES_ACTIVE=false` in the environment the schedule is registered
  inactive, whatever the table says. That is the quick way back during the cutover.
- Sets `PREFECT_FLOWS_HEARTBEAT_FREQUENCY=180` for the deployment's runs, so a run beats
  three times inside the server automation's 540 s. The flow's process beats, not the
  command, so a long DuckDB query does not stop it.
- Deletes any deployment on `fundlens-jobs` that the table no longer names.
- Never touches another pool's deployments. If a deployment of the row's name is on another
  pool, it raises `RegisterError` naming it and its pool, and writes nothing.
- Makes and changes no automation. Running it twice changes nothing the second time.

**The worker.** `scripts/fundlens-worker.sh fundlens-jobs`, ported from
`scripts/tvbf-worker.sh`:

1. Wait up to 60 seconds for `GET $PREFECT_API_URL/health`, using the image's Python.
2. **Version guard** (`flows.guard`): exit non-zero if the server is older than the
   installed Prefect. A container that exits never becomes healthy, so Coolify keeps the
   one it was replacing.
3. `python -m flows.register --pool fundlens-jobs`.
4. `exec /opt/prefect-venv/bin/prefect worker start --pool fundlens-jobs --type process
   --with-healthcheck`. No `--limit`.

`HEALTH_PROBE_ARGV` is the health check's argument list, defined once in
`src/fundlens/deploy_gate.py`, which is how the gate tells a probe from a run. The compose
file repeats it, and §4.4's parity test asserts the two are equal.

### 4.9 The backup (ops)

One ops PR, after the switch (§4.2 step 5) and before the old service is removed (step 6):

- `backups/backup-postgres.sh`: `REQUIRED_CONTAINERS` names `fundlens-db`'s UUID in place of
  `fundlens-postgres-lvch8zyndujjzkz16ksys8im`, and `FUNDLENS_DB_CONTAINER` defaults to it.
  The comment about a merge recreating `fundlens-postgres` is rewritten: it no longer does.
- `backups/postgres.md`: the *Variables* rows, and the note on the retry (NEU-2405), which
  stays, since a host reboot can still end a dump.
- `docs/inventory.md`: no row for fundlens's database exists today; the ticket adds it to
  whichever row lists the Coolify databases, or says there is none.
- Installed on the VM (`backups/postgres.md` → *Install on the VM*), run once, and the dump
  listed: a `<fundlens-db uuid>…` file of about 0.7 GB, `Backup complete` in the log, and
  Kuma's `backups/postgres` up. The next night's cron run is checked too.
- Between the switch and this install, the script still dumps the old container without
  `gold*` and dumps `fundlens-db` whole, as any other Postgres container. That is a
  complete backup; it holds locks on gold for the dump's length, which matters only to a
  Sunday `publish`. **So the switch and this install happen on the same weekday.**

### 4.10 The cutover

**The first run, midweek** (the worker stand-up's follow-on ticket). With the schedule
inactive, press *Run* on `fundlens-weekly/scheduled` in the Prefect UI on a weekday, away
from 02:00 UTC.

- It is a real `run --scheduled --dataset`: a new build of the current cycle, a publish, a
  push of both monitors, and one dataset snapshot dated that day.
- While it runs, prove the gate's refusal (§4.3 step 4).
- Record in the ticket: the Prefect run, `Completed`; the build id from the worker's log;
  `fundlens/weekly` and `fundlens/publish` up at its end; the snapshot's date.
- A failure here is a failure of the worker's environment, volumes or permissions, since
  the command has not changed. Fix it and run again before the cutover.

**The cutover**, one ticket, a PR then manual steps.

The PR sets `active=True` on the row, and rewrites the comments that say Coolify schedules
the run: `docker-compose.prod.yml`, the Dockerfile's last comment, and the `--scheduled`
help text and `reporting`'s docstring in `src/fundlens/cli.py`.

1. On a Friday or Saturday, check nothing is running in the worker or in `pipeline`.
2. **Disable** the `fundlens weekly` task in Coolify. Do not delete it. Confirm
   `enabled = f` in `coolify-db`.
3. Merge. The worker deploys itself, behind its gate, and registers the row active.
4. Confirm in the Prefect UI that the next run is scheduled for Sunday 03:00 UTC.
5. **The bar: one green Sunday.** Record in the ticket: the Prefect run, created by the
   scheduler and `Completed`; the build id; `fundlens/weekly` up at the run's end; the live
   build in `gold.meta` naming that build.
6. **Delete** the Coolify task, and `crash-test (NEU-2063)` if it is still there. Confirm in
   `coolify-db` that no scheduled task remains on any fundlens resource.

- **Roll back** by setting `FUNDLENS_SCHEDULES_ACTIVE=false` on the worker and redeploying
  it, or by reverting the PR, then re-enabling the Coolify task.
- If Sunday's run is missed or fails, `weekly.md` → *A run missed* applies as today, with
  the worker in place of `pipeline`.

**Then `pipeline` leaves**, in the docs ticket's PR (§4.13): the service, and the `bronze`,
`scratch` and `resolution` declarations, go from `docker-compose.prod.yml`. `silver` stays,
for `api`. The volumes themselves stay on the box: the worker names them. After the deploy
the `pipeline` container is gone (§3.6), and the variables only `pipeline` read are deleted
from the API resource's Coolify UI, by name, each confirmed absent from
`docker-compose.prod.yml` first.

### 4.11 Running by hand, and a replaced worker

- **The weekly run, as scheduled:** *Run* on the deployment in the Prefect UI. It is a new
  build.
- **Anything else:** `docker exec "$W" …` in the worker: a resume
  (`run --build-id <B> --scheduled`), a backfill, `load`, `publish`, `alembic upgrade head`.
- **Nothing guards against two runs.** As it was. The runbooks' rule stands: no hand run
  over Sunday's.
- `task` targets in localdev are unchanged.

**A worker container replaced mid-run.** The gate makes this rare. A host reboot, an
out-of-memory kill and a deploy forced past the gate still do it.

| Who | What it does | When |
| --- | --- | --- |
| The flow | Pushes `fundlens/weekly` down and stops the command (§4.7). | At once, if it was told to stop. Not at all on a SIGKILL. |
| Prefect's server | Marks the flow run `Crashed`. | After 540 s without a heartbeat. |
| Kuma | Fires on silence. | At about 15:00 UTC that Sunday, when nothing was pushed. |

Nothing reruns it. A person resumes the build by hand, as `weekly.md` says today. A hand
run killed the same way leaves what it leaves today, DuckDB's spill in
`/data/fundlens/scratch` included.

### 4.12 Localdev

Not in scope. `docker-compose.yml` is unchanged.

- Flows are tested against Prefect's in-process test server.
- The first end-to-end run is §4.10's, on the box.
- If a later ticket needs a dev server, ss.fm's ADR-0052 amendment names the place: a shared
  one in `tbc-localdev-infra`, built from ops' `prefect/` directory.

### 4.13 The docs

**Runbooks still run**, whose session setup and commands change as §4.2 and §4.4 say:
`weekly.md`, `adding-an-override.md`, `adjudicating.md`, `refreshing-dime.md`, and
`every-fec-dollar-backfill.md`. Every other runbook is the record of a run that happened
(`first-run.md`, `first-resolved-run.md`, `backfill.md`, `dataset-launch.md`,
`coolify-setup.md`, and the P-NEU-107 `*-run.md` files) and gets one dated line at its top
pointing at `weekly.md` → *Facts* for where things run now. The ticket that touches them
reads each one's status before it decides which list it is in, and says which in its PR.

**The last ticket's sweep:**

- `weekly.md`: *Facts* (the scheduled task row becomes the deployment; *A run's output*
  becomes `docker logs` on the worker and SigNoz; *What a merge does* is rewritten to the
  three resources, the gate and the refused deploy, with no no-merge window; the nightly
  backup row names `fundlens-db`); §4 becomes a record with a dated pointer; *Reading a
  run's output* and *A run missed* are rewritten; a Log entry.
- The v1 spec: §2's deploy row, the non-goals' "Dagster/Prefect", §3.2's table, §5.1's
  "which only the Coolify task passes", §5.6, §10.1 and §10.4, each amended in place and
  dated, pointing here.
- `docs/adr/0001`: already carries its pointer to ADR-0014.
- `CLAUDE.md`: the opening line's "on the Hetzner Coolify box", the ADR list, *Layout*
  (`orchestration/`, three resources), *Toolchain* (Prefect, `task test:flows`), and a
  *Docs* line for this spec.
- `README.md`: wherever it describes the deploy or the schedule.
- **Ops**, in one PR: `uptime-kuma-monitors.md` (the two fundlens rows name the deployment
  and the worker, and a log entry) and `scheduled-task-telemetry.md` if it lists fundlens.
- After it merges, no text in the repository, outside dated history and this spec, says a
  fundlens run is a Coolify scheduled task, that a merge recreates the database, or that
  there is a no-merge window.

## 5. Decisions (from the interview, 2026-12-02)

| # | Decision | Where |
| --- | --- | --- |
| D1 | A deploy must be unable to break all three: the database and its dump, the scheduled run, and a hand run. | §1, §4.3 |
| D2 | The database is a standalone Coolify PostgreSQL resource. A compose resource of its own, which keeps the tuning in git and the hostname, was offered and declined. | §4.2 |
| D3 | The data moves by a full dump and restore, gold included. Rebuilding gold from silver was declined. | §4.2 |
| D4 | The worker is a resource of its own that replaces `pipeline`, sharing the volumes as external ones. | §4.1, §4.4 |
| D5 | The gate reads the worker container's processes. An advisory lock and run rows were declined. | §4.3 |
| D6 | Prefect schedules the one command. No deployments for hand runs, no parameters, no task per step. | §4.7, §4.8 |
| D7 | Watch paths are narrowed on both resources. | §4.5 |
| D8 | A refused deploy is redeployed by hand. `#alerts` is the prompt. | §4.3 |
| D9 | No schema check at the start of `run`. | §2 |
| D10 | The first Prefect-started run is a real one, midweek, by hand. | §4.10 |
| D11 | The resource is `fundlens-worker`; "the worker" is that container, and the SPA's is "the Cloudflare Worker". | `CONTEXT.md` |
| D12 | One ADR, 0014, for the whole shape. | `docs/adr/` |
| D13 | The old database volume is deleted once the switch's checks pass, not after a week. | §4.2 step 6 |

Names: resources `fundlens-db` and `fundlens-worker`; compose service `fundlens-worker`;
pool `fundlens-jobs`; flow `fundlens-weekly`; deployment `scheduled`;
`python -m fundlens.deploy_gate`; `scripts/fundlens-worker.sh`; `FUNDLENS_SCHEDULES_ACTIVE`;
`HEALTH_PROBE_ARGV`; `deploy/watch-paths.txt`; `docs/runbooks/database-move.md`.

## 6. Milestones and tickets

Created in Linear on 2026-12-02. Every work ticket carries `repo:fundlens` or `repo:ops`
and a `**Target repo:**` line. None is labelled `planit`.

### M1 — The database is a resource of its own

| Ticket | What | Repo | Spec | Blocked by |
| --- | --- | --- | --- | --- |
| NEU-2706 | Story: A deploy never touches the database | | | |
| NEU-2710 | Create `fundlens-db`, prove it runs Postgres 18 as tuned, and rehearse the restore | fundlens | §3.6, §4.2 steps 1 to 3 | — |
| NEU-2711 | Read `DATABASE_URL` from Coolify, and switch the API and `pipeline` to `fundlens-db` | fundlens | §4.2 steps 4 and 5 | NEU-2710 |
| NEU-2712 | Point the nightly backup at `fundlens-db` | ops | §4.9 | NEU-2711 |
| NEU-2713 | Remove `fundlens-postgres` from the compose file and delete its volume | fundlens | §4.2 step 6 | NEU-2712 |

Shared contracts: the names `fundlens-db` and `docs/runbooks/database-move.md`; every
service reads a bare `${DATABASE_URL}` set in Coolify, and the entry exists before the PR
that reads it deploys; the comparison that says the switch passed (§4.2); nothing running
in `pipeline` during the switch, which is away from 02:00 UTC and Sunday 03:00 UTC; the
switch and the ops install on the same weekday; the old volume deleted only as NEU-2713's
last step, with the switch's dump kept until the project ends; `pg()` naming the UUID.

### M2 — A worker a deploy cannot interrupt, with Prefect standing by

| Ticket | What | Repo | Spec | Blocked by |
| --- | --- | --- | --- | --- |
| NEU-2707 | Story: A deploy cannot end a run in the worker | | | |
| NEU-2714 | Add the deploy gate: refuse a deploy while anything runs in the container | fundlens | §4.3 | — |
| NEU-2715 | Stop docs-only and frontend-only merges from deploying | fundlens | §4.5 | — |
| NEU-2719 | Add the worker's compose file and start script, with the parity test | fundlens | §4.4, §4.8 | NEU-2714, NEU-2718 |
| NEU-2720 | Stand up `fundlens-worker` in Coolify behind its gate, and move hand runs into it | fundlens | §4.3, §4.4 | NEU-2713, NEU-2715, NEU-2719 |
| NEU-2721 | Add fundlens to the Prefect server's tenants | ops | §4.4 | NEU-2720 |
| NEU-2708 | Story: Prefect knows the weekly run and starts it only when asked | | | |
| NEU-2716 | Add the orchestration project: Prefect's environment in the image, and its tooling | fundlens | §4.6 | — |
| NEU-2717 | Run the weekly command from a flow and map its exit to the run's state | fundlens | §4.7 | NEU-2716 |
| NEU-2718 | Register `fundlens-weekly` from a table in code, inactive | fundlens | §4.8 | NEU-2717 |
| NEU-2722 | Start one `fundlens-weekly` run by hand midweek, and prove the gate refuses a deploy during it | fundlens | §4.10 | NEU-2720 |
| NEU-2781 | Give the R2 client's server-side copies a read timeout longer than botocore's 60 s (created 2026-12-04, when NEU-2722's first run failed on it) | fundlens | §4.10 | — |

Shared contracts: the names in §5; the gate's command, exit codes, log lines and allow
list, with `HEALTH_PROBE_ARGV` defined once (§4.3); the command and its exit map (§4.7); a
table row's fields (§4.8); nothing of a run's output in Prefect, and no parameters; Prefect
pinned to ops' tag in `/opt/prefect-venv`; the parity test and the hash proof (§4.4);
`deploy/watch-paths.txt`, identical on both resources; `service.name` staying
`fundlens-pipeline`; hand runs as `docker exec "$W" …`.

NEU-2720 waits for NEU-2713 so that the worker's environment is copied once, after
`DATABASE_URL` has its final value. NEU-2714, NEU-2715 and NEU-2716 block on nothing, so
M2's code can start while M1's manual steps are in progress.

### M3 — Prefect schedules the weekly run, and Coolify schedules nothing

| Ticket | What | Repo | Spec | Blocked by |
| --- | --- | --- | --- | --- |
| NEU-2709 | Story: Prefect schedules the weekly run, and Coolify schedules nothing | | | |
| NEU-2723 | Cut the weekly run over to Prefect and delete the Coolify task | fundlens | §4.10 | NEU-2722 |
| NEU-2724 | Remove `pipeline` from the API's resource and sweep the docs | fundlens | §4.10, §4.13 | NEU-2723 |
| NEU-2725 | Name the Prefect deployment and the worker in the fundlens monitor docs | ops | §4.13 | NEU-2723 |

Shared contracts: the Coolify task disabled before the merge and deleted after one green
Sunday; one green Sunday being a scheduler-created `Completed` run, `fundlens/weekly` up
and `gold.meta` naming its build; rollback as `FUNDLENS_SCHEDULES_ACTIVE=false`, then
re-enabling the task; records not rewritten; and, after NEU-2724, no text outside dated
history saying a run is a Coolify task, that a merge recreates the database, or that there
is a no-merge window.

## 7. Open items (not blocking)

- **The tuning is no longer in git.** If that proves a nuisance, the fallback of §3.6's
  first row is also the fix.
- **`service.name` stays `fundlens-pipeline`** on the worker. Renaming it to
  `fundlens-worker`, as the sibling apps did, would move every existing SigNoz view.
- **A second guard.** If two runs at once ever happens, `--limit 1` on the worker covers
  Prefect's own runs only; a hand run would still need a lock.
