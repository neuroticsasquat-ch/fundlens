# Runbook: moving the database to `fundlens-db`

How fundlens's database leaves the compose resource for a standalone Coolify PostgreSQL resource, `fundlens-db`,
which no merge redeploys (deploy-hardening spec §4.2, ADR-0014). This runbook has the spec's steps in order. Steps
1 to 3 are NEU-2710's:

1. **Create and prove the resource:** `postgres:18`, tuned as `fundlens-postgres` is, with its data on a named
   volume.
2. **Rehearse the restore:** dump the whole database from `fundlens-postgres`, restore it into `fundlens-db`, time
   both, then empty `fundlens-db` again.
3. **Add the `DATABASE_URL` entry** to the API's resource, with today's value. Nothing reads it yet.

Steps 4 and 5, the compose file reading the entry and the switch, are NEU-2711's. Step 6, removing
`fundlens-postgres`, is NEU-2713's. Each ticket appends its steps here.

Run each step once, top to bottom, on `music-box-dancer`. Append to the [Log](#log) at the bottom; never rewrite it.

**Why a rehearsal.** The switch (step 5) is a dump and restore made while nothing runs, so its length is how long
the pipeline must stay idle. Nobody has measured it. The rehearsal measures it and proves the dump restores cleanly
into the new resource, while `fundlens-postgres` is still the only database anything reads.

**Not in this runbook's first three steps:** any change to `docker-compose.prod.yml`, the switch, and the nightly
backup (ops, NEU-2712).

## Before you start

- This runbook is merged.
- You can sign in to Coolify as the admin, `ssh hetzner-01` works, and the laptop has `gh`.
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
| The API's resource | Docker Compose, UUID `lvch8zyndujjzkz16ksys8im` ([coolify-setup.md](coolify-setup.md)): `api`, `pipeline`, `fundlens-postgres` |
| The old database | Service `fundlens-postgres`: `postgres:18`, user and database `fundlens`, volume `postgres` at `/var/lib/postgresql`. Its tuning is in `docker-compose.prod.yml` |
| The new database | Coolify PostgreSQL resource `fundlens-db`, same project and environment, UUID `oyz6158qcyhfzgb2masioluy` (Log, 2026-12-02). Its container's name is the UUID, on the `coolify` network. Its data is on the named volume `postgres-data-oyz6158qcyhfzgb2masioluy` at `/var/lib/postgresql` |
| Its password | Coolify's generated one, letters and digits only. Vault item `fundlens-db`, in the business vault beside `fundlens Postgres` |
| Its URL, from step 5 | `postgresql://fundlens:<fundlens-db password>@<fundlens-db UUID>:5432/fundlens` |
| Today's `DATABASE_URL` | `postgresql://fundlens:<POSTGRES_PASSWORD>@fundlens-postgres:5432/fundlens`, built in `docker-compose.prod.yml` for `api` and `pipeline` |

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
