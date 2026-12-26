"""`fundlens seats` and `fundlens transform --jurisdiction <ST>`: one state's cycle into the
canonical silver tables (state foundation spec §3.3).

On the transform's DuckDB connection (`runner.connect`, so a model or check puts the larger input
on the left of each join) it registers the contributor normalizers and `spending_category`, then
whatever the state's package registers over its bronze, and runs `sql/silver/<st>/*.sql` in
filename order, each of which must make its table's canonical columns. `{cycle}`, `{build_id}`,
`{jurisdiction}`, `{bronze_dir}` and `{silver_dir}` in a model or check are parameters. A canonical
table the state has no model for is created empty, so every schema check can run; it is not
written. Then the schema checks of `sql/checks/silver_*` and the state's own run
(`runner.silver_checks`), and only the modelled tables are written, uploaded under the state's paths
and marked `transformed`.

A state's package makes the table `race` itself, since its races come from its bronze, and `seats`
writes it, as the federal step does. `seats` also records in `app.unmatched_filing` the candidates
whose office and district have no race. A transform needs no Postgres: only a federal check reads
that table.
"""

import logging
import shutil
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

import duckdb
from psycopg import Connection
from psycopg.rows import TupleRow

from fundlens import paths, states
from fundlens.paths import SilverTable
from fundlens.publish.dataset_schema import committed_columns
from fundlens.r2 import R2
from fundlens.resolve import normalize
from fundlens.transform import seats as seat_calendar
from fundlens.transform import spending
from fundlens.transform.runner import (
    Limits,
    Transformed,
    check,
    connect,
    log_memory,
    render,
    silver_models,
    upload_silver,
    write_tables,
)

log = logging.getLogger(__name__)

# The columns of each silver table the dataset does not publish, so has no committed schema.
UNPUBLISHED: dict[SilverTable, list[tuple[str, str]]] = {
    "jfc_attribution": [
        ("cycle", "INTEGER"),
        ("source", "VARCHAR"),
        ("source_record_id", "UBIGINT"),
        ("jurisdiction", "VARCHAR"),
        ("contributor_name", "VARCHAR"),
        ("contributor_city", "VARCHAR"),
        ("contributor_state", "VARCHAR"),
        ("contributor_zip", "VARCHAR"),
        ("contributor_employer", "VARCHAR"),
        ("contributor_occupation", "VARCHAR"),
        ("contributor_key", "VARCHAR"),
        ("participant_committee_id", "VARCHAR"),
        ("jfc_committee_id", "VARCHAR"),
        ("candidate_id", "VARCHAR"),
        ("amount", "DECIMAL(14,2)"),
        ("date", "DATE"),
    ]
}


def canonical_columns(docs_dir: Path, table: SilverTable) -> list[tuple[str, str]]:
    """`table`'s canonical columns, each name with its DuckDB type: the committed dataset schema's
    (`docs/dataset/schema/<table>.json`), or `UNPUBLISHED`'s."""
    return UNPUBLISHED.get(table) or committed_columns(docs_dir, table)


def _create_missing(con: duckdb.DuckDBPyConnection, docs_dir: Path) -> None:
    """Every canonical silver table no model or registration made, empty."""
    present = {
        name
        for (name,) in con.execute("SELECT table_name FROM information_schema.tables").fetchall()
    }
    for table in get_args(SilverTable):
        if table not in present:
            columns = ", ".join(
                f'"{name}" {kind}' for name, kind in canonical_columns(docs_dir, table)
            )
            con.execute(f"CREATE TABLE {table} ({columns})")


def _check_columns(con: duckdb.DuckDBPyConnection, docs_dir: Path, table: SilverTable) -> None:
    """Raise `ValueError` unless the `table` a model made has its canonical columns, in their
    order and types: no check or later step reads every one."""
    expected = canonical_columns(docs_dir, table)
    made = [
        (str(name), str(kind)) for name, kind, *_ in con.execute(f"DESCRIBE {table}").fetchall()
    ]
    if made != expected:
        raise ValueError(
            f"{table} is not its canonical columns:"
            f" lacks {[column for column in expected if column not in made]},"
            f" adds {[column for column in made if column not in expected]}"
        )


@contextmanager
def _registered(
    state: states.State,
    cycle: int,
    store: R2,
    *,
    step: str,
    build_id: str,
    data_dir: Path,
    limits: Limits,
) -> Generator[tuple[duckdb.DuckDBPyConnection, dict[str, object]]]:
    """A connection with everything `state`'s models read registered on it, and the models'
    parameters. What `step` keeps on disk goes when it is left."""
    if state.register is None:
        raise ValueError(f"{state.code} has no transform yet")
    scratch = paths.scratch_dir(data_dir)
    work = scratch / f"{step}-{state.code}-{cycle}-{build_id}"
    params: dict[str, object] = {
        "cycle": cycle,
        "build_id": build_id,
        "jurisdiction": state.code,
        "bronze_dir": paths.local_path(data_dir, paths.bronze_cycle_dir(cycle, state.code)),
        "silver_dir": paths.local_path(data_dir, "silver"),
    }
    work.mkdir(parents=True, exist_ok=True)
    try:
        with connect(limits, scratch) as con:
            normalize.register(con)
            spending.register(con)
            state.register(con, states.Inputs(store, cycle, data_dir, work))
            yield con, params
    finally:
        shutil.rmtree(work, ignore_errors=True)


@dataclass(frozen=True)
class StateSeats:
    """What `seats` did for a state: its races by office, where they were written, and (with a
    connection) the unmatched filings."""

    # Each office's races, and how many of them are specials.
    races: dict[str, tuple[int, int]]
    key: str
    unmatched: list[seat_calendar.Filing] | None


def seats(
    state: states.State,
    cycle: int,
    store: R2,
    *,
    build_id: str,
    data_dir: Path,
    sql_dir: Path,
    docs_dir: Path,
    limits: Limits,
    conn: Connection[TupleRow] | None = None,
) -> StateSeats:
    """Write `state`'s `race` partition of `cycle` for `build_id`.

    With `conn`, also record in `app.unmatched_filing` every candidate the state's own `candidate`
    model gives no race.
    """
    with _registered(
        state, cycle, store, step="seats", build_id=build_id, data_dir=data_dir, limits=limits
    ) as (con, params):
        _check_columns(con, docs_dir, "race")
        races = {
            str(office): (int(count), int(specials))
            for office, count, specials in con.execute(
                "SELECT office, count(*), count(*) FILTER (is_special) FROM race"
                " GROUP BY office ORDER BY office"
            ).fetchall()
        }
        key = seat_calendar.write_race_table(
            con,
            cycle=cycle,
            build_id=build_id,
            store=store,
            data_dir=data_dir,
            jurisdiction=state.code,
        )
        if conn is None:
            return StateSeats(races, key, None)
        for table, path in silver_models(sql_dir, state.code):
            con.execute(render(path, params))
            if table == "candidate":
                break
        unmatched = [
            seat_calendar.Filing(*row)
            for row in con.execute(
                "SELECT candidate_id, coalesce(office, ''), state, coalesce(district, '')"
                " FROM candidate WHERE race_id IS NULL ORDER BY office, district, candidate_id"
            ).fetchall()
        ]
    seat_calendar.record_unmatched(
        conn, cycle, unmatched, seen_at=datetime.now(UTC), jurisdiction=state.code
    )
    return StateSeats(races, key, unmatched)


def transform(
    state: states.State,
    cycle: int,
    store: R2,
    *,
    build_id: str,
    data_dir: Path,
    sql_dir: Path,
    docs_dir: Path,
    limits: Limits,
) -> Transformed:
    """Build, check and upload `state`'s silver tables of `cycle` for `build_id`; write
    `transformed`. Raises `ChecksFailed` when a check fails, before anything is written.
    """
    started_at = datetime.now(UTC)
    models = silver_models(sql_dir, state.code)
    with _registered(
        state, cycle, store, step="transform", build_id=build_id, data_dir=data_dir, limits=limits
    ) as (con, params):
        log_memory(f"views {cycle}", con)
        for table, path in models:
            log.info("silver %s %s %d: %s", table, state.code, cycle, path.name)
            con.execute(render(path, params))
            _check_columns(con, docs_dir, table)
            log_memory(f"silver {table} {cycle}", con)
        _create_missing(con, docs_dir)
        check(
            con,
            sql_dir,
            params,
            tier="silver",
            consequence="nothing uploaded",
            after=lambda step: log_memory(step, con),
            jurisdiction=state.code,
        )
        written = write_tables(
            con,
            [table for table, _ in models],
            cycle=cycle,
            build_id=build_id,
            data_dir=data_dir,
            jurisdiction=state.code,
        )
    return upload_silver(
        store,
        written,
        cycle=cycle,
        build_id=build_id,
        data_dir=data_dir,
        started_at=started_at,
        jurisdiction=state.code,
    )
