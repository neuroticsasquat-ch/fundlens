# Runbook: moving the database to `fundlens-db`

> **2026-12-03 (NEU-2720):** this runbook is the record of a run that happened, and it is not kept current. Its
> commands run hand commands in `pipeline`; they now run in the worker, `fundlens-worker`. [weekly.md](weekly.md) →
> *Facts* says where things run now.
>
> **2026-12-04 (NEU-2724):** `pipeline`, where its commands run, has left the API's resource. Hand commands run in
> the worker, `fundlens-worker`, and the weekly run is the Prefect deployment `fundlens-weekly/scheduled`, not a
> Coolify task: [weekly.md](weekly.md) → *Facts*.
>
> **2026-12-17 (NEU-3161):** the switch's dump is deleted. It went on 2026-12-04, when the project closed, as this
> runbook planned (Log, 2026-12-04). The way back to an earlier state of `fundlens-db` is now a nightly Borg archive
> on the Storage Box: ops `backups/postgres.md`, *Restore*. Where a step below keeps the dump or restores from it,
> that is the record of the run, not a way back that exists today.

How fundlens's database leaves the compose resource for a standalone Coolify PostgreSQL resource, `fundlens-db`,
which no merge redeploys (deploy-hardening spec §4.2, ADR-0014). This runbook has the spec's steps in order. Steps
1 to 3 are NEU-2710's:

1. **Create and prove the resource:** `postgres:18`, tuned as `fundlens-postgres` is, with its data on a named
   volume.
2. **Rehearse the restore:** dump the whole database from `fundlens-postgres`, restore it into `fundlens-db`, time
   both, then empty `fundlens-db` again.
3. **Add the `DATABASE_URL` entry** to the API's resource, with today's value. Nothing reads it yet.

Steps 4 and 5 are NEU-2711's:

4. **The compose file reads the entry.** Its deploy changes nothing that runs: both services still reach
   `fundlens-postgres`.
5. **Switch:** dump the whole database again, restore it into `fundlens-db`, compare the two, point the entry at
   `fundlens-db` and redeploy.

Step 6 is NEU-2713's:

6. **Remove the old service.** The compose file loses `fundlens-postgres`; after its deploy the old container is
   gone, and the `POSTGRES_PASSWORD` entry is deleted. A later merge is shown to leave `fundlens-db` running. Last,
   the old volume is deleted, which cannot be undone.

Run each step once, top to bottom, on `music-box-dancer`. Append to the [Log](#log) at the bottom; never rewrite it.

**Why a rehearsal.** The switch (step 5) is a dump and restore made while nothing runs, so its length is how long
the pipeline must stay idle. Nobody has measured it. The rehearsal measures it and proves the dump restores cleanly
into the new resource, while `fundlens-postgres` is still the only database anything reads.

**Not in this runbook's first three steps:** any change to `docker-compose.prod.yml`, the switch, and the nightly
backup (ops, NEU-2712).

## Before you start

- This runbook is merged.
- You can sign in to Coolify as the admin, `ssh hetzner-01` works, and the laptop has `gh` and `jq`.
- **Nothing runs in `pipeline` during step 2, and nothing merges to `main`.** These are the hard rules. A merge
  recreates `fundlens-postgres` and ends the dump (NEU-2405). A `publish` would wait on the dump's locks on gold and
  give up. Step 2.1 checks `pipeline` and turns Dependabot's auto-merge off; step 2.6 turns it back on.
- **Run step 2 on a weekday, and finish it before 02:00 UTC if you can.** The nightly backup dumps every Postgres
  container from then on ([weekly.md](weekly.md) Facts), `fundlens-db` included. An overlap only adds load, but
  step 2.5 cannot empty `fundlens-db` while the backup is dumping it.
- Allow about an hour and a half. On 2026-12-02 the dump and the restore took 43 minutes together, on a database of
  35.12 GB ([capacity.md](../capacity.md) Database move).

## Facts

| What | Value |
| --- | --- |
| Host | `music-box-dancer` (tailnet `hetzner-01`) |
| Coolify project / environment | `fundlens` / `production` |
| The API's resource | Docker Compose, UUID `lvch8zyndujjzkz16ksys8im` ([coolify-setup.md](coolify-setup.md)): `api`, `pipeline`, and until step 6 `fundlens-postgres` |
| The old database | Until step 6. Service `fundlens-postgres`: `postgres:18`, user and database `fundlens`, volume `postgres` at `/var/lib/postgresql`, which Docker names `lvch8zyndujjzkz16ksys8im_postgres` (step 6.1 reads the name from the box). Its tuning was in `docker-compose.prod.yml`. **Gone since 2026-12-03:** the service with PR #294, the volume in step 6.5 (Log) |
| The new database | Coolify PostgreSQL resource `fundlens-db`, same project and environment, UUID `oyz6158qcyhfzgb2masioluy` (Log, 2026-12-02). Its container's name is the UUID, on the `coolify` network. Its data is on the named volume `postgres-data-oyz6158qcyhfzgb2masioluy` at `/var/lib/postgresql` |
| Its password | Coolify's generated one, letters and digits only. Vault item `fundlens-db`, in the business vault beside `fundlens Postgres` |
| Its URL, from step 5 | `postgresql://fundlens:<fundlens-db password>@<fundlens-db UUID>:5432/fundlens` |
| Today's `DATABASE_URL` | `postgresql://fundlens:<POSTGRES_PASSWORD>@fundlens-postgres:5432/fundlens`. Until step 4 it is built in `docker-compose.prod.yml`. From step 4, `api` and `pipeline` read the Coolify entry of step 3, which holds the same value until step 5 changes it |
| The switch's dump | **Deleted on 2026-12-04** (Log, 2026-12-04). It was `/home/tom/fundlens-db-move/fundlens-switch-20261203.dump` on the VM, 4.10 GB (Log, 2026-12-03), kept until the project closed. The way back to an earlier state of `fundlens-db` is now a nightly Borg archive on the Storage Box (ops `backups/postgres.md`, *Restore*) |

**The tuning.** The same as `fundlens-postgres`'s (v1 spec §10.1). From this resource on, it lives in the Coolify
UI, not in git, and this table is where it is written down. Step 1.2 corrects the *Where* column if Coolify puts a
setting somewhere else, and the Log says so.

| Setting | Value | Where in Coolify |
| --- | --- | --- |
| `shared_buffers` | `4GB` | `fundlens-db` → *General* → *Custom PostgreSQL Configuration* |
| `work_mem` | `256MB` | the same |
| `maintenance_work_mem` | `2GB` | the same |
| `max_wal_size` | `4GB` | the same |
| `/dev/shm` | 1 GB | `fundlens-db` → *General* → *Custom Docker Options*, `--shm-size=1g` |

**Why `/dev/shm`.** Parallel query workers share memory through it, and Docker caps it at 64 MB.

**Why the data directory is checked.** The `postgres:18` image keeps its data in
`/var/lib/postgresql/18/docker` and declares `/var/lib/postgresql` a volume. Older images used
`/var/lib/postgresql/data`. If Coolify mounted its named volume there, the data would sit on an anonymous volume
that the next recreate of the container throws away (spec §3.6, first row). On 2026-12-02 Coolify mounted it at
`/var/lib/postgresql`, which covers the image's directory (Log). Step 1.4 looks at where the data is, and step 1.5
restarts the resource to prove a row survives.

## 0. Session setup

Every step runs on the VM, in this shell, unless it says `# laptop` or *Coolify*.

```bash
# laptop
ssh hetzner-01
```

```bash
# VM. tmux keeps the dump and the restore running if the SSH session drops.
tmux new -s fundlens-db-move
```

In the tmux session, define the helpers. Paste the whole block:

```bash
# VM, in tmux
mkdir -p ~/fundlens-db-move && cd ~/fundlens-db-move
set -o pipefail
# Container names change on every deploy: look each one up when it is used (coolify-setup Log).
fl() { docker ps --format '{{.Names}}' | grep "^$1-lvch8zyndujjzkz16ksys8im" | head -1; }
# psql in the old database.
pgold() { docker exec -i "$(fl fundlens-postgres)" psql -U fundlens -d fundlens "$@"; }
# psql in the new one. $D is fundlens-db's UUID, from step 1.2.
pgnew() { docker exec -i "$D" psql -U fundlens -d fundlens "$@"; }
# Free disk on / in decimal GB, as capacity.md counts sizes.
free_gb() { df -BGB --output=avail / | tail -1 | tr -dc '0-9'; }
[ -f db-uuid.txt ] && export D=$(cat db-uuid.txt)
```

**Expected:** no output. If the tmux session is lost, run `tmux attach -t fundlens-db-move`. If the session itself is
gone, paste the helpers again: the last line reads `$D` back from step 1.2's file.

## 1. Create and prove the resource

### 1.1 Create it

In Coolify: *Projects → fundlens → production → + New → Databases → PostgreSQL*.

| Field | Value |
| --- | --- |
| Name | `fundlens-db` |
| Image | `postgres:18`, the old service's image. Not Coolify's default |
| Username | `fundlens` |
| Password | Coolify's generated one. Before the first Start, check it is letters and digits only: it goes into a URL unescaped, and Postgres reads it only when it initialises the volume, so it cannot be changed here afterwards. Store it in the vault as `fundlens-db`. Step 1.3 checks it again |
| Initial Database | `fundlens`. Set it **before the first Start**: Coolify locks the field once the database has started, and Postgres reads it only when it initialises an empty volume |
| Make it publicly available | **off** |
| Custom Docker Options | `--shm-size=1g` |
| Custom PostgreSQL Configuration | The block below |

```text
listen_addresses = '*'
shared_buffers = 4GB
work_mem = 256MB
maintenance_work_mem = 2GB
max_wal_size = 4GB
```

`listen_addresses` is there because a configuration file Coolify passes in replaces the one in the data directory,
whose `'*'` is what lets other containers connect. Without it the server listens on `localhost` only. Step 1.6
checks the connection from `api`.

*Save*. *Backups*: add **no** scheduled backup; the VM's nightly script is the backup (spec §4.9). **Start** it.

If Coolify has no *Custom Docker Options* field, or `--shm-size` is refused, stop here and bring it back to the
ticket: spec §3.6 has no other way to set `/dev/shm`, and the fallback is a compose resource of its own (ADR-0014,
*Considered options*).

### 1.2 Record the UUID

When the resource shows *Running (healthy)*, its UUID is the last path segment of the page's URL.

```bash
# VM
echo '<fundlens-db UUID>' > db-uuid.txt && export D=$(cat db-uuid.txt)
docker ps --filter "name=^${D}\$" --format '{{.Names}} {{.Image}} {{.Status}}'
docker inspect -f '{{json .NetworkSettings.Networks}}' "$D" | grep -o '"coolify"'
```

**Expected:** `<UUID> postgres:18 Up … (healthy)`, then `"coolify"`. Write the UUID in the Log. If Coolify put a
setting of step 1.1 somewhere other than the Facts table's *Where* column says, write where in the Log too.

### 1.3 Version, database and password

```bash
# VM
docker exec "$D" printenv POSTGRES_DB
docker exec "$D" printenv POSTGRES_PASSWORD | grep -qE '^[A-Za-z0-9]+$' && echo "password is URL-safe"
pgnew -c 'select version()'
pgnew -c '\l'
```

**Expected:** `fundlens`, then `password is URL-safe`. `PostgreSQL 18.x`, the same major as `pgold -Atc 'select
version()'` prints. `\l` lists `fundlens` with owner `fundlens`, `postgres`, `template0` and `template1`, and nothing
else. Paste the `version()` and `\l` output into the ticket.

If `POSTGRES_DB` prints `postgres` and `\l` has no `fundlens`, the initial database did not take, as on prefect-db's
first run (ops `docs/runbooks/prefect-server.md`, *Deploy* step 1). On this new, empty instance, create it:

```bash
# VM
docker exec "$D" createdb -U fundlens -O fundlens fundlens
```

**Expected:** nothing. Run `pgnew -c '\l'` again. If the password check prints nothing, the password has a character
a URL would need escaped. Changing it in Coolify now would not change the role's. The instance is new and
empty: delete the resource in Coolify, and create it again from step 1.1 with a password of letters and digits.

### 1.4 The tuning, `/dev/shm` and the data directory

```bash
# VM
for s in shared_buffers work_mem maintenance_work_mem max_wal_size listen_addresses data_directory; do
  printf '%s = ' "$s"; pgnew -Atc "show $s"
done
docker exec "$D" df -h /dev/shm
docker inspect -f '{{range .Mounts}}{{.Type}} {{.Name}} -> {{.Destination}}{{"\n"}}{{end}}' "$D"
```

**Expected:**

- `shared_buffers = 4GB`, `work_mem = 256MB`, `maintenance_work_mem = 2GB`, `max_wal_size = 4GB`,
  `listen_addresses = *`. Paste the four tuning lines into the ticket.
- `df` prints `shm` with size `1.0G`. Paste it into the ticket.
- `data_directory` is under the `Destination` of a mount of type `volume` whose name is not 64 hex characters, which
  is to say a named volume, not an anonymous one. Write the data directory and that volume's name in the Log.

If a setting prints Postgres's default (`128MB`, `4MB`, `64MB`, `1GB`), the configuration did not take: check the
field in step 1.1's table, *Save*, *Restart*, and run this step again. If Coolify offers no field for it, stop and
bring it back to the ticket.

The expected mounts are a `bind` to `/etc/postgresql/postgresql.conf`, which is the *Custom PostgreSQL
Configuration*, and a `volume` `postgres-data-<UUID>` at `/var/lib/postgresql`. With those, `data_directory` is
`/var/lib/postgresql/18/docker`, on the named volume, and nothing more is needed.

If the only mount covering `data_directory` is anonymous, for example because Coolify mounted its named volume at
`/var/lib/postgresql/data`, the data would not survive a recreate. In Coolify → `fundlens-db` →
*Environment Variables*, add `PGDATA` = `/var/lib/postgresql/data`, *Save*, then *Restart*. Postgres initialises
the named volume empty, so run steps 1.3 and 1.4 again: `data_directory` must now be `/var/lib/postgresql/data`.
Write in the Log that `PGDATA` was set.

### 1.5 A row survives a restart

```bash
# VM
pgnew -c "create table scratch_restart (note text, at timestamptz default now())"
pgnew -c "insert into scratch_restart (note) values ('NEU-2710 before restart')"
docker inspect -f '{{.Id}} {{.State.StartedAt}}' "$D" | tee before-restart.txt
```

**Expected:** `CREATE TABLE`, `INSERT 0 1`, the container's id and start time.

In Coolify: `fundlens-db` → **Restart**. Wait for *Running (healthy)*.

```bash
# VM
docker inspect -f '{{.Id}} {{.State.StartedAt}}' "$D"; cat before-restart.txt
pgnew -c "select * from scratch_restart"
pgnew -c "drop table scratch_restart"
```

**Expected:** a later start time than `before-restart.txt`'s; then the row, `NEU-2710 before restart` with its time;
then `DROP TABLE`. Write in the Log whether the id changed: on 2026-12-02 it did, because Coolify's Restart
recreates the container. Neither answer makes this check prove more: a plain restart keeps the container's
anonymous volumes, and Docker Compose carries them over to a recreated container too.
What proves the data outlives the container is step 1.4's: `data_directory` on the named volume. Steps 1.4 and 1.5
both pass, or the resource is not done.

If the row is gone, the data is not on the named volume: apply step 1.4's `PGDATA` fix and repeat steps 1.3 to 1.5.
If the row is still gone after that, stop: spec §3.6 says the fallback is a compose resource of its own, and the
question goes back to the ticket.

### 1.6 `api` can reach it

```bash
# VM
PGPASSWORD="$(docker exec "$D" printenv POSTGRES_PASSWORD)" docker exec -e PGPASSWORD "$(fl api)" python -c 'import sys, psycopg; c = psycopg.connect(host=sys.argv[1], user="fundlens", dbname="fundlens"); print(c.execute("select current_user, current_database()").fetchone())' "$D"
```

`-e PGPASSWORD` with no value passes the variable through, so the password reaches neither the screen nor a process
list.

**Expected:** `('fundlens', 'fundlens')`. A `connection refused` means `listen_addresses` did not take (step 1.4); a
`password authentication failed` means the password check of step 1.3 read another password than the role has.

## 2. Rehearse the restore

### 2.1 Preflight, and the merge freeze

```bash
# VM
date -u
docker top "$(fl pipeline)" | grep -E 'fundlens (run|transform|resolve|load|publish|adjudicate|dataset)' || echo "nothing running"
pgold -Atc "select round(pg_database_size('fundlens') / 1e9, 2) || ' GB'"
pgold -c '\dn'
echo "free: $(free_gb) GB"
```

```bash
# laptop
gh workflow disable dependencies --repo neuroticsasquat-ch/fundlens
gh pr list --repo neuroticsasquat-ch/fundlens --state open
```

**Expected:** a weekday time at least an hour before 02:00 UTC, so step 2 can end before the nightly backup starts;
`nothing running`;
the database's size in decimal GB, about 35 (write it in the Log); `\dn` lists `app`, `gold`, `gold_prev` and
`public` (and `gold_build` only if a load was never published); and at least 60 GB free, for the dump and a
second copy of the database. On the laptop, no output from `gh workflow disable`, and the open PRs: none of them
merges until step 2.6. If something is running, wait for it to end.

### 2.2 Dump the old database

The whole database, every schema, gold included, in the custom format (`-Fc`) the switch will use. It is written
to the VM's disk, not into either container.

```bash
# VM, in tmux
time (docker exec "$(fl fundlens-postgres)" pg_dump -U fundlens -d fundlens -Fc > fundlens-rehearsal.dump); echo "exit=$?"
stat -c %s fundlens-rehearsal.dump | awk '{printf "%.2f GB\n", $1/1e9}'
docker exec -i "$D" pg_restore -l < fundlens-rehearsal.dump | grep -c 'TABLE DATA'
```

**Expected:** `time`'s `real`, `user` and `sys`, then `exit=0`. Then the dump's size: 4.10 GB on 2026-12-02. Then
the number of tables with data in the dump: 64 on 2026-12-02, and step 2.4 checks it against the database. Write
`real`, the size and the count in the Log. A non-zero exit, or a `pg_dump: error`, means the dump is not usable:
find out why before going on (a merge during it is the likeliest cause).

### 2.3 Restore it into `fundlens-db`

```bash
# VM, in tmux
time (docker exec -i "$D" pg_restore -U fundlens -d fundlens --exit-on-error < fundlens-rehearsal.dump); echo "exit=$?"
```

**Expected:** `time`'s three lines, then `exit=0`, and nothing else: `--exit-on-error` stops at the first error and
prints it. Write `real` in the Log. On an error, write it in the Log and bring it to the ticket: the switch would
hit it too.

### 2.4 Check the restore

```bash
# VM
pgnew -c '\dn'
for q in "select version_num from app.alembic_version" "select build_id, published_at from gold.meta" "select build_id from gold_prev.meta" "select count(*) from pg_tables where schemaname in ('app','gold','gold_prev','gold_build','public')"; do
  echo "== $q"; pgold -Atc "$q"; pgnew -Atc "$q"
done
pgnew -Atc "select round(pg_database_size('fundlens') / 1e9, 2) || ' GB'"
echo "free: $(free_gb) GB"
```

**Expected:** `\dn` lists the same schemas as step 2.1. Each query prints the same line twice: the old
database's, then the new one's. The table count also equals step 2.2's count of `TABLE DATA` entries. The new
database's size, within a few GB of the old one's: a restore rebuilds indexes without their bloat. Write the size
in the Log. This is a sanity check, not the switch's comparison (spec §4.2), which counts every table's rows.

### 2.5 Empty `fundlens-db` again

The switch restores into an empty database, so the rehearsal's copy goes. Then the dump, which the switch takes
again from the data of that day.

First, see whether anything else holds the database. Any run of ops's `backup-postgres.sh`, the nightly one or one
started by hand, dumps every Postgres container, `fundlens-db` included:

```bash
# VM
pgnew -c "select pid, application_name, backend_start, state, left(query, 60) as query from pg_stat_activity where datname = 'fundlens' and pid <> pg_backend_pid()"
```

**Expected:** `(0 rows)`. An `autovacuum` row is harmless. A `pg_dump` row is a backup run: wait for it to end and
look again. `dropdb --force` would end it, and the backup script would log `Dump FAILED` for `fundlens-db` and retry
it ten minutes later, when the database is empty. If you have to use `--force`, tell the backup's owner. On
2026-12-02 it ended a hand run of the script (NEU-2732).

```bash
# VM
docker exec "$D" dropdb -U fundlens fundlens
docker exec "$D" createdb -U fundlens -O fundlens fundlens
pgnew -c '\dn'
pgnew -c '\l'
rm fundlens-rehearsal.dump
echo "free: $(free_gb) GB"
```

**Expected:** nothing from `dropdb` and `createdb`. `\dn` lists `public` alone: no `app` and no `gold`. `\l` lists
`fundlens` owned by `fundlens`, as in step 1.3. Free disk back near step 2.1's. Paste the `\dn` output into the
ticket.

### 2.6 End the merge freeze

```bash
# laptop
gh workflow enable dependencies --repo neuroticsasquat-ch/fundlens
```

**Expected:** no output; Dependabot's auto-merge runs on its schedule again.

### 2.7 Record it in capacity.md

Add a row to [capacity.md](../capacity.md) → *Database move*, in the PR that logs this run: today's date, the old
database's size from step 2.1, the dump's size and `real` from step 2.2, the restore's `real` from step 2.3, the
restored database's size from step 2.4, and the SHA deployed (`docker exec "$(fl api)" printenv
OTEL_RESOURCE_ATTRIBUTES`).

**Expected:** one new row under the table's header, every column filled; the Notes name NEU-2710 and say it was the
rehearsal.

## 3. Add the `DATABASE_URL` entry

Step 4's PR changes both services to `DATABASE_URL: "${DATABASE_URL}"`. Coolify would seed a bare `${NAME}` it has
never seen as an empty entry, so the entry must exist, with today's value, before that PR deploys. Today the
compose file builds the URL itself, so nothing reads the entry yet.

### 3.1 Today's value, before

```bash
# VM
for s in api pipeline; do
  printf '%s: ' "$s"; docker exec "$(fl "$s")" printenv DATABASE_URL | sed -E 's#(://[^:]+:)[^@]+@#\1***@#'
  printf '%s sha256: ' "$s"; docker exec "$(fl "$s")" printenv DATABASE_URL | sha256sum | cut -c1-16
done | tee database-url-before.txt
```

**Expected:** for both services, `postgresql://fundlens:***@fundlens-postgres:5432/fundlens`, and the same hash.
The password is masked; the hash is what step 3.3 compares.

### 3.2 Add the entry

Copy today's value from the running `api` container onto the laptop's clipboard, without printing it:

```bash
# laptop
ssh hetzner-01 'docker exec "$(docker ps --format "{{.Names}}" | grep "^api-lvch8zyndujjzkz16ksys8im" | head -1)" printenv DATABASE_URL' | tr -d '\n' | pbcopy
```

**Expected:** nothing.

In Coolify: the `fundlens` resource (the API's, `lvch8zyndujjzkz16ksys8im`) → *Environment Variables* (production)
→ *+ Add*. Name `DATABASE_URL` and paste the value, then *Save*.

Coolify lets you set a new entry's checkboxes only after a redeploy. **Redeploy** the resource, but not while
anything runs in `pipeline`, and not from 02:00 to 02:30 UTC, because a redeploy recreates `fundlens-postgres`.
Once it is back, set the entry's checkboxes as `POSTGRES_PASSWORD`'s entry has them, and *Save*.

**Check:** the list shows a `DATABASE_URL` entry, with its checkboxes set. Step 3.3 checks the redeployed
containers.

### 3.3 Unchanged, after

```bash
# VM
docker ps --filter name=lvch8zyndujjzkz16ksys8im --format '{{.Names}}\t{{.Status}}'
for s in api pipeline; do
  printf '%s: ' "$s"; docker exec "$(fl "$s")" printenv DATABASE_URL | sed -E 's#(://[^:]+:)[^@]+@#\1***@#'
  printf '%s sha256: ' "$s"; docker exec "$(fl "$s")" printenv DATABASE_URL | sha256sum | cut -c1-16
done | diff - database-url-before.txt && echo "unchanged"
```

**Expected:** `api`, `pipeline` and `fundlens-postgres` are all `Up`, and those with a healthcheck show
`(healthy)`. The last line is `unchanged`. Run it again after the next deploy, which the PR logging this run makes:
still `unchanged`, since the compose file's literal is what reaches the containers until step 4. Write both results
in the Log, with the masked line.

## 4. The compose file reads the entry

NEU-2711's PR changes `api` and `pipeline` to `DATABASE_URL: "${DATABASE_URL}"`, the entry of step 3. Merging it
deploys it. The entry still holds today's value, so the deploy changes nothing that runs.

### 4.1 Unchanged, after the deploy

When the PR's deployment has finished, in the tmux session of step 0 (paste the helpers again if it is gone):

```bash
# VM, in tmux
docker ps --filter name=lvch8zyndujjzkz16ksys8im --format '{{.Names}}\t{{.Status}}'
for s in api pipeline; do
  printf '%s: ' "$s"; docker exec "$(fl "$s")" printenv DATABASE_URL | sed -E 's#(://[^:]+:)[^@]+@#\1***@#'
  printf '%s sha256: ' "$s"; docker exec "$(fl "$s")" printenv DATABASE_URL | sha256sum | cut -c1-16
done | diff - database-url-before.txt && echo "unchanged"
docker exec "$(fl api)" fundlens health; echo "exit=$?"
```

**Expected:** `api`, `pipeline` and `fundlens-postgres` are all `Up`, and those with a healthcheck show `(healthy)`.
Then `unchanged`: both services still name `fundlens-postgres`, with the same hash as step 3.1's. Then `exit=0`.
Write the result in the Log.

If `diff` prints lines with an empty URL instead, Coolify seeded the entry empty: the entry of step 3.2 is missing
from this resource. Add it now as step 3.2 says and redeploy; until then `api` cannot reach a database. If it prints
another host, someone changed the entry: set it back to today's value and redeploy.

## 5. Switch

**When.** Start Monday to Friday, between 06:00 and 21:30 UTC. Then the whole step, step 5.7's `publish
--rollback` included, ends the same weekday and well before the nightly backup at 02:00 UTC: on 2026-12-02 the dump
and the restore alone took 43 minutes, and step 5.5's counts add some more. Nothing may run in `pipeline` from step 5.1 to the end of step 5.6, and nothing
merges to `main`, for the reasons of [Before you start](#before-you-start). A `run` or `publish` that wrote to the
old database after step 5.3's dump would be lost.

**The same weekday, after this step**, ops's NEU-2712 points the nightly backup at `fundlens-db`. Until it does,
the backup's dump of `fundlens-postgres` holds the old copy of `app`, not the live one.

**Revert the entry**, any time before step 6: do step 5.6 with the old value on the clipboard instead, and redeploy. This
copies it, built from the old container's password as the compose file built it before step 4:

```bash
# laptop
ssh hetzner-01 'printf "postgresql://fundlens:%s@fundlens-postgres:5432/fundlens" "$(docker exec "$(docker ps --format "{{.Names}}" | grep "^fundlens-postgres-lvch8zyndujjzkz16ksys8im" | head -1)" printenv POSTGRES_PASSWORD)"' | pbcopy
{ pbpaste; echo; } | shasum -a 256 | cut -c1-16
```

**Expected:** `22cf022ee72accea`, step 3.1's hash, which was taken over `printenv`'s line, newline included. Nothing was written to either database in between unless a run
was started, which this step forbids: from step 5.1 to step 5.8 only step 5.7's `publish --rollback` writes, and it
ends where it began. After a run has written to `fundlens-db`, reverting the entry loses what it wrote.

### 5.1 Preflight, and the merge freeze

```bash
# VM, in tmux
date -u
docker top "$(fl pipeline)" | grep -E 'fundlens (run|transform|resolve|load|publish|adjudicate|dataset)' || echo "nothing running"
pgold -Atc "select round(pg_database_size('fundlens') / 1e9, 2) || ' GB'"
pgold -c '\dn'
pgnew -c '\dn'
pgnew -c "select pid, application_name, backend_start, state, left(query, 60) as query from pg_stat_activity where datname = 'fundlens' and pid <> pg_backend_pid()"
echo "free: $(free_gb) GB"
```

```bash
# laptop
gh workflow disable dependencies --repo neuroticsasquat-ch/fundlens
gh pr list --repo neuroticsasquat-ch/fundlens --state open
```

**Expected:** Monday to Friday, between 06:00 and 21:30 UTC; `nothing running`; the old database's size in decimal GB, about
35 (write it in the Log); the old database's `\dn` lists `app`, `gold`, `gold_prev` and `public`; the new one's lists
`public` alone, as step 2.5 left it; `(0 rows)` from `pg_stat_activity`, or an `autovacuum` row; and at least 60 GB
free. On the laptop, no output from `gh workflow disable`, and the open PRs: none of them merges until step 5.8.

If `fundlens-db`'s `\dn` lists more than `public`, something was restored into it since step 2.5: empty it as step
2.5 does, without its `rm`, before going on.

### 5.2 Record what the API returns now

One race, one donor and one committee, read from the origin: the `nocache` parameter makes each a new cache key, so
Cloudflare passes it through. Keep this shell open until step 5.7, which uses the same helpers and files.

```bash
# laptop
mkdir -p ~/fundlens-db-move && cd ~/fundlens-db-move
# GET a /v1 path, with a cache key of its own, keys sorted so two reads compare byte for byte.
api_get() {
  local sep='?'; [[ $1 == *\?* ]] && sep='&'
  curl -sSL --fail "https://api.fundlens.org/v1/$1${sep}nocache=$(date +%s)$RANDOM" | jq -S .
}
RACE=races/2024/senate/MD
DONOR=donors/$(api_get 'search?q=musk%20elon&kind=donor' | jq -r '.[0].id')
COMMITTEE=committees/$(api_get "$RACE" | jq -r '.candidates | sort_by(-.total_individual) | .[0].principal_committee_id')
printf '%s\n' "$RACE" "$DONOR" "$COMMITTEE" | tee api-urls.txt
while read -r u; do api_get "$u" > "before-${u//\//_}.json"; done < api-urls.txt
wc -c before-*.json
api_get meta | jq '{build_id, published_at}'
```

**Expected:** three paths, `races/2024/senate/MD`, `donors/<id>` and `committees/C…`, neither of the last two ending
in `null`; three files of some kilobytes each, none empty; and the live build, which step 5.5's `gold.meta` matches.

### 5.3 Dump the old database

As step 2.2, into a file on the VM, which step 5.8 keeps. From here until step 5.6 the old database must not change.

**Ctrl-C does not stop it.** Ctrl-C on a `docker exec` ends the client, not the `pg_dump` or `pg_restore` inside
the container. To stop one, find it with `docker top` on that container and `docker exec <container> kill <pid>`.

```bash
# VM, in tmux
docker top "$(fl pipeline)" | grep -E 'fundlens (run|transform|resolve|load|publish|adjudicate|dataset)' || echo "nothing running"
DUMP="$PWD/fundlens-switch-$(date -u +%Y%m%d).dump"; echo "$DUMP" | tee dump-path.txt
time (docker exec "$(fl fundlens-postgres)" pg_dump -U fundlens -d fundlens -Fc > "$DUMP"); echo "exit=$?"
stat -c %s "$DUMP" | awk '{printf "%.2f GB\n", $1/1e9}'
docker exec -i "$D" pg_restore -l < "$DUMP" | grep -c 'TABLE DATA'
```

**Expected:** `nothing running`, the dump's path, then `time`'s three lines and `exit=0`, then its size, about 4.10 GB, then the
number of tables with data, 64 on 2026-12-02. Write the path, `real`, the size and the count in the Log. A non-zero
exit or a `pg_dump: error` means the dump is not usable: find out why before going on.

### 5.4 Restore it into `fundlens-db`

```bash
# VM, in tmux
DUMP="$(cat dump-path.txt)"
time (docker exec -i "$D" pg_restore -U fundlens -d fundlens --exit-on-error < "$DUMP"); echo "exit=$?"
```

**Expected:** `time`'s three lines, then `exit=0`, and nothing else. Write `real` in the Log.

On an error, stop: nothing points at `fundlens-db` yet, so stopping here changes nothing that runs. Empty
`fundlens-db` again, keeping the dump, then end the freeze (step 5.8) and bring the error to the ticket:

```bash
# VM, in tmux
docker exec "$D" dropdb -U fundlens --force fundlens
docker exec "$D" createdb -U fundlens -O fundlens fundlens
pgnew -c '\dn'
```

**Expected:** nothing from `dropdb` and `createdb`, then `\dn` lists `public` alone.

### 5.5 Compare

Every table's row count in `app`, `gold` and `gold_prev`, in both databases, then the two queries spec §4.2 names.

```bash
# VM, in tmux
# One `select '<schema.table>', count(*)` per table, generated from the catalogue and run in the same database.
counts() {
  "$1" -Atc "select format('select %L, count(*) from %I.%I;', table_schema || '.' || table_name, table_schema, table_name) from information_schema.tables where table_schema in ('app', 'gold', 'gold_prev') and table_type = 'BASE TABLE' order by table_schema, table_name" \
    | "$1" -At -F ' '
}
time counts pgold > counts-old.txt; time counts pgnew > counts-new.txt
wc -l < counts-old.txt; wc -l < counts-new.txt
diff counts-old.txt counts-new.txt && echo "no line differs"
for q in "select version_num from app.alembic_version" "select * from gold.meta" "select build_id from gold_prev.meta"; do
  echo "== $q"; pgold -Atc "$q" > old.txt; pgnew -Atc "$q" > new.txt; cat new.txt
  diff old.txt new.txt && echo "equal"
done
```

**Expected:** two `time`s; the same number of tables twice, 64 or near it; `no line differs`; then each query's
line and `equal`, three times. `gold.meta`'s `build_id` is the one step 5.2 read from `/v1/meta`. Paste into the
ticket: `counts-new.txt`, the `no line differs` line, and the three queries' output.

Any `diff` output means the copies differ. Stop, empty `fundlens-db` and end the freeze, as step 5.4 says for an
error.

### 5.6 Point the entry at `fundlens-db`, and redeploy

Copy the new URL onto the laptop's clipboard without printing it. The password is the one `fundlens-db` was
initialised with, read from its container as step 1.6 does:

```bash
# laptop
ssh hetzner-01 'D=oyz6158qcyhfzgb2masioluy; printf "postgresql://fundlens:%s@%s:5432/fundlens" "$(docker exec "$D" printenv POSTGRES_PASSWORD)" "$D"' | pbcopy
pbpaste | sed -E 's#(://[^:]+:)[^@]+@#\1***@#'; echo
```

**Expected:** `postgresql://fundlens:***@oyz6158qcyhfzgb2masioluy:5432/fundlens`.

To time how long the API is down, start a probe in a second laptop terminal. `/healthz` is never cached
(`no-store`) and fails when `api` cannot reach Postgres:

```bash
# laptop, a second terminal
cd ~/fundlens-db-move && while :; do printf '%s %s\n' "$(date -u +%T)" "$(curl -s -m 5 -o /dev/null -w '%{http_code}' https://api.fundlens.org/healthz)"; sleep 1; done | tee api-probe.txt
```

**Expected:** a line a second, each ending `200`.

In Coolify: the `fundlens` resource (`lvch8zyndujjzkz16ksys8im`) → *Environment Variables* (production) →
`DATABASE_URL`. Replace the value with the clipboard's, keep its checkboxes as they are, and *Save*. Then
**Redeploy** the resource. First check the clock (not from 02:00 to 02:30 UTC) and that `pipeline` is still idle:

```bash
# VM, in tmux
date -u; docker top "$(fl pipeline)" | grep -E 'fundlens (run|transform|resolve|load|publish|adjudicate|dataset)' || echo "nothing running"
```

**Expected:** `nothing running`.

When the deployment has finished and the probe has printed `200` for a minute, stop it with Ctrl-C, then:

```bash
# laptop, the second terminal
grep -v ' 200$' api-probe.txt
```

**Expected:** a run of consecutive lines whose code is not `200` (`000`, `502`, `503` or `504`), the seconds the
redeploy took, and nothing before or after it. Write the first and last of those times, and the seconds between,
in the Log. No lines at all means the API was never down; say so in the Log.

### 5.7 After the switch

```bash
# VM, in tmux
docker ps --filter name=lvch8zyndujjzkz16ksys8im --format '{{.Names}}\t{{.Status}}'
for s in api pipeline; do
  printf '%s: ' "$s"; docker exec "$(fl "$s")" printenv DATABASE_URL | sed -E 's#(://[^:]+:)[^@]+@#\1***@#'
done
docker exec "$(fl api)" fundlens health; echo "exit=$?"
echo "old: $(pgold -Atc "select count(*) from pg_stat_activity where datname = 'fundlens' and backend_type = 'client backend' and pid <> pg_backend_pid()") clients"
echo "new: $(pgnew -Atc "select count(*) from pg_stat_activity where datname = 'fundlens' and backend_type = 'client backend' and pid <> pg_backend_pid()") clients"
```

**Expected:** `api`, `pipeline` and `fundlens-postgres` `Up`, `api` and `fundlens-postgres` `(healthy)`. Both
services print `postgresql://fundlens:***@oyz6158qcyhfzgb2masioluy:5432/fundlens`. `exit=0`. The old database has
`0 clients`, the new one at least one: the API's pool. Paste the two masked `DATABASE_URL` lines and the exit code into the
ticket.

The same three API reads as step 5.2, in its shell:

```bash
# laptop, step 5.2's shell
cd ~/fundlens-db-move
while read -r u; do
  f="${u//\//_}.json"; api_get "$u" > "after-$f"
  cmp -s "before-$f" "after-$f" && echo "same: $u" || echo "DIFFERS: $u"
done < api-urls.txt
```

**Expected:** three `same:` lines. Paste them into the ticket. On a `DIFFERS`, `diff before-<file> after-<file>`
shows what. Anything but a difference you can explain from a deploy (a new field in the response, say) is a reason
to revert the entry (the top of step 5) and bring it to the ticket.

Then prove `gold_prev` came across: roll back to the previous build, and forward again.

```bash
# VM, in tmux
pgnew -Atc "select 'gold ' || build_id from gold.meta union all select 'gold_prev ' || build_id from gold_prev.meta order by 1" | tee meta-before-rollback.txt
docker exec "$(fl pipeline)" fundlens publish --rollback; echo "exit=$?"
docker exec "$(fl pipeline)" fundlens publish --rollback; echo "exit=$?"
pgnew -Atc "select 'gold ' || build_id from gold.meta union all select 'gold_prev ' || build_id from gold_prev.meta order by 1" | diff - meta-before-rollback.txt && echo "gold.meta as before"
```

**Expected:** the two builds of step 5.5. Then `rolled back: build <gold_prev's> is live`, `build <gold's> is now
gold_prev` and `exit=0`; then the same two lines the other way round and `exit=0`; then `gold.meta as before`. A log line may
come with each, `rolled back to build …`, saying the same thing.
Paste it into the ticket. Each rollback purges the Cloudflare zone and rewrites `markers/live.json` in R2, so for
the seconds between the two the site serves the previous build. Each pushes `ok` to the `fundlens/publish` monitor.

### 5.8 End the merge freeze, and keep the dump

```bash
# laptop
gh workflow enable dependencies --repo neuroticsasquat-ch/fundlens
```

```bash
# VM
cat ~/fundlens-db-move/dump-path.txt; ls -l "$(cat ~/fundlens-db-move/dump-path.txt)"
echo "free: $(free_gb) GB"
```

**Expected:** no output from `gh`. The dump's path and its file, about 4.10 GB. **Do not delete it**: once step 6
deletes the old volume, it is the only copy of the old database, and it is kept until the project's last ticket
closes (it was deleted on 2026-12-04, Log). Write the path in the Log, and in the PR that logs the switch, in the
Facts table's *The switch's dump* row.

Then append the Log entry: the date, each step's results as above, the dump's path, and how long the API was down
(step 5.6).

## 6. Remove the old service

NEU-2713's PR deletes the `fundlens-postgres` service, the `postgres` volume's entry, both `depends_on` blocks and
`POSTGRES_PASSWORD` from `docker-compose.prod.yml`. Merging it deploys it. Steps 6.1 to 6.4 can be undone: the old
volume still holds the database as it was at the switch. **Step 6.5 deletes that volume and cannot be undone.**

**When.** After NEU-2712: the nightly backup must already name `fundlens-db`. Step 6.1 checks the installed
script, and step 6.5 checks that a dump has come from it.
Merge with nothing running in `pipeline`, as for any merge, and not on Sunday from 03:00 UTC until the weekly run
ends. For this one merge, stay out of 02:00 to 02:30 UTC too: until the old container is gone the nightly backup
still dumps it, whole, like any Postgres container it finds, and a merge during that dump ends it and fails the
night (ops `backups/postgres.md`). Once it is gone the script no longer finds it, and nothing requires it: ops's
`REQUIRED_CONTAINERS` names `fundlens-db` alone.

Every step is in the tmux session of step 0. If the session is gone, paste step 0's helpers again: `fl`, `pgold`,
`pgnew`, `free_gb` and `$D` are all used here. Steps 6.1 and 6.5 begin by checking for them, because without them
two of step 6.1's checks pass falsely: `docker top` fails and the line prints `nothing running`, and `grep -c ""`
counts every line of the backup script (2026-12-03, Log).

### 6.1 Before the merge

```bash
# VM, in tmux
cd ~/fundlens-db-move
type fl pgold pgnew free_gb > /dev/null && [ -n "$D" ] && echo "helpers ok, D=$D" || echo "STOP: paste step 0's helpers"
date -u
docker top "$(fl pipeline)" | grep -E 'fundlens (run|transform|resolve|load|publish|adjudicate|dataset)' || echo "nothing running"
docker ps --filter name=lvch8zyndujjzkz16ksys8im --format '{{.Names}}\t{{.Status}}'
for s in api pipeline; do
  printf '%s: ' "$s"; docker exec "$(fl "$s")" printenv DATABASE_URL | sed -E 's#(://[^:]+:)[^@]+@#\1***@#'
done
echo "old: $(pgold -Atc "select count(*) from pg_stat_activity where datname = 'fundlens' and backend_type = 'client backend' and pid <> pg_backend_pid()") clients"
docker inspect -f '{{range .Mounts}}{{.Type}} {{.Name}} -> {{.Destination}}{{"\n"}}{{end}}' "$(fl fundlens-postgres)" | tee old-mounts.txt
docker inspect -f '{{.Id}} {{.State.StartedAt}}' "$D" | tee db-before-step6.txt
grep -c "$D" /usr/local/bin/backup-postgres.sh
```

**Expected:** `helpers ok, D=oyz6158qcyhfzgb2masioluy`: on `STOP`, nothing below it counts, so paste step 0's
helpers and run the block again. Not 02:00 to 02:30 UTC, and not Sunday after 03:00 UTC; `nothing running`, with no
`command not found` above it; `api`, `pipeline` and `fundlens-postgres` `Up`. Both services print `postgresql://fundlens:***@oyz6158qcyhfzgb2masioluy:5432/fundlens`,
and the old database has `0 clients`: nothing has read it since the switch. Then the old container's one mount,
`volume lvch8zyndujjzkz16ksys8im_postgres -> /var/lib/postgresql`, and `fundlens-db`'s container id and start time.
Paste the start time into the ticket. Last, `2` or more: the installed backup script names `fundlens-db`'s UUID, in
`REQUIRED_CONTAINERS` and in `FUNDLENS_DB_CONTAINER` (ops NEU-2712). `0` means the script still requires the old
container, and the first night after this merge would fail: install ops's script first (ops `backups/postgres.md`,
*Install on the VM*).

If the volume has another name, the box's name is the right one: write it in the Log, and use it wherever steps
6.2 and 6.5 say `lvch8zyndujjzkz16ksys8im_postgres`. If a service names another host, or the old database has a
client, stop: something still reads `fundlens-postgres`, and the switch (step 5.6) is not what is deployed.

### 6.2 Merge, and check the deploy

Merge NEU-2713's PR. When its deployment has finished in Coolify:

```bash
# VM, in tmux
docker ps -a --filter name=lvch8zyndujjzkz16ksys8im --format '{{.Names}}\t{{.Status}}'
docker ps --format '{{.Names}}' | grep -c '^fundlens-postgres-'
docker exec "$(fl api)" fundlens health; echo "exit=$?"
docker exec "$(fl api)" printenv OTEL_RESOURCE_ATTRIBUTES
docker inspect -f '{{.Id}} {{.State.StartedAt}}' "$D" | diff - db-before-step6.txt && echo "fundlens-db untouched"
docker volume ls --format '{{.Name}}' | grep -c '^lvch8zyndujjzkz16ksys8im_postgres$'
```

**Expected:** `api` and `pipeline` `Up`, each under a new deploy timestamp, `api` `(healthy)`, and no
`fundlens-postgres` line; `0`; `postgres: ok`, `r2: ok`, `exit=0`; `service.version=` the PR's merge commit; then
`fundlens-db untouched`, which says its container's id and start time are step 6.1's; then `1`, because a deploy
does not delete a volume. Paste the `0` and the start time into the ticket.

**If the old container is still listed,** Coolify did not remove the service's container when the service left the
file (spec §3.6). Stop it and remove it by hand. Neither command touches the volume:

```bash
# VM, in tmux
OLD=$(docker ps -a --format '{{.Names}}' | grep '^fundlens-postgres-lvch8zyndujjzkz16ksys8im'); echo "$OLD"
docker stop "$OLD" && docker rm "$OLD"
docker ps -a --format '{{.Names}}' | grep -c '^fundlens-postgres-'
```

**Expected:** the old container's name, twice more from `stop` and `rm`, then `0`. Write in the Log which happened:
Coolify removed it, or it was removed by hand. The cutover's ticket relies on the answer for `pipeline` (spec §4.10).

If the health check fails, or a `diff` line shows `fundlens-db` restarted, bring it to the ticket before going on.
To go back, revert the PR: the old volume is intact, and the service comes back on it at the next deploy.

### 6.3 Delete the `POSTGRES_PASSWORD` entry

In Coolify: the `fundlens` resource (`lvch8zyndujjzkz16ksys8im`) → *Environment Variables* (production) →
`POSTGRES_PASSWORD` → delete it, and confirm. Nothing reads it: the compose file no longer names it, and
`DATABASE_URL` holds `fundlens-db`'s own password. No redeploy is needed.

**Check:** the list has no `POSTGRES_PASSWORD` entry. Step 6.4 looks again after the next deploy, since Coolify
seeds an entry for every `${NAME}` it finds in the compose file, and the file now has none for it.

### 6.4 The next merge leaves `fundlens-db` running

The project's point: a merge that deploys the API no longer restarts the database (spec §2, *Done when*). Step
6.2 showed it for NEU-2713's own merge. Show it once more for the next merge that deploys the API. Until the
watch paths of NEU-2715 are set, every merge deploys, so any PR will do: a PR that logs steps 6.1 to 6.3 is one.

Before that merge:

```bash
# VM, in tmux
docker inspect -f '{{.State.StartedAt}}' "$D" | tee db-started-before.txt
{ fl api; docker exec "$(fl api)" printenv OTEL_RESOURCE_ATTRIBUTES; } | tee api-before.txt
```

**Expected:** `fundlens-db`'s start time, the `api` container's name and its `service.version=<sha>`.

After the merge, when its deployment has finished:

```bash
# VM, in tmux
docker inspect -f '{{.State.StartedAt}}' "$D" | tee db-started-after.txt
diff db-started-before.txt db-started-after.txt && echo "same start time"
{ fl api; docker exec "$(fl api)" printenv OTEL_RESOURCE_ATTRIBUTES; } | diff - api-before.txt
docker ps --format '{{.Names}}' | grep -c '^fundlens-postgres-'
```

**Expected:** the same start time twice over, and `same start time`. Then `diff` prints both lines changed: a new
`api` container name and a new `service.version`, which is what shows the merge deployed the API. Then `0`. Paste
the two start times and the two `service.version` values into the ticket. In Coolify, the resource's
*Environment Variables* still has no `POSTGRES_PASSWORD` entry.

If `diff` prints nothing for `api`, that merge did not deploy it: wait for one that does, and run the second
block again.

### 6.5 Delete the old volume

**This cannot be undone.** Do it last, and only when all of these hold: the switch's checks passed (below), steps
6.2 and 6.4 passed, a dump has come from `fundlens-db` since the switch, and the switch's dump is still on the VM.
From here the switch's dump is the only copy of the old database (until it was deleted on 2026-12-04, Log).

**The switch's checks are not all in.** Spec §4.2 lets the volume go "once step 5's checks have passed". Step 5.5's
comparison passed, but the switch was a hard cutover and left two checks out (Log, 2026-12-03): step 5.2's
snapshot of the API with step 5.7's comparison against it, and step 5.7's two `publish --rollback`s. The snapshot
cannot be taken after the fact: the API has answered from `fundlens-db` since the switch. The rollbacks can still
be run, and they are what proves `gold_prev` came across by swapping it in. Run them now, on a weekday, with nothing
running in `pipeline`:

```bash
# VM, in tmux
docker top "$(fl pipeline)" | grep -E 'fundlens (run|transform|resolve|load|publish|adjudicate|dataset)' || echo "nothing running"
pgnew -Atc "select 'gold ' || build_id from gold.meta union all select 'gold_prev ' || build_id from gold_prev.meta order by 1" | tee meta-before-rollback.txt
docker exec "$(fl pipeline)" fundlens publish --rollback; echo "exit=$?"
docker exec "$(fl pipeline)" fundlens publish --rollback; echo "exit=$?"
pgnew -Atc "select 'gold ' || build_id from gold.meta union all select 'gold_prev ' || build_id from gold_prev.meta order by 1" | diff - meta-before-rollback.txt && echo "gold.meta as before"
```

**Expected:** `nothing running`; the two builds; then `rolled back: build <gold_prev's> is live`, `build <gold's> is
now gold_prev` and `exit=0`; then the same two lines the other way round and `exit=0`; then `gold.meta as before`.
Paste it into the ticket. Each rollback purges the Cloudflare zone and rewrites `markers/live.json`, so for the
seconds between the two the site serves the previous build. If a rollback fails, stop: the old volume still holds
`gold_prev` as it was, and that is the reason not to delete it yet.

Leaving the rollbacks out is Tom's call, not this runbook's: if he waives them, the ticket says so, and the Log
entry records that `gold_prev` is proven by step 5.5's row counts and `gold_prev.meta` alone.

Then confirm the volume by name, and that nothing uses it:

```bash
# VM, in tmux
cd ~/fundlens-db-move
type fl pgold pgnew free_gb > /dev/null && [ -n "$D" ] && echo "helpers ok, D=$D" || echo "STOP: paste step 0's helpers"
V=lvch8zyndujjzkz16ksys8im_postgres
cat old-mounts.txt
docker volume inspect -f '{{.Name}} {{.CreatedAt}} {{.Mountpoint}}' "$V"
docker ps -a --filter volume="$V" --format '{{.Names}}\t{{.Status}}'
docker inspect -f '{{range .Mounts}}{{.Type}} {{.Name}} -> {{.Destination}}{{"\n"}}{{end}}' "$D"
sudo du -sh --si "$(docker volume inspect -f '{{.Mountpoint}}' "$V")"
ls -l "$(cat dump-path.txt)"
sudo ls -l --time-style=+%FT%T%z "/var/backups/postgres/staging/$D.sql"
sudo tail -20 /var/log/postgres-backup.log
pgnew -Atc "select 'gold ' || build_id from gold.meta union all select 'gold_prev ' || build_id from gold_prev.meta order by 1"
echo "free: $(free_gb) GB"
```

**Expected, each one:**

- `helpers ok, D=oyz6158qcyhfzgb2masioluy`. On `STOP`, paste step 0's helpers and run the block again.
- `old-mounts.txt` names the same volume as `$V`: the one the old container mounted in step 6.1.
- `docker volume inspect` prints that name, a creation date of 2026-10-30 or near it, the day of the first
  deploy ([coolify-setup.md](coolify-setup.md) Log), and a mountpoint ending
  `/lvch8zyndujjzkz16ksys8im_postgres/_data`.
- **No container uses it:** `docker ps -a --filter volume=` prints nothing.
- **`fundlens-db` is on another volume:** its mounts are the `bind` of its configuration and
  `volume postgres-data-oyz6158qcyhfzgb2masioluy -> /var/lib/postgresql`. That name must not be `$V`.
- The old volume's size, about 35 GB or more.
- The switch's dump, 4,101,306,814 bytes, at `/home/tom/fundlens-db-move/fundlens-switch-20261203.dump`.
- The latest dump of `fundlens-db` in the backup's staging directory. It must be dated after the switch ended, at
  `2026-12-03T03:33+0100` (02:33 UTC): a dump the nightly run began at 02:00 UTC that day was taken mid-restore.
  It must also be hundreds of megabytes, not kilobytes: spec §4.9 expected about 0.7 GB, and a dump of a few
  kilobytes holds only the roles. The log's last run ends in `Backup complete`, and names no failed container.
- The live build and the rollback target, read from `fundlens-db`.

> 2026-12-03, after the run (NEU-2713): the date floor above compares the wrong time. A dump's file is dated when
> the dump ended, but the dump holds the database as it was when the dump began. So what must come after the switch
> is the run's `Starting backup` line in the log, which `tail -20` does not reach. On the day, the file passed the
> floor although its run had begun at 02:00 UTC, and a fresh dump was taken by a hand run of ops's
> `backup-postgres.sh` (Log). The size to expect is 2.81 GB, not spec §4.9's 0.7 GB.

Any line that differs is a reason to stop and bring it to the ticket. A container still using the volume is the
old one, stopped: remove it as step 6.2 does.

Then delete it. The name is typed out, not `$V`, so that what is deleted is what was read above:

```bash
# VM, in tmux
docker volume rm lvch8zyndujjzkz16ksys8im_postgres
docker volume ls | grep -c 'lvch8zyndujjzkz16ksys8im_postgres'
docker exec "$(fl api)" fundlens health; echo "exit=$?"
ls -l "$(cat dump-path.txt)"
echo "free: $(free_gb) GB"
```

**Expected:** the volume's name, from `rm`; then `0`; `postgres: ok`, `r2: ok`, `exit=0`; the dump, still there;
and free disk up by about the volume's size. Paste the `0` and the dump's line into the ticket. `volume is in use`
from `rm` means a container still holds it: find it with the `docker ps -a --filter volume=` line above.

**The way back, as it was on 2026-12-03.** (The dump was deleted on 2026-12-04, so this is the record of the run.
Today's way back is a nightly Borg archive: ops `backups/postgres.md`, *Restore*.) `pg_restore` the switch's dump
into an empty `fundlens` database, as step 5.4 does: `fundlens-db` emptied as step 5.4's error path shows, or a
new `postgres:18`. It holds the database as it was at 01:27 UTC on 2026-12-03, so whatever a run has written to
`app` since is lost, and gold is rebuilt by a `load` and a `publish`. The nightly backup holds `app` as of last
night (ops `backups/postgres.md`, *Restore*). The dump was kept until the project's last ticket closed.

Then append the Log entry: the date, each step's results, whether Coolify removed the old container, whether the
two rollbacks were run or waived, the volume's name and size, and free disk before and after.

## Log

<!-- Append entries below; never rewrite one. -->

### 2026-12-02 — Runbook written (NEU-2710)

Written from `main` at `6373c19`, from spec §3.6 and §4.2. The *Where* column of the tuning table, the Custom
PostgreSQL Configuration's `listen_addresses` line and the `PGDATA` fix are what the spec expects of Coolify, not
yet what it was seen to do: step 1 checks each and corrects them here.

**Pending:** steps 1 to 3.

### 2026-12-02 — Steps 1 to 3 run (NEU-2710)

Run on the evening of 2026-12-02, ending at 00:29 UTC on 2026-12-03, on `main` at `a27fd07`. Each step's output
is in a reply to NEU-2710's checklist comment.

- **1.1, 1.2:** `fundlens-db` was created as step 1.1's table says. Its UUID is
  **`oyz6158qcyhfzgb2masioluy`**. It runs `postgres:18`, healthy, on `coolify`.
- **1.3:** `POSTGRES_DB` is `fundlens`, so the initial database took and no `createdb` was needed. The password is
  letters and digits only. The version is `PostgreSQL 18.7 (Debian 18.7-1.pgdg13+5)`, the same as
  `fundlens-postgres`.
- **1.4:** all four settings took, with `listen_addresses = *`, and `/dev/shm` is `1.0G`. The *Where* column held:
  the configuration is bind-mounted at `/etc/postgresql/postgresql.conf`. `data_directory` is
  `/var/lib/postgresql/18/docker`, on the named volume `postgres-data-oyz6158qcyhfzgb2masioluy`. Coolify mounts that
  volume at `/var/lib/postgresql`, not at `/var/lib/postgresql/data`, so **no `PGDATA`** was needed (spec §3.6, rows
  1 and 2).
- **1.5:** the row survived a Coolify Restart. **The id changed**, because Restart recreates the container.
- **1.6:** `api` connected: `('fundlens', 'fundlens')`.
- **2.1:** at 23:25 UTC nothing was running. The database was **35.12 GB**, with schemas `app`, `gold`, `gold_prev`
  and `public`, and 132 GB was free. Dependabot was off and no PRs were open. The run began before 00:00 UTC, against
  the window this runbook then gave, because only the no-run and no-merge rules are hard. The window is corrected
  above.
- **2.2:** the dump took `real 8m34.688s` (**514.7 s**). It is **4.10 GB** and has 64 `TABLE DATA` entries.
- **2.3:** the restore took `real 34m29.550s` (**2,069.6 s**), with no error. Dump and restore together took
  43m04s.
- **2.4:** every check matched: `alembic_version` `a3c51f0e7d2b`; `gold` `20261202T193339Z`, published
  2026-12-02 20:29:24 UTC; `gold_prev` `20261130T093124Z`; and 64 tables in `pg_tables`. The restored database is
  **31.77 GB**, and 95 GB was free.
- **2.5:** the first `dropdb` failed with `database "fundlens" is being accessed by other users`. The holder was a
  `pg_dump`, started at 00:10:51 UTC by a hand run of ops's `backup-postgres.sh` (NEU-2732), plus an autovacuum.
  `dropdb --force` ended both. The backup logged `Dump FAILED` for `fundlens-db` and queued its ten-minute retry.
  Step 2.5 now checks `pg_stat_activity` first. Afterwards `\dn` listed `public` only, and 137 GB was free.
- **2.6:** `✓ Enabled dependencies`.
- **3.1:** both `api` and `pipeline` gave `postgresql://fundlens:***@fundlens-postgres:5432/fundlens`, sha256
  `22cf022ee72accea`.
- **3.2:** the entry was saved on `lvch8zyndujjzkz16ksys8im`. The clipboard value had the same hash. Coolify allowed
  setting the checkboxes only after a redeploy, so **the resource was redeployed** at 00:28 UTC; §3.2 now says so.
- **3.3, after that redeploy:** `api`, `pipeline` and `fundlens-postgres` were up, `api` and `fundlens-postgres`
  healthy, and the result was `unchanged`.

The capacity row is under [capacity.md](../capacity.md) → *Database move*.

**Pending:** step 3.3 again after this entry's PR deploys.

### 2026-12-03 — Steps 4 and 5 written (NEU-2711)

Written from `main` at `2f8e75d`, from spec §4.2. The PR that adds them is step 4's: it changes `api` and
`pipeline` to read `${DATABASE_URL}`. Step 5's commands are what the spec expects, not yet what was seen.

**Pending:** step 4.1, after that PR deploys; then step 5. Step 3.3's second run, owed since NEU-2710's Log PR
deployed, compares the same hash as step 4.1: if it was not run before this PR deployed, step 4.1's `unchanged`
stands for both.

### 2026-12-03 — Steps 4 and 5 run: the switch (NEU-2711)

Run from 01:22 to 02:33 UTC on Thursday 2026-12-03, on `main` at `652e9de` (PR #292). Each step's output is in a reply
to NEU-2711's checklist comment.

**A hard cutover, on purpose.** Step 5 ran at night, ahead of its 06:00 to 21:30 UTC window, and ran across the nightly
backup at 02:00 UTC. What was kept: the idle checks, the merge freeze, the dump, the restore, the full comparison,
and no redeploy from 02:00 to 02:30 UTC. **What was not run:** step 5.2's snapshot of the API and step 5.7's
comparison against it, and step 5.7's two `publish --rollback`s. So `gold_prev`'s restore is proven by the row counts
and `gold_prev.meta`, not by swapping it in.

- **4.1:** the deploy of `652e9de` changed nothing that runs: `unchanged`, the same hash as step 3.1, health `exit=0`.
  This stands for step 3.3's second run too.
- **5.1:** at 01:27:50 UTC nothing was running in `pipeline`, `fundlens-db` held `public` alone, and 124 GB was free.
  The old database was **35.12 GB**. Dependabot was off.
- **5.3:** the dump took `real 8m29.020s` (**509.0 s**), `exit=0`. It is **4.10 GB** (4,101,306,814 bytes) with 64
  `TABLE DATA` entries, at **`/home/tom/fundlens-db-move/fundlens-switch-20261203.dump`**, kept then, and deleted
  on 2026-12-04 (Log, 2026-12-04).
- **5.4:** the restore took `real 45m25.455s` (**2,725.5 s**), `exit=0`. That is 11 minutes over the rehearsal's,
  most likely because the nightly backup ran against both databases from 02:00 UTC.
- **5.5:** 64 tables in each database and `no line differs`. `app.alembic_version` `a3c51f0e7d2b`, `gold.meta`
  `20261202T193339Z` published 2026-12-02 20:29:24 UTC, and `gold_prev.meta` `20261130T093124Z`, each equal.
- **5.6:** at 02:30:17 UTC nothing was running in `pipeline` and no backup was running. The entry was set to
  `postgresql://fundlens:***@oyz6158qcyhfzgb2masioluy:5432/fundlens` and the resource redeployed (`20261203T023048`).
  **The API was down for about 27 s:** `/healthz`'s last `200` was at 02:31:29 UTC and its first after that at
  02:31:56, with a timeout and then `503`s in between. The probe ran from the laptop, not the step's second terminal.
- **5.7, as run:** `api` and `pipeline` both name `oyz6158qcyhfzgb2masioluy`. `fundlens health` gave `postgres: ok`,
  `r2: ok`, `exit=0`. `fundlens-postgres` had 0 client backends and `fundlens-db` had 1. `/v1/races/2024/senate/MD`
  and `/v1/meta` answered `200`, the latter with `20261202T193339Z`.
- **5.8:** `✓ Enabled dependencies`. The restored database is **31.78 GB**, and 173 GB was free with the dump kept.

From here `fundlens-postgres` is idle, and reverting the entry loses whatever a run writes to `fundlens-db`. The
capacity row is under [capacity.md](../capacity.md) → *Database move*.

**Pending:** NEU-2712 (the nightly backup names `fundlens-db`), then NEU-2713 (step 6).

### 2026-12-03 — Step 6 written (NEU-2713)

Written from `main` at `cc0870e`, from spec §4.2 step 6 and §3.6. The PR that adds it is step 6.2's: it removes
`fundlens-postgres` from `docker-compose.prod.yml`. Step 6's commands are what the spec expects, not yet what was
seen: whether Coolify removes the old container by itself, and the old volume's name, are read from the box in
steps 6.1 and 6.2. The same PR points `pg()` at `fundlens-db` in the runbooks that are still run, and marks the
others as records.

Step 6.1's first run, at 22:12 UTC before the merge, was in a shell without step 0's helpers. Every `fl` and
`pgold` line failed, yet two checks read as passes: `nothing running`, printed because `docker top` failed, and
`286` from `grep -c ""`, the backup script's line count. Steps 6.1 and 6.5 now begin with a check for the helpers
and `$D`.

**Pending:** step 6, after that PR is merged.

### 2026-12-03 — Steps 6.1 to 6.3 run: the old service is gone (NEU-2713)

Run from 22:14 UTC on Thursday 2026-12-03. PR #294 merged at 22:18:28 UTC, as `5d2c3e6`. Each step's output is in
a reply to NEU-2713's checklist comment.

- **6.1, before the merge:** at 22:14:40 UTC nothing was running in `pipeline`, and `api`, `pipeline` and
  `fundlens-postgres` were up on deploy `20261203T024210`. Both services named `oyz6158qcyhfzgb2masioluy`, and the
  old database had 0 clients. The old container's one mount was `lvch8zyndujjzkz16ksys8im_postgres` at
  `/var/lib/postgresql`: **the volume's name is the one this runbook assumed.** `fundlens-db`'s container
  `6e4392a5f936` had started at `2026-12-02T23:20:14.085142653Z`. The installed backup script names its UUID twice.
- **6.2, after the deploy** (`20261203T221839`): **Coolify removed the old container by itself** when the service
  left the compose file, so spec §3.6's row holds for this resource and nothing was stopped by hand. `docker ps -a`
  listed `api` and `pipeline` only. `fundlens health` gave `postgres: ok`, `r2: ok`, `exit=0`, on
  `service.version=5d2c3e6`. **`fundlens-db` kept its id and start time** across a merge that deployed the API. The
  old volume was still listed.
- **6.3:** the `POSTGRES_PASSWORD` entry was deleted from the resource in Coolify, with no redeploy.

**Pending:** step 6.4, across the merge of this entry's PR; then step 6.5.

### 2026-12-03 — Steps 6.4 and 6.5 run: the old volume is deleted (NEU-2713)

Run across PR #295's merge, at 22:30:04 UTC on Thursday 2026-12-03 as `c80852a`, and until 22:50 UTC. Each step's
output is in a reply to NEU-2713's checklist comment.

- **6.4, across PR #295's merge:** `fundlens-db`'s start time was `2026-12-02T23:20:14.085142653Z` before the merge
  and after its deploy. The `api` container went from `…-20261203T221839` to `…-20261203T223016`, and its
  `service.version` from `5d2c3e6` to `c80852a`. **A second merge deployed the API and left the database running.**
  No `fundlens-postgres` container came back. The *Environment Variables* list was not looked at again in Coolify
  after this deploy.
- **6.5, the two rollbacks: run, not waived.** At 22:32:25 UTC the first `publish --rollback` made
  `20261130T093124Z` live, and at 22:33:45 UTC the second put `20261202T193339Z` back. Both gave `exit=0` and took
  about 76 s, nearly all of it the Cloudflare purge. `gold.meta` and `gold_prev.meta` ended as they began. With
  step 5.5's comparison, the switch's checks are in but for the snapshot of the API, which cannot be taken after
  the fact.
- **6.5, the volume confirmed** (22:41 UTC): `old-mounts.txt` and `docker volume inspect` both named
  `lvch8zyndujjzkz16ksys8im_postgres`, created `2026-10-30T05:18:42+01:00`. No container used it, and
  `fundlens-db` was on `postgres-data-oyz6158qcyhfzgb2masioluy`. The old volume was **40 GB** (`du --si`). The
  switch's dump was at its path, 4,101,306,814 bytes. **162 GB** was free.
- **6.5, the dump from `fundlens-db`:** the file in staging was dated 03:10:23 UTC, after the step's floor, but its
  run had begun at 02:00 UTC, before the switch ended: the floor compares the wrong time (the note under the step).
  So ops's `backup-postgres.sh` was run by hand, from 22:44:38 to 22:47:33 UTC: nine containers, no failure or
  retry, `Backup complete`, `exit=0`. Its dump of `fundlens-db`, written at 22:45:07 UTC, has no `COPY gold…`
  statement and six `COPY app.…` statements. It is **2.81 GB** (2,811,118,637 bytes), the same size to the byte as
  the night's. So the night's dump was most likely whole too, and spec §4.9's "about 0.7 GB" is out of date.
- **6.5, the volume deleted** (22:50 UTC, by Tom): `docker volume rm lvch8zyndujjzkz16ksys8im_postgres`, and then
  `docker volume ls | grep -c` printed `0`. `fundlens health` gave `postgres: ok`, `r2: ok`, `exit=0`, on
  `c80852a`. The switch's dump was still at its path. **Free disk went from 162 GB to 214 GB:** the volume's 40 GB,
  and most of the rest from the hand run of the backup, which replaced the night's 23.4 GB of staging dumps with
  9.0 GB.

From here the switch's dump, `/home/tom/fundlens-db-move/fundlens-switch-20261203.dump`, was the only copy of
the database as it was at 01:27 UTC on 2026-12-03. It was kept on the VM until the project's last ticket closed, and
deleted on 2026-12-04 (Log, 2026-12-04).

**Pending:** nothing in this runbook.

### 2026-12-04 — The switch's dump is deleted (NEU-3161)

Written 2026-12-17. The dump was deleted on 2026-12-04, once the project, *fundlens: deploy hardening*, closed
(20:24 UTC), as this runbook planned. This runbook did not record it then. The evidence: on 2026-12-17, `ls -la
/home/tom/fundlens-db-move` on `hetzner-01` showed the folder empty, last changed 2026-12-04 20:47, 23 minutes after
the project closed.

- **No new dump was made.** `fundlens-db` has changed every week since 2026-12-03, so a dump of it now would serve
  no rollback.
- **The way back, from here:** the nightly Borg archives on the Storage Box. They hold the database but not the gold
  schemas (`--exclude-schema='gold*'`): gold is rebuilt by a `load` and a `publish`. Restore from ops
  `backups/postgres.md`, *Restore*.
- What the backups leave on the VM's disk is NEU-3159's.

**Pending:** nothing in this runbook.
