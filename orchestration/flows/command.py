"""Run the weekly command and map its exit to the flow run's state (deploy hardening spec §4.7).

Ported from tvbf's `orchestration/flows/command.py` (NEU-2552), with fundlens's command and exit
codes. `fundlens run --scheduled` reports through its exit code and its own push to
`fundlens/weekly` (`fundlens.heartbeat`). Prefect records the first and leaves the second alone,
except where the command cannot push: killed by the flow's timeout, dead by a signal, or stopped
with the flow's own process. Then the flow pushes the monitor down itself.

The flow never imports `fundlens` (ADR-0014 decision 5): it meets the app at an argument list and
an exit code. The command's stdout and stderr are inherited, so they reach the worker's container
log and SigNoz, never Prefect's database.
"""

import contextlib
import logging
import os
import signal
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence

import httpx
from prefect.client.schemas.objects import State
from prefect.exceptions import MissingContextError
from prefect.logging import get_run_logger
from prefect.states import Completed, Failed

# The command the flow runs, wrapper included, as Coolify's scheduled task ran it (spec §3.2).
# The wrapper is what gives a run its root span in SigNoz, so it is not optional.
WRAPPER = "/usr/local/bin/opentelemetry-instrument"
# The app's console script, on the image's system Python, never /opt/prefect-venv's.
FUNDLENS = "/usr/local/bin/fundlens"
WORKING_DIRECTORY = "/app"
# How long the command has to stop after SIGTERM before it is sent SIGKILL.
TERM_GRACE_SECONDS = 30.0
# The same, when the flow's own process is being stopped. Shorter, because the worker SIGKILLs
# the flow itself 30 s after its SIGTERM, and the command must be stopped before then or it is
# orphaned.
STOP_GRACE_SECONDS = 10.0
# `fundlens.heartbeat`'s protocol (spec §3.2), re-implemented: a flow never imports the app.
MAX_PUSH_MESSAGE = 250
PUSH_TIMEOUT_SECONDS = 10.0

# `run`'s exit codes (`fundlens.cli.run`): 0 every step finished; 1 a step crashed or stopped,
# and `run` pushed down; 2 a usage error, which ran nothing and pushed nothing.
EXIT_OK = 0

Pusher = Callable[[str, str], None]

log = logging.getLogger(__name__)


def push_down(url: str, message: str) -> None:
    """Push a Kuma monitor down. An empty URL is a no-op; a failed push is logged and swallowed.

    The parameters replace any query string on the URL, as `fundlens.heartbeat`'s do: Kuma shows
    the push URL with `?status=up&msg=OK&ping=` on the end, and a URL pasted whole must not leave
    a stale `status=up` on a down. The log line names the exception's type only, never the URL or
    the exception's text, which can hold it: the token in the URL's path is the monitor's
    credential.
    """
    if not url:
        return
    params = {"status": "down", "msg": message[:MAX_PUSH_MESSAGE], "ping": ""}
    # The missed push is itself what the monitor alerts on, so nothing here may raise into the
    # flow. InvalidURL is not an HTTPError.
    try:
        httpx.get(httpx.URL(url).copy_with(params=params), timeout=PUSH_TIMEOUT_SECONDS)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        log.warning("kuma push (down) failed: %s", type(exc).__name__)


def run_logger() -> logging.Logger | logging.LoggerAdapter[logging.Logger]:
    """The flow run's logger, or this module's outside a run (a direct call in a test)."""
    try:
        return get_run_logger()
    except MissingContextError:
        return log


def state_for_exit(code: int) -> State:
    """The flow run's state for a command that exited by itself with `code`.

    1 is `run`'s own failure, and `run` pushed down. 2 is a usage error: the table is wrong, and
    nothing was pushed (spec §4.7). Any other non-zero code is a failure nobody pushed for.
    """
    if code == EXIT_OK:
        return Completed()
    return Failed(message=f"the command exited {code}")


def _stop_group(proc: subprocess.Popen[bytes], grace_seconds: float) -> None:
    """SIGTERM the command's process group, then SIGKILL it after the grace.

    The SIGKILL goes to the group whether or not the command itself has exited, so a child that
    ignored SIGTERM goes too, and it goes even if the wait is cut short by the flow being
    stopped. The group's id is not reused while any member lives.
    """
    with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        pass
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


def _push(pusher: Pusher, url: str, message: str) -> None:
    """Push, and never let the push change the run's state."""
    with contextlib.suppress(Exception):
        pusher(url, message)


def argv_for(args: Sequence[str]) -> list[str]:
    """The argument list that runs `fundlens <args>` behind the wrapper (spec §4.7)."""
    return [WRAPPER, FUNDLENS, *args]


def run_command(
    argv: Sequence[str],
    *,
    job: str,
    timeout_seconds: float,
    deadman_env: str,
    grace_seconds: float = TERM_GRACE_SECONDS,
    stop_grace_seconds: float = STOP_GRACE_SECONDS,
    pusher: Pusher = push_down,
    environ: Mapping[str, str] = os.environ,
) -> State:
    """Run `argv` to its end and return the state its exit maps to.

    `argv` is a list built in code, beginning with the wrapper and `fundlens`; nothing is ever
    joined into a shell string. The command runs in a session of its own, so the flow can stop
    it and everything it started as one process group. `deadman_env` names the variable holding
    the monitor's push URL; unset, every push is a no-op.
    """
    if list(argv[:2]) != [WRAPPER, FUNDLENS]:
        raise ValueError(f"a flow runs only {WRAPPER} {FUNDLENS}, not {list(argv[:2])}")
    logger = run_logger()
    url = environ.get(deadman_env, "")
    logger.info("Running %s", list(argv))
    started = time.monotonic()
    proc = subprocess.Popen(
        list(argv),
        cwd=WORKING_DIRECTORY,
        env=dict(environ),
        start_new_session=True,
    )
    try:
        code: int | None = proc.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        code = None
    except BaseException:
        # The flow's own process was told to stop (Prefect raises its SIGTERM as an exception).
        # The worker stops only the flow's process group, not the command's session, so the
        # command is stopped here before the flow exits. The push goes first: the stop may not
        # finish before the worker's SIGKILL.
        message = f"{job}: stopped with the flow's process"
        _push(pusher, url, message)
        logger.warning("%s after %s s", message, round(time.monotonic() - started))
        _stop_group(proc, stop_grace_seconds)
        raise
    if code is None:
        message = f"{job}: killed by the flow's timeout after {timeout_seconds:g} s"
        logger.error(message)
        # Before the stop, whose grace the flow's own stop can cut short: the monitor is down
        # either way.
        _push(pusher, url, message)
        _stop_group(proc, grace_seconds)
        return Failed(name="Timed out", message=message)
    logger.info("%s exited %s after %s s", job, code, round(time.monotonic() - started))
    if code < 0:
        message = f"{job}: died by signal {-code}"
        logger.error(message)
        _push(pusher, url, message)
        return Failed(name="Killed", message=message)
    return state_for_exit(code)
