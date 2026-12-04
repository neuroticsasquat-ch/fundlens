# scripts/

Shell scripts the prod image carries, copied to `/app/scripts/` and readable by its user
`fundlens` (deploy hardening spec §4.6). The worker's start script, `fundlens-worker.sh`, lands
here with NEU-2719 (spec §4.4).

Every file here is in `deploy/watch-paths.txt` (`scripts/**`), so a change to one deploys.
