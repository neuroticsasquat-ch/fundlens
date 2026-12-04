"""Registering a pool's deployments from the table (deploy hardening spec §4.8).

Ported from tvbf's `orchestration/tests/test_register.py`. fundlens's table has one row, so the
second deployment a test needs (one to prune, one that clashes) is the weekly flow under another
deployment name: `fundlens-weekly/<name>` loads the same flow, and is a different deployment.
"""

import contextlib
import dataclasses
import functools
import re
from datetime import timedelta
from pathlib import Path

import pytest
from prefect import get_client
from prefect.client.orchestration import SyncPrefectClient
from prefect.client.schemas.actions import DeploymentUpdate
from prefect.client.schemas.filters import WorkPoolFilter, WorkPoolFilterName
from prefect.client.schemas.objects import StateType
from prefect.client.schemas.responses import DeploymentResponse
from prefect.events.actions import ChangeFlowRunState
from prefect.events.schemas.automations import (
    Automation,
    AutomationCore,
    EventTrigger,
    Posture,
)
from prefect.events.schemas.events import ResourceSpecification
from prefect.exceptions import ObjectNotFound

from flows import register as reg
from flows.deployments import BY_FLOW, DEPLOYMENTS

# The project's own directory: /app/orchestration in the container, the checkout in CI.
ORCHESTRATION = Path(__file__).resolve().parents[1]
POOL = "fundlens-jobs"
ROWS = [row for row in DEPLOYMENTS if row.pool == POOL]
WEEKLY = BY_FLOW["fundlens-weekly"]


def _client() -> SyncPrefectClient:
    return get_client(sync_client=True)


def _clear_server() -> None:
    with _client() as client:
        for deployment in client.read_deployments():
            client.delete_deployment(deployment.id)
        for automation in client.read_automations():
            client.delete_automation(automation.id)


def _on_pool(client: SyncPrefectClient, pool: str) -> list[DeploymentResponse]:
    return client.read_deployments(
        work_pool_filter=WorkPoolFilter(name=WorkPoolFilterName(any_=[pool]))
    )


def _servers_automation() -> AutomationCore:
    """One the ops repository could have made: register must leave it as it is."""
    return AutomationCore(
        name="the server's own automation",
        enabled=True,
        trigger=EventTrigger(
            after={"prefect.flow-run.heartbeat"},
            expect={"prefect.flow-run.heartbeat"},
            match=ResourceSpecification({"prefect.resource.id": ["prefect.flow-run.*"]}),
            for_each={"prefect.resource.id"},
            posture=Posture.Proactive,
            threshold=1,
            within=timedelta(seconds=540),
        ),
        actions=[
            ChangeFlowRunState(
                state=StateType.CRASHED, message="no heartbeat", name=None, force=False
            )
        ],
    )


def _register(pool: str, **kwargs: object) -> reg.Registered:
    kwargs.setdefault("environ", {})
    return reg.register(pool, source=ORCHESTRATION, **kwargs)  # type: ignore[arg-type]


def _by_name(client: SyncPrefectClient) -> dict[str, DeploymentResponse]:
    return {row.name: client.read_deployment_by_name(row.name) for row in ROWS}


@pytest.fixture
def clear_server() -> None:
    _clear_server()


@dataclasses.dataclass(frozen=True)
class TwoRegisters:
    first: reg.Registered
    second: reg.Registered
    deployments: list[DeploymentResponse]
    after_first: dict[str, DeploymentResponse]
    by_name: dict[str, DeploymentResponse]
    pool_type: str
    automation_before: Automation
    automations: list[Automation]


@pytest.fixture(scope="module")
def pool_twice() -> TwoRegisters:
    """Pool `fundlens-jobs` registered twice on a server holding one automation."""
    _clear_server()
    with _client() as client:
        automation_id = client.create_automation(_servers_automation())
        automation_before = client.read_automation(automation_id)
    assert automation_before is not None
    first = _register(POOL)
    with _client() as client:
        after_first = _by_name(client)
    second = _register(POOL)
    with _client() as client:
        return TwoRegisters(
            first=first,
            second=second,
            deployments=_on_pool(client, POOL),
            after_first=after_first,
            by_name=_by_name(client),
            pool_type=client.read_work_pool(POOL).type,
            automation_before=automation_before,
            automations=client.read_automations(),
        )


def test_registering_creates_the_pool_and_one_inactive_weekly_deployment(
    pool_twice: TwoRegisters,
) -> None:
    assert pool_twice.pool_type == "process"
    assert [d.name for d in pool_twice.deployments] == ["scheduled"]
    deployment = pool_twice.by_name["fundlens-weekly/scheduled"]
    assert deployment.id == pool_twice.deployments[0].id
    assert deployment.work_pool_name == POOL
    assert [s.schedule.cron for s in deployment.schedules] == ["0 3 * * 0"]  # type: ignore[union-attr]
    assert [s.schedule.timezone for s in deployment.schedules] == ["UTC"]  # type: ignore[union-attr]
    # Inactive until the cutover (spec §4.10): Prefect knows the run and starts none.
    assert [s.active for s in deployment.schedules] == [False]
    assert not deployment.paused


def test_registering_twice_keeps_the_ids_and_one_schedule_each(
    pool_twice: TwoRegisters,
) -> None:
    assert pool_twice.second.deployment_ids == pool_twice.first.deployment_ids
    assert pool_twice.second.deleted == ()
    assert all(len(d.schedules) == 1 for d in pool_twice.deployments)


def test_a_second_register_writes_nothing(pool_twice: TwoRegisters) -> None:
    # Any write would delete each deployment's future scheduled runs. Not checked through
    # `updated`: the server's own services touch that.
    assert pool_twice.first.written == tuple(row.name for row in ROWS)
    assert pool_twice.second.written == ()
    for name, before in pool_twice.after_first.items():
        after = pool_twice.by_name[name]
        assert [s.id for s in after.schedules] == [s.id for s in before.schedules]


def test_each_deployment_runs_its_flow_from_the_project_directory(
    pool_twice: TwoRegisters,
) -> None:
    assert Path("/app/orchestration") == reg.SOURCE
    for row in ROWS:
        deployment = pool_twice.by_name[row.name]
        assert deployment.entrypoint == row.entrypoint == "flows/jobs.py:fundlens_weekly"
        assert deployment.pull_steps == [
            {"prefect.deployments.steps.set_working_directory": {"directory": str(ORCHESTRATION)}}
        ]
        assert deployment.job_variables == {"env": {"PREFECT_FLOWS_HEARTBEAT_FREQUENCY": "180"}}
        assert deployment.parameters == {}


def test_register_makes_no_automation_and_leaves_the_servers_alone(
    pool_twice: TwoRegisters,
) -> None:
    # The heartbeat automation is the server's, made in the ops repository.
    assert pool_twice.automations == [pool_twice.automation_before]


def test_the_table_wins_over_a_schedule_or_pause_set_through_the_api(
    clear_server: None,
) -> None:
    rows = [dataclasses.replace(WEEKLY, active=False)]
    _register(POOL, rows=rows)
    with _client() as client:
        deployment = client.read_deployment_by_name(WEEKLY.name)
        client.update_deployment_schedule(deployment.id, deployment.schedules[0].id, active=True)
        client.update_deployment(deployment.id, DeploymentUpdate(paused=True))

    result = _register(POOL, rows=rows)

    assert result.written == (WEEKLY.name,)
    with _client() as client:
        after = client.read_deployment(deployment.id)
    assert [s.active for s in after.schedules] == [False]
    assert not after.paused


@pytest.mark.parametrize(
    ("environ", "active"),
    [({"FUNDLENS_SCHEDULES_ACTIVE": "false"}, False), ({}, True)],
    ids=["false", "unset"],
)
def test_fundlens_schedules_active_false_overrides_an_active_row(
    clear_server: None, environ: dict[str, str], active: bool
) -> None:
    rows = [dataclasses.replace(WEEKLY, active=True)]

    _register(POOL, rows=rows, environ=environ)

    with _client() as client:
        deployment = client.read_deployment_by_name(WEEKLY.name)
    assert [s.active for s in deployment.schedules] == [active]


def test_main_logs_each_deployment(
    clear_server: None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Importing Prefect gives the root logger its handler at WARNING, so `basicConfig` in `main`
    # would do nothing and these lines would never reach the worker's log. `caplog` sets no level:
    # a record it sees is one `main` let through to the root's handlers.
    monkeypatch.delenv(reg.SCHEDULES_ACTIVE_ENV, raising=False)
    # The image's path, `SOURCE`, is not where CI's checkout is.
    monkeypatch.setattr(reg, "register", functools.partial(reg.register, source=ORCHESTRATION))

    assert reg.main(["--pool", POOL]) == 0

    lines = [r.getMessage() for r in caplog.records if r.name == "flows.register"]
    for row in ROWS:
        line = rf"registered {re.escape(row.name)} \([0-9a-f-]+\), schedule active: {row.active}"
        assert any(re.fullmatch(line, message) for message in lines), row.name


@pytest.mark.parametrize(
    ("value", "forced_off"),
    [("false", True), ("FALSE", True), (" false ", True), ("true", False), ("", False)],
)
def test_the_schedules_flag_forces_off_only_on_false(value: str, forced_off: bool) -> None:
    assert reg.schedules_forced_off({"FUNDLENS_SCHEDULES_ACTIVE": value}) is forced_off
    assert reg.schedules_forced_off({}) is False


def test_an_unclear_schedules_flag_is_refused() -> None:
    with pytest.raises(reg.RegisterError, match="FUNDLENS_SCHEDULES_ACTIVE"):
        reg.schedules_forced_off({"FUNDLENS_SCHEDULES_ACTIVE": "no"})


def test_a_deployment_the_table_no_longer_names_is_deleted_and_nothing_else_is(
    clear_server: None,
) -> None:
    # A deployment an earlier table named, on this pool, and another app's on its own.
    retired = dataclasses.replace(WEEKLY, deployment="retired")
    elsewhere = dataclasses.replace(WEEKLY, pool="elsewhere", deployment="kept")
    before = _register(POOL, rows=[*ROWS, retired]).deployment_ids
    _register("elsewhere", rows=[elsewhere])

    result = _register(POOL)

    with _client() as client:
        assert {d.id for d in _on_pool(client, POOL)} == {before[row.name] for row in ROWS}
        assert [d.name for d in _on_pool(client, "elsewhere")] == ["kept"]
    assert result.deleted == (f"retired ({before[retired.name]})",)
    assert result.written == ()


def test_a_pool_the_table_does_not_name_is_refused_before_anything_changes() -> None:
    with pytest.raises(reg.RegisterError, match="no deployment on pool"):
        _register("nowhere")


def test_the_cli_takes_only_the_tables_pools(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        reg.main(["--pool", "nowhere"])
    assert "invalid choice" in capsys.readouterr().err


def test_a_name_another_pool_holds_is_refused_and_nothing_is_written(
    clear_server: None,
) -> None:
    # Another app on the shared server, holding the weekly row's name.
    theirs = dataclasses.replace(WEEKLY, pool="another-app")
    [their_id] = _register("another-app", rows=[theirs]).deployment_ids.values()
    # An earlier test made it; without it, the refusal must not make it again.
    with _client() as client, contextlib.suppress(ObjectNotFound):
        client.delete_work_pool(POOL)

    # The clash is on the second row, so the first must not be written either.
    first = dataclasses.replace(WEEKLY, deployment="first")
    with pytest.raises(reg.RegisterError, match=r"fundlens-weekly/scheduled .* is on another-app"):
        _register(POOL, rows=[first, WEEKLY])

    with _client() as client:
        held = client.read_deployment_by_name(WEEKLY.name)
        assert _on_pool(client, POOL) == []
        with pytest.raises(ObjectNotFound):
            client.read_deployment_by_name(first.name)
        with pytest.raises(ObjectNotFound):
            client.read_work_pool(POOL)
    assert held.id == their_id
    assert held.work_pool_name == "another-app"
