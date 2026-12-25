"""`fundlens compare-gold` on two loads of the fixture cycle from the same silver (state
foundation spec §3.4): `gold` the first, `gold_build` the second."""

from collections.abc import Iterator
from pathlib import Path
from typing import get_args

import psycopg
import pytest
from typer.testing import CliRunner, Result

from fundlens import cli
from fundlens.load.gold import GoldTable
from fundlens.publish import gold as gold_publish
from fundlens.settings import get_settings
from tests.integration.conftest import Snapshot, build_snapshot, point_cli_at, scratch_database
from tests.integration.test_load import load
from tests.integration.test_resolve import MEMORY_LIMIT

# Every gold table but `meta`, which holds a build's own record.
COMPARED = sorted(set(get_args(GoldTable)) - {"meta"})


@pytest.fixture(scope="module")
def two_loads(
    resolved_snapshot: Snapshot,
    migrated_template: str,
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[Snapshot]:
    """The resolved fixture loaded, swapped in as `gold`, and loaded again into `gold_build`."""

    def steps(env: pytest.MonkeyPatch) -> None:
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        first = load()
        assert first.exit_code == 0, first.output
        with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
            gold_publish.swap(conn)
        second = load()
        assert second.exit_code == 0, second.output

    yield from build_snapshot(
        "compare-gold",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=resolved_snapshot,
    )


@pytest.fixture
def schemas(two_loads: Snapshot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[str]:
    """A copy of `two_loads`'s database, which the test may change, with the CLI pointed at it;
    its conninfo. The command reads Postgres alone, so no bucket or `DATA_DIR` is copied."""
    with scratch_database(template=two_loads.database) as conninfo:
        point_cli_at(monkeypatch, conninfo=conninfo, data_dir=tmp_path)
        yield conninfo
        get_settings.cache_clear()


def compare(*args: str) -> Result:
    return CliRunner().invoke(cli.app, ["compare-gold", *args])


def execute(conninfo: str, *statements: str) -> None:
    with psycopg.connect(conninfo) as conn:
        for statement in statements:
            conn.execute(statement.encode())


def lines(result: Result) -> dict[str, str]:
    """The command's report, by table."""
    return dict(line.split(": ", 1) for line in result.stdout.splitlines())


def test_two_loads_of_the_same_silver_compare_equal_table_by_table(schemas: str) -> None:
    result = compare()

    assert result.exit_code == 0, result.output
    assert lines(result) == {table: "equal" for table in COMPARED}


def test_a_changed_amount_names_its_table_and_fails(schemas: str) -> None:
    execute(
        schemas,
        "UPDATE gold_build.cycle SET total_amount = total_amount + 1 WHERE cycle = 2024",
    )

    result = compare()

    assert result.exit_code == 1, result.output
    assert lines(result) == {table: "equal" for table in COMPARED} | {
        "cycle": "1 rows only in gold_build, 1 only in gold"
    }


def test_an_added_column_and_a_states_row_are_not_differences(schemas: str) -> None:
    execute(
        schemas,
        # `gold` as one loaded before the column existed.
        "ALTER TABLE gold.cycle DROP COLUMN jurisdiction",
        "INSERT INTO gold_build.cycle (cycle, race_count, contribution_count, total_amount,"
        " jurisdiction) VALUES (2024, 1, 1, 1.00, 'MA')",
    )

    result = compare()

    assert result.exit_code == 0, result.output
    assert lines(result)["cycle"] == "equal (not compared: jurisdiction, only in gold_build)"


def test_a_row_of_a_states_id_is_not_a_difference(schemas: str) -> None:
    # A table keyed by a race, candidate or committee id has no jurisdiction column: the id says.
    execute(
        schemas,
        "INSERT INTO gold_build.race_candidate (race_id, candidate_id, total_individual,"
        " total_committee, total_jfc_transfers, self_funding, ie_support, ie_oppose,"
        " communication_cost_support, communication_cost_oppose, party_coordinated)"
        " VALUES ('MA-2024-H-01', 'MA-1', 1, 0, 0, 0, 0, 0, 0, 0, 0)",
    )

    result = compare()

    assert result.exit_code == 0, result.output
    assert lines(result)["race_candidate"] == "equal"


def test_a_row_of_no_jurisdiction_is_still_compared(schemas: str) -> None:
    for schema in ("gold", "gold_build"):
        execute(
            schemas,
            f"ALTER TABLE {schema}.cycle DROP CONSTRAINT cycle_pkey",
            f"ALTER TABLE {schema}.cycle ALTER COLUMN jurisdiction DROP NOT NULL",
            f"UPDATE {schema}.cycle SET jurisdiction = NULL",
        )
    execute(schemas, "UPDATE gold_build.cycle SET total_amount = total_amount + 1")

    result = compare()

    assert result.exit_code == 1, result.output
    assert lines(result)["cycle"] == "1 rows only in gold_build, 1 only in gold"


def test_a_table_only_one_schema_has_is_named_and_fails(schemas: str) -> None:
    execute(
        schemas,
        "DROP TABLE gold_build.race",
        "CREATE TABLE gold_build.donor_jurisdiction (donor_id bigint)",
    )

    result = compare()

    assert result.exit_code == 1, result.output
    report = lines(result)
    assert report["race"] == "only in gold"
    assert report["donor_jurisdiction"] == "only in gold_build"


def test_other_schemas_are_compared_when_named(schemas: str) -> None:
    execute(
        schemas,
        # The first swap left an empty `gold_prev`.
        "DROP SCHEMA gold_prev",
        "ALTER SCHEMA gold RENAME TO gold_prev",
        "ALTER SCHEMA gold_build RENAME TO gold",
        "DELETE FROM gold.meta",
    )

    result = compare("--schema", "gold_prev")

    assert result.exit_code == 0, result.output
    assert lines(result) == {table: "equal" for table in COMPARED}


@pytest.mark.parametrize(
    "emptied",
    [
        pytest.param(("DROP SCHEMA gold_build CASCADE",), id="no schema"),
        pytest.param(
            (
                "DROP SCHEMA gold_build CASCADE",
                "CREATE SCHEMA gold_build",
                "CREATE TABLE gold_build.meta (build_id text)",
            ),
            id="meta alone",
        ),
    ],
)
def test_a_schema_with_nothing_to_compare_is_refused(
    schemas: str, emptied: tuple[str, ...]
) -> None:
    execute(schemas, *emptied)

    result = compare()

    assert result.exit_code == 1, result.output
    assert result.stdout == ""
    assert "no tables to compare in schema gold_build" in result.stderr
