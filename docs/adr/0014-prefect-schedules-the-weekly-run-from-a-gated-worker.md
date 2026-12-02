---
status: accepted
---

# Prefect schedules the weekly run from a gated worker, and the database is a resource of its own

**Not yet built:** nothing changes in production until the *fundlens: deploy hardening* project lands (`docs/specs/fundlens-deploy-hardening-project-spec.md`).

fundlens ran as one Coolify compose resource: the API, an idle `pipeline` container and Postgres. Every merge to `main` recreated all three. That ended a running dump of the database (the nightly dumps of 2026-11-19 and 2026-11-20, NEU-2405), the scheduled run that Coolify started by `docker exec` in `pipeline`, and any hand run there. The only protection was a rule about when not to merge, and `main` took 212 merges in the 30 days before this was written. The one schedule lived in the Coolify UI, and a run's output in Coolify's own database.

## Decision

1. **Three resources.** The API stays where it is. The database is a standalone Coolify PostgreSQL resource, `fundlens-db`, that no deploy touches. The pipeline runs in a worker resource, `fundlens-worker`, built from the API's image, that carries the volumes and the memory limit `pipeline` had.
2. **A deploy of the worker is gated on what is running in it.** Its pre-deployment command, `python -m fundlens.deploy_gate`, reads the container's own process table and refuses the deploy while anything but the idle worker is there: a scheduled run, a hand run, a migration, an open shell. A refused deploy is redeployed by hand. The API is not gated.
3. **Prefect schedules the weekly run and does nothing else.** fundlens is a tenant of the shared server (ops `docs/runbooks/prefect-server.md`). One deployment, `fundlens-weekly`, runs the command Coolify ran, and maps its exit code to the run's state. No retries, no notifications, no parameters, no task per step. The Kuma monitors stay the only alerts.
4. **The CLI stays the orchestrator.** `fundlens run` and its R2 markers decide what runs, in what order, and what a resume skips, as ADR-0001 says. Prefect starts that one command on a clock. This amends ADR-0001's "Dagster/Prefect are not required" and the v1 spec's non-goal only that far.
5. **Prefect has its own Python environment in the image.** The app never imports Prefect, and a flow never imports `fundlens`.

## Considered options

- **The database as a compose resource of its own**, from a file in this repository. It keeps the image, the four tuning flags and `shm_size` in git, keeps the `fundlens-postgres` hostname, and could mount the existing volume with no copy. Declined for the box's convention: every other app's database is a Coolify database resource. The tuning now lives in the Coolify UI, recorded in `docs/runbooks/database-move.md`. This option is the fallback if a Coolify database cannot run `postgres:18` as tuned.
- **`pipeline` becomes the worker, in the API's resource.** No shared volumes and no second copy of the environment. Declined because the gate would then refuse the API's deploys too, for the hours a backfill runs.
- **A gate that asks Postgres**, by an advisory lock every long command takes, or by run rows with a heartbeat, as tvbf and backlotter have. Declined: fundlens records a run as R2 markers and has no run table, a lock misses a script that bypasses the CLI, and the process table needs no change to any command and nothing to clean up after a crash.
- **A cron line on the VM**, or leaving the task in Coolify on the worker. Either would do for one schedule. Prefect is chosen because the shared server exists anyway, its three other tenants already carry the build this ports, and the schedule and its timeout then live in the repository.

## Consequences

- **The gate is a check, not a lock.** A run that starts between the check and the container swap is not protected.
- **The worker can run an older image than the API**, from a refused deploy until someone redeploys it.
- **The worker's environment is a second copy** of values the API's resource also holds. A test compares the two compose files; nothing compares the two Coolify UIs but the hash diff in the runbook.
- **The database's tuning is not in git.**
- **Watch paths decide what deploys.** The deployed commit is the last one that changed the image, not `main`'s tip.
- **"The worker" is the pipeline's container.** The program that serves the SPA is always "the Cloudflare Worker" (`CONTEXT.md`, ADR-0003).
