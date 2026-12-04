"""The one flow, `fundlens-weekly` (deploy hardening spec §4.7).

The deployments table is NEU-2718's: until it exists, the weekly row's values are given here.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from prefect.client.schemas.objects import FlowRun, State, StateType

from flows import command, jobs


@dataclass(frozen=True)
class WeeklyRow:
    flow: str = "fundlens-weekly"
    args: tuple[str, ...] = ("run", "--scheduled", "--dataset")
    job: str = "weekly"
    timeout_seconds: int = 21600
    deadman_env: str = "KUMA_PUSH_WEEKLY"
    tolerance_minutes: int = 30


ROW = WeeklyRow()


class FakeRunner:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str], dict[str, object]]] = []

    def __call__(self, argv: list[str], **kwargs: object) -> State:
        self.calls.append((argv, kwargs))
        return State(type=StateType.COMPLETED)


@pytest.fixture(autouse=True)
def weekly_row(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs, "WEEKLY", ROW)


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch) -> FakeRunner:
    fake = FakeRunner()
    monkeypatch.setattr(jobs, "run_command", fake)
    return fake


def _scheduled_run(*, minutes_late: float, auto_scheduled: bool = True) -> FlowRun:
    return FlowRun.model_validate(
        {
            "flow_id": uuid.uuid4(),
            "auto_scheduled": auto_scheduled,
            "expected_start_time": datetime.now(UTC) - timedelta(minutes=minutes_late),
        }
    )


def test_the_flow_has_no_retries_and_no_parameters() -> None:
    assert jobs.fundlens_weekly.name == "fundlens-weekly"
    assert jobs.fundlens_weekly.retries == 0
    assert jobs.fundlens_weekly.parameters.properties == {}


def test_the_flow_runs_its_rows_command(runner: FakeRunner) -> None:
    state = jobs.fundlens_weekly(return_state=True)

    assert state.is_completed()
    assert runner.calls == [
        (
            [command.WRAPPER, command.FUNDLENS, "run", "--scheduled", "--dataset"],
            {"job": "weekly", "timeout_seconds": 21600, "deadman_env": "KUMA_PUSH_WEEKLY"},
        )
    ]


def test_the_flows_state_is_its_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    def killed(argv: list[str], **_: object) -> State:
        return State(type=StateType.FAILED, name="Killed")

    monkeypatch.setattr(jobs, "run_command", killed)

    state = jobs.fundlens_weekly(return_state=True)

    assert (state.type, state.name) == (StateType.FAILED, "Killed")


def test_a_scheduled_run_31_minutes_late_is_missed_and_starts_nothing(
    runner: FakeRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(jobs, "_current_flow_run", lambda: _scheduled_run(minutes_late=31))

    state = jobs.fundlens_weekly(return_state=True)

    assert (state.type, state.name) == (StateType.CANCELLED, "Missed")
    # No command, so no push either: the flow pushes only around a command it started.
    assert runner.calls == []


@pytest.mark.parametrize(
    ("minutes_late", "auto_scheduled"), [(29, True), (24 * 60, False)], ids=["29-late", "by-hand"]
)
def test_a_run_within_tolerance_or_by_hand_runs(
    minutes_late: float,
    auto_scheduled: bool,
    runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow_run = _scheduled_run(minutes_late=minutes_late, auto_scheduled=auto_scheduled)
    monkeypatch.setattr(jobs, "_current_flow_run", lambda: flow_run)

    state = jobs.fundlens_weekly(return_state=True)

    assert state.is_completed()
    assert len(runner.calls) == 1


def test_the_flow_fails_with_no_row(runner: FakeRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs, "WEEKLY", None)

    state = jobs.fundlens_weekly(return_state=True)

    assert state.is_failed()
    assert runner.calls == []
