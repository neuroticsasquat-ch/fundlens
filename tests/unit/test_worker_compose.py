"""The worker's compose file is `pipeline`'s, plus Prefect (deploy hardening spec §4.4, NEU-2719).

The worker runs every scheduled and hand run once `pipeline` is gone, from a compose file of its
own, so a variable added to `pipeline` and not to the worker is a run on the code default,
silently. Until `pipeline` leaves `docker-compose.prod.yml`: the worker's variable names are
`pipeline`'s plus `PREFECT_API_URL` and `PREFECT_API_AUTH_STRING`, and every expression they share
is identical; its mount paths are `pipeline`'s, each on a volume declared `external`; and its
health check is the deploy gate's `HEALTH_PROBE_ARGV`, which is how the gate tells a probe from a
run. The ticket that removes `pipeline` rewrites this test against `api` (spec §4.4).

The start script's own checks are here too: its syntax, its usage, and its exit when the server
never answers.
"""

import os
import subprocess
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from fundlens.deploy_gate import HEALTH_PROBE_ARGV

ROOT = Path(__file__).parents[2]
PROD = ROOT / "docker-compose.prod.yml"
WORKER = ROOT / "docker-compose.worker.yml"
SCRIPT = ROOT / "scripts" / "fundlens-worker.sh"

WORKER_ONLY = frozenset({"PREFECT_API_URL", "PREFECT_API_AUTH_STRING"})


def _service(text: str, name: str) -> dict[str, Any]:
    service: dict[str, Any] = yaml.safe_load(text)["services"][name]
    return service


def parity_problems(prod_text: str, worker_text: str) -> list[str]:
    """Every way the worker's compose file fails to be `pipeline`'s as §4.4 states it."""
    pipeline = _service(prod_text, "pipeline")
    worker = _service(worker_text, "fundlens-worker")
    problems: list[str] = []

    shared: dict[str, str] = pipeline["environment"]
    own: dict[str, str] = worker["environment"]
    expected = shared.keys() | WORKER_ONLY
    problems += [f"{name} is missing from the worker" for name in sorted(expected - own.keys())]
    problems += [f"{name} is only in the worker" for name in sorted(own.keys() - expected)]
    for name in sorted(shared.keys() & own.keys()):
        if shared[name] != own[name]:
            problems.append(f"{name} is {own[name]!r} in the worker, {shared[name]!r} in pipeline")

    probe = ["CMD", *HEALTH_PROBE_ARGV]
    if worker["healthcheck"]["test"] != probe:
        problems.append(
            f"the worker's health check is {worker['healthcheck']['test']!r}, not {probe!r}"
        )

    pipeline_paths = sorted(mount.partition(":")[2] for mount in pipeline["volumes"])
    worker_paths = sorted(mount.partition(":")[2] for mount in worker["volumes"])
    if worker_paths != pipeline_paths:
        problems.append(f"the worker mounts {worker_paths}, pipeline {pipeline_paths}")

    declared: dict[str, dict[str, Any]] = yaml.safe_load(worker_text)["volumes"]
    for mount in worker["volumes"]:
        volume = mount.partition(":")[0]
        if not declared.get(volume, {}).get("external"):
            problems.append(f"the worker's volume {volume} is not declared external")
    return problems


@cache
def _texts() -> tuple[str, str]:
    return PROD.read_text(), WORKER.read_text()


def _edited(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, f"{old!r} is not in the file exactly once"
    return text.replace(old, new)


def test_the_worker_is_pipeline_plus_prefect() -> None:
    prod, worker = _texts()

    assert parity_problems(prod, worker) == []


def test_a_variable_added_to_pipeline_only_fails() -> None:
    prod, worker = _texts()
    anchor = '      KUMA_PUSH_PUBLISH: "${KUMA_PUSH_PUBLISH}"\n'

    edited = _edited(prod, anchor, anchor + '      NEW_KNOB: "${NEW_KNOB:-1}"\n')

    assert parity_problems(edited, worker) == ["NEW_KNOB is missing from the worker"]


def test_a_shared_expression_that_differs_fails() -> None:
    prod, worker = _texts()

    edited = _edited(worker, '"${DUCKDB_THREADS:-6}"', '"${DUCKDB_THREADS:-8}"')

    assert parity_problems(prod, edited) == [
        "DUCKDB_THREADS is '${DUCKDB_THREADS:-8}' in the worker, '${DUCKDB_THREADS:-6}' in pipeline"
    ]


def test_a_health_check_other_than_the_gates_probe_fails() -> None:
    prod, worker = _texts()

    edited = _edited(worker, "timeout=2).status", "timeout=5).status")

    problems = parity_problems(prod, edited)
    assert len(problems) == 1
    assert problems[0].startswith("the worker's health check is ")


def test_a_mount_path_that_differs_fails() -> None:
    prod, worker = _texts()

    edited = _edited(worker, "scratch:/data/fundlens/scratch", "scratch:/data/fundlens/tmp")

    problems = parity_problems(prod, edited)
    assert len(problems) == 1
    assert problems[0].startswith("the worker mounts ")


def test_a_volume_not_declared_external_fails() -> None:
    prod, worker = _texts()

    edited = _edited(
        worker, "    external: true\n    name: lvch8zyndujjzkz16ksys8im_silver\n", "    {}\n"
    )

    assert parity_problems(prod, edited) == ["the worker's volume silver is not declared external"]


def _run_script(*args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["sh", str(SCRIPT), *args],
        env={"PATH": os.environ["PATH"], **env},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_the_start_script_parses() -> None:
    subprocess.run(["sh", "-n", str(SCRIPT)], check=True, timeout=30)


def test_the_start_script_is_executable() -> None:
    # tini runs it by path; the image copies it with the checkout's mode.
    assert os.access(SCRIPT, os.X_OK)


def test_the_start_script_without_a_pool_prints_its_usage() -> None:
    result = _run_script()

    assert result.returncode == 2
    assert "usage: " in result.stderr
    assert "<pool>" in result.stderr


def test_the_start_script_exits_when_the_server_never_answers() -> None:
    # Port 1 on the loopback: nothing listens, so every attempt is refused at once.
    result = _run_script(
        "fundlens-jobs", PREFECT_API_URL="http://127.0.0.1:1/api", FUNDLENS_WORKER_WAIT_SECONDS="0"
    )

    assert result.returncode == 1
    assert result.stderr.strip() == (
        "fundlens-worker: http://127.0.0.1:1/api/health did not answer within 0 s"
    )
