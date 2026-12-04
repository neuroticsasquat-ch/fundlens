"""The one flow, `fundlens-weekly` (deploy hardening spec §4.7).

Ported from the flow body of tvbf's `orchestration/flows/jobs.py`, without its wait: fundlens has
one job, so there is no order between jobs to hold. The flow applies the missed-run rule, builds
its argument list from its row of the deployments table, and returns the state its command's exit
maps to. It has no retries and takes no parameters: the CLI, with its R2 markers, stays the
orchestrator (ADR-0001, ADR-0014).
"""

from collections.abc import Callable
from datetime import datetime
from typing import Protocol

from prefect import flow
from prefect.client.schemas.objects import FlowRun, State
from prefect.context import FlowRunContext

from flows.command import argv_for, run_command, run_logger
from flows.late import missed_run_state


class Row(Protocol):
    """What the flow reads from its row of the deployments table (spec §4.8)."""

    @property
    def flow(self) -> str: ...

    # The command's arguments after `fundlens`.
    @property
    def args(self) -> tuple[str, ...]: ...

    # The name the flow's own push messages give the run: `weekly: died by signal 9`.
    @property
    def job(self) -> str: ...

    @property
    def timeout_seconds(self) -> int: ...

    # The environment variable that holds the monitor's push URL.
    @property
    def deadman_env(self) -> str: ...

    @property
    def tolerance_minutes(self) -> int: ...


# The weekly row. The deployments table that holds it is NEU-2718's (spec §4.8): until it exists,
# the tests set this, and nothing registers the flow, so no run of it can start. NEU-2718 replaces
# this and `Row` with the table's own row type and its lookup, so the table stays the one place
# the schedule is written.
WEEKLY: Row | None = None


def _current_flow_run() -> FlowRun | None:
    context = FlowRunContext.get()
    return context.flow_run if context is not None else None


def run_job(
    row: Row,
    *,
    flow_run: FlowRun | None = None,
    now: datetime | None = None,
    runner: Callable[..., State] | None = None,
) -> State:
    """The flow's body: the missed-run rule, then the row's command.

    `flow_run` defaults to the current run and `runner` to `run_command`, looked up when called,
    so a test can replace either. A missed run starts no command and pushes nothing.
    """
    if flow_run is None:
        flow_run = _current_flow_run()
    missed = missed_run_state(flow_run, tolerance_minutes=row.tolerance_minutes, now=now)
    if missed is not None:
        run_logger().warning("%s: missed run, %s", row.flow, missed.message)
        return missed
    return (runner or run_command)(
        argv_for(row.args),
        job=row.job,
        timeout_seconds=row.timeout_seconds,
        deadman_env=row.deadman_env,
    )


@flow(name="fundlens-weekly", retries=0)
def fundlens_weekly() -> State:
    """The weekly run: `fundlens run --scheduled --dataset` (spec §3.2, §4.7)."""
    if WEEKLY is None:
        raise RuntimeError("fundlens-weekly has no row in the deployments table")
    return run_job(WEEKLY)
