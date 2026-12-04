# scripts/

Shell scripts the prod image carries, copied to `/app/scripts/` and readable by its user
`fundlens` (deploy hardening spec §4.6). `fundlens-worker.sh` is the worker's start script:
`docker-compose.worker.yml` runs it under `tini`, so it is committed executable (spec §4.4, §4.8).

Every file here is in `deploy/watch-paths.txt` (`scripts/**`), so a change to one deploys.
