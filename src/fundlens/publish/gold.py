"""`fundlens publish`: make a loaded gold build live (spec §5.5, NEU-2039 §4.2–§4.6).

One transaction renames `gold_build` to `gold` and the old `gold` to `gold_prev`, so a reader
sees the old build or the new one and never a half-loaded state. Then the manifest of each
cycle's live build (`markers/live.json`, which the next `load` reads) is rewritten from the new
`gold.meta`'s `cycles` and `jurisdictions`, and, once the API's build-id cache has surely
expired, the Cloudflare zone is
purged, `app.crosswalk` snapshotted to R2, the `published` marker written and silver builds of
the cycle older than its previous live one pruned from R2, and every local copy of the cycle's
silver but the live build's deleted (R2 holds the rest, ADR-0002; NEU-3160). A build of another
jurisdiction that the load brought in under the same id, as the weekly run's do for each state,
gets its own `published` marker and prune (state foundation spec §3.5). `--rollback` downloads
the build it swaps back to, if the disk lacks it, since the API reads the live build's silver from
the disk and cannot fetch it, then swaps `gold_prev` back and rewrites the manifest the same way.

Every Postgres statement here is DDL or a fixed `UPDATE` with nothing to parameterise; the
connection is autocommit so that `conn.transaction()` is one real transaction, not a savepoint
inside an implicit one.
"""

import logging
import shutil
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

import psycopg
from psycopg import Connection, sql
from psycopg.rows import TupleRow

from fundlens import markers, paths
from fundlens.api.cache import BUILD_ID_TTL_SECONDS
from fundlens.paths import SilverTable
from fundlens.publish.cloudflare import Purge
from fundlens.r2 import R2
from fundlens.resolve import crosswalk

log = logging.getLogger(__name__)

# The API re-reads the live build id for its `ETag` at most once a minute (`api.cache`); a purge
# inside that window would let the edge keep a new body under the old `ETag` for a week.
PURGE_DELAY_SECONDS = BUILD_ID_TTL_SECONDS + 15
# A waiting `AccessExclusiveLock` queues ahead of new readers, so a stuck session on a `gold_prev`
# table would stall every API request: the swap gives up instead, and tries again.
LOCK_TIMEOUT = "10s"
SWAP_ATTEMPTS = 3
SWAP_RETRY_SECONDS = 5.0

Sleep = Callable[[float], None]


class NothingToPublish(Exception):
    """No `gold_build` holds this cycle and there is no interrupted publish to finish."""


class NothingToRollBack(Exception):
    """No `gold_prev` build to swap back in."""


@dataclass(frozen=True)
class Pruned:
    builds: int
    objects: int


@dataclass(frozen=True)
class Published:
    """What `publish` did."""

    build_id: str
    # The build now in `gold_prev`, or None on the first publish ever.
    previous_build_id: str | None
    # False when an interrupted publish was resumed: the swap had already happened.
    swapped: bool
    purged: bool
    # The R2 key of the crosswalk as of this publish (spec §5.5).
    crosswalk_key: str
    marker: markers.Marker
    # Its builds' and those of `states`.
    pruned: Pruned
    # The states whose build of the same id and cycle went live with it.
    states: tuple[str, ...]


@dataclass(frozen=True)
class RolledBack:
    """What `rollback` did: the build now live, and the one it put in `gold_prev`."""

    build_id: str
    previous_build_id: str


def _schema_exists(conn: Connection[TupleRow], schema: str) -> bool:
    row = conn.execute("SELECT 1 FROM pg_namespace WHERE nspname = %s", (schema,)).fetchone()
    return row is not None


# Each jurisdiction's cycles as `meta` holds them: {"<cycle>": {"build_id": …}}.
MetaCycles = dict[str, dict[str, dict[str, str]]]


def _meta(conn: Connection[TupleRow], schema: str) -> tuple[str, MetaCycles] | None:
    """`<schema>.meta`'s build_id and its cycles by jurisdiction, or None when there is no such
    row."""
    if not _schema_exists(conn, schema):
        return None
    try:
        # Read whole: a gold loaded before states has no `jurisdictions` column.
        row = conn.execute(
            sql.SQL("SELECT to_jsonb(meta) FROM {}.meta AS meta").format(sql.Identifier(schema))
        ).fetchone()
    except psycopg.errors.UndefinedTable:
        return None
    if row is None:
        return None
    meta = row[0]
    return str(meta["build_id"]), {paths.FEDERAL: meta["cycles"]} | meta.get("jurisdictions", {})


def _live_builds(conn: Connection[TupleRow], schema: str) -> dict[str, dict[int, str]]:
    """Each cycle's build in `<schema>.meta`, by jurisdiction; empty when there is no such row."""
    meta = _meta(conn, schema)
    if meta is None:
        return {}
    return {
        jurisdiction: {int(cycle): entry["build_id"] for cycle, entry in cycles.items()}
        for jurisdiction, cycles in meta[1].items()
    }


def _live_build(
    conn: Connection[TupleRow], schema: str, cycle: int, jurisdiction: str
) -> str | None:
    """The build `<schema>.meta` names for the jurisdiction's `cycle`, or None."""
    return _live_builds(conn, schema).get(jurisdiction, {}).get(cycle)


def _of(cycle: int, jurisdiction: str) -> str:
    return f"{cycle}" if jurisdiction == paths.FEDERAL else f"{jurisdiction} {cycle}"


def _args(cycle: int, jurisdiction: str) -> str:
    state = "" if jurisdiction == paths.FEDERAL else f"--jurisdiction {jurisdiction} "
    return f"{state}--cycle {cycle}"


def _staged_build(conn: Connection[TupleRow], cycle: int, jurisdiction: str) -> str | None:
    """The build of the jurisdiction's `cycle` that `gold_build` was loaded from, or None when
    there is no `gold_build`.

    Every `gold_build` names every cycle it holds in `meta` (NEU-2059), so the one a load was for
    is the one whose build is `meta.build_id`. Raises `NothingToPublish` when `gold_build` holds
    another load, before anything is swapped.
    """
    meta = _meta(conn, "gold_build")
    if meta is None:
        return None
    build_id, cycles = meta
    entry = cycles.get(jurisdiction, {}).get(str(cycle))
    if entry is None or entry["build_id"] != build_id:
        raise NothingToPublish(
            f"gold_build holds build {build_id}, loaded for another cycle than"
            f" {_of(cycle, jurisdiction)}: publish that cycle, or run"
            f" `fundlens load {_args(cycle, jurisdiction)}`"
        )
    return build_id


def _record_live(conn: Connection[TupleRow], store: R2) -> None:
    """Rewrite `markers/live.json` from the live `gold.meta`, so the next `load` rebuilds each
    other cycle from the build that is live now. A jurisdiction the live gold holds nothing of,
    after a rollback, loses its entry."""
    builds = _live_builds(conn, "gold")
    for jurisdiction in builds.keys() | markers.read_all_live(store).keys():
        markers.write_live(store, builds.get(jurisdiction, {}), jurisdiction)


def _with_lock_timeout(conn: Connection[TupleRow], statements: list[str], *, sleep: Sleep) -> None:
    """Run `statements` in one transaction under `LOCK_TIMEOUT`, retrying a lock timeout."""
    for attempt in range(1, SWAP_ATTEMPTS + 1):
        try:
            with conn.transaction():
                conn.execute(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'")
                for statement in statements:
                    # The statements are the fixed DDL below, never built from input.
                    conn.execute(statement.encode())
            return
        except psycopg.errors.LockNotAvailable:
            if attempt == SWAP_ATTEMPTS:
                raise
            log.warning(
                "schema swap waited %s for a lock (attempt %d), retrying", LOCK_TIMEOUT, attempt
            )
            sleep(SWAP_RETRY_SECONDS)


def swap(conn: Connection[TupleRow], *, sleep: Sleep = time.sleep) -> None:
    """`gold_build` becomes `gold`, `gold` becomes `gold_prev`, the old `gold_prev` is dropped.

    The drop comes first: `gold_prev` holds a build no API query names, so its exclusive locks
    never wait on a reader, while a rename locks only the schema's catalog row. A first-ever
    publish creates an empty `gold` so the renames are uniform.
    """
    _with_lock_timeout(
        conn,
        [
            "UPDATE gold_build.meta SET published_at = now()",
            "CREATE SCHEMA IF NOT EXISTS gold",
            "DROP SCHEMA IF EXISTS gold_prev CASCADE",
            "ALTER SCHEMA gold RENAME TO gold_prev",
            "ALTER SCHEMA gold_build RENAME TO gold",
        ],
        sleep=sleep,
    )


def _purge(purge: Purge | None, *, sleep: Sleep) -> bool:
    """Wait out the API's build-id cache, then purge; False when no zone is configured."""
    if purge is None:
        log.info("cloudflare purge skipped: not configured")
        return False
    sleep(PURGE_DELAY_SECONDS)
    purge()
    return True


def _trim_local(
    data_dir: Path, live: Mapping[int, str], *, keep_newer: bool, jurisdiction: str = paths.FEDERAL
) -> int:
    """Delete from the local silver every build of each cycle in `live` but its live one; with
    `keep_newer`, builds newer than the live one stay (a transform of the next build may be
    writing them). Returns how many (cycle, build) pairs it deleted.

    The disk is a cache of R2 (ADR-0002): whatever step needs a deleted build downloads it again.
    """
    deleted: set[tuple[int, str]] = set()
    for table in get_args(SilverTable):
        for cycle, build in live.items():
            cycle_dir = paths.local_path(
                data_dir, paths.silver_cycle_dir(table, cycle, jurisdiction)
            )
            if not cycle_dir.is_dir():
                continue
            for entry in cycle_dir.iterdir():
                if entry.name == f"build={build}" or (keep_newer and entry.name > f"build={build}"):
                    continue
                if entry.is_dir():
                    shutil.rmtree(entry, ignore_errors=True)
                else:
                    entry.unlink(missing_ok=True)
                deleted.add((cycle, entry.name))
    return len(deleted)


def prune(
    store: R2,
    *,
    data_dir: Path,
    cycle: int,
    live: str,
    prev: str | None,
    jurisdiction: str = paths.FEDERAL,
) -> Pruned:
    """Delete every silver build of `cycle` older than the previous live one from R2, and every
    local copy of the cycle's silver but the live build's.

    R2 keeps the previous build for `--rollback`, which downloads it back, and every build newer
    than the live one: someone may have transformed the next build and not loaded it yet. The
    disk keeps neither (NEU-3160): each is a download away. Markers are never pruned.
    """
    cutoff = min(live, prev) if prev else live
    builds: set[str] = set()
    objects = 0
    for table in get_args(SilverTable):
        prefix = paths.silver_cycle_dir(table, cycle, jurisdiction)
        stale = {
            build
            for key in store.list_keys(prefix)
            if (build := paths.build_of(key)) is not None and build < cutoff
        }
        for build in sorted(stale):
            partition = paths.silver_partition(table, cycle, build, jurisdiction)
            objects += store.delete_prefix(partition + "/")
            builds.add(build)
    if builds:
        log.info("pruned %d silver builds of %d (%d objects)", len(builds), cycle, objects)
    local = _trim_local(data_dir, {cycle: live}, keep_newer=False, jurisdiction=jurisdiction)
    if local:
        log.info("deleted %d local silver builds of %d: R2 holds them", local, cycle)
    return Pruned(len(builds), objects)


def _download_silver(
    store: R2, data_dir: Path, *, cycle: int, build_id: str, jurisdiction: str
) -> int:
    """Download the Parquet of every silver table of one build that the disk lacks; how many."""
    downloaded = 0
    for table in get_args(SilverTable):
        partition = paths.silver_partition(table, cycle, build_id, jurisdiction)
        for key in store.list_keys(partition + "/"):
            local = paths.local_path(data_dir, key)
            if key.endswith(".parquet") and not local.exists():
                store.download_to(key, local)
                downloaded += 1
    return downloaded


def publish(
    cycle: int,
    store: R2,
    *,
    conn: Connection[TupleRow],
    data_dir: Path,
    purge: Purge | None,
    build_id: str | None = None,
    sleep: Sleep = time.sleep,
    jurisdiction: str = paths.FEDERAL,
) -> Published:
    """Swap the loaded build of the jurisdiction's `cycle` in, purge the edge, snapshot the
    crosswalk, write `published`, prune silver.

    Resumes a publish that swapped but did not finish (a `PurgeFailed`, a crash): with no
    `gold_build`, `gold` naming a build for `cycle` and no `published` marker for it, only the
    purge, the marker and the prune are done. Raises `NothingToPublish` when neither applies,
    or when `build_id` is given and the build either would publish is another, before
    anything is swapped, as it does when `gold_build` holds a load of another cycle; and
    `PurgeFailed` after the swap, in which case re-running finishes
    the publish.
    """
    expected = build_id
    started_at = datetime.now(UTC)
    of, args = _of(cycle, jurisdiction), _args(cycle, jurisdiction)
    staged = _staged_build(conn, cycle, jurisdiction)
    if expected is not None and staged is not None and staged != expected:
        raise NothingToPublish(
            f"gold_build holds build {staged} of {of}, not {expected}:"
            f" run `fundlens load {args} --build-id {expected}`"
        )
    if staged is not None:
        previous = _live_build(conn, "gold", cycle, jurisdiction)
        swap(conn, sleep=sleep)
        build_id, swapped = staged, True
        log.info("published build %s of %s (previous: %s)", build_id, of, previous or "none")
    else:
        live = _live_build(conn, "gold", cycle, jurisdiction)
        if live is None or markers.exists(
            "published", store, cycle=cycle, build_id=live, jurisdiction=jurisdiction
        ):
            raise NothingToPublish(f"no loaded build for {of}: run `fundlens load {args}`")
        if expected is not None and live != expected:
            raise NothingToPublish(
                f"no loaded build {expected} of {of}:"
                f" run `fundlens load {args} --build-id {expected}`"
            )
        previous = _live_build(conn, "gold_prev", cycle, jurisdiction)
        build_id, swapped = live, False
        log.info("resuming the publish of build %s of %s after its swap", build_id, of)
    # Before anything that can fail after the swap: a resumed publish writes it again.
    _record_live(conn, store)
    purged = _purge(purge, sleep=sleep)
    # Before the marker: a publish resumed after a failed snapshot must take it again.
    crosswalk_key = crosswalk.snapshot(
        conn, store, build_id=build_id, scratch=paths.scratch_dir(data_dir)
    )
    live_builds = _live_builds(conn, "gold")
    # The states whose builds one load brought in with a federal one: a run gives them all its id.
    with_states = tuple(
        each
        for each, builds in sorted(live_builds.items())
        if jurisdiction == paths.FEDERAL and each != paths.FEDERAL and builds.get(cycle) == build_id
    )
    # From `gold_prev`, as a resumed publish must: the swap has put the old live builds there.
    previous_builds = _live_builds(conn, "gold_prev")

    def finish(whose: str) -> tuple[markers.Marker, Pruned]:
        """`whose` build's `published` marker, then its prune."""
        loaded = markers.read("loaded", store, cycle=cycle, build_id=build_id, jurisdiction=whose)
        marker = markers.write(
            "published",
            store,
            cycle=cycle,
            build_id=build_id,
            started_at=started_at,
            finished_at=datetime.now(UTC),
            row_counts=loaded.row_counts if loaded else {},
            jurisdiction=whose,
        )
        prev = previous_builds.get(whose, {}).get(cycle)
        return marker, prune(
            store, data_dir=data_dir, cycle=cycle, live=build_id, prev=prev, jurisdiction=whose
        )

    # The build's own last: a publish is resumed until its marker is there.
    prunes = [finish(each)[1] for each in with_states]
    marker, pruned = finish(jurisdiction)
    prunes.append(pruned)
    # Every other cycle's local silver older than its live build: what this prune did not reach
    # before it deleted local copies, and what a hand transform left. A cycle's newer builds stay
    # until that cycle's own publish.
    swept = 0
    for each, cycles in live_builds.items():
        published = each == jurisdiction or each in with_states
        others = {c: b for c, b in cycles.items() if not (published and c == cycle)}
        swept += _trim_local(data_dir, others, keep_newer=True, jurisdiction=each)
    if swept:
        log.info("deleted %d older local silver builds of other cycles: R2 holds them", swept)
    return Published(
        build_id,
        previous,
        swapped,
        purged,
        crosswalk_key,
        marker,
        Pruned(sum(each.builds for each in prunes), sum(each.objects for each in prunes)),
        with_states,
    )


def rollback(
    conn: Connection[TupleRow],
    store: R2,
    *,
    data_dir: Path,
    purge: Purge | None,
    sleep: Sleep = time.sleep,
) -> RolledBack:
    """Swap `gold_prev` back in as `gold`, rewrite the live-build manifest and purge again; a
    second rollback swaps forward.

    First downloads, for each cycle whose build changes, the silver the disk no longer holds
    (`publish` deletes every local build but the live one): the API reads the live build's
    silver from the disk, so the swap must not come before it. No marker and no prune: the build
    was published, and its marker stands. Raises `NothingToRollBack` when `gold_prev` holds no
    build.
    """
    previous = _meta(conn, "gold_prev")
    if previous is None:
        raise NothingToRollBack("nothing to roll back to: gold_prev holds no build")
    live = _meta(conn, "gold")
    if live is None:
        raise NothingToRollBack("nothing to roll back from: gold holds no build")
    for jurisdiction, cycles in previous[1].items():
        for cycle, entry in cycles.items():
            current = live[1].get(jurisdiction, {}).get(cycle, {})
            if current.get("build_id") == entry["build_id"]:
                continue
            restored = _download_silver(
                store,
                data_dir,
                cycle=int(cycle),
                build_id=entry["build_id"],
                jurisdiction=jurisdiction,
            )
            if restored:
                log.info(
                    "downloaded %d silver files of build %s of %s for the rollback",
                    restored,
                    entry["build_id"],
                    _of(int(cycle), jurisdiction),
                )
    _with_lock_timeout(
        conn,
        [
            "ALTER SCHEMA gold RENAME TO gold_rollback",
            "ALTER SCHEMA gold_prev RENAME TO gold",
            "ALTER SCHEMA gold_rollback RENAME TO gold_prev",
        ],
        sleep=sleep,
    )
    log.info("rolled back to build %s; build %s is now gold_prev", previous[0], live[0])
    _record_live(conn, store)
    _purge(purge, sleep=sleep)
    return RolledBack(previous[0], live[0])
