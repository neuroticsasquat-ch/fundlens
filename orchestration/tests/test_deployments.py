"""The deployments table (deploy hardening spec §4.8)."""

import ast
import sys
from pathlib import Path

import pytest
from prefect.client.schemas.schedules import CronSchedule

from flows import deployments
from flows.deployments import BY_FLOW, DEPLOYMENTS


def test_the_table_is_the_one_weekly_row() -> None:
    [row] = DEPLOYMENTS

    assert row.name == "fundlens-weekly/scheduled"
    assert row.args == ("run", "--scheduled", "--dataset")
    assert (row.cron, row.timeout_seconds) == ("0 3 * * 0", 21600)
    assert row.deadman_env == "KUMA_PUSH_WEEKLY"
    assert row.tolerance_minutes == 30
    assert row.job == "weekly"


def test_the_weekly_row_is_active() -> None:
    # Spec §4.10: the cutover. Prefect schedules the weekly run; Coolify schedules nothing.
    assert [row.flow for row in DEPLOYMENTS if row.active] == ["fundlens-weekly"]


def test_every_flow_name_starts_with_fundlens() -> None:
    # The server is shared by every app on the box: the prefix is fundlens's namespace.
    assert all(row.flow.startswith("fundlens-") for row in DEPLOYMENTS)


def test_flow_names_are_unique() -> None:
    assert len(BY_FLOW) == len(DEPLOYMENTS)


def test_every_row_has_a_timeout() -> None:
    assert all(row.timeout_seconds > 0 for row in DEPLOYMENTS)


@pytest.mark.parametrize("row", DEPLOYMENTS, ids=lambda row: row.flow)
def test_every_rows_cron_parses(row: deployments.Deployment) -> None:
    assert CronSchedule(cron=row.cron, timezone="UTC").cron == row.cron


def test_every_row_is_on_the_one_pool() -> None:
    assert {row.pool for row in DEPLOYMENTS} == {"fundlens-jobs"}


def test_the_table_imports_only_the_standard_library() -> None:
    tree = ast.parse(Path(deployments.__file__).read_text())
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import is not the standard library"
            imported.add((node.module or "").split(".")[0])

    assert imported, "no imports found: the check read the wrong file"
    assert imported <= sys.stdlib_module_names, imported - sys.stdlib_module_names
