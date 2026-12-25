"""A state's build loaded and published beside the federal fixture cycle (state foundation spec
§3.1, §3.4, NEU-3121): `load` and `publish --jurisdiction`, the live-build manifest and
`compare-gold`, against a small fake state `XX` with no model for most silver tables."""

from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import psycopg
import pytest
from psycopg.rows import dict_row
from typer.testing import CliRunner, Result

from fundlens import cli, markers, paths, states
from fundlens.paths import SilverTable
from fundlens.r2 import R2
from fundlens.settings import get_settings
from fundlens.transform.state import canonical_columns
from tests.integration.conftest import (
    REPO_ROOT,
    Snapshot,
    build_snapshot,
    point_cli_at,
    restore,
    scratch_database,
)
from tests.integration.test_load import load
from tests.integration.test_resolve import MEMORY_LIMIT
from tests.integration.test_transform import BUILD

STATE_BUILD = "20261224T030000Z"
RACE = "XX-2024-H-01"
COMMON: dict[str, Any] = {"cycle": 2024, "source": "xx", "jurisdiction": "XX"}


def state_rows(organization_key: str) -> dict[SilverTable, list[dict[str, Any]]]:
    """`XX`'s 2024: one candidate and their committee in one race, two people's gifts, and an
    organization the federal fixture lists too, under a spelling of the state's own with far more
    money."""
    gift: dict[str, Any] = COMMON | {
        "recipient_committee_id": "XX-1",
        "candidate_id": "XX-1",
        "entity_type": "IND",
        "is_self_funding": False,
        "is_other_line": False,
        "is_non_contribution_account": False,
        "date": date(2024, 5, 1),
    }
    return {
        "committee": [
            COMMON
            | {
                "committee_id": "XX-1",
                "name": "FRIENDS OF QUIMBY",
                "candidate_id": "XX-1",
                "designation": "P",
                "type": "H",
                "is_conduit": False,
            }
        ],
        "candidate": [
            COMMON
            | {
                "candidate_id": "XX-1",
                "name": "QUIMBY, JOE",
                "office": "H",
                "state": "XX",
                "district": "01",
                "race_id": RACE,
                "principal_committee_id": "XX-1",
            }
        ],
        "race": [
            {
                "race_id": RACE,
                "cycle": 2024,
                "jurisdiction": "XX",
                "office": "H",
                "state": "XX",
                "district": "01",
                "is_special": False,
                "slug": "xx/2024/house/01",
            }
        ],
        "contribution": [
            gift | {"source_record_id": 1, "contributor_key": "XX KEY 1", "amount": Decimal(400)},
            gift | {"source_record_id": 2, "contributor_key": "XX KEY 2", "amount": Decimal(600)},
        ],
        "organization_receipt": [
            COMMON
            | {
                "source_record_id": 3,
                "recipient_committee_id": "XX-1",
                "organization_key": organization_key,
                "organization_name": "THE STATE'S SPELLING",
                "amount": Decimal(10_000_000),
                "is_other_line": False,
                "is_non_contribution_account": False,
                "is_returned_cost": False,
                "date": date(2024, 5, 1),
            }
        ],
    }


def put_state_build(
    store: R2,
    tables: Mapping[SilverTable, Sequence[Mapping[str, Any]]],
    work: Path,
    *,
    build_id: str = STATE_BUILD,
) -> None:
    """`XX`'s silver partitions of 2024 under the canonical columns, and their `transformed`
    marker, as `transform --jurisdiction XX` leaves them."""
    with duckdb.connect() as con:
        for table, rows in tables.items():
            columns = canonical_columns(REPO_ROOT / "docs" / "dataset", table)
            con.execute(
                f"CREATE TABLE {table} ({', '.join(f'"{name}" {kind}' for name, kind in columns)})"
            )
            for row in rows:
                names = ", ".join(f'"{name}"' for name in row)
                marks = ", ".join("?" for _ in row)
                con.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", list(row.values()))
            part = work / f"{table}.parquet"
            con.execute(f"COPY {table} TO '{part}' (FORMAT parquet)")
            key = f"{paths.silver_partition(table, 2024, build_id, 'XX')}/{paths.part(0)}"
            store.put(key, part.read_bytes())
    now = paths.parse_build_id(build_id)
    markers.write(
        "transformed",
        store,
        cycle=2024,
        build_id=build_id,
        started_at=now,
        finished_at=now,
        row_counts={table: len(rows) for table, rows in tables.items()},
        jurisdiction="XX",
    )


def cli_run(*args: str) -> Result:
    return CliRunner().invoke(cli.app, list(args))


def load_state(build_id: str = STATE_BUILD) -> Result:
    return cli_run("load", "--jurisdiction", "XX", "--cycle", "2024", "--build-id", build_id)


def publish(*args: str) -> None:
    result = cli_run("publish", *args)
    assert result.exit_code == 0, result.output


def rows(conninfo: str, query: str) -> list[dict[str, Any]]:
    with psycopg.connect(conninfo) as conn:
        return conn.cursor(row_factory=dict_row).execute(query.encode()).fetchall()


def _no_inputs(con: duckdb.DuckDBPyConnection, inputs: states.Inputs) -> None:
    raise AssertionError("nothing here transforms the state")


def register_state(env: pytest.MonkeyPatch) -> None:
    env.setitem(states.STATES, "XX", states.State("XX", register=_no_inputs))


@pytest.fixture(scope="module")
def staged_state(
    resolved_snapshot: Snapshot,
    migrated_template: str,
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[Snapshot]:
    """The resolved federal fixture loaded and published, then `XX`'s build loaded into
    `gold_build`."""

    def steps(env: pytest.MonkeyPatch) -> None:
        register_state(env)
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        first = load()
        assert first.exit_code == 0, first.output
        publish("--cycle", "2024")
        [listed] = rows(
            get_settings().database_url,
            "SELECT organization_key FROM gold.committee_top_organization"
            " ORDER BY committee_id, rank LIMIT 1",
        )
        store = R2.from_settings(get_settings())
        put_state_build(
            store,
            state_rows(listed["organization_key"]),
            tmp_path_factory.mktemp("state-silver"),
        )
        state = load_state()
        assert state.exit_code == 0, state.output

    yield from build_snapshot(
        "state-gold",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=resolved_snapshot,
    )


@pytest.fixture
def staged_db(
    staged_state: Snapshot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[str]:
    """A copy of `staged_state`'s database alone, for a test that reads Postgres and no more, with
    the CLI pointed at it and `XX` registered; its conninfo."""
    with scratch_database(template=staged_state.database) as conninfo:
        register_state(monkeypatch)
        point_cli_at(monkeypatch, conninfo=conninfo, data_dir=tmp_path)
        yield conninfo
        get_settings.cache_clear()


@pytest.fixture
def staged(
    staged_state: Snapshot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, store: R2
) -> Iterator[str]:
    """A copy of all of `staged_state`, bucket and `DATA_DIR` too, for a test that changes it;
    its database's conninfo."""
    with scratch_database(template=staged_state.database) as conninfo:
        register_state(monkeypatch)
        point_cli_at(monkeypatch, conninfo=conninfo, data_dir=tmp_path / "data")
        restore(staged_state, store=store, data_dir=tmp_path / "data", conninfo=conninfo)
        monkeypatch.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        yield conninfo
        get_settings.cache_clear()


def test_every_federal_table_equals_a_build_without_the_state(staged_db: str) -> None:
    result = cli_run("compare-gold")

    assert result.exit_code == 0, result.output


def test_the_state_has_its_own_rows_beside_the_federal_ones(staged_db: str) -> None:
    cycle = rows(staged_db, "SELECT * FROM gold_build.cycle WHERE jurisdiction = 'XX'")
    assert cycle == [
        {
            "jurisdiction": "XX",
            "cycle": 2024,
            "race_count": 1,
            "contribution_count": 2,
            "total_amount": Decimal("1000.00"),
        }
    ]
    for table, id_column in (("race", "race_id"), ("candidate", "candidate_id")):
        assert rows(
            staged_db, f"SELECT DISTINCT jurisdiction FROM gold_build.{table} ORDER BY 1"
        ) == [
            {"jurisdiction": "US"},
            {"jurisdiction": "XX"},
        ], id_column
    # Its gifts have no donor, which leaves federal donor counts as they were.
    assert rows(
        staged_db,
        "SELECT contributor_count, total_individual FROM gold_build.candidate_cycle"
        " WHERE candidate_id = 'XX-1'",
    ) == [{"contributor_count": None, "total_individual": Decimal("1000.00")}]
    assert rows(
        staged_db,
        "SELECT DISTINCT jurisdiction FROM gold_build.search_entity"
        " WHERE id IN ('XX-1', 'XX-2024-H-01')",
    ) == [{"jurisdiction": "XX"}]
    [meta] = rows(staged_db, "SELECT cycles, jurisdictions FROM gold_build.meta")
    assert meta["cycles"]["2024"]["build_id"] == BUILD
    assert meta["jurisdictions"] == {"XX": {"2024": {"build_id": STATE_BUILD, "source_dates": {}}}}


def test_a_published_state_stays_in_the_next_federal_load_until_rolled_back(
    staged: str, store: R2
) -> None:
    publish("--jurisdiction", "XX", "--cycle", "2024")

    assert markers.read_live(store) == {2024: BUILD}
    assert markers.read_live(store, "XX") == {2024: STATE_BUILD}
    assert markers.exists("published", store, cycle=2024, build_id=STATE_BUILD, jurisdiction="XX")

    again = load()

    assert again.exit_code == 0, again.output
    [meta] = rows(staged, "SELECT jurisdictions FROM gold_build.meta")
    assert meta["jurisdictions"]["XX"]["2024"]["build_id"] == STATE_BUILD

    publish("--rollback")

    assert markers.read_live(store) == {2024: BUILD}
    assert markers.read_live(store, "XX") == {}


def test_publish_of_the_federal_cycle_refuses_a_staged_state_load(staged_db: str) -> None:
    result = cli_run("publish", "--cycle", "2024")

    assert result.exit_code == 1, result.output
    assert f"gold_build holds build {STATE_BUILD}" in result.output


def test_a_table_the_marker_names_but_r2_lacks_fails_the_load(staged: str, store: R2) -> None:
    store.delete_prefix(paths.silver_partition("contribution", 2024, STATE_BUILD, "XX") + "/")

    result = load_state()

    assert result.exit_code == 1, result.output
    assert (
        f"no silver contribution partition for build {STATE_BUILD} of XX 2024:"
        f" run `fundlens transform --jurisdiction XX --cycle 2024 --build-id {STATE_BUILD}`"
    ) in result.output


def test_a_state_does_not_load_before_a_federal_build_is_live(
    cli_env: Path, store: R2, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    register_state(monkeypatch)
    put_state_build(store, {"race": state_rows("X")["race"]}, tmp_path)

    result = load_state()

    assert result.exit_code == 1, result.output
    assert "no federal build is live" in result.output
