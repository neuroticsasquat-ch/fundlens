"""`python -m fundlens.deploy_gate`: refuse a worker deploy while anything runs in it.

The worker's **pre-deployment command** in Coolify (deploy hardening spec §4.3, ADR-0014). A
deploy replaces the container a run's process lives in, and the run ends without a marker, a
traceback or a push. Coolify runs this command inside the running worker container and stops
the deploy when it fails, so the gate reads that container's own process table and exits **1**,
naming each process it found, while anything but the idle worker is there: a flow run and the
command it started, a hand `fundlens …`, a migration, an open shell.

Not a run, and so allowed: process 1 (`tini`), the worker itself, the gate's own process and
its ancestors, the health probe, and an entry with an empty `cmdline` (a zombie awaiting
`tini`). Everything else is live.

It **fails closed**. A `cmdline` it cannot read counts as live, and any other error escapes as
a traceback and a non-zero exit, so a deploy the gate could not vouch for waits for one it can.

It is a check, not a lock: a run that starts between the check and the container swap is not
protected.

Standard library only. It reads no settings, opens no database connection and touches no R2,
pushes no monitor and reports nothing to Bugsink: a refused deploy is the gate working, and
Coolify shows its output.
"""

import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

log = logging.getLogger(__name__)

PROC = Path("/proc")

INIT_PID = 1

# The command `scripts/fundlens-worker.sh` ends by exec'ing (spec §4.8). A process is the
# worker when its argument list starts with this.
WORKER_COMMAND = ("/opt/prefect-venv/bin/prefect", "worker", "start")

# The worker's health check, argument for argument: the worker's own endpoint
# (`--with-healthcheck`), asked with the image's Python because the image has no curl. Defined
# here and nowhere else (spec §4.8): the worker's compose file repeats it after `CMD`, and the
# parity test holds the two equal. The gate allows a process only when its argument list is
# exactly this, which is how it tells a probe from a run.
HEALTH_PROBE_ARGV = (
    "python",
    "-c",
    "import sys, urllib.request; "
    "sys.exit(0 if urllib.request.urlopen('http://localhost:8080/health', timeout=2).status "
    "== 200 else 1)",
)

# How much of a command line a refusal shows.
SHOWN_CHARACTERS = 200

UNREADABLE = "<cmdline could not be read>"


@dataclass(frozen=True)
class Process:
    """One numeric entry of `/proc`."""

    pid: int
    # None when `status` could not be read. 0 for a process started from outside the
    # container's process tree, which is every `docker exec`.
    parent: int | None
    # None when `cmdline` could not be read. Empty for a zombie.
    argv: tuple[str, ...] | None


def _argv(entry: Path) -> tuple[str, ...] | None:
    try:
        raw = (entry / "cmdline").read_bytes()
    except OSError:
        return None
    if not raw:
        return ()
    # The kernel ends every argument with a NUL. Only the last one's is dropped before the
    # split, so an empty argument stays an argument and the probe's match stays exact.
    return tuple(part.decode(errors="replace") for part in raw.removesuffix(b"\0").split(b"\0"))


def _parent(entry: Path) -> int | None:
    try:
        lines = (entry / "status").read_text(errors="replace").splitlines()
    except OSError:
        return None
    for line in lines:
        field, _, value = line.partition(":")
        if field == "PPid":
            return int(value)
    return None


def list_processes(proc_root: Path) -> list[Process]:
    """Every process under `proc_root`, in pid order.

    The one place the process table is read, so a test hands it a directory tree. An entry that
    goes away or cannot be read while it is listed is still returned, with `None` for what was
    missing. Only a `proc_root` that cannot be listed at all raises.
    """
    entries = sorted(
        (entry for entry in proc_root.iterdir() if entry.name.isdecimal()),
        key=lambda entry: int(entry.name),
    )
    return [
        Process(pid=int(entry.name), parent=_parent(entry), argv=_argv(entry)) for entry in entries
    ]


def _lineage(processes: list[Process], own_pid: int) -> set[int]:
    """`own_pid` and every ancestor of it the listing can name.

    Raises when the listing does not hold `own_pid`: it is then not this container's process
    table, and nothing read from it says what is running here.
    """
    parents = {process.pid: process.parent for process in processes}
    if own_pid not in parents:
        raise RuntimeError(f"pid {own_pid}, the gate's own, is not in the process listing")
    lineage: set[int] = set()
    pid: int | None = own_pid
    while pid is not None and pid in parents and pid not in lineage:
        lineage.add(pid)
        pid = parents[pid]
    return lineage


def _is_worker(argv: tuple[str, ...]) -> bool:
    # `prefect` is a console script, so the kernel runs it through its shebang line and the
    # interpreter is the first argument, ahead of the script's own path.
    start = 1 if PurePosixPath(argv[0]).name.startswith("python") else 0
    return argv[start : start + len(WORKER_COMMAND)] == WORKER_COMMAND


def live_processes(processes: list[Process], own_pid: int) -> list[Process]:
    """The processes a deploy would end: everything the allow list does not name."""
    lineage = _lineage(processes, own_pid)

    def allowed(process: Process) -> bool:
        if process.pid == INIT_PID or process.pid in lineage:
            return True
        if process.argv is None:
            return False
        return not process.argv or process.argv == HEALTH_PROBE_ARGV or _is_worker(process.argv)

    return [process for process in processes if not allowed(process)]


def check(proc_root: Path, own_pid: int) -> int:
    """The gate, minus logging setup. Returns the process exit code."""
    live = live_processes(list_processes(proc_root), own_pid)
    for process in live:
        shown = UNREADABLE if process.argv is None else " ".join(process.argv)
        log.error("deploy refused: pid %d is running: %s", process.pid, shown[:SHOWN_CHARACTERS])
    if live:
        return 1
    log.info("nothing is running in the worker; the deploy may proceed")
    return 0


def main(proc_root: Path = PROC) -> int:
    # Bare lines on stderr, for Coolify's deployment log. Not `fundlens.logging`'s JSON: the
    # gate stays standard library only.
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    return check(proc_root, os.getpid())


if __name__ == "__main__":
    sys.exit(main())
