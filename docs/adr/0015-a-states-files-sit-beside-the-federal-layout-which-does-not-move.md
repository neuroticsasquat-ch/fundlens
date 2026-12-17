---
status: accepted
---

# A state's files sit beside the federal layout, which does not move

Every R2 key, marker and dataset path was `<table>/cycle=<cycle>/…`, with nothing to say whose data it is. A state's 2024 build would collide with FEC's. Silver's rows already carry `jurisdiction`, so the paths were the gap.

**A state's path has `jurisdiction=<ST>/` before `cycle=`. A path without it is federal.** The same holds in the private bucket, on local disk, in the markers and in the public dataset. `markers/live.json` and `gold.meta` keep `cycles` as the federal map and gain `jurisdictions` beside it.

The reason is the public dataset. Anyone already reading `contribution/cycle=2024/*.parquet`, or `contribution/cycle=*/`, reads exactly the rows they read before. Were state rows in those folders, every such script's totals would change without a word. Federal builds also stay readable where they are, with nothing to copy.

Rejected: `jurisdiction=US/` on federal paths too (uniform, but it moves every published path, which means a `v2/` and two versions to maintain, and it rewrites every build for no reader's gain); state rows inside the cycle folders (a silent change to everyone's totals); a bucket per state (the crosswalk and the donors are shared).

## Consequences

- The layout is uneven for good: an absent `jurisdiction=` means `US`. `paths.py` is the one place that knows it.
- Reading all jurisdictions takes two globs, which the dataset README shows.
- `donor.parquet` is shared, so its totals do change when a state arrives. It gains `total_federal`, and the CHANGELOG says so.
- Spec: `docs/specs/fundlens-state-foundation-first-state-project-spec.md` §3.1, §3.6.
