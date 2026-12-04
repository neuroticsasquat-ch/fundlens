"""Every row of the Prefect deployments table runs a command this app has (deploy hardening §4.7).

A typo in a row's arguments would otherwise be a usage error (exit 2) at its first scheduled run,
and a typo in its deadman variable a monitor nobody pushes. The table is loaded by its path: the
app's environment has no Prefect, and the table imports only the standard library so that it can
be. Ported from backlotter's `tests/unit/test_orchestration_deployments.py`.
"""

import dataclasses
import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from typer.main import get_group

from fundlens.cli import app
from fundlens.settings import Settings

TABLE = Path(__file__).parents[2] / "orchestration" / "flows" / "deployments.py"


def _load_table() -> ModuleType:
    spec = importlib.util.spec_from_file_location("orchestration_deployments", TABLE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # A dataclass resolves its module through sys.modules while it is being built.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


table = _load_table()
ROWS = table.DEPLOYMENTS
COMMANDS = get_group(app).commands
ALIASES = {field.alias for field in Settings.model_fields.values() if field.alias}


def problems(row: Any) -> list[str]:
    """What is wrong with `row` as a command of `fundlens.cli.app`. Empty: nothing."""
    name, *rest = row.args or ("",)
    command = COMMANDS.get(name)
    if command is None:
        return [f"{name!r} is not a fundlens command"]
    found: list[str] = []
    options = {opt for param in command.params for opt in param.opts if opt.startswith("-")}
    for arg in rest:
        if arg.startswith("-") and arg.split("=", 1)[0] not in options:
            found.append(f"{arg!r} is not an option of `fundlens {name}`")
    # `run` pushes the weekly monitor only with it: without it, a scheduled run is silent.
    if "--scheduled" not in rest:
        found.append("--scheduled is not among the arguments")
    if row.deadman_env not in ALIASES:
        found.append(f"{row.deadman_env!r} is not a Settings alias")
    return found


def test_the_table_has_the_weekly_row() -> None:
    assert [row.flow for row in ROWS] == ["fundlens-weekly"]


@pytest.mark.parametrize("row", ROWS, ids=lambda row: row.flow)
def test_a_row_runs_a_fundlens_command_with_its_options_and_a_settings_deadman(row: Any) -> None:
    assert problems(row) == []


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"args": ("runn", "--scheduled", "--dataset")}, "'runn' is not a fundlens command"),
        (
            {"args": ("run", "--scheduled", "--datasets")},
            "'--datasets' is not an option of `fundlens run`",
        ),
        ({"args": ("run", "--dataset")}, "--scheduled is not among the arguments"),
        ({"deadman_env": "KUMA_PUSH_WEKLY"}, "'KUMA_PUSH_WEKLY' is not a Settings alias"),
    ],
    ids=["not-a-command", "not-an-option", "not-scheduled", "not-an-alias"],
)
def test_the_check_catches_a_wrong_row(change: dict[str, Any], problem: str) -> None:
    row = dataclasses.replace(ROWS[0], **change)

    assert problems(row) == [problem]
