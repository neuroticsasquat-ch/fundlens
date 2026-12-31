"""`fundlens transform --jurisdiction <ST>` with a small fake state of one silver model, against
MinIO (state foundation spec §3.3, NEU-3119)."""

import logging
import re
import shutil
from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest
from typer.testing import CliRunner, Result

from fundlens import cli, markers, paths, states
from fundlens.r2 import R2
from fundlens.settings import get_settings
from fundlens.transform.runner import ChecksFailed, check_kind
from tests.integration.conftest import REPO_ROOT, leave_logging_alone

BUILD = "20261224T030000Z"
CHECKS = REPO_ROOT / "sql" / "checks"

# The one silver model of the fake state: `committee`, under the canonical columns.
COMMITTEE = """
CREATE TABLE committee AS
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    '{jurisdiction}-' || id AS committee_id,
    'xx' AS source,
    '{jurisdiction}' AS jurisdiction,
    name,
    NULL::VARCHAR AS treasurer,
    NULL::VARCHAR AS street,
    NULL::VARCHAR AS city,
    NULL::VARCHAR AS state,
    NULL::VARCHAR AS zip,
    NULL::VARCHAR AS designation,
    NULL::VARCHAR AS type,
    NULL::VARCHAR AS party,
    NULL::VARCHAR AS filing_frequency,
    NULL::VARCHAR AS org_type,
    NULL::VARCHAR AS connected_org,
    NULL::VARCHAR AS candidate_id,
    false AS is_conduit
FROM xx_filers;
"""
# A rule of the state's own.
OWN_CHECK = "SELECT committee_id FROM committee WHERE name IS NULL;\n"


def register(con: duckdb.DuckDBPyConnection, inputs: states.Inputs) -> None:
    """`xx_filers`, from the newest bronze file of the fake state's cycle."""
    keys = sorted(inputs.store.list_keys(paths.bronze_dir(inputs.cycle, "filers", "XX")))
    local = inputs.store.download_to(keys[-1], inputs.work / "filers.csv")
    con.execute(
        f"CREATE TABLE xx_filers AS SELECT * FROM read_csv('{local}', header = true,"
        " columns = {'id': 'VARCHAR', 'name': 'VARCHAR'})"
    )


@pytest.fixture
def xx(monkeypatch: pytest.MonkeyPatch, store: R2, tmp_path: Path) -> Iterator[None]:
    """The fake state `XX` registered, its SQL beside a copy of the shared checks, and the CLI
    pointed at both. No database: a state's transform reads none."""
    sql_dir = tmp_path / "sql"
    shutil.copytree(CHECKS, sql_dir / "checks")
    (sql_dir / "checks" / "xx").mkdir()
    (sql_dir / "checks" / "xx" / "silver_committee_named.sql").write_text(OWN_CHECK)
    (sql_dir / "silver" / "xx").mkdir(parents=True)
    (sql_dir / "silver" / "xx" / "01_committee.sql").write_text(COMMITTEE)
    monkeypatch.setitem(
        states.STATES,
        "XX",
        states.State("XX", name="Examplia", register=register, kinds=frozenset()),
    )
    monkeypatch.setattr(cli, "configure_logging", leave_logging_alone)
    monkeypatch.setenv("SQL_DIR", str(sql_dir))
    monkeypatch.setenv("DATASET_DOCS_DIR", str(REPO_ROOT / "docs" / "dataset"))
    monkeypatch.setenv("R2_BUCKET", store.bucket)
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("DUCKDB_MEMORY_LIMIT", "1GB")
    monkeypatch.setenv("DUCKDB_THREADS", "2")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def put_filers(store: R2, *rows: str) -> None:
    body = "\n".join(["id,name", *rows]) + "\n"
    key = f"{paths.bronze_dir(2024, 'filers', 'XX')}2026-12-24.csv"
    store.put(key, body.encode())


def transform() -> Result:
    args = ["transform", "--jurisdiction", "XX", "--cycle", "2024", "--build-id", BUILD]
    return CliRunner().invoke(cli.app, args)


def test_a_state_transforms_under_its_own_paths_and_runs_no_federal_check(
    xx: None, store: R2, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    put_filers(store, "15637,Friends of A. Person", "90001,Committee for B. Example")

    with caplog.at_level(logging.INFO, logger="fundlens.transform.runner"):
        result = transform()

    assert result.exit_code == 0, result.output
    assert "committee: 2 rows" in result.output
    shared = {path.name for path in CHECKS.glob("silver_*.sql") if check_kind(path) != "federal"}
    ran = {
        record.getMessage().removeprefix("silver check ")
        for record in caplog.records
        if record.getMessage().startswith("silver check ")
    }
    assert ran == shared | {"silver_committee_named.sql"}
    # Only the table the state has a model for is written, under its jurisdiction.
    part = f"{paths.silver_partition('committee', 2024, BUILD, 'XX')}/{paths.part(0)}"
    assert store.list_keys("silver/") == [part]
    marker = markers.read("transformed", store, cycle=2024, build_id=BUILD, jurisdiction="XX")
    assert marker is not None
    assert marker.row_counts == {"committee": 2}
    assert not markers.exists("transformed", store, cycle=2024, build_id=BUILD)
    local = store.download_to(part, tmp_path / "committee.parquet")
    with duckdb.connect() as con:
        rows = con.execute(
            "SELECT committee_id, jurisdiction FROM read_parquet(?, hive_partitioning = false)"
            " ORDER BY committee_id",
            [str(local)],
        ).fetchall()
    assert rows == [("XX-15637", "XX"), ("XX-90001", "XX")]


@pytest.mark.parametrize(
    ("rows", "check"),
    [
        (("1,Twice", "1,Twice"), "silver_committee_key.sql"),
        (("1,",), "silver_committee_named.sql"),
    ],
    ids=["a shared schema check", "the state's own check"],
)
def test_a_state_build_that_fails_a_check_uploads_nothing(
    xx: None, store: R2, rows: tuple[str, ...], check: str
) -> None:
    put_filers(store, *rows)

    result = transform()

    assert isinstance(result.exception, ChecksFailed), result.output
    assert check in str(result.exception)
    assert store.list_keys("silver/") == []
    assert not markers.exists("transformed", store, cycle=2024, build_id=BUILD, jurisdiction="XX")


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("    NULL::VARCHAR AS zip,\n", "", r"lacks \[\('zip', 'VARCHAR'\)\]"),
        ("CAST({cycle} AS INTEGER)", "CAST({cycle} AS BIGINT)", r"adds \[\('cycle', 'BIGINT'\)\]"),
    ],
    ids=["a missing column", "a mistyped column"],
)
def test_a_model_without_its_tables_canonical_columns_fails(
    xx: None, store: R2, tmp_path: Path, old: str, new: str, message: str
) -> None:
    assert old in COMMITTEE
    model = tmp_path / "sql" / "silver" / "xx" / "01_committee.sql"
    model.write_text(COMMITTEE.replace(old, new))
    put_filers(store, "1,Example")

    result = transform()

    assert isinstance(result.exception, ValueError), result.output
    assert re.search(message, str(result.exception))
    assert store.list_keys("silver/") == []


def test_a_state_transform_of_an_odd_year_is_a_usage_error(xx: None) -> None:
    result = CliRunner().invoke(
        cli.app, ["transform", "--jurisdiction", "XX", "--cycle", "2023", "--build-id", BUILD]
    )

    assert result.exit_code == 2, result.output
