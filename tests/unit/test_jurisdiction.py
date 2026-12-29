"""`--jurisdiction` on the pipeline commands, and the mark every shared silver check carries
(state foundation spec §3.1, §3.3, NEU-3119)."""

from pathlib import Path
from typing import get_args

import duckdb
import pytest
from typer.testing import CliRunner, Result

from fundlens import cli, states
from fundlens.paths import SilverTable
from fundlens.settings import get_settings
from fundlens.transform.runner import check_kind, silver_checks

SQL = Path(__file__).resolve().parents[2] / "sql"
# Each command that takes `--jurisdiction`, with the options it needs to get past its parsing.
COMMANDS = {
    "extract": ["--cycle", "2024"],
    "seats": ["--cycle", "2024"],
    "transform": ["--cycle", "2024"],
    "resolve": [],
    "validate": ["--cycle", "2024"],
    "load": ["--cycle", "2024"],
    "publish": ["--cycle", "2024"],
    "run": [],
}


def _no_inputs(con: duckdb.DuckDBPyConnection, inputs: states.Inputs) -> None:
    raise AssertionError("a command that takes no state ran one")


@pytest.fixture(autouse=True)
def quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    def leave_logging_alone(level: str) -> None:
        # The callback reconfigures the root logger, which would outlive the test.
        pass

    monkeypatch.setattr(cli, "configure_logging", leave_logging_alone)


@pytest.fixture
def fake_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        states.STATES,
        "XX",
        states.State("XX", name="Examplia", register=_no_inputs, kinds=frozenset()),
    )


def invoke(command: str, jurisdiction: str) -> Result:
    args = [command, *COMMANDS[command], "--jurisdiction", jurisdiction]
    # Wide, so the usage error's box does not wrap the message the test reads.
    return CliRunner().invoke(cli.app, args, env={"COLUMNS": "200"})


@pytest.mark.parametrize("command", COMMANDS)
def test_a_jurisdiction_with_no_package_is_refused_by_name(command: str, fake_state: None) -> None:
    result = invoke(command, "ZZ")

    assert result.exit_code == 2, result.output
    assert "'ZZ' has no package; known: US, MA, XX" in result.output


# The commands with a state step: the rest still refuse one. `resolve` has its own refusal below.
STATE_COMMANDS = {"seats", "transform", "resolve", "validate", "load", "publish"}


@pytest.mark.parametrize("command", [name for name in COMMANDS if name not in STATE_COMMANDS])
def test_a_command_with_no_state_step_refuses_a_state(command: str, fake_state: None) -> None:
    result = invoke(command, "XX")

    assert result.exit_code == 2, result.output
    assert f"`{command}` does not run for XX yet" in result.output


@pytest.mark.parametrize(
    ("args", "refusal"),
    [
        (["--jurisdiction", "XX"], "`resolve` runs for XX only with --trial"),
        (["--trial"], "--trial needs a state's --jurisdiction"),
        (["--jurisdiction", "XX", "--trial", "--full"], "give --trial or --full, not both"),
        (["--jurisdiction", "XX", "--trial", "--cycle", "2023"], "cycle 2023 is not an even year"),
    ],
)
def test_a_state_is_resolved_only_as_a_trial_and_only_a_state_is(
    args: list[str], refusal: str, fake_state: None
) -> None:
    result = CliRunner().invoke(cli.app, ["resolve", *args], env={"COLUMNS": "200"})

    assert result.exit_code == 2, result.output
    assert refusal in result.output


def test_a_state_threshold_under_the_match_threshold_is_refused(
    monkeypatch: pytest.MonkeyPatch, fake_state: None
) -> None:
    monkeypatch.setenv("RESOLVE_STATE_THRESHOLD", "0.5")
    get_settings.cache_clear()
    try:
        result = CliRunner().invoke(
            cli.app,
            ["resolve", "--jurisdiction", "XX", "--trial", "--cycle", "2024"],
            env={"COLUMNS": "200"},
        )
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()

    assert result.exit_code == 2, result.output
    assert "must be at least the match threshold, 0.9" in result.output


@pytest.mark.parametrize(
    ("args", "refusal"),
    [
        (["--seed", "2"], "--seed needs a state's --jurisdiction"),
        (["--export", "/tmp/none.csv"], "--export needs a state's --jurisdiction"),
        (["--answers", "/tmp/none.csv"], "--answers needs a state's --jurisdiction"),
        (["--jurisdiction", "XX", "--clusters"], "--clusters is for US only"),
        (["--jurisdiction", "XX", "--top", "5"], "--top is for US only"),
        (["--jurisdiction", "XX", "--model-version", "v"], "--model-version is for US only"),
        (["--jurisdiction", "XX", "--answers", "/no/such.csv"], "no such file"),
        (["--jurisdiction", "XX", "--export", "/no/such.csv"], "its directory does not exist"),
        (["--jurisdiction", "XX", "--export", "/"], "the file exists, and may hold answers"),
        (
            ["--jurisdiction", "XX", "--export", "/tmp/a.csv", "--answers", "/tmp/b.csv"],
            "give --export or --answers, not both",
        ),
    ],
)
def test_validate_takes_a_states_options_for_a_state_and_dimes_for_us(
    args: list[str], refusal: str, fake_state: None
) -> None:
    result = CliRunner().invoke(
        cli.app, ["validate", "--cycle", "2024", *args], env={"COLUMNS": "200"}
    )

    assert result.exit_code == 2, result.output
    assert refusal in result.output


def test_a_rollback_takes_no_state(fake_state: None) -> None:
    result = CliRunner().invoke(
        cli.app, ["publish", "--rollback", "--jurisdiction", "XX"], env={"COLUMNS": "200"}
    )

    assert result.exit_code == 2, result.output
    assert "--rollback takes no --jurisdiction" in result.output


def test_a_state_is_two_capital_letters_other_than_us() -> None:
    for code in ("US", "ma", "MASS"):
        with pytest.raises(ValueError):
            states.State(code, name="Examplia", register=_no_inputs, kinds=frozenset())


def test_every_shared_silver_check_is_marked_schema_or_federal() -> None:
    marked = {path.name: check_kind(path) for path in (SQL / "checks").glob("silver_*.sql")}

    assert set(marked.values()) == {"schema", "federal"}


def test_every_silver_tables_key_check_is_a_schema_check() -> None:
    kinds = {
        path.name: check_kind(path)
        for table in get_args(SilverTable)
        for path in (SQL / "checks").glob(f"silver_{table}_key.sql")
    }

    assert kinds
    assert set(kinds.values()) == {"schema"}, kinds


def test_an_unmarked_check_is_refused(tmp_path: Path) -> None:
    (tmp_path / "checks").mkdir()
    (tmp_path / "checks" / "silver_new.sql").write_text("-- A new rule.\nSELECT 1 WHERE false;\n")

    # For every jurisdiction, `US` too, which runs both kinds: an unmarked check never ships.
    for jurisdiction in ("US", "XX"):
        with pytest.raises(ValueError, match="silver_new.sql"):
            silver_checks(tmp_path, jurisdiction)


def test_a_state_runs_the_schema_checks_and_its_own_and_federal_runs_every_shared_one(
    tmp_path: Path,
) -> None:
    for name, kind in (("silver_a.sql", "schema"), ("silver_b.sql", "federal")):
        (tmp_path / "checks").mkdir(exist_ok=True)
        (tmp_path / "checks" / name).write_text(f"-- check: {kind}\nSELECT 1 WHERE false;\n")
    (tmp_path / "checks" / "xx").mkdir()
    (tmp_path / "checks" / "xx" / "silver_c.sql").write_text("SELECT 1 WHERE false;\n")

    assert [path.name for path in silver_checks(tmp_path, "US")] == ["silver_a.sql", "silver_b.sql"]
    assert [path.name for path in silver_checks(tmp_path, "XX")] == ["silver_a.sql", "silver_c.sql"]
