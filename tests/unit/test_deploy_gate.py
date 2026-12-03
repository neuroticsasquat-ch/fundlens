"""The deploy gate against a `/proc` tree built for each case (deploy hardening spec §4.3)."""

import ast
import logging
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from fundlens import deploy_gate
from fundlens.deploy_gate import HEALTH_PROBE_ARGV, Process, check, list_processes

PASS_LINE = "nothing is running in the worker; the deploy may proceed"

GATE_PID = 90

TINI = ("tini", "-g", "--", "/app/scripts/fundlens-worker.sh", "fundlens-jobs")
# As the kernel shows a console script: the interpreter of its shebang line, then the script.
WORKER = (
    "/opt/prefect-venv/bin/python",
    "/opt/prefect-venv/bin/prefect",
    "worker",
    "start",
    "--pool",
    "fundlens-jobs",
    "--type",
    "process",
    "--with-healthcheck",
)
GATE = ("python", "-m", "fundlens.deploy_gate")

FLOW_RUN = ("/opt/prefect-venv/bin/python", "-m", "prefect.engine")
WEEKLY = ("/usr/local/bin/python", "/usr/local/bin/fundlens", "run", "--scheduled", "--dataset")
HAND_LOAD = ("/usr/local/bin/python", "/usr/local/bin/fundlens", "load", "--cycle", "2024")
ALEMBIC = ("/usr/local/bin/python", "/usr/local/bin/alembic", "upgrade", "head")

# pid -> (parent pid, argument list). `None` for an argument list makes `cmdline` unreadable.
Table = dict[int, tuple[int, Sequence[str] | None]]

# `docker exec` starts a process with no parent inside the container: its PPid reads 0.
IDLE: Table = {1: (0, TINI), 7: (1, WORKER), GATE_PID: (0, GATE)}


def proc_tree(root: Path, table: Table) -> Path:
    """Write `table` under `root` as the kernel lays `/proc` out, and return `root`."""
    for pid, (parent, argv) in table.items():
        entry = root / str(pid)
        entry.mkdir()
        (entry / "status").write_text(f"Name:\tx\nPid:\t{pid}\nPPid:\t{parent}\n")
        if argv is None:
            # Reading a directory fails for every user, root included.
            (entry / "cmdline").mkdir()
        else:
            (entry / "cmdline").write_bytes(b"".join(arg.encode() + b"\0" for arg in argv))
    # What else `/proc` holds, which is not a process.
    (root / "meminfo").write_text("MemTotal: 1 kB\n")
    (root / "self").mkdir()
    (root / "sys").mkdir()
    return root


def messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records]


@pytest.fixture(autouse=True)
def _capture_the_gate(caplog: pytest.LogCaptureFixture) -> None:  # pyright: ignore[reportUnusedFunction]
    caplog.set_level(logging.INFO, logger=deploy_gate.__name__)


def test_an_idle_worker_passes(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    assert check(proc_tree(tmp_path, IDLE), GATE_PID) == 0

    assert messages(caplog) == [PASS_LINE]


def test_a_flow_run_and_its_command_are_both_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    tree = proc_tree(tmp_path, IDLE | {31: (7, FLOW_RUN), 32: (31, WEEKLY)})

    assert check(tree, GATE_PID) == 1

    assert messages(caplog) == [
        "deploy refused: pid 31 is running: /opt/prefect-venv/bin/python -m prefect.engine",
        "deploy refused: pid 32 is running: "
        "/usr/local/bin/python /usr/local/bin/fundlens run --scheduled --dataset",
    ]


@pytest.mark.parametrize(
    ("argv", "shown"),
    [
        pytest.param(HAND_LOAD, " ".join(HAND_LOAD), id="a hand fundlens load"),
        pytest.param(ALEMBIC, " ".join(ALEMBIC), id="alembic upgrade head"),
        pytest.param(("bash",), "bash", id="an open shell"),
        pytest.param(("python", "-"), "python -", id="a measurement script on stdin"),
        pytest.param(None, deploy_gate.UNREADABLE, id="an unreadable cmdline"),
        pytest.param(
            (*HEALTH_PROBE_ARGV[:2], "import time; time.sleep(3600)"),
            "python -c import time; time.sleep(3600)",
            id="a python -c that is not the probe",
        ),
        pytest.param(
            (*HEALTH_PROBE_ARGV, "extra"),
            " ".join((*HEALTH_PROBE_ARGV, "extra"))[:200],
            id="the probe with one more argument",
        ),
        pytest.param(
            (*HEALTH_PROBE_ARGV, ""),
            " ".join((*HEALTH_PROBE_ARGV, ""))[:200],
            id="the probe with one more argument, an empty one",
        ),
        pytest.param(("",), "", id="a single empty argument, which is not a zombie"),
        pytest.param(
            (*WORKER[:2], "deployment", "run", "fundlens-weekly/scheduled"),
            "/opt/prefect-venv/bin/python /opt/prefect-venv/bin/prefect deployment run "
            "fundlens-weekly/scheduled",
            id="a prefect command that is not the worker",
        ),
    ],
)
def test_a_process_outside_the_allow_list_is_refused(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    argv: Sequence[str] | None,
    shown: str,
) -> None:
    tree = proc_tree(tmp_path, IDLE | {55: (0, argv)})

    assert check(tree, GATE_PID) == 1

    assert messages(caplog) == [f"deploy refused: pid 55 is running: {shown}"]


@pytest.mark.parametrize(
    "extra",
    [
        pytest.param({55: (0, HEALTH_PROBE_ARGV)}, id="a health probe"),
        pytest.param({55: (1, ())}, id="a zombie"),
        pytest.param(
            {7: (1, WORKER[1:])}, id="the worker without an interpreter ahead of its script"
        ),
        pytest.param(
            {
                60: (0, ("sh", "-c", "python -m fundlens.deploy_gate")),
                61: (60, ("timeout", "30", "python", "-m", "fundlens.deploy_gate")),
                GATE_PID: (61, GATE),
            },
            id="the gate's own ancestors",
        ),
    ],
)
def test_a_process_on_the_allow_list_passes(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, extra: Table
) -> None:
    assert check(proc_tree(tmp_path, IDLE | extra), GATE_PID) == 0

    assert messages(caplog) == [PASS_LINE]


def test_process_one_is_allowed_whatever_it_is(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Localdev's `app` container: `sleep infinity` as process 1, and no worker.
    tree = proc_tree(tmp_path, {1: (0, ("sleep", "infinity")), GATE_PID: (0, GATE)})

    assert check(tree, GATE_PID) == 0

    assert messages(caplog) == [PASS_LINE]


def test_another_gate_that_is_not_an_ancestor_is_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Only this process's lineage is allowed, not the command's name.
    tree = proc_tree(tmp_path, IDLE | {70: (0, ("sh",)), 71: (70, GATE)})

    assert check(tree, GATE_PID) == 1

    assert messages(caplog) == [
        "deploy refused: pid 70 is running: sh",
        "deploy refused: pid 71 is running: python -m fundlens.deploy_gate",
    ]


def test_a_refusal_names_the_pid_and_the_first_200_characters_of_the_command(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    argv = ("python", "-c", "x = 1; " * 60)
    command = " ".join(argv)
    assert len(command) > 200

    assert check(proc_tree(tmp_path, IDLE | {4242: (0, argv)}), GATE_PID) == 1

    assert messages(caplog) == [f"deploy refused: pid 4242 is running: {command[:200]}"]


def test_the_listing_reads_each_numeric_entry_in_pid_order(tmp_path: Path) -> None:
    table: Table = {10: (1, ("b", "two words")), 9: (1, None), 1: (0, ()), 2: (1, ("a",))}
    tree = proc_tree(tmp_path, table)
    (tree / "9" / "status").unlink()

    assert list_processes(tree) == [
        Process(pid=1, parent=0, argv=()),
        Process(pid=2, parent=1, argv=("a",)),
        Process(pid=9, parent=None, argv=None),
        Process(pid=10, parent=1, argv=("b", "two words")),
    ]


@pytest.mark.parametrize(
    "table",
    [
        pytest.param({}, id="an empty listing"),
        pytest.param({1: (0, TINI), 7: (1, WORKER)}, id="an idle worker's, without the gate"),
    ],
)
def test_a_listing_without_the_gate_itself_is_an_error_not_a_pass(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, table: Table
) -> None:
    with pytest.raises(RuntimeError, match=f"pid {GATE_PID}"):
        check(proc_tree(tmp_path, table), GATE_PID)

    assert messages(caplog) == []


def test_the_command_exits_with_what_it_printed() -> None:
    # `python -m fundlens.deploy_gate` itself, against the kernel's `/proc`. What runs beside
    # the suite decides which way it goes (the other xdist workers are live to it), so the
    # test holds the exit code to the lines, and the gate to never refusing itself.
    done = subprocess.run(
        [sys.executable, "-m", "fundlens.deploy_gate"], capture_output=True, text=True, check=False
    )

    lines = done.stderr.splitlines()
    assert done.stdout == ""
    if done.returncode == 0:
        assert lines == [PASS_LINE]
    else:
        assert done.returncode == 1
        assert lines
        assert all(line.startswith("deploy refused: pid ") for line in lines)
        assert not any("fundlens.deploy_gate" in line for line in lines)


def test_an_error_in_the_listing_is_a_traceback_and_a_non_zero_exit(tmp_path: Path) -> None:
    # `main` in a process of its own, pointed at a `/proc` that is not there: only a real
    # exit shows that the error is not swallowed into a pass.
    script = (
        "import sys; from pathlib import Path; from fundlens import deploy_gate; "
        "sys.exit(deploy_gate.main(Path(sys.argv[1])))"
    )

    done = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path / "no-such-proc")],
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode != 0
    assert "Traceback" in done.stderr
    assert "FileNotFoundError" in done.stderr
    assert PASS_LINE not in done.stderr + done.stdout


def test_the_module_imports_only_the_standard_library() -> None:
    source = Path(deploy_gate.__file__).read_text()
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import reaches into the package"
            assert node.module is not None
            imported.add(node.module.split(".")[0])

    assert imported, "the walk found no imports at all"
    assert imported <= sys.stdlib_module_names
