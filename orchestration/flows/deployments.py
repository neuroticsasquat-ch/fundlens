"""The deployments table: one row per scheduled flow (deploy hardening spec §4.8).

Standard library only. The app's suite loads this file by its path and checks every row against
`fundlens.cli.app` and `Settings` (`tests/unit/test_orchestration_deployments.py`), and the app's
environment has no Prefect.

**This table is the one place in the repository the weekly run's schedule is written.** Ported
from tvbf's `orchestration/flows/deployments.py`, with backlotter's `args` in place of tvbf's
module: fundlens has one console script, `fundlens`, and a row carries the arguments after it. No
deployment takes a parameter (spec §4.7, decision D6).

The cron and the timeout are the retired Coolify scheduled task `fundlens weekly`'s, as
`dataset-launch.md` recorded them from `coolify-db` on 2026-11-18 and NEU-2718 read them again
with `weekly.md` §4's query: the port moved where a number lives, not what it is. The timeout
covers the command; the flow sends SIGTERM at it, then SIGKILL 30 s later (`flows/command.py`).

The weekly row is active since the cutover (spec §4.10, NEU-2723): Prefect starts the Sunday run,
and Coolify schedules nothing. `FUNDLENS_SCHEDULES_ACTIVE=false` on the worker registers it
inactive whatever this table says: the quick way back (`flows/register.py`). `active` defaults to
False, so a row added later registers its schedule inactive until it is set.
"""

from collections.abc import Mapping
from dataclasses import dataclass

# The one work pool every fundlens deployment is on.
POOL = "fundlens-jobs"

# The prefix of every flow name. A flow's name is unique across the shared server, so the prefix
# is fundlens's namespace (spec §3.4).
FLOW_PREFIX = "fundlens-"

# A scheduled run that starts later than this is a missed run (spec §4.7).
DEFAULT_TOLERANCE_MINUTES = 30


@dataclass(frozen=True)
class Deployment:
    """One deployment of one flow."""

    flow: str
    # The command's arguments, after `fundlens`: its subcommand, then its options.
    args: tuple[str, ...]
    # UTC.
    cron: str
    timeout_seconds: int
    # The environment variable that holds the monitor's push URL: a `Settings` alias.
    deadman_env: str
    active: bool = False
    tolerance_minutes: int = DEFAULT_TOLERANCE_MINUTES
    pool: str = POOL
    deployment: str = "scheduled"

    @property
    def name(self) -> str:
        return f"{self.flow}/{self.deployment}"

    @property
    def entrypoint(self) -> str:
        """Where Prefect finds the flow: `flows/jobs.py:<function>`, its name with `_`."""
        return f"flows/jobs.py:{self.flow.replace('-', '_')}"

    @property
    def job(self) -> str:
        """The run's name in a push message the flow sends: its flow, unprefixed."""
        return self.flow.removeprefix(FLOW_PREFIX)


DEPLOYMENTS: tuple[Deployment, ...] = (
    # The weekly run: every step of the current cycle, then the dataset snapshot (spec §3.2).
    # Six hours: room for a slow incremental resolution on top of the run's 45 minutes and the
    # snapshot's 16, inside the monitors' 12 h grace (`weekly.md` §4).
    Deployment(
        flow="fundlens-weekly",
        args=("run", "--scheduled", "--dataset"),
        cron="0 3 * * 0",
        timeout_seconds=21600,
        deadman_env="KUMA_PUSH_WEEKLY",
        active=True,
    ),
)

BY_FLOW: Mapping[str, Deployment] = {row.flow: row for row in DEPLOYMENTS}
