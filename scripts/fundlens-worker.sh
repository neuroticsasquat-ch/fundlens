#!/bin/sh
# Start a Prefect process worker on one work pool (deploy hardening spec §4.8, ADR-0014).
#
#   scripts/fundlens-worker.sh <pool>
#
# Ported from tvbf's scripts/tvbf-worker.sh. The worker resource (docker-compose.worker.yml) runs
# it under tini:
#
#   tini -g -- /app/scripts/fundlens-worker.sh fundlens-jobs
#
# tini reaps what a killed flow run leaves behind and passes a stop signal to the whole group. In
# order, the script:
#
#   1. waits up to 60 s for the server's health endpoint (it needs no auth string), with the
#      image's Python, since the image has no curl;
#   2. runs the version guard, which refuses a server older than the installed Prefect
#      (orchestration/flows/guard.py);
#   3. registers the pool's deployments from the table (orchestration/flows/register.py);
#   4. becomes the worker, which serves GET /health on port 8080 for the compose file's health
#      check. The deploy gate knows it by this argument list (`WORKER_COMMAND` in
#      src/fundlens/deploy_gate.py).
#
# Any step that fails exits non-zero before a worker starts. A container that exits never becomes
# healthy, so Coolify keeps the one it was replacing.
#
# FUNDLENS_WORKER_WAIT_SECONDS shortens step 1's wait for the test that runs this against a closed
# port (tests/unit/test_worker_compose.py). Nothing sets it in production.
set -eu

if [ "$#" -ne 1 ]; then
    echo "usage: $0 <pool>" >&2
    exit 2
fi
pool=$1
: "${PREFECT_API_URL:?must be set to the API URL of the Prefect server}"

prefect_venv=/opt/prefect-venv
health_timeout=${FUNDLENS_WORKER_WAIT_SECONDS:-60}

deadline=$(($(date +%s) + health_timeout))
until python -c 'import sys, urllib.request; urllib.request.urlopen(sys.argv[1], timeout=3)' \
    "$PREFECT_API_URL/health" 2>/dev/null; do
    if [ "$(date +%s)" -ge "$deadline" ]; then
        echo "fundlens-worker: $PREFECT_API_URL/health did not answer within ${health_timeout} s" >&2
        exit 1
    fi
    sleep 2
done

# The flows package is importable from its project directory only.
cd /app/orchestration
"$prefect_venv/bin/python" -m flows.guard
"$prefect_venv/bin/python" -m flows.register --pool "$pool"

exec "$prefect_venv/bin/prefect" worker start --pool "$pool" --type process --with-healthcheck
