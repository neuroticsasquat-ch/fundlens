"""The missed-run rule (deploy hardening spec §4.7).

Ported from tvbf's `orchestration/flows/late.py`. Prefect never expires a late run, and a worker
that comes back after an outage runs the whole backlog: a Sunday 03:00 UTC run could start on
Monday afternoon. So a run the scheduler created that starts later than its tolerance runs
nothing, pushes nothing and is recorded as missed. `fundlens/weekly` then goes silent and fires,
as it does when a Sunday never finishes, and a person runs `weekly.md` → *A run missed*. A run
started by hand is never missed.
"""

from datetime import UTC, datetime, timedelta

from prefect.client.schemas.objects import FlowRun, State
from prefect.states import Cancelled


def missed_run_state(
    flow_run: FlowRun | None,
    *,
    tolerance_minutes: int,
    now: datetime | None = None,
) -> State | None:
    """`Cancelled(name="Missed")` if this run is a missed run, else None."""
    if flow_run is None or not flow_run.auto_scheduled:
        return None
    scheduled = flow_run.expected_start_time
    if scheduled is None:
        return None
    lateness = (now or datetime.now(UTC)) - scheduled
    if lateness <= timedelta(minutes=tolerance_minutes):
        return None
    minutes = int(lateness.total_seconds() // 60)
    return Cancelled(
        name="Missed",
        message=(
            f"started {minutes} minutes after its scheduled time "
            f"{scheduled.isoformat()}; the tolerance is {tolerance_minutes}"
        ),
    )
