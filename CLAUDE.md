# fundlens

Free public campaign-finance platform: donor, candidate and committee money for every federal race since 1980, presented by race, with individual donors resolved across name/employer/address variants. The resolved dataset is the product; the web app at fundlens.org is its demo. Runs as a weekly batch ELT on one Hetzner box, as three Coolify resources (the API, a gated worker, the database), scheduled by the shared Prefect server, with R2 as the store of record.

## Linear

linear_initiative: fundlens
linear_team: NEU
linear_repo: fundlens

Project: P-NEU-105 "fundlens v1: federal races, resolved donors, public dataset" (initiative I-16)
Project: P-NEU-107 "fundlens: every FEC dollar" (initiative I-16)
Project: P-NEU-125 "fundlens: deploy hardening" (initiative I-16)
Project: P-NEU-141 "fundlens: state foundation + first state" (initiative I-16)

## Docs

specs_dir: docs

Project spec: `docs/specs/fundlens-v1-federal-races-resolved-donors-public-dataset-project-spec.md` — the shared reference for every ticket; read it before implementing anything.
Every FEC dollar spec: `docs/specs/fundlens-every-fec-dollar-project-spec.md` — the shared reference for P-NEU-107's tickets, read with the v1 project spec: the file catalogue, the milestones' shared contracts, and how a new silver table joins the dataset.
Deploy hardening spec: `docs/specs/fundlens-deploy-hardening-project-spec.md` — the shared reference for P-NEU-125's tickets: the database as its own Coolify resource, the gated worker, and the weekly run on the shared Prefect server (ADR-0014). Built: §4 is how production runs, and `docs/runbooks/weekly.md` → *Facts* is where it is written down.
State foundation spec: `docs/specs/fundlens-state-foundation-first-state-project-spec.md` — the shared reference for P-NEU-141's tickets, read with the v1 project spec: jurisdiction through the pipeline, Massachusetts' sources and counting rules, and donors across federal and state.
Glossary: `CONTEXT.md` (terms are enforced in code and tickets; avoid the listed synonyms).
Decisions: `docs/adr/` (0001 batch ELT on one machine, 0002 R2 is the source of truth, 0003 monorepo + Worker frontend, 0004 earmarks count once, 0005 overrides in git / crosswalk in Postgres, 0006 itemized via DuckDB in the API, 0007 gold loads by DuckDB → CSV → `COPY`, 0008 Mantine is the SPA's component library, 0009 resolution quality is scored against DIME by FEC ids, 0010 clusters are re-clustered by constrained single-linkage, 0011 organizations are grouped by normalized name, not resolved, 0012 payees are grouped like organizations and get pages; people and sub-items do not, 0013 a payee with no page is looked up by name across committees, not indexed, 0014 Prefect schedules the weekly run from a gated worker, 0015 a state's files sit beside the federal layout, 0016 a local race needs a ballot flag, 0017 state and federal giving is joined after a labelled sample passes, 0018 raw filings are a source beside the bulk files).
Original brief: `docs/campaign-finance-handover.md`.

## Layout

One repo, one Python package (`src/fundlens`: pipeline + API, one image, per-service entrypoints), `orchestration/` (the Prefect flow that runs the weekly command and the table that registers its deployment: a uv project of its own, on Prefect's interpreter in `/opt/prefect-venv`, which never imports `fundlens`) and `frontend/` (React + Vite + TypeScript SPA deployed by Cloudflare Workers Builds from this subdirectory).

Production is three Coolify resources: the API (`docker-compose.prod.yml`, `api` alone), the worker (`docker-compose.worker.yml`, a Prefect worker where the weekly run and every hand step run, behind the deploy gate `python -m fundlens.deploy_gate`) and the database (`fundlens-db`, a Coolify PostgreSQL resource).

## Toolchain

Backend: Python 3.13, uv, ruff, pyright strict, pytest, typer, FastAPI, psycopg 3 (plain SQL), Alembic (`app` schema only), DuckDB, Splink. Postgres 18. Orchestration: Prefect, pinned to the shared server's tag, tested with `task test:flows`. Frontend: pnpm, Vite, React, TypeScript, TanStack Query, ECharts, oxlint, vitest, Node 24.

On a dev machine everything runs in the container (a cloud session uses `run-check` instead, below): never run `pytest`, `ruff`, `pyright`, `alembic`, `python` or `pnpm` on the host — use `task` targets, which `docker compose exec` into the service. Pre-commit hooks run inside containers too. `task format` before committing; stage files by name.

## Cloud sessions

A cloud session has no `task` and no dev containers: run every check on the VM through `run-check`, which the environment's setup script installs. It prepares the checkout as CI does (Postgres 18, MinIO and its buckets, `.github/ci/env`, the locked dependencies, migrations), then runs the command. Don't start `dockerd`, build the image or run `docker compose` first.

```sh
run-check uv run ruff check
run-check uv run ruff format --check   # without --check to format before committing
run-check uv run pyright
run-check uv run alembic check
run-check uv run pytest [path]         # the whole suite takes about 3.5 minutes
(cd frontend && run-check pnpm lint)   # likewise typecheck, test and build
```

`run-check` does not prepare `orchestration/`, a uv project of its own:

```sh
uv sync --locked --project orchestration
run-check .venv/bin/pyright -p orchestration --pythonpath orchestration/.venv/bin/python
run-check orchestration/.venv/bin/python -m pytest orchestration/tests
```

After an API contract change, in place of `task fe:generate`:

```sh
run-check uv run fundlens api --export-openapi > openapi.json
run-check sh frontend/scripts/generate-api.sh < openapi.json
```

Exit 97 with `run-check: environment failure:` means the environment broke, not the check; the boot log is `/var/log/run-check-setup.log`. `run-check --help` lists the steps. The script's source is `environments/setup.sh` in the relay repo: change it there, never on the VM. The pre-commit hooks call `task`, so they are not installed here: run the checks yourself before pushing.

The environment's network policy must allow `cgr.dev` (MinIO) and `extensions.duckdb.org` (DuckDB's httpfs) on top of the default package hosts.

## Branch flow

Greenfield: every ticket branches from and PRs into `main`. Conventional Commits with the Linear ID parenthetical; no `Co-Authored-By` trailer.
