"""The states of the weekly run (`fundlens run --scheduled`, state foundation spec §3.5, NEU-3133):
each built inside a failure boundary of its own, then one load and one publish with the federal
cycle, against MinIO and Postgres.

One run holds every case, a small fake state for each, so gold is loaded once.
"""

import shutil
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, urlsplit

import duckdb
import psycopg
import pytest
from typer.testing import CliRunner, Result

from fundlens import cli, markers, paths, states
from fundlens.heartbeat import Heartbeat, JobFamily
from fundlens.load.compare import compare
from fundlens.paths import SilverTable
from fundlens.r2 import R2
from fundlens.settings import Settings, get_settings
from fundlens.transform.state import canonical_columns
from tests.fake_bugsink import fake_bugsink
from tests.integration.conftest import (
    REPO_ROOT,
    Snapshot,
    bucket_name,
    cli_pointed_at,
    copy_files,
    empty_store,
    scratch_database,
)
from tests.integration.test_resolve import MEMORY_LIMIT
from tests.integration.test_state_resolve import contribution_rows
from tests.integration.test_transform import BUILD
from tests.integration.test_trial import PEOPLE, contributor_rows, key_of

CYCLE = 2024
OLDER = 2022
# Each state's live build, older than the run's.
LIVE = "20261018T030000Z"

WORKS = "AA"
FAILS_AT_EXTRACT = "BB"
FAILS_ITS_CHECKS = "CC"
FAILS_AT_TRANSFORM = "DD"
LACKS_A_RESPONSE = "EE"
# Its joins have passed their check, so its donors are resolved; the others' have not.
RESOLVED = "GG"
# So have this one's, and its build has no `contributor` to resolve.
FAILS_AT_RESOLVE = "HH"
# It resolves, and its other live cycle, `OLDER`, cannot be restamped (NEU-3451).
FAILS_AT_RESTAMP = "II"
# Registered, and never published.
NOT_LIVE = "FF"
FAILED = (
    FAILS_AT_EXTRACT,
    FAILS_ITS_CHECKS,
    FAILS_AT_TRANSFORM,
    FAILS_AT_RESOLVE,
    FAILS_AT_RESTAMP,
)
WITH_LIVE_BUILD = (WORKS, *FAILED, LACKS_A_RESPONSE, RESOLVED)

# The one silver model of every fake state but the two with gifts: its committees, from `filer`,
# which `register` makes.
COMMITTEE = """
CREATE TABLE committee AS
SELECT
    {columns}
FROM filer;
"""


@cache
def _columns(table: SilverTable) -> list[tuple[str, str]]:
    return canonical_columns(REPO_ROOT / "docs" / "dataset", table)


def _create_empty(con: duckdb.DuckDBPyConnection, table: SilverTable) -> None:
    columns = ", ".join(f'"{name}" {kind}' for name, kind in _columns(table))
    con.execute(f"CREATE TABLE {table} ({columns})")


def _committee_model() -> str:
    given = {
        "cycle": "CAST({cycle} AS INTEGER)",
        "committee_id": "'{jurisdiction}-' || id",
        "source": "'fake'",
        "jurisdiction": "'{jurisdiction}'",
        "name": "'COMMITTEE ' || id",
        "is_conduit": "false",
    }
    return COMMITTEE.replace(
        "{columns}",
        ",\n    ".join(
            f'{given.get(name, f"NULL::{kind}")} AS "{name}"'
            for name, kind in _columns("committee")
        ),
    )


def _create_gifts(con: duckdb.DuckDBPyConnection, code: str) -> None:
    """`code`'s gifts and givers, `test_trial`'s people, as its two models read them."""
    for table, rows in (
        ("contribution", contribution_rows(code)),
        ("contributor", contributor_rows()),
    ):
        columns = ", ".join(f'"{name}" {kind}' for name, kind in _columns(table))
        con.execute(f"CREATE TABLE given_{table} ({columns})")
        names = ", ".join(rows[0])
        marks = ", ".join("?" for _ in rows[0])
        con.executemany(
            f"INSERT INTO given_{table} ({names}) VALUES ({marks})",
            [list(row.values()) for row in rows],
        )


def _extract(code: str) -> states.Extract:
    def extract(
        cycle: int, store: R2, *, build_id: str, data_dir: Path, settings: Settings
    ) -> list[states.Extracted]:
        if code == FAILS_AT_EXTRACT:
            raise OSError("no route to the regulator")
        now = datetime.now(UTC)
        markers.write(
            "extracted",
            store,
            cycle=cycle,
            build_id=build_id,
            started_at=now,
            finished_at=now,
            row_counts={},
            jurisdiction=code,
            not_kept=("flags",) if code == LACKS_A_RESPONSE else (),
        )
        problem = "answered 500" if code == LACKS_A_RESPONSE else None
        return [states.Extracted("flags", "bronze/flags", downloaded=False, problem=problem)]

    return extract


def _register(code: str) -> Callable[[duckdb.DuckDBPyConnection, states.Inputs], None]:
    def register(con: duckdb.DuckDBPyConnection, inputs: states.Inputs) -> None:
        if code == FAILS_AT_TRANSFORM:
            raise FileNotFoundError("no filers in the state's bronze")
        # Two committees of one id break the shared check of `committee`'s key.
        ids = "('1'), ('1')" if code == FAILS_ITS_CHECKS else "('1'), ('2')"
        con.execute(f"CREATE TABLE filer AS SELECT * FROM (VALUES {ids}) AS filer (id)")
        _create_empty(con, "race")
        _create_empty(con, "candidate")
        if code in (RESOLVED, FAILS_AT_RESTAMP):
            _create_gifts(con, code)

    return register


def _put_live_build(store: R2, code: str, work: Path) -> None:
    """`code`'s live build: a committee `<code>-1` alone, in silver and in `markers/live.json`."""
    with duckdb.connect() as con:
        _create_empty(con, "committee")
        _create_empty(con, "race")
        con.execute(
            "INSERT INTO committee (cycle, committee_id, source, jurisdiction, name, is_conduit)"
            " VALUES (?, ?, 'fake', ?, 'COMMITTEE 1', false)",
            [CYCLE, f"{code}-1", code],
        )
        for table in ("committee", "race"):
            part = work / f"{code}-{table}.parquet"
            con.execute(f"COPY {table} TO '{part}' (FORMAT parquet)")
            key = f"{paths.silver_partition(table, CYCLE, LIVE, code)}/{paths.part(0)}"
            store.put(key, part.read_bytes())
    at = paths.parse_build_id(LIVE)
    markers.write(
        "transformed",
        store,
        cycle=CYCLE,
        build_id=LIVE,
        started_at=at,
        finished_at=at,
        row_counts={"committee": 1},
        jurisdiction=code,
    )
    markers.write_live(store, {CYCLE: LIVE}, code)


def _put_older_live_build(store: R2, code: str, work: Path) -> None:
    """`code`'s live build of `OLDER`, resolved, with a giver whose key has a donor_id and is not in
    the working file, as a `resolve --full` leaves a state's own."""
    with duckdb.connect() as con:
        for table in ("committee", "race", "contribution", "contributor"):
            _create_empty(con, table)
        con.execute(
            "INSERT INTO contributor (contributor_key, donor_id) VALUES ('GONE, GILES|21401||', 1)"
        )
        for table in ("committee", "race", "contribution", "contributor"):
            part = work / f"{code}-{OLDER}-{table}.parquet"
            con.execute(f"COPY {table} TO '{part}' (FORMAT parquet)")
            key = f"{paths.silver_partition(table, OLDER, LIVE, code)}/{paths.part(0)}"
            store.put(key, part.read_bytes())
    at = paths.parse_build_id(LIVE)
    for step in ("transformed", "resolved"):
        markers.write(
            step,
            store,
            cycle=OLDER,
            build_id=LIVE,
            started_at=at,
            finished_at=at,
            row_counts={"committee": 0, "contribution": 0, "contributor": 1},
            jurisdiction=code,
        )
    markers.write_live(store, {OLDER: LIVE, CYCLE: LIVE}, code)


type Push = tuple[str, str, str]


def pushed(pushes: list[Push], monitor: str) -> list[tuple[str, str]]:
    """The status and message of each push to `monitor`."""
    return [(status, message) for whose, status, message in pushes if whose == monitor]


@dataclass
class Weekly:
    """Where the weekly run ran, and what it told whom."""

    conninfo: str
    store: R2
    # Each push, as its monitor, status and message.
    pushes: list[Push] = field(default_factory=list[Push])
    events: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    snapshots: int = 0

    def run(self, *args: str) -> Result:
        """`fundlens run --scheduled --dataset` of `BUILD`, whose federal steps through resolve
        are done; `pushes`, `events` and `snapshots` are this run's alone."""
        self.pushes.clear()
        self.snapshots = 0
        command = ["run", "--scheduled", "--dataset", "--cycle", str(CYCLE), "--build-id", BUILD]
        with fake_bugsink() as bugsink:
            result = CliRunner().invoke(cli.app, [*command, *args])
        self.events = [dict(event) for event in bugsink.events]
        return result

    def live_gold(self) -> dict[str, str]:
        """Each state's build of the cycle in the live gold."""
        with psycopg.connect(self.conninfo) as conn:
            [(cycles,)] = conn.execute("SELECT jurisdictions FROM gold.meta").fetchall()
        return {code: builds[str(CYCLE)]["build_id"] for code, builds in cycles.items()}


@contextmanager
def _weekly(federal: Snapshot, work: Path, purpose: str) -> Generator[Weekly]:
    """A copy of `federal`, with every fake state registered and its live build in place but
    `NOT_LIVE`'s, and the CLI, the monitors and the dataset snapshot pointed at it."""
    store = empty_store(bucket_name(purpose))
    sql_dir = work / "sql"
    shutil.copytree(REPO_ROOT / "sql", sql_dir)
    with (
        scratch_database(template=federal.database) as conninfo,
        cli_pointed_at(conninfo=conninfo, data_dir=work / "data", bucket=store.bucket) as env,
    ):
        copy_files(federal, store=store, data_dir=work / "data")
        env.setenv("SQL_DIR", str(sql_dir))
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        weekly = Weekly(conninfo, store)

        registered: dict[str, states.State] = {}
        for code in (*WITH_LIVE_BUILD, NOT_LIVE):
            registered[code] = states.State(
                code,
                name=code,
                kinds=frozenset(),
                register=_register(code),
                extract=_extract(code),
                monitor=cast(JobFamily, code),
                join_threshold=0.95
                if code in (RESOLVED, FAILS_AT_RESOLVE, FAILS_AT_RESTAMP)
                else None,
            )
            (sql_dir / "silver" / code.lower()).mkdir()
            model = sql_dir / "silver" / code.lower() / "01_committee.sql"
            model.write_text(_committee_model())
        for name in ("04_contribution", "07_contributor"):
            table = name.partition("_")[2]
            for code in (RESOLVED, FAILS_AT_RESTAMP):
                (sql_dir / "silver" / code.lower() / f"{name}.sql").write_text(
                    f"CREATE TABLE {table} AS SELECT * FROM given_{table};\n"
                )
        env.setattr(states, "STATES", registered)
        for code in WITH_LIVE_BUILD:
            _put_live_build(store, code, work)
        _put_older_live_build(store, FAILS_AT_RESTAMP, work)

        def fake_heartbeat_for(family: JobFamily | None, settings: Settings) -> Heartbeat:
            def send(url: str) -> None:
                query = parse_qs(urlsplit(url).query)
                weekly.pushes.append((str(family), query["status"][0], query["msg"][0]))

            return Heartbeat("https://kuma.example/api/push/x" if family else None, send=send)

        def fake_snapshot() -> None:
            weekly.snapshots += 1

        env.setattr(cli, "heartbeat_for", fake_heartbeat_for)
        env.setattr(cli, "_snapshot", fake_snapshot)
        # The federal steps up to resolve, as a run of `BUILD` leaves them.
        at = paths.parse_build_id(BUILD)
        markers.write(
            "extracted",
            store,
            cycle=CYCLE,
            build_id=BUILD,
            started_at=at,
            finished_at=at,
            row_counts={},
        )
        try:
            yield weekly
        finally:
            store.delete_prefix("")


@dataclass(frozen=True)
class Finished:
    """A weekly run that ended, and what it did, kept from the runs after it."""

    weekly: Weekly
    result: Result
    pushes: list[Push]
    events: list[dict[str, Any]]
    snapshots: int


@pytest.fixture(scope="module")
def finished(
    federal_live: Snapshot, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Finished]:
    """One weekly run over every fake state. The tests only read what it left."""
    with _weekly(federal_live, tmp_path_factory.mktemp("weekly"), "weekly") as weekly:
        # `federal_live` has loaded and published `BUILD` already.
        result = weekly.run("--from", "load")
        yield Finished(weekly, result, [*weekly.pushes], weekly.events, weekly.snapshots)


def test_a_state_that_fails_leaves_the_run_published_and_its_exit_code_0(
    finished: Finished,
) -> None:
    assert finished.result.exit_code == 0, finished.result.output
    assert f"published build {BUILD} of {CYCLE}\n" in finished.result.output
    assert pushed(finished.pushes, "publish") == [("up", "publish: ok")]
    assert pushed(finished.pushes, "weekly") == [("up", "run: ok")]
    assert finished.snapshots == 1


@pytest.mark.parametrize("code", FAILED)
def test_a_state_failing_at_any_step_keeps_its_live_build(finished: Finished, code: str) -> None:
    weekly = finished.weekly

    assert markers.read_live(weekly.store, code)[CYCLE] == LIVE
    assert weekly.live_gold()[code] == LIVE
    for step in ("loaded", "published"):
        assert not markers.exists(
            step, weekly.store, cycle=CYCLE, build_id=BUILD, jurisdiction=code
        )
    partition = paths.silver_partition("committee", CYCLE, LIVE, code)
    assert weekly.store.list_keys(partition + "/") != []


@pytest.mark.parametrize(
    ("code", "why"),
    [
        (FAILS_AT_EXTRACT, "OSError: no route to the regulator"),
        (FAILS_ITS_CHECKS, "ChecksFailed: "),
        # The step only exits 1, saying why on stderr.
        (FAILS_AT_TRANSFORM, "FileNotFoundError: no filers in the state's bronze"),
        (FAILS_AT_RESOLVE, "FileNotFoundError: no silver contributor partition for build"),
        (FAILS_AT_RESTAMP, "RuntimeError: 1 contributor keys with a donor_id in II 2022 are not"),
    ],
)
def test_a_state_that_fails_tells_bugsink_once_and_its_own_monitor(
    finished: Finished, code: str, why: str
) -> None:
    [(status, message)] = pushed(finished.pushes, code)
    assert status == "down"
    assert message.startswith(f"{code}: {why}")

    [event] = [event for event in finished.events if event["tags"].get("jurisdiction") == code]
    assert event["exception"]["values"][-1]["type"] == why.partition(":")[0]


def test_a_state_that_is_built_goes_live_with_the_federal_cycle(finished: Finished) -> None:
    weekly = finished.weekly

    assert f"published build {BUILD} of {WORKS} {CYCLE}\n" in finished.result.output
    assert weekly.live_gold()[WORKS] == BUILD
    assert markers.read_live(weekly.store, WORKS) == {CYCLE: BUILD}
    assert markers.read_live(weekly.store) == {CYCLE: BUILD}
    with psycopg.connect(weekly.conninfo) as conn:
        committees = conn.execute(
            "SELECT committee_id FROM gold.committee WHERE jurisdiction = ANY(%s) ORDER BY 1",
            ([WORKS, FAILS_AT_EXTRACT],),
        ).fetchall()
    # The new build's two, and the live build's one.
    assert committees == [("AA-1",), ("AA-2",), ("BB-1",)]
    for step in ("transformed", "loaded", "published"):
        assert markers.exists(step, weekly.store, cycle=CYCLE, build_id=BUILD, jurisdiction=WORKS)
    assert pushed(finished.pushes, WORKS) == [
        ("up", f"{WORKS}: published build {BUILD} of {CYCLE}")
    ]


def test_a_state_whose_joins_passed_their_check_goes_live_with_its_donors(
    finished: Finished,
) -> None:
    weekly = finished.weekly

    assert weekly.live_gold()[RESOLVED] == BUILD
    resolved = {
        code
        for code in WITH_LIVE_BUILD
        if markers.exists("resolved", weekly.store, cycle=CYCLE, build_id=BUILD, jurisdiction=code)
    }
    assert resolved == {RESOLVED, FAILS_AT_RESTAMP}
    with psycopg.connect(weekly.conninfo) as conn:
        split = conn.execute(
            "SELECT array_agg(jurisdiction ORDER BY jurisdiction) FROM gold.donor_jurisdiction"
            " WHERE donor_id IN"
            " (SELECT donor_id FROM app.crosswalk WHERE contributor_key = ANY(%s))"
            " GROUP BY donor_id ORDER BY 1",
            ([key_of(person) for person in PEOPLE],),
        ).fetchall()
    # One donor gave in both; the namesake and the newcomer are the state's own.
    assert split == [([RESOLVED],), ([RESOLVED],), ([RESOLVED, "US"],)]


def test_joined_donors_change_only_the_rows_every_jurisdiction_shares(finished: Finished) -> None:
    # What `compare-gold` says before the publish of docs/runbooks/massachusetts.md, *Donors*.
    with psycopg.connect(finished.weekly.conninfo) as conn:
        compared = compare(conn, "gold", "gold_prev")

    changed = {table.table for table in compared if not table.equal}
    assert changed == {"donor", "donor_top_recipient", "search_entity"}


def test_a_state_published_without_a_response_of_its_source_pushes_its_monitor_down(
    finished: Finished,
) -> None:
    assert finished.weekly.live_gold()[LACKS_A_RESPONSE] == BUILD
    assert pushed(finished.pushes, LACKS_A_RESPONSE) == [
        (
            "down",
            f"{LACKS_A_RESPONSE}: published build {BUILD} of {CYCLE},"
            " but 1 responses not kept: flags",
        )
    ]


def test_a_state_with_no_live_build_is_not_built(finished: Finished) -> None:
    assert f"{NOT_LIVE}: not live, so not built" in finished.result.output
    assert NOT_LIVE not in finished.weekly.live_gold()
    assert pushed(finished.pushes, NOT_LIVE) == []


def test_a_resume_with_nothing_left_to_do_reports_only_the_states_it_published(
    finished: Finished,
) -> None:
    result = finished.weekly.run()

    assert result.exit_code == 0, result.output
    assert "load: skipped, done already" in result.output
    assert {(code, status) for code, status, _ in finished.weekly.pushes} == {
        (WORKS, "up"),
        (RESOLVED, "up"),
        # Its extract was skipped, and its build still lacks the response.
        (LACKS_A_RESPONSE, "down"),
        ("weekly", "up"),
    }


def test_a_federal_failure_still_fails_the_run(federal_live: Snapshot, tmp_path: Path) -> None:
    with _weekly(federal_live, tmp_path, "weekly-federal") as weekly:
        partition = paths.silver_partition("contribution", CYCLE, BUILD)
        weekly.store.delete_prefix(partition + "/")

        result = weekly.run("--from", "load")

        assert result.exit_code == 1, result.output
        assert f"no silver contribution partition for build {BUILD} of {CYCLE}" in result.output
        assert pushed(weekly.pushes, "weekly") == [("down", "run: exited 1")]
        # Built, and not published: its monitor hears nothing, and its live build stays.
        assert pushed(weekly.pushes, WORKS) == []
        assert markers.read_live(weekly.store, WORKS) == {CYCLE: LIVE}
        assert weekly.snapshots == 0
