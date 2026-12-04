"""run_command: the weekly command's exit becomes the flow run's state (deploy hardening spec §4.7).

The stand-in command is this test run's interpreter running `-c`, behind `env` as a stand-in
wrapper: `env` execs its argument, as `opentelemetry-instrument` does, so the command's pid, exit
code and signals are the interpreter's. These tests run with no `/app` and no `fundlens` on the
flow's interpreter, so the module's wrapper, command and working directory are pointed at this
test run's own for every test here.
"""

import logging
import os
import shutil
import signal
import sys
import threading
import time
import uuid
from pathlib import Path

import httpx
import pytest
from prefect import flow
from prefect.client.orchestration import get_client
from prefect.client.schemas.filters import LogFilter, LogFilterFlowRunId
from prefect.client.schemas.objects import State, StateType
from prefect.logging.handlers import APILogWorker

from flows import command
from flows.command import argv_for, push_down, run_command

DEADMAN = "TEST_KUMA_PUSH_WEEKLY"
TOKEN = "s3cr3t-push-token"
URL = f"https://kuma.example/api/push/{TOKEN}"
ENVIRON = {**os.environ, DEADMAN: URL}
# Read before the autouse fixture patches them: these are what ships.
SHIPPED = (command.WRAPPER, command.FUNDLENS)


class FakePusher:
    def __init__(self) -> None:
        self.pushes: list[tuple[str, str]] = []

    def __call__(self, url: str, message: str) -> None:
        self.pushes.append((url, message))


@pytest.fixture(autouse=True)
def stand_in_command(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env = shutil.which("env")
    assert env is not None
    monkeypatch.setattr(command, "WRAPPER", env)
    monkeypatch.setattr(command, "FUNDLENS", sys.executable)
    monkeypatch.setattr(command, "WORKING_DIRECTORY", str(tmp_path))


def _run(
    code: str,
    pusher: command.Pusher,
    *,
    timeout_seconds: float = 30,
    grace_seconds: float = command.TERM_GRACE_SECONDS,
    stop_grace_seconds: float = command.STOP_GRACE_SECONDS,
    environ: dict[str, str] = ENVIRON,
) -> State:
    return run_command(
        [command.WRAPPER, command.FUNDLENS, "-c", code],
        job="weekly",
        timeout_seconds=timeout_seconds,
        deadman_env=DEADMAN,
        grace_seconds=grace_seconds,
        stop_grace_seconds=stop_grace_seconds,
        pusher=pusher,
        environ=environ,
    )


@flow
def exits_with(code: int, pusher: FakePusher) -> State:
    """A flow whose command exits with `code`, so the state is the run's own."""
    return _run(f"raise SystemExit({code})", pusher)


@pytest.mark.parametrize(
    ("code", "state_type"),
    [(0, StateType.COMPLETED), (1, StateType.FAILED), (2, StateType.FAILED)],
)
def test_an_exit_code_becomes_the_runs_state(code: int, state_type: StateType) -> None:
    pusher = FakePusher()

    state = exits_with(code, pusher, return_state=True)

    assert state.type == state_type
    # `run` pushed for itself (0 and 1), or ran nothing and pushes nothing on purpose (2): the
    # flow sends nothing.
    assert pusher.pushes == []


def test_a_command_past_its_timeout_is_terminated_then_killed(tmp_path: Path) -> None:
    termed = tmp_path / "termed"
    pid_file = tmp_path / "pid"
    # Ignores SIGTERM after noting it, so only SIGKILL ends it.
    code = (
        "import os, signal, time, pathlib\n"
        f"p = pathlib.Path({str(termed)!r})\n"
        "signal.signal(signal.SIGTERM, lambda *a: p.write_text('yes'))\n"
        f"pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
        "while True: time.sleep(0.05)\n"
    )
    pusher = FakePusher()

    state = _run(code, pusher, timeout_seconds=1, grace_seconds=0.5)

    assert pid_file.exists(), "the command never started"
    assert termed.read_text() == "yes"
    assert (state.type, state.name) == (StateType.FAILED, "Timed out")
    # The command led its own session, so its process group's id is its pid.
    with pytest.raises(ProcessLookupError):
        os.killpg(int(pid_file.read_text()), 0)
    assert pusher.pushes == [(URL, "weekly: killed by the flow's timeout after 1 s")]


def _alive(pid: int) -> bool:
    """Whether `pid` is a live process: a reparented zombie is not."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except (FileNotFoundError, ProcessLookupError):
        # A process reaped mid-read raises ESRCH, not ENOENT.
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def test_a_child_that_ignores_sigterm_is_killed_with_its_group(tmp_path: Path) -> None:
    child_pid = tmp_path / "child"
    # The command exits on SIGTERM at once; the child it started ignores SIGTERM.
    child = "import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(60)\n"
    code = (
        "import subprocess, sys, time, pathlib\n"
        f"c = subprocess.Popen([sys.executable, '-c', {child!r}])\n"
        f"pathlib.Path({str(child_pid)!r}).write_text(str(c.pid))\n"
        "time.sleep(60)\n"
    )

    state = _run(code, FakePusher(), timeout_seconds=1, grace_seconds=0.5)

    assert state.name == "Timed out"
    pid = int(child_pid.read_text())
    deadline = time.monotonic() + 5
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _alive(pid)


_DIE_BY_SIGKILL = "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"


def test_a_command_that_dies_by_a_signal_pushes_down() -> None:
    pusher = FakePusher()

    state = _run(_DIE_BY_SIGKILL, pusher)

    assert (state.type, state.name) == (StateType.FAILED, "Killed")
    assert pusher.pushes == [(URL, "weekly: died by signal 9")]


class _Stop(Exception):
    """Stands in for Prefect's TerminationSignal, raised on the flow's SIGTERM."""


def test_a_stopped_flow_pushes_down_and_stops_its_command(tmp_path: Path) -> None:
    pid_file = tmp_path / "pid"
    code = (
        "import os, time, pathlib\n"
        f"pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
        "time.sleep(60)\n"
    )
    pusher = FakePusher()

    def raise_stop(*_: object) -> None:
        raise _Stop

    previous = signal.signal(signal.SIGTERM, raise_stop)
    timer = threading.Timer(1.0, os.kill, (os.getpid(), signal.SIGTERM))
    timer.start()
    try:
        with pytest.raises(_Stop):
            _run(code, pusher, stop_grace_seconds=1)
    finally:
        timer.cancel()
        signal.signal(signal.SIGTERM, previous)

    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)
    assert pusher.pushes == [(URL, "weekly: stopped with the flow's process")]


@pytest.mark.parametrize(
    "argv",
    [
        ["/bin/sh", "-c", "true"],
        [SHIPPED[1], "run", "--scheduled", "--dataset"],
        [SHIPPED[0], "/bin/sh", "-c", "true"],
        [SHIPPED[0], "/usr/local/bin/python", "-m", "fundlens.cli"],
        [],
    ],
)
def test_only_the_wrapped_fundlens_command_is_run(
    argv: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The shipped prefix, not the stand-in, so a wrong second element is refused on its own.
    monkeypatch.setattr(command, "WRAPPER", SHIPPED[0])
    monkeypatch.setattr(command, "FUNDLENS", SHIPPED[1])

    with pytest.raises(ValueError, match="runs only"):
        run_command(argv, job="weekly", timeout_seconds=1, deadman_env=DEADMAN)


def test_the_real_wrapper_and_command_are_the_ones_the_worker_runs() -> None:
    assert SHIPPED == ("/usr/local/bin/opentelemetry-instrument", "/usr/local/bin/fundlens")


def test_argv_for_puts_the_arguments_behind_the_wrapper_and_fundlens() -> None:
    assert argv_for(("run", "--scheduled", "--dataset")) == [
        command.WRAPPER,
        command.FUNDLENS,
        "run",
        "--scheduled",
        "--dataset",
    ]


def _recording_get(monkeypatch: pytest.MonkeyPatch) -> list[httpx.URL]:
    """Replace `httpx.get` with one that records the URLs it is given."""
    sent: list[httpx.URL] = []

    def get(url: httpx.URL, timeout: float) -> None:
        sent.append(url)

    monkeypatch.setattr(command.httpx, "get", get)
    return sent


def test_an_unset_deadman_sends_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = _recording_get(monkeypatch)
    environ = {k: v for k, v in os.environ.items() if k != DEADMAN}

    state = _run(_DIE_BY_SIGKILL, push_down, environ=environ)

    assert state.name == "Killed"
    assert sent == []


def test_a_pusher_that_raises_does_not_change_the_state() -> None:
    def broken(url: str, message: str) -> None:
        raise RuntimeError("a pusher that breaks its own contract")

    assert _run(_DIE_BY_SIGKILL, broken).name == "Killed"


def test_a_push_replaces_the_query_and_cuts_its_message_to_250_characters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = _recording_get(monkeypatch)

    push_down(f"{URL}?status=up&msg=OK&ping=", "x" * 300)
    push_down("", "an unset deadman pushes nothing")

    assert len(sent) == 1
    assert (sent[0].host, sent[0].path) == ("kuma.example", f"/api/push/{TOKEN}")
    assert dict(sent[0].params) == {"status": "down", "msg": "x" * 250, "ping": ""}


def test_a_push_kuma_refuses_is_swallowed_and_logged_without_the_url(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def refuse(url: httpx.URL, timeout: float) -> None:
        # The error's own text holds the URL, as httpx's can: the log line must not repeat it.
        raise httpx.ConnectError(f"cannot reach {url}")

    monkeypatch.setattr(command.httpx, "get", refuse)

    with caplog.at_level(logging.WARNING, logger=command.__name__):
        push_down(URL, "down")

    assert [r.getMessage() for r in caplog.records] == ["kuma push (down) failed: ConnectError"]
    assert TOKEN not in caplog.text


def test_a_url_httpx_refuses_is_swallowed_and_logged_without_the_url(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger=command.__name__):
        # httpx's InvalidURL message quotes the host, which here is the token.
        push_down(f"http://[{TOKEN}]/api/push", "down")

    assert [r.getMessage() for r in caplog.records] == ["kuma push (down) failed: InvalidURL"]
    assert TOKEN not in caplog.text


@flow
def prints(reversed_marker: str) -> State:
    # The command prints the marker the right way round, so the line it prints is in no
    # argument list the flow logs.
    return _run(f"print({reversed_marker!r}[::-1], flush=True)", FakePusher())


def test_a_commands_output_stays_out_of_prefects_logs() -> None:
    marker = f"donor-{uuid.uuid4()}@example.com"

    state = prints(marker[::-1], return_state=True)
    APILogWorker.instance().drain()

    assert state.is_completed()
    flow_run_id = state.state_details.flow_run_id
    assert flow_run_id is not None
    with get_client(sync_client=True) as client:
        logs = client.read_logs(
            log_filter=LogFilter(flow_run_id=LogFilterFlowRunId(any_=[flow_run_id]))
        )
    messages = [log.message for log in logs]
    # The flow's own lines are there, so the logs were read.
    assert any("exited 0" in message for message in messages), messages
    assert not any(marker in message for message in messages)
