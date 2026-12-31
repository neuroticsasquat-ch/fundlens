"""`fundlens resolve --full`: every cycle's contributor keys linked into clusters (spec §6).

Resolution reads the newest transformed `contributor` partition of every cycle into its DuckDB
working file (`paths.resolution_database`) as one table, `contributor`: a key reported in several
cycles is one row, its attributes the variant of the cycle with the most contributions (for a key
with none, the most JFC attributions), its counts and totals summed. It trains the Splink model
on that table (`resolve.model`) and saves it as JSON, locally and in R2 under this run's
`build_id`, straight away, so a run that fails later keeps its training; or, with `reuse`, reads
a saved model back and trains nothing (NEU-2325). It writes the `edge`, `component` and
re-clustered `cluster` tables beside `contributor` (`resolve.cluster`), merges and
splits it as `resolution/overrides.yaml` asserts (`resolve.overrides`) and then as the confident
verdicts of `fundlens adjudicate` say (`resolve.adjudicate`), gives every key its
persistent donor_id in `app.crosswalk` (`resolve.crosswalk`), rewrites each cycle's
`contribution`, `jfc_attribution` and `contributor` partitions with it, and writes a `resolved`
marker for each cycle's transformed build and, last, the run's record (`RunRecord`) beside its
model, which makes that model the live model (`model.live_version`).
Splink's scratch tables are dropped as soon as the run has used them (`model.drop_scratch`),
and once the working file is closed it is rewritten without the blocks they left free (NEU-2406).
DuckDB runs under the pipeline's memory limit and
spills under `scratch/`, and each phase's wall time is logged.

`resolve_incremental` (spec §6.10, NEU-2062) resolves only one cycle's keys the crosswalk has
not seen, against that working file and with the live model, untrained: the weekly run's. It is also
how a state's keys are resolved, once its joins have passed their check (state foundation spec §8,
NEU-3138): `--full` reads federal cycles alone. `restamp_live` then stamps the state's other live
cycles again from what that resolve left (NEU-3451).

`resolve_trial` (state foundation spec §8, ADR-0017, NEU-3134) links a state's keys the same way
against a copy of that working file, and writes only what each would join, to R2.
"""

import json
import logging
import os
import shutil
import time
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, cast

import duckdb
from psycopg import Connection
from psycopg.rows import TupleRow
from pydantic import BaseModel
from splink import DuckDBAPI, Linker

from fundlens import markers, paths
from fundlens.memory import peak_resident_gib
from fundlens.paths import SilverTable
from fundlens.r2 import R2
from fundlens.resolve import adjudicate, crosswalk, join_guard, model, nicknames, overrides
from fundlens.resolve.adjudicate import UNADJUDICATED_TABLE
from fundlens.resolve.cluster import (
    CLUSTER_TABLE,
    COMPONENT_TABLE,
    EDGE_TABLE,
    Attached,
    Reclustered,
    attach,
    cluster,
    components_at,
    recluster,
)
from fundlens.transform.runner import DuckDBConfig, Limits, literal

log = logging.getLogger(__name__)

CONTRIBUTOR_TABLE = "contributor"


@dataclass(frozen=True)
class Thresholds:
    """Where a predicted pair is kept, and where it joins two keys (spec §6.4)."""

    match: float
    cluster: float


class Parameters(StrEnum):
    """Where a run's model parameters came from, as the CLI prints it."""

    # u and m estimated from the contributors (`model.train`).
    TRAINED = "trained"
    # Too few keys to estimate u and m: the model keeps its priors.
    PRIORS = "priors (too few keys to train on)"
    # A saved model read back (`resolve --full --model`): nothing trained.
    REUSED = "reused (saved model)"


@dataclass(frozen=True)
class Resolved:
    """What `resolve_full` did."""

    model_version: str
    model_key: str
    parameters: Parameters
    contributor_keys: int
    clusters: int
    reclustered: Reclustered
    # Each cycle resolved, and the transformed build its contributors came from.
    builds: dict[int, str]
    overridden: overrides.Applied
    adjudicated: adjudicate.Applied
    assigned: crosswalk.Assigned
    # DuckDB's memory limit as the run's connection had it.
    memory_limit: str
    # Wall time of each phase, in run order.
    phase_s: dict[str, float] = field(default_factory=dict[str, float])


class RunRecord(BaseModel):
    """What a `resolve --full` run applied, saved under its model version
    (`paths.resolution_run`) for `load` to carry into `gold.meta` (NEU-2056).

    Keyed by the model, so it describes the run that last resolved with the live model: a
    `--full` run, whose record is what makes its saved model live (`model.live_version`), or an
    incremental one (`resolve_incremental`, NEU-2062), which writes its own over it.
    """

    # The deployed release (commit) that resolved; None where none is known (dev, CI).
    release: str | None
    # Override entries applied: merges and splits.
    overrides: int
    # Adjudication verdicts that merged or split clusters.
    adjudications: int


def run_record(store: R2, version: str) -> RunRecord | None:
    """The record of the run that resolved with model `version`, or None if it wrote none (a
    run before NEU-2056, or one that stopped part way). The live model always has one."""
    try:
        raw = store.get(paths.resolution_run(version))
    except FileNotFoundError:
        return None
    return RunRecord.model_validate_json(raw)


def transformed_builds(store: R2, jurisdiction: str = paths.FEDERAL) -> dict[int, str]:
    """Every cycle with a transformed build of `jurisdiction`, and its newest one, in cycle
    order."""
    builds: dict[int, str] = {}
    for key in store.list_keys(paths.MARKERS_PREFIX):
        if not key.endswith("/transformed.json") or paths.jurisdiction_of(key) != jurisdiction:
            continue
        cycle, build = paths.cycle_of(key), paths.build_of(key)
        if cycle is not None and build is not None:
            builds[cycle] = max(builds.get(cycle, build), build)
    return dict(sorted(builds.items()))


def _cache_partition(store: R2, prefix: str, keys: list[str], *, data_dir: Path) -> Path:
    """The silver partition `prefix`, whose objects are `keys`, on local disk, each downloaded
    first if not cached."""
    for key in keys:
        local = paths.local_path(data_dir, key)
        if not local.exists():
            store.download_to(key, local)
    return paths.local_path(data_dir, prefix)


def _local_partition(
    store: R2, cycle: int, build_id: str, *, data_dir: Path, jurisdiction: str = paths.FEDERAL
) -> Path:
    """The cycle's `contributor` partition on local disk, downloaded first if not cached.

    Raises `FileNotFoundError` when the build has no `contributor` partition, or a federal one no
    `jfc_attribution` one: a build transformed before JFC attributions (NEU-2078) has neither
    that table nor `contributor.attribution_count`, and must be transformed again. No state has
    joint fundraising attributions.
    """
    federal = jurisdiction == paths.FEDERAL
    required: list[SilverTable] = ["contributor", *(["jfc_attribution"] if federal else [])]
    prefixes = {
        table: paths.silver_partition(table, cycle, build_id, jurisdiction) for table in required
    }
    keys = {table: store.list_keys(prefix + "/") for table, prefix in prefixes.items()}
    for table, present in keys.items():
        if not present:
            of, option = (
                (f"{cycle}", "")
                if federal
                else (f"{jurisdiction} {cycle}", f" --jurisdiction {jurisdiction}")
            )
            raise FileNotFoundError(
                f"no silver {table} partition for build {build_id} of {of}:"
                f" run `fundlens transform{option} --cycle {cycle} --build-id {build_id}`"
            )
    return _cache_partition(store, prefixes["contributor"], keys["contributor"], data_dir=data_dir)


def _count(con: duckdb.DuckDBPyConnection, partition: Path) -> int:
    [(rows,)] = con.execute(
        f"SELECT count(*) FROM read_parquet({literal(partition / '*.parquet')},"
        " hive_partitioning = false)"
    ).fetchall()
    return rows


def _load_contributors(con: duckdb.DuckDBPyConnection, partitions: list[Path]) -> int:
    """The table `contributor`: one row per key across `partitions`, in the columns the model
    reads (`model.settings`, the first name's `first_name_nicknames` from `nicknames.pairs`), with
    its counts and totals across cycles; its row count."""
    _write_contributors(con, CONTRIBUTOR_TABLE, partitions)
    [(rows,)] = con.execute(f"SELECT count(*) FROM {CONTRIBUTOR_TABLE}").fetchall()
    return rows


def _write_contributors(
    con: duckdb.DuckDBPyConnection,
    table: str,
    partitions: list[Path],
    *,
    only: str | None = None,
    fold_place: bool = False,
) -> None:
    """The table `table`, in `contributor`'s columns (`_load_contributors`), of the keys of
    `partitions`, or only those in the table `only`.

    With `fold_place`, cities and states are put in FEC's capitals. Silver keeps them as reported,
    and a state's regulator reports `Boston` where FEC reports `BOSTON`: the model compares them
    exactly, so unfolded no state key would ever agree with a federal one on its city."""
    city, state = (
        (f"upper(trim(chosen.{name}))" if fold_place else f"chosen.{name}")
        for name in ("city", "state")
    )
    files = "[" + ", ".join(literal(part / "*.parquet") for part in partitions) + "]"
    keys = "" if only is None else f"WHERE contributor_key IN (SELECT contributor_key FROM {only})"
    linked = sorted(nicknames.pairs())
    con.execute(
        f"""
        CREATE TABLE {table} AS
        WITH reported AS (
            SELECT * FROM read_parquet({files}, hive_partitioning = false) {keys}
        ),
        chosen AS (
            SELECT
                *,
                sum(contribution_count) OVER by_key AS contributions,
                sum(amount_total) OVER by_key AS amount,
                sum(attribution_count) OVER by_key AS attributions,
                min(first_cycle) OVER by_key AS first_seen,
                max(last_cycle) OVER by_key AS last_seen
            FROM reported
            WINDOW by_key AS (PARTITION BY contributor_key)
            QUALIFY row_number() OVER (
                PARTITION BY contributor_key
                ORDER BY
                    contribution_count DESC,
                    amount_total DESC,
                    attribution_count DESC,
                    last_cycle DESC
            ) = 1
        ),
        surname AS (
            SELECT name_last, soundex(name_last) AS last_name_soundex
            FROM (SELECT DISTINCT name_last FROM chosen)
        ),
        -- Each first name the nickname table names, and the names it links to that one.
        nickname AS (
            SELECT name, list(DISTINCT other ORDER BY other) AS first_name_nicknames
            FROM (SELECT unnest($names::VARCHAR[]) AS name, unnest($others::VARCHAR[]) AS other)
            GROUP BY name
        )
        SELECT
            chosen.contributor_key,
            chosen.name_first AS first_name,
            coalesce(nickname.first_name_nicknames, []::VARCHAR[]) AS first_name_nicknames,
            chosen.name_last AS last_name,
            left(chosen.name_first, 1) AS first_initial,
            surname.last_name_soundex,
            chosen.zip5,
            left(chosen.zip5, 3) AS zip3,
            {city} AS city,
            {state} AS state,
            chosen.employer_norm,
            chosen.occupation_norm,
            chosen.contributions AS contribution_count,
            chosen.amount AS amount_total,
            chosen.attributions AS attribution_count,
            chosen.first_seen AS first_cycle,
            chosen.last_seen AS last_cycle
        FROM chosen
        LEFT JOIN surname ON surname.name_last = chosen.name_last
        LEFT JOIN nickname ON nickname.name = chosen.name_first
        """,
        {"names": [name for name, _ in linked], "others": [other for _, other in linked]},
    )


@contextmanager
def _phase(name: str, times: dict[str, float]) -> Generator[None]:
    started = time.perf_counter()
    yield
    times[name] = time.perf_counter() - started
    log.info("resolve %s: %.2f s", name, times[name])


def _fresh_database(data_dir: Path) -> Path:
    """The working file, with any earlier run's removed: `--full` rebuilds it whole. So is any
    copy an interrupted compaction left, which would otherwise hold disk through the run's peak."""
    database = paths.resolution_database(data_dir)
    database.parent.mkdir(parents=True, exist_ok=True)
    for stale in (database, _compact_path(database)):
        _remove_database(stale)
    return database


def _remove_database(path: Path) -> None:
    """Remove the DuckDB file `path` and its WAL, either of which may be missing."""
    for part in (path, path.with_name(path.name + ".wal")):
        part.unlink(missing_ok=True)


def _compact_path(database: Path) -> Path:
    """Where `_compact` writes the working file's copy, beside it."""
    return database.with_name("resolve.compact.duckdb")


def _copy_database(source: Path, target: Path, *, config: DuckDBConfig) -> None:
    """Copy every table of the DuckDB file `source` into a new file `target`, which holds no
    free blocks."""
    with duckdb.connect(config=config) as con:
        con.execute(f"ATTACH {literal(source)} AS working (READ_ONLY)")
        con.execute(f"ATTACH {literal(target)} AS compacted")
        con.execute("COPY FROM DATABASE working TO compacted")
        con.execute("CHECKPOINT compacted")
        con.execute("DETACH compacted")
        con.execute("DETACH working")


def _gib(path: Path) -> float:
    return path.stat().st_size / 2**30


def _compact(database: Path, *, config: DuckDBConfig) -> None:
    """Rewrite the closed working file `database` without its free blocks (NEU-2406).

    DuckDB never gives a file's free blocks back to the disk, and `--full` drops most of what it
    wrote (Splink's scratch and working tables), so the file would stay at the run's peak: 102
    GiB against 13.5 GiB of live data on every cycle since 1980. The copy is renamed over the
    file, atomically. A copy that fails, most likely for want of disk, is removed and the run
    goes on with the file as it is: still a valid working file, only large, which is not worth
    hours of training and clustering.
    """
    compacted = _compact_path(database)
    _remove_database(compacted)
    before = _gib(database)
    try:
        _copy_database(database, compacted, config=config)
    except (duckdb.Error, OSError) as exc:
        _remove_database(compacted)
        log.warning(
            "resolve: left the working file uncompacted at %.2f GiB, the copy failed: %s",
            before,
            exc,
        )
        return
    # The copy holds anything a WAL left beside the file held: replayed onto the copy, it would
    # corrupt it.
    database.with_name(database.name + ".wal").unlink(missing_ok=True)
    os.replace(compacted, database)
    log.info(
        "resolve: compacted the working file from %.2f GiB to %.2f GiB", before, _gib(database)
    )


def _saved_model(store: R2, version: str) -> dict[str, Any]:
    """Model `version` as `resolve --full` saved it; `FileNotFoundError` naming its key if it
    was never saved."""
    key = paths.resolution_model(version)
    try:
        raw = store.get(key)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"no saved model at {key}: see `{paths.MODEL_PREFIX}`") from exc
    return cast(dict[str, Any], json.loads(raw))


def resolve_full(
    store: R2,
    *,
    build_id: str,
    reuse: bool = False,
    data_dir: Path,
    limits: Limits,
    thresholds: Thresholds,
    max_keys: int,
    min_training_keys: int,
    em_max_pairs: float,
    overrides_path: Path,
    adjudication: adjudicate.Version,
    adjudicate_min_amount: int,
    conn: Connection[TupleRow],
    release: str | None,
) -> Resolved:
    """Train the model on every cycle's contributors, cluster them and re-cluster under the
    cluster cap `max_keys`, then apply the overrides file at `overrides_path` and the confident
    verdicts of `adjudication` (`adjudicate.apply`); write the model as version `build_id` right
    after training, then the `edge`, `component` and `cluster` tables, the crosswalk, each
    cycle's silver with its donor_ids, the working file compacted (`_compact`), each cycle's
    `resolved` marker and, last, the run's record naming `release`, which makes the model live
    (spec §6.3–§6.6, §5.1, NEU-2122, NEU-2056, NEU-2325, NEU-2406).

    With `reuse`, the model saved as version `build_id` is read back from R2 instead: nothing is
    trained or saved, and the rest of the run is the same, under that version.

    Raises `FileNotFoundError` when no cycle has been transformed, or `reuse` names a model never
    saved, and `OverridesError` when the overrides file is malformed or names a key or donor_id
    the run does not know, before the run trains anything.
    """
    # Read first, so a malformed file stops the run before it trains anything.
    asserted = overrides.load(overrides_path)
    model_key = paths.resolution_model(build_id)
    # Before the contributors load, so a mistyped version costs seconds.
    saved = _saved_model(store, build_id) if reuse else None
    started_at = datetime.now(UTC)
    builds = transformed_builds(store)
    if not builds:
        raise FileNotFoundError("no transformed build of any cycle: run `fundlens transform`")
    times: dict[str, float] = {}
    scratch = paths.scratch_dir(data_dir)
    scratch.mkdir(parents=True, exist_ok=True)
    database = _fresh_database(data_dir)
    model_path = paths.local_path(data_dir, model_key)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(database, config=limits.duckdb_config(scratch)) as con:
        model.register(con)
        _stamp(con, build_id)
        [(memory_limit,)] = con.execute("SELECT current_setting('memory_limit')").fetchall()
        with _phase("load", times):
            partitions = {
                cycle: _local_partition(store, cycle, build, data_dir=data_dir)
                for cycle, build in builds.items()
            }
            keys = _load_contributors(con, list(partitions.values()))
            cycle_keys = {cycle: _count(con, part) for cycle, part in partitions.items()}
            # Before training, so an entry naming a key or donor_id the run does not know costs
            # minutes, not a full training run.
            overrides.check(con, conn, asserted)
        db_api = DuckDBAPI(con)
        if saved is not None:
            linker = model.linker(db_api, CONTRIBUTOR_TABLE, saved)
            parameters = Parameters.REUSED
        else:
            linker = model.linker(db_api, CONTRIBUTOR_TABLE, model.settings())
            with _phase("train", times):
                trained = model.train(
                    linker,
                    db_api,
                    keys=keys,
                    min_training_keys=min_training_keys,
                    em_max_pairs=em_max_pairs,
                )
            parameters = Parameters.TRAINED if trained else Parameters.PRIORS
            # Now, not after the run: a run that fails later keeps hours of training, and
            # `--model` resolves with it (NEU-2325). It is not live until the run's record is.
            with _phase("model", times):
                linker.misc.save_model_to_json(str(model_path), overwrite=True)
                store.put(model_key, model_path)
        with _phase("cluster", times):
            cluster(
                linker, con, match_threshold=thresholds.match, cluster_threshold=thresholds.cluster
            )
            # `edge` and `component` hold what these did.
            model.drop_scratch(db_api, model.PREDICTION_SCRATCH)
        with _phase("recluster", times):
            reclustered = recluster(con, max_keys=max_keys, cluster_threshold=thresholds.cluster)
        with _phase("overrides", times):
            overridden = overrides.rewrite(con, asserted)
        with _phase("adjudications", times):
            adjudicated = adjudicate.apply(
                con,
                adjudicate.confident(conn, adjudication),
                min_amount=adjudicate_min_amount,
                overrides=asserted,
            )
        [(clusters,)] = con.execute(
            f"SELECT count(DISTINCT cluster_id) FROM {CLUSTER_TABLE}"
        ).fetchall()
        with _phase("save", times):
            # Splink's working tables are a run's scratch; the file keeps the input, the edges,
            # the components and the clusters.
            linker.table_management.delete_tables_created_by_splink_from_db()
        with _phase("crosswalk", times):
            assigned = crosswalk.assign(con, conn, build_id=build_id, scratch=scratch)
        with _phase("silver", times):
            contributions = {
                cycle: crosswalk.onto_silver(
                    con, store, cycle=cycle, build_id=build, data_dir=data_dir
                )
                for cycle, build in builds.items()
            }
    with _phase("compact", times):
        _compact(database, config=limits.duckdb_config(scratch))
    finished_at = datetime.now(UTC)
    for cycle, build in builds.items():
        markers.write(
            "resolved",
            store,
            cycle=cycle,
            build_id=build,
            started_at=started_at,
            finished_at=finished_at,
            # The cycle's own keys, each in `cluster` (a key of several cycles counts in each).
            row_counts={CLUSTER_TABLE: cycle_keys[cycle], "contribution": contributions[cycle]},
        )
    record = RunRecord(
        release=release,
        overrides=overridden.merges + overridden.splits,
        adjudications=adjudicated.merges + adjudicated.splits,
    )
    store.put(paths.resolution_run(build_id), record.model_dump_json().encode())
    log.info(
        "resolved %d contributor keys into %d clusters across %d cycles (model %s, %s;"
        " DuckDB memory limit %s)",
        keys,
        clusters,
        len(builds),
        build_id,
        parameters.name.lower(),
        memory_limit,
    )
    return Resolved(
        build_id,
        model_key,
        parameters,
        keys,
        clusters,
        reclustered,
        builds,
        overridden,
        adjudicated,
        assigned,
        memory_limit,
        times,
    )


class NoBaseline(Exception):
    """Incremental resolution has nothing to resolve against: no live model, or no working file
    whose clusters are the crosswalk's donors. `resolve --full` makes both."""


# The working file's tables incremental resolution builds on.
_BASELINE_TABLES = frozenset({CONTRIBUTOR_TABLE, EDGE_TABLE, COMPONENT_TABLE, CLUSTER_TABLE})
# The temp tables and tables `resolve_incremental` works in, dropped when it is done.
_NEW_KEYS, _NEW_CONTRIBUTORS, _NEW_EDGES, _KNOWN = "new_key", "new_contributor", "new_edge", "known"
# A trial's temp table of the clusters whose donor passes the join guard (`_write_joins`).
_CLEAN_CLUSTERS = "clean_cluster"
# The keys the run under way is linking, and whether each is returning, kept in the working file
# until its crosswalk commits, so a run that dies first leaves the next one, of any cycle and
# jurisdiction, the keys to forget (`_forget_pending`).
_PENDING_TABLE = "pending_key"
# The model version the working file's clusters were made with (`_stamp`).
_STAMP_TABLE = "resolved_with"


def incremental_ready(store: R2, data_dir: Path) -> bool:
    """Whether there is a live model and a working file holding clusters to resolve against:
    whether `resolve_incremental` can run, short of the check it makes against the crosswalk."""
    database = paths.resolution_database(data_dir)
    if model.live_version(store) is None or not database.exists():
        return False
    with duckdb.connect(database, read_only=True) as con:
        tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
    return _BASELINE_TABLES <= tables


@dataclass(frozen=True)
class Linked:
    """What `resolve_incremental` did."""

    model_version: str
    cycle: int
    build: str
    # The cycle's keys, and those of them the crosswalk had not given a donor_id.
    cycle_keys: int
    new_keys: int
    # Those of them the crosswalk holds but the working file does not: keys a `--full` over a
    # build without them dropped, back in this one (NEU-2465). They are linked as new keys are.
    returning_keys: int
    # Pairs at or above the match threshold with a new or returning key at either end.
    edges: int
    attached: Attached
    # Of a state's new keys, those the join guard refused a donor: `attached` counts them, and the
    # crosswalk never holds them. 0 for a federal cycle.
    refused: int
    overridden: overrides.Applied
    adjudicated: adjudicate.Applied
    assigned: crosswalk.Assigned
    memory_limit: str
    phase_s: dict[str, float] = field(default_factory=dict[str, float])


def _newest_build(store: R2, cycle: int, jurisdiction: str) -> str:
    """The newest transformed build of `jurisdiction`'s `cycle`; `FileNotFoundError` naming the
    command that makes one if there is none."""
    build = transformed_builds(store, jurisdiction).get(cycle)
    if build is None:
        of, option = (
            (f"{cycle}", "")
            if jurisdiction == paths.FEDERAL
            else (f"{jurisdiction} {cycle}", f" --jurisdiction {jurisdiction}")
        )
        raise FileNotFoundError(
            f"no transformed build of {of}: run `fundlens transform{option} --cycle {cycle}`"
        )
    return build


def _live_model(store: R2) -> tuple[str, dict[str, Any]]:
    """The live model's version, and the model; `NoBaseline` if there is none."""
    version = model.live_version(store)
    if version is None:
        raise NoBaseline("no live model to resolve with: run `fundlens resolve --full`")
    return version, _saved_model(store, version)


def _working_file(data_dir: Path) -> Path:
    """The working file; `NoBaseline` if there is none."""
    database = paths.resolution_database(data_dir)
    if not database.exists():
        raise NoBaseline("no working file to resolve against: run `fundlens resolve --full`")
    return database


def _open_baseline(con: duckdb.DuckDBPyConnection, version: str) -> None:
    """Make `con`, the working file or a copy of it, ready to link with the live model `version`;
    `NoBaseline` if it holds no clusters, or clusters another model made (`_check_stamp`)."""
    tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
    if not _BASELINE_TABLES <= tables:
        raise NoBaseline(
            "the working file holds no clusters to resolve against: run `fundlens resolve --full`"
        )
    model.register(con)
    _check_stamp(con, version, tables)


def _stamp(con: duckdb.DuckDBPyConnection, version: str) -> None:
    """Record in the working file the model version its clusters were made with."""
    con.execute(
        f"CREATE OR REPLACE TABLE {_STAMP_TABLE} AS SELECT $version::VARCHAR AS model_version",
        {"version": version},
    )


def _check_stamp(con: duckdb.DuckDBPyConnection, live: str, tables: set[str]) -> None:
    """Raise `NoBaseline` if the working file's clusters were made with a model other than the
    live one: a `--full` run that died after its crosswalk and before its record leaves its
    clusters, and the crosswalk, made with a model that is not live. A working file from before
    the stamp (NEU-2062) is the backfill's, which finished."""
    if _STAMP_TABLE not in tables:
        return
    [(version,)] = con.execute(f"SELECT model_version FROM {_STAMP_TABLE}").fetchall()
    if version != live:
        raise NoBaseline(
            f"the working file was resolved with model {version}, but the live model is {live}:"
            f" finish that run with `fundlens resolve --full --model {version}`"
        )


def _forget_unknown(con: duckdb.DuckDBPyConnection, cycle: int) -> int:
    """Remove from the working file every key the crosswalk (the temp table `known`) does not
    hold, which an incremental run of `cycle` that died before its crosswalk committed left;
    how many. A cluster or component named by such a key is named again by its lowest key, so
    no id names a key the file does not hold.

    Raises `NoBaseline` if one of them was seen in another cycle: no incremental run of `cycle`
    left that, and the crosswalk is not the one the working file was resolved into."""
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE unknown AS SELECT contributor_key, first_cycle"
        f" FROM {CONTRIBUTOR_TABLE} ANTI JOIN {_KNOWN} USING (contributor_key)"
    )
    [(stale, foreign)] = con.execute(
        "SELECT count(*), count(*) FILTER (WHERE first_cycle <> $cycle) FROM unknown",
        {"cycle": cycle},
    ).fetchall()
    if foreign:
        raise NoBaseline(
            f"the working file holds {foreign} keys of other cycles than {cycle} that"
            " app.crosswalk does not: it is not the crosswalk the file was resolved into. Run"
            " `fundlens resolve --full`"
        )
    if stale:
        _forget(con, "unknown")
        log.info("resolve: forgot %d keys an earlier run left without a donor_id", stale)
    con.execute("DROP TABLE unknown")
    return stale


def _forget(con: duckdb.DuckDBPyConnection, keys: str) -> None:
    """Remove the keys of the table `keys` from the working file's `contributor`, its clustered
    tables and `edge`. A cluster or component named by one of them is named again by its lowest
    key, so no id names a key the file does not hold."""
    tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
    clustered = [
        table for table in (COMPONENT_TABLE, CLUSTER_TABLE, UNADJUDICATED_TABLE) if table in tables
    ]
    for table in (CONTRIBUTOR_TABLE, *clustered):
        con.execute(
            f"DELETE FROM {table} WHERE contributor_key IN (SELECT contributor_key FROM {keys})"
        )
    for table in clustered:
        con.execute(
            f"""
            UPDATE {table} SET cluster_id = renamed.lowest
            FROM (
                SELECT cluster_id, min(contributor_key) AS lowest FROM {table}
                WHERE cluster_id IN (SELECT contributor_key FROM {keys})
                GROUP BY cluster_id
            ) AS renamed
            WHERE {table}.cluster_id = renamed.cluster_id
            """
        )
    con.execute(
        f"DELETE FROM {EDGE_TABLE}"
        f" WHERE contributor_key_l IN (SELECT contributor_key FROM {keys})"
        f" OR contributor_key_r IN (SELECT contributor_key FROM {keys})"
    )


def _forget_pending(con: duckdb.DuckDBPyConnection) -> int:
    """Remove from the working file the keys a run that died before its crosswalk committed left in
    it, recorded in `pending_key`; how many. Left in place they would sit in clusters no donor_id
    stands for, or in `contributor` with no cluster (NEU-2465), and `_forget_unknown` would not
    find a returning key, which the crosswalk (the temp table `known`) holds, and would refuse a
    new one of another cycle: a state's resolve that dies must not stop the next federal one.

    A new key the crosswalk does hold is left: that run died once its crosswalk had committed."""
    tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
    if _PENDING_TABLE not in tables:
        return 0
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE unassigned AS SELECT contributor_key FROM {_PENDING_TABLE}"
        f" WHERE is_returning OR contributor_key NOT IN (SELECT contributor_key FROM {_KNOWN})"
    )
    [(left,)] = con.execute("SELECT count(*) FROM unassigned").fetchall()
    if left:
        _forget(con, "unassigned")
        log.info("resolve: forgot %d keys an earlier run left unassigned", left)
    con.execute("DROP TABLE unassigned")
    con.execute(f"DROP TABLE {_PENDING_TABLE}")
    return left


def _extend_unadjudicated(con: duckdb.DuckDBPyConnection) -> None:
    """Add each new key to `unadjudicated` (the clusters after overrides and before
    adjudications), where `attach` put it in `cluster`: in the unadjudicated cluster of the lowest
    key that stood in its cluster, or, in a cluster of new keys alone, in that cluster. So
    `adjudicate` goes on choosing among clusters no verdict has shaped (spec §6.8). A working
    file from before adjudication (NEU-2055) gets its `unadjudicated` from `cluster` first."""
    tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
    if UNADJUDICATED_TABLE not in tables:
        con.execute(
            f"CREATE TABLE {UNADJUDICATED_TABLE} AS"
            f" FROM {CLUSTER_TABLE} ANTI JOIN {_NEW_KEYS} USING (contributor_key)"
        )
    con.execute(
        f"""
        INSERT INTO {UNADJUDICATED_TABLE} BY NAME
        WITH
            fresh AS (
                SELECT c.* FROM {CLUSTER_TABLE} AS c JOIN {_NEW_KEYS} USING (contributor_key)
            ),
            stood AS (
                SELECT c.cluster_id, arg_min(u.cluster_id, c.contributor_key) AS unadjudicated
                FROM {CLUSTER_TABLE} AS c
                JOIN {UNADJUDICATED_TABLE} AS u USING (contributor_key)
                WHERE c.cluster_id IN (SELECT cluster_id FROM fresh)
                GROUP BY c.cluster_id
            )
        SELECT
            coalesce(s.unadjudicated, f.cluster_id) AS cluster_id,
            f.contributor_key,
            f.match_probability
        FROM fresh AS f
        LEFT JOIN stood AS s USING (cluster_id)
        """
    )


def _refuse(con: duckdb.DuckDBPyConnection) -> int:
    """Remove from the working file the new keys the join guard refuses the donor `attach` gave them
    (`join_guard.refuse`); how many. No id is given to one, so the next run links it, and judges
    it, again: a donor that has since gained a key like it can then take it."""
    refused = join_guard.refuse(con, new_keys=_NEW_KEYS, standing=_KNOWN)
    # From the file before `pending_key`: a run that dies between the two leaves it to the next.
    _forget(con, join_guard.REFUSED_TABLE)
    for table in (_PENDING_TABLE, _NEW_KEYS):
        con.execute(
            f"DELETE FROM {table} WHERE contributor_key IN"
            f" (SELECT contributor_key FROM {join_guard.REFUSED_TABLE})"
        )
    con.execute(f"DROP TABLE {join_guard.REFUSED_TABLE}")
    log.info("resolve: the join guard refused %d new keys a donor", refused)
    return refused


def _check_baseline(con: duckdb.DuckDBPyConnection) -> None:
    """Raise `NoBaseline` unless the working file's clusters are the crosswalk's donors: each
    cluster's keys carry one donor_id, and each donor_id's keys are in one cluster. Else a run
    that died between clustering and its crosswalk left clusters no donor_id stands for, and new
    keys joining them would re-point the keys around them."""
    [(mixed, spread)] = con.execute(
        f"""
        WITH carried AS (
            SELECT c.cluster_id, k.donor_id
            FROM {CLUSTER_TABLE} AS c JOIN {_KNOWN} AS k USING (contributor_key)
        )
        SELECT
            (SELECT count(*) FROM (SELECT cluster_id FROM carried GROUP BY cluster_id
                HAVING count(DISTINCT donor_id) > 1)),
            (SELECT count(*) FROM (SELECT donor_id FROM carried GROUP BY donor_id
                HAVING count(DISTINCT cluster_id) > 1))
        """
    ).fetchall()
    if mixed or spread:
        raise NoBaseline(
            f"the working file's clusters are not the crosswalk's donors ({mixed} clusters hold"
            f" several donor_ids, {spread} donor_ids span several clusters): run"
            " `fundlens resolve --full`"
        )


def _load_new(con: duckdb.DuckDBPyConnection, partition: Path, *, fold_place: bool = False) -> int:
    """The keys of `partition` that the working file's `contributor` does not hold, as the temp
    table `new_key`, and their rows in `contributor`'s columns, as the table `new_contributor`
    (`_write_contributors`); how many."""
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE {_NEW_KEYS} AS
        SELECT DISTINCT contributor_key
        FROM read_parquet({literal(partition / "*.parquet")}, hive_partitioning = false)
        ANTI JOIN {CONTRIBUTOR_TABLE} USING (contributor_key)
        """
    )
    con.execute(f"DROP TABLE IF EXISTS {_NEW_CONTRIBUTORS}")
    _write_contributors(con, _NEW_CONTRIBUTORS, [partition], only=_NEW_KEYS, fold_place=fold_place)
    [(rows,)] = con.execute(f"SELECT count(*) FROM {_NEW_KEYS}").fetchall()
    return rows


def _link(
    linker: Linker, db_api: DuckDBAPI, con: duckdb.DuckDBPyConnection, *, match_threshold: float
) -> int:
    """Score the new keys against every key that stood and against each other with the saved
    model, writing each pair at or above `match_threshold` once (`contributor_key_l` the lower) to
    the table `new_edge`; its row count. The pairs among keys that stood are never scored again.
    The new keys and their edges then join the working file's `contributor` and `edge`."""
    [(new_keys,)] = con.execute(f"SELECT count(*) FROM {_NEW_CONTRIBUTORS}").fetchall()
    if not new_keys:
        # Splink cannot block an empty table.
        con.execute(f"CREATE OR REPLACE TABLE {_NEW_EDGES} AS FROM {EDGE_TABLE} LIMIT 0")
        return 0
    # Splink's stub leaves one of `register`'s input types unknown, as `model.linker` says.
    new = db_api.register(_NEW_CONTRIBUTORS)  # pyright: ignore[reportUnknownMemberType]
    stood = db_api.register(CONTRIBUTOR_TABLE)  # pyright: ignore[reportUnknownMemberType]
    between = linker.inference.predict_between(
        new, stood, threshold_match_probability=match_threshold, warning_mode="never"
    )
    within = linker.inference.predict_within(
        new, threshold_match_probability=match_threshold, warning_mode="never"
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE {_NEW_EDGES} AS
        SELECT
            least(contributor_key_l, contributor_key_r) AS contributor_key_l,
            greatest(contributor_key_l, contributor_key_r) AS contributor_key_r,
            max(match_probability) AS match_probability
        FROM (
            SELECT contributor_key_l, contributor_key_r, match_probability
            FROM {between.physical_name}
            UNION ALL
            SELECT contributor_key_l, contributor_key_r, match_probability
            FROM {within.physical_name}
        )
        GROUP BY ALL
        """
    )
    for predictions in (between, within):
        predictions.drop_table_from_database_and_remove_from_cache()
    con.execute(f"INSERT INTO {CONTRIBUTOR_TABLE} BY NAME FROM {_NEW_CONTRIBUTORS}")
    con.execute(f"INSERT INTO {EDGE_TABLE} BY NAME FROM {_NEW_EDGES}")
    [(edges,)] = con.execute(f"SELECT count(*) FROM {_NEW_EDGES}").fetchall()
    return edges


def resolve_incremental(
    store: R2,
    *,
    cycle: int,
    jurisdiction: str = paths.FEDERAL,
    data_dir: Path,
    limits: Limits,
    thresholds: Thresholds,
    max_keys: int,
    overrides_path: Path,
    adjudication: adjudicate.Version,
    adjudicate_min_amount: int,
    conn: Connection[TupleRow],
    release: str | None,
) -> Linked:
    """Resolve the keys of `cycle`'s newest transformed build that the working file does not hold
    against everything resolved before, with the live model and no training (spec §6.10): the
    new keys, which `app.crosswalk` does not hold either, and the returning ones, which it does.
    A returning key was given a donor_id by an earlier build, then left the working file with a
    `resolve --full` over a build without it (NEU-2465). It is linked as a new key is, and the
    crosswalk gives it back its donor_id wherever its cluster keeps that id (§6.6).

    The new and returning keys are scored against every key in the working file's `contributor`
    and against each other (`_link`), never the keys already there against each other, and join
    the working file's tables: `contributor`, `edge`, then `cluster` and `component` by
    `attach`, which leaves every cluster standing, so a new key joins a donor or forms a new
    one. Until the crosswalk commits, the new and returning keys are also kept in `pending_key`,
    so the next run can forget them should this one die first (`_forget_pending`). The overrides
    file at `overrides_path` and the confident verdicts of `adjudication` are applied again, as
    `resolve_full` applies them; the crosswalk gives each new key its donor_id, writing only the
    rows that change; and only this cycle's build gets its silver rewritten with donor_ids and
    its `resolved` marker. The run's record, written last under the live model's version, says
    what it applied (`RunRecord`).

    A key that stood keeps the attributes and totals of the run that resolved it: its totals
    weigh only which id a cluster keeps should one hold two (§6.6).

    A state's `jurisdiction` is resolved the same way, its cities and states in FEC's capitals
    (`_write_contributors`), with the state threshold its join check passed at as
    `thresholds.cluster`: what a trial at that threshold said (`resolve_trial`), but for the
    overrides and verdicts. A new key the join guard refuses is forgotten before those are applied
    (`_refuse`), and its gifts carry no donor_id. A `resolve --full` since leaves the state's keys
    returning ones, which only the stamp tests (`crosswalk.onto_silver`).

    Raises `NoBaseline` when there is no live model, no working file with clusters, or one
    whose clusters are not the crosswalk's donors; `FileNotFoundError` when `cycle` has no
    transformed build; and `OverridesError` as `resolve_full` does.
    """
    asserted = overrides.load(overrides_path)
    version, saved = _live_model(store)
    build = _newest_build(store, cycle, jurisdiction)
    database = _working_file(data_dir)
    started_at = datetime.now(UTC)
    times: dict[str, float] = {}
    scratch = paths.scratch_dir(data_dir)
    scratch.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(database, config=limits.duckdb_config(scratch)) as con:
        _open_baseline(con, version)
        [(memory_limit,)] = con.execute("SELECT current_setting('memory_limit')").fetchall()
        with _phase("load", times):
            partition = _local_partition(
                store, cycle, build, data_dir=data_dir, jurisdiction=jurisdiction
            )
            crosswalk.read_crosswalk(con, conn, table=_KNOWN, work=scratch / f"known-{build}")
            _forget_pending(con)
            _forget_unknown(con, cycle)
            _check_baseline(con)
            # Against the working file, not the crosswalk: the two above have left it no key the
            # crosswalk lacks, so this is every new key and every returning one.
            linked_keys = _load_new(con, partition, fold_place=jurisdiction != paths.FEDERAL)
            con.execute(
                f"CREATE TABLE {_PENDING_TABLE} AS SELECT contributor_key,"
                f" contributor_key IN (SELECT contributor_key FROM {_KNOWN}) AS is_returning"
                f" FROM {_NEW_KEYS}"
            )
            [(returning_keys,)] = con.execute(
                f"SELECT count(*) FROM {_PENDING_TABLE} WHERE is_returning"
            ).fetchall()
            new_keys = linked_keys - returning_keys
            cycle_keys = _count(con, partition)
        db_api = DuckDBAPI(con)
        linker = model.linker(db_api, CONTRIBUTOR_TABLE, saved)
        with _phase("link", times):
            edges = _link(linker, db_api, con, match_threshold=thresholds.match)
            # An override may name a key new this week, so after the new keys are in.
            overrides.check(con, conn, asserted)
        with _phase("attach", times):
            attached = attach(
                con,
                new_keys=_NEW_KEYS,
                new_edges=_NEW_EDGES,
                max_keys=max_keys,
                cluster_threshold=thresholds.cluster,
            )
            refused = 0 if jurisdiction == paths.FEDERAL else _refuse(con)
            _extend_unadjudicated(con)
        with _phase("overrides", times):
            overridden = overrides.rewrite(con, asserted)
            overrides.rewrite(con, asserted, table=UNADJUDICATED_TABLE)
        with _phase("adjudications", times):
            adjudicated = adjudicate.apply(
                con,
                adjudicate.confident(conn, adjudication),
                min_amount=adjudicate_min_amount,
                overrides=asserted,
                snapshot=False,
            )
        with _phase("save", times):
            linker.table_management.delete_tables_created_by_splink_from_db()
            for table in (_NEW_CONTRIBUTORS, _NEW_EDGES, _NEW_KEYS, _KNOWN):
                con.execute(f"DROP TABLE {table}")
            con.execute("CHECKPOINT")
        with _phase("crosswalk", times):
            assigned = crosswalk.assign(con, conn, build_id=build, scratch=scratch)
            # The crosswalk holds every key's id now: nothing is left to forget.
            con.execute(f"DROP TABLE {_PENDING_TABLE}")
        with _phase("silver", times):
            contributions = crosswalk.onto_silver(
                con,
                store,
                cycle=cycle,
                build_id=build,
                data_dir=data_dir,
                jurisdiction=jurisdiction,
            )
    markers.write(
        "resolved",
        store,
        cycle=cycle,
        build_id=build,
        started_at=started_at,
        finished_at=datetime.now(UTC),
        # A refused key is in no cluster.
        row_counts={CLUSTER_TABLE: cycle_keys - refused, "contribution": contributions},
        jurisdiction=jurisdiction,
    )
    record = RunRecord(
        release=release,
        overrides=overridden.merges + overridden.splits,
        adjudications=adjudicated.merges + adjudicated.splits,
    )
    store.put(paths.resolution_run(version), record.model_dump_json().encode())
    log.info(
        "resolved %d new and %d returning contributor keys of %d in %s %d (model %s, %.2f s;"
        " DuckDB memory limit %s)",
        new_keys,
        returning_keys,
        cycle_keys,
        jurisdiction,
        cycle,
        version,
        sum(times.values()),
        memory_limit,
    )
    return Linked(
        version,
        cycle,
        build,
        cycle_keys,
        new_keys,
        returning_keys,
        edges,
        attached,
        refused,
        overridden,
        adjudicated,
        assigned,
        memory_limit,
        times,
    )


def restamp_live(
    store: R2, *, jurisdiction: str, but: int, data_dir: Path, limits: Limits
) -> Iterator[crosswalk.Restamped]:
    """Stamp the live build of each of the state's cycles other than `but`, the one just resolved,
    again from the working file, linking nothing (`crosswalk.restamp`). A cycle whose live build
    was never resolved has no stamps, and gets none."""
    builds: dict[int, str] = {}
    for cycle, build in markers.read_live(store, jurisdiction).items():
        if cycle == but:
            continue
        if markers.exists(
            "resolved", store, cycle=cycle, build_id=build, jurisdiction=jurisdiction
        ):
            builds[cycle] = build
        else:
            log.info("%s %d build %s: not resolved, so not restamped", jurisdiction, cycle, build)
    if not builds:
        return
    scratch = paths.scratch_dir(data_dir)
    scratch.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(
        _working_file(data_dir), read_only=True, config=limits.duckdb_config(scratch)
    ) as con:
        yield from crosswalk.restamp(
            con, store, builds=builds, data_dir=data_dir, jurisdiction=jurisdiction
        )


def put_back_live(store: R2, *, jurisdiction: str, data_dir: Path) -> None:
    """Put back each live build of the state that a donor_id rewrite left half-written, in this
    run or one before it: a load, the federal one too, reads them all (`crosswalk.put_back`)."""
    for cycle, build in markers.read_live(store, jurisdiction).items():
        crosswalk.put_back(
            store, cycle=cycle, build_id=build, data_dir=data_dir, jurisdiction=jurisdiction
        )


class TrialRecord(BaseModel):
    """What a state's trial resolve ran with and found, saved beside its joins
    (`paths.resolution_trial_record`). Counts only: it names no one."""

    jurisdiction: str
    cycle: int
    # The state's transformed build whose keys were linked, and the live model that linked them.
    build_id: str
    model_version: str
    # The deployed release (commit) that ran it; None where none is known (dev, CI).
    release: str | None
    match_threshold: float
    # The state threshold (CONTEXT.md).
    state_threshold: float
    max_cluster_keys: int
    # The build's contributor keys: those joined to a donor because the crosswalk holds them
    # already, those linkage joins to one, and those that would be a new donor's. The join guard
    # refuses the rest a donor (`refused_exact`, `refused_linked`).
    keys: int
    exact: int
    linked: int
    unjoined: int
    # Of `linked`, keys with no pair of their own at the state threshold with a key of the donor:
    # another of the state's keys joins them to it.
    linked_through_state_keys: int
    # Of `linked` and `unjoined`, keys with a pair with a donor they did not join.
    near_misses: int
    # The donors `exact` and `linked` keys are on.
    donors: int
    seconds: float
    # The process's peak resident memory (`fundlens.memory`).
    peak_memory_gib: float
    # Each below has a default, for the records of trials before the join guard (NEU-3450).
    # Keys the guard refused the donor that the crosswalk, or linkage, gives them.
    refused_exact: int = 0
    refused_linked: int = 0
    # Of `unjoined`, keys whose gifts a real run would stamp no donor_id on either: their new donor
    # would hold more than one middle initial, or is a returning key's that they are unlike.
    new_donors_refused: int = 0
    # The build's dollars from the keys of each outcome, to the whole dollar.
    amount_exact: int = 0
    amount_linked: int = 0
    amount_refused_exact: int = 0
    amount_refused_linked: int = 0
    amount_unjoined: int = 0


@dataclass(frozen=True)
class Trial:
    """What `resolve_trial` did."""

    record: TrialRecord
    joins_key: str
    record_key: str
    memory_limit: str
    phase_s: dict[str, float]


def _check_settled(con: duckdb.DuckDBPyConnection) -> None:
    """Raise `NoBaseline` if an incremental run that died before its crosswalk committed left keys
    in the working file: ones the crosswalk (`known`) lacks, or returning ones. The next
    run's start forgets them (`_forget_pending`, `_forget_unknown`), which a trial, on its copy,
    cannot do for it."""
    tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
    [(unknown,)] = con.execute(
        f"SELECT count(*) FROM {CONTRIBUTOR_TABLE} ANTI JOIN {_KNOWN} USING (contributor_key)"
    ).fetchall()
    if unknown or _PENDING_TABLE in tables:
        raise NoBaseline(
            "a resolve stopped before its crosswalk was written, and the working file holds its"
            f" keys ({unknown} the crosswalk lacks): run that `fundlens resolve` again first"
        )


def _write_joins(
    con: duckdb.DuckDBPyConnection, partition: Path, path: Path, *, state_threshold: float
) -> None:
    """The trial's joins, one row per contributor key of `partition`, as Parquet at `path`:

    - `outcome`: `exact` (the crosswalk already holds the key), `linked` (linkage joins it to a
      donor), `refused` (either, but the join guard refuses it) or `none` (it would be a new
      donor's);
    - `refused_as`: `exact` or `linked`, what a refused key would have been;
    - `donor_id`: the donor of an exact or linked key, or the one a refused key was refused;
    - `match_probability`, `matched_key`, `through_state_key`: the pair that joins a linked key, or
      would have joined a refused one: its strongest with a key of the donor's, or, when none of
      those reaches `state_threshold`, its strongest with another of the state's keys, which joins
      it to the donor;
    - `near_miss_probability`, `near_miss_key`, `near_miss_donor_id`: a linked or unjoined key's
      strongest pair with a donor's key outside its cluster, at or above the match threshold. One
      at or above the state threshold was refused: a vetoed pair, the cluster cap, or a stronger
      pair with another donor.

    A new key's donor is the one the crosswalk would give its cluster (`crosswalk.claim`). The
    guard's two halves are applied as a real run applies them: a linked key is tested at the join
    (`join_guard.refuse`), and an exact one by whether its donor, without the keys refused there,
    could be stamped. The clusters that could be are left on `con` as `clean_cluster`, beside
    `refused_key`, for `_count_joins`."""
    con.execute(f"CREATE OR REPLACE TEMP VIEW prior AS FROM {_KNOWN}")
    crosswalk.claim(con)
    join_guard.refuse(con, new_keys=_NEW_KEYS, standing=_KNOWN)
    kept = f"(FROM {CLUSTER_TABLE} ANTI JOIN {join_guard.REFUSED_TABLE} USING (contributor_key))"
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE {_CLEAN_CLUSTERS} AS"
        f" {join_guard.single_initial(kept, by='cluster_id')}"
    )
    con.execute(
        f"""
        COPY (
            WITH
                -- The new keys the crosswalk does not hold, and the donor each one's cluster is.
                placed AS (
                    SELECT c.contributor_key, c.cluster_id, claim.donor_id
                    FROM {CLUSTER_TABLE} AS c
                    JOIN {_NEW_KEYS} USING (contributor_key)
                    LEFT JOIN claim USING (cluster_id)
                    ANTI JOIN {_KNOWN} AS held ON held.contributor_key = c.contributor_key
                ),
                ends AS (
                    SELECT contributor_key_l AS contributor_key, contributor_key_r AS other_key,
                        match_probability
                    FROM {_NEW_EDGES}
                    UNION ALL
                    SELECT contributor_key_r, contributor_key_l, match_probability
                    FROM {_NEW_EDGES}
                ),
                scored AS (
                    SELECT
                        p.contributor_key,
                        e.other_key,
                        e.match_probability,
                        k.donor_id AS other_donor_id,
                        o.cluster_id = p.cluster_id AS is_joined
                    FROM placed AS p
                    JOIN ends AS e USING (contributor_key)
                    JOIN {CLUSTER_TABLE} AS o ON o.contributor_key = e.other_key
                    LEFT JOIN {_KNOWN} AS k ON k.contributor_key = e.other_key
                ),
                joining AS (
                    SELECT * FROM scored
                    WHERE is_joined AND match_probability >= {state_threshold!r}::DOUBLE
                    QUALIFY row_number() OVER (
                        PARTITION BY contributor_key
                        ORDER BY other_donor_id IS NULL, match_probability DESC, other_key
                    ) = 1
                ),
                missed AS (
                    SELECT * FROM scored
                    WHERE NOT is_joined AND other_donor_id IS NOT NULL
                    QUALIFY row_number() OVER (
                        PARTITION BY contributor_key ORDER BY match_probability DESC, other_key
                    ) = 1
                ),
                judged AS (
                    SELECT
                        b.contributor_key,
                        coalesce(k.donor_id, p.donor_id) AS donor_id,
                        CASE
                            WHEN k.donor_id IS NOT NULL THEN 'exact'
                            WHEN p.donor_id IS NOT NULL THEN 'linked'
                            ELSE 'none'
                        END AS found_as,
                        CASE found_as
                            WHEN 'exact' THEN c.cluster_id NOT IN (
                                SELECT cluster_id FROM {_CLEAN_CLUSTERS}
                            )
                            WHEN 'linked' THEN b.contributor_key IN (
                                SELECT contributor_key FROM {join_guard.REFUSED_TABLE}
                            )
                            ELSE false
                        END AS is_refused
                    FROM (
                        SELECT DISTINCT contributor_key FROM read_parquet(
                            {literal(partition / "*.parquet")}, hive_partitioning = false
                        )
                    ) AS b
                    LEFT JOIN {CLUSTER_TABLE} AS c USING (contributor_key)
                    LEFT JOIN {_KNOWN} AS k USING (contributor_key)
                    LEFT JOIN placed AS p USING (contributor_key)
                )
            SELECT
                b.contributor_key,
                if(b.is_refused, 'refused', b.found_as) AS outcome,
                if(b.is_refused, b.found_as, NULL) AS refused_as,
                b.donor_id,
                j.match_probability,
                j.other_key AS matched_key,
                j.other_donor_id IS NULL AND j.other_key IS NOT NULL AS through_state_key,
                m.match_probability AS near_miss_probability,
                m.other_key AS near_miss_key,
                m.other_donor_id AS near_miss_donor_id
            FROM judged AS b
            -- Unjoined keys pair up too, into a donor that would be new: no join to report.
            LEFT JOIN joining AS j
                ON j.contributor_key = b.contributor_key AND b.found_as = 'linked'
            LEFT JOIN missed AS m
                ON m.contributor_key = b.contributor_key AND NOT b.is_refused
            ORDER BY b.contributor_key
        ) TO {literal(path)} (FORMAT parquet, COMPRESSION zstd)
        """
    )


def _count_joins(con: duckdb.DuckDBPyConnection, partition: Path, joins: Path) -> dict[str, int]:
    """The counts and dollars of `TrialRecord`, by field, from the joins `_write_joins` has just
    written to `joins` and the build's `partition`."""

    def dollars(where: str) -> str:
        return f"coalesce(round(sum(amount) FILTER ({where})), 0)::BIGINT"

    found = con.execute(
        f"""
        WITH
            build AS (
                SELECT contributor_key, sum(amount_total) AS amount
                FROM read_parquet({literal(partition / "*.parquet")}, hive_partitioning = false)
                GROUP BY contributor_key
            )
        SELECT
            count(*) AS keys,
            count(*) FILTER (outcome = 'exact') AS exact,
            count(*) FILTER (outcome = 'linked') AS linked,
            count(*) FILTER (outcome = 'none') AS unjoined,
            count(*) FILTER (refused_as = 'exact') AS refused_exact,
            count(*) FILTER (refused_as = 'linked') AS refused_linked,
            count(*) FILTER (
                outcome = 'none' AND (
                    cluster_id NOT IN (SELECT cluster_id FROM {_CLEAN_CLUSTERS})
                    OR contributor_key IN (SELECT contributor_key FROM {join_guard.REFUSED_TABLE})
                )
            ) AS new_donors_refused,
            count(*) FILTER (outcome = 'linked' AND through_state_key)
                AS linked_through_state_keys,
            count(near_miss_key) AS near_misses,
            count(DISTINCT donor_id) FILTER (outcome IN ('exact', 'linked')) AS donors,
            {dollars("outcome = 'exact'")} AS amount_exact,
            {dollars("outcome = 'linked'")} AS amount_linked,
            {dollars("refused_as = 'exact'")} AS amount_refused_exact,
            {dollars("refused_as = 'linked'")} AS amount_refused_linked,
            {dollars("outcome = 'none'")} AS amount_unjoined
        FROM read_parquet({literal(joins)})
        JOIN build USING (contributor_key)
        LEFT JOIN {CLUSTER_TABLE} USING (contributor_key)
        """
    )
    names = [column[0] for column in found.description or []]
    [row] = found.fetchall()
    return dict(zip(names, row, strict=True))


def resolve_trial(
    store: R2,
    *,
    jurisdiction: str,
    cycle: int,
    data_dir: Path,
    limits: Limits,
    match_threshold: float,
    state_threshold: float,
    max_keys: int,
    conn: Connection[TupleRow],
    release: str | None,
) -> Trial:
    """What `jurisdiction`'s contributor keys of `cycle` would join, were its newest transformed
    build resolved now (state foundation spec §8, ADR-0017): each key's donor, or none, written to
    R2 with its match probability and best near miss (`_write_joins`), then the trial's record.
    One trial a cycle is kept, the last.

    The keys are linked as `resolve_incremental` links a week's, with the live model and the same
    clustering, but in a copy of the working file under `scratch/`, removed afterwards. Nothing
    else is written: not the crosswalk (`conn` is only read), the working file, silver or a
    marker, and no donor_id is drawn. Overrides and adjudications are not applied again: the
    donors that stood carry those the last resolve applied.

    `state_threshold` is the least match probability at which a state's key joins anything, a
    donor or another of the state's keys. Both, so that a raised one cannot be got round: a key
    whose own pair with a donor is too weak would else join it through a second state key.

    Raises `NoBaseline` as `resolve_incremental` does, and when a run that stopped part way left
    its keys in the working file (`_check_settled`); `FileNotFoundError` when `cycle` has no
    transformed build of `jurisdiction`.
    """
    version, saved = _live_model(store)
    build = _newest_build(store, cycle, jurisdiction)
    # Before the working file is copied, so a build without it costs seconds.
    partition = _local_partition(store, cycle, build, data_dir=data_dir, jurisdiction=jurisdiction)
    working_file = _working_file(data_dir)
    started = time.perf_counter()
    times: dict[str, float] = {}
    scratch = paths.scratch_dir(data_dir)
    work = scratch / f"trial-{jurisdiction}-{cycle}"
    # One a killed trial left would hold the working file's size on disk.
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    config = limits.duckdb_config(scratch)
    joins = work / "join.parquet"
    try:
        with _phase("copy", times):
            _copy_database(working_file, work / "resolve.duckdb", config=config)
        with duckdb.connect(work / "resolve.duckdb", config=config) as con:
            _open_baseline(con, version)
            [(memory_limit,)] = con.execute("SELECT current_setting('memory_limit')").fetchall()
            with _phase("load", times):
                crosswalk.read_crosswalk(con, conn, table=_KNOWN, work=work)
                _check_settled(con)
                _check_baseline(con)
                _load_new(con, partition, fold_place=True)
            db_api = DuckDBAPI(con)
            linker = model.linker(db_api, CONTRIBUTOR_TABLE, saved)
            with _phase("link", times):
                _link(linker, db_api, con, match_threshold=match_threshold)
            with _phase("attach", times):
                attach(
                    con,
                    new_keys=_NEW_KEYS,
                    new_edges=_NEW_EDGES,
                    max_keys=max_keys,
                    cluster_threshold=state_threshold,
                )
            with _phase("joins", times):
                _write_joins(con, partition, joins, state_threshold=state_threshold)
                counts = _count_joins(con, partition, joins)
        joins_key = paths.resolution_trial_joins(cycle, jurisdiction)
        record_key = paths.resolution_trial_record(cycle, jurisdiction)
        with _phase("save", times):
            store.put(joins_key, joins)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    record = TrialRecord(
        jurisdiction=jurisdiction,
        cycle=cycle,
        build_id=build,
        model_version=version,
        release=release,
        match_threshold=match_threshold,
        state_threshold=state_threshold,
        max_cluster_keys=max_keys,
        seconds=round(time.perf_counter() - started, 2),
        peak_memory_gib=round(peak_resident_gib(), 2),
        **counts,
    )
    store.put(record_key, record.model_dump_json().encode())
    log.info("resolve trial: %s", record.model_dump_json())
    return Trial(record, joins_key, record_key, memory_limit, times)


@dataclass(frozen=True)
class Rewritten:
    """What `recluster_working_file` did."""

    reclustered: Reclustered
    overridden: overrides.Applied
    adjudicated: adjudicate.Applied
    clusters: int


def recluster_working_file(
    *,
    data_dir: Path,
    limits: Limits,
    max_keys: int,
    cluster_threshold: float,
    overrides_path: Path,
    adjudication: adjudicate.Version,
    adjudicate_min_amount: int,
    conn: Connection[TupleRow],
    rebuild: bool = False,
) -> Rewritten:
    """Rewrite the working file's `cluster` table as `resolve_full` would under the cluster cap
    `max_keys`: its components re-clustered, then the overrides file at `overrides_path` and the
    confident verdicts of `adjudication` applied (NEU-2122 §5.1, spec §6.8). Nothing else
    changes: no crosswalk, silver, marker or R2.

    With `rebuild`, the components are first rebuilt from `edge` at `cluster_threshold`
    (`components_at`) into a temp table, `component` left as linkage wrote it: the threshold
    sweep (NEU-2182). Without it, `component` is re-clustered as it stands.

    Raises `FileNotFoundError` when there is no working file or it holds no `component`, `edge`
    or `contributor` table, and `OverridesError` as `resolve_full` does; in every case, and on
    any failure part way, the previous `cluster` table stands.
    """
    asserted = overrides.load(overrides_path)
    database = paths.resolution_database(data_dir)
    missing = FileNotFoundError("no components in the working file: run `fundlens resolve --full`")
    if not database.exists():
        raise missing
    scratch = paths.scratch_dir(data_dir)
    scratch.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(database, config=limits.duckdb_config(scratch)) as con:
        tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
        if not {COMPONENT_TABLE, EDGE_TABLE, CONTRIBUTOR_TABLE} <= tables:
            raise missing
        overrides.check(con, conn, asserted)
        # One transaction, so a failure part way leaves the previous clusters in place.
        con.begin()
        try:
            components = (
                components_at(con, cluster_threshold=cluster_threshold)
                if rebuild
                else COMPONENT_TABLE
            )
            reclustered = recluster(
                con, max_keys=max_keys, cluster_threshold=cluster_threshold, components=components
            )
            overridden = overrides.rewrite(con, asserted)
            adjudicated = adjudicate.apply(
                con,
                adjudicate.confident(conn, adjudication),
                min_amount=adjudicate_min_amount,
                overrides=asserted,
            )
            [(clusters,)] = con.execute(
                f"SELECT count(DISTINCT cluster_id) FROM {CLUSTER_TABLE}"
            ).fetchall()
        except BaseException:
            con.rollback()
            raise
        con.commit()
    return Rewritten(reclustered, overridden, adjudicated, clusters)
