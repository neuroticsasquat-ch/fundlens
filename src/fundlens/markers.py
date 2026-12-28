"""Per-step completion markers in R2 (spec §5.1), and the manifest of each cycle's live build.

A marker says one step finished for one build of one cycle; `run` skips a step whose marker
exists, which is what lets a crashed run resume with `--build-id`. Its JSON is the M1 shared
contract: `{build_id, step, cycle, started_at, finished_at, row_counts, duration_s}`, and, on a
state's `extracted` marker alone, `not_kept` when an API response was not kept.

The manifest, `markers/live.json`, is `{"cycles": {"<cycle>": "<build_id>", …}, "jurisdictions":
{"<ST>": {"<cycle>": "<build_id>", …}}}`: the build of each cycle that the live `gold` was loaded
from (NEU-2059), federal under `cycles` and each state's under `jurisdictions` (ADR-0015). A
manifest without the second key, written before states, is federal only. `publish` and
`--rollback` rewrite it from `gold.meta` (`cycles` and `jurisdictions`) after every swap; `load`
reads it to rebuild gold from every cycle of every jurisdiction, the cycle being loaded from its
new build and the others from their live ones.

A marker's key says whose build it is (`paths`); its JSON does not.
"""

from collections.abc import Mapping
from datetime import datetime

from pydantic import AwareDatetime, BaseModel, Field

from fundlens import paths
from fundlens.paths import FEDERAL, Step
from fundlens.r2 import R2


class Marker(BaseModel):
    build_id: str
    step: Step
    cycle: int
    started_at: AwareDatetime
    finished_at: AwareDatetime
    # Rows written, per table the step wrote.
    row_counts: dict[str, int]
    duration_s: float
    # The files whose response a state's extract did not keep, and read an earlier copy of (state
    # foundation spec §4). In the JSON only when there are some.
    not_kept: tuple[str, ...] = ()


def write(
    step: Step,
    store: R2,
    *,
    cycle: int,
    build_id: str,
    started_at: datetime,
    finished_at: datetime,
    row_counts: dict[str, int],
    jurisdiction: str = FEDERAL,
    not_kept: tuple[str, ...] = (),
) -> Marker:
    """Record that `step` finished; the marker written."""
    marker = Marker(
        build_id=build_id,
        step=step,
        cycle=cycle,
        started_at=started_at,
        finished_at=finished_at,
        row_counts=row_counts,
        duration_s=(finished_at - started_at).total_seconds(),
        not_kept=not_kept,
    )
    key = paths.marker(cycle, build_id, step, jurisdiction)
    store.put(key, marker.model_dump_json(exclude_defaults=True).encode())
    return marker


def read(
    step: Step, store: R2, *, cycle: int, build_id: str, jurisdiction: str = FEDERAL
) -> Marker | None:
    """The marker `step` wrote for this build, or None if it has not finished."""
    try:
        raw = store.get(paths.marker(cycle, build_id, step, jurisdiction))
    except FileNotFoundError:
        return None
    return Marker.model_validate_json(raw)


def exists(
    step: Step, store: R2, *, cycle: int, build_id: str, jurisdiction: str = FEDERAL
) -> bool:
    return store.exists(paths.marker(cycle, build_id, step, jurisdiction))


class LiveBuilds(BaseModel):
    # The federal builds.
    cycles: dict[int, str]
    # Each state's, by its code.
    jurisdictions: dict[str, dict[int, str]] = Field(default_factory=dict[str, dict[int, str]])


def _read_manifest(store: R2) -> LiveBuilds:
    try:
        raw = store.get(paths.LIVE_BUILDS)
    except FileNotFoundError:
        return LiveBuilds(cycles={})
    return LiveBuilds.model_validate_json(raw)


def read_live(store: R2, jurisdiction: str = FEDERAL) -> dict[int, str]:
    """Each cycle's live build of one jurisdiction, in cycle order; empty before its first
    publish."""
    paths.check_jurisdiction(jurisdiction)
    manifest = _read_manifest(store)
    builds = (
        manifest.cycles if jurisdiction == FEDERAL else manifest.jurisdictions.get(jurisdiction, {})
    )
    return dict(sorted(builds.items()))


def write_live(store: R2, builds: Mapping[int, str], jurisdiction: str = FEDERAL) -> None:
    """Record `builds` as each cycle's live build of one jurisdiction, keeping the others'."""
    paths.check_jurisdiction(jurisdiction)
    manifest = _read_manifest(store)
    ordered = dict(sorted(builds.items()))
    if jurisdiction == FEDERAL:
        manifest.cycles = ordered
    elif ordered:
        states = manifest.jurisdictions | {jurisdiction: ordered}
        manifest.jurisdictions = dict(sorted(states.items()))
    else:
        manifest.jurisdictions.pop(jurisdiction, None)
    store.put(paths.LIVE_BUILDS, manifest.model_dump_json().encode())


def read_all_live(store: R2) -> dict[str, dict[int, str]]:
    """Each cycle's live build of every jurisdiction that has one, `US` among them."""
    manifest = _read_manifest(store)
    every = {paths.FEDERAL: manifest.cycles} | manifest.jurisdictions
    return {each: dict(sorted(builds.items())) for each, builds in every.items() if builds}
