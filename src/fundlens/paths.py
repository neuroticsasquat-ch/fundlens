"""Every R2 key and local cache path the pipeline uses (spec §3.4), as pure functions.

R2 keys are relative to the bucket. The local cache mirrors them under `DATA_DIR`
(`local_path`), so a step that downloads an object finds it where the key says it lives, and the
disk can be dropped at any time without losing anything R2 does not hold (ADR-0002).

A build belongs to one jurisdiction and one cycle (CONTEXT.md). A state's bronze, silver and
marker keys have `jurisdiction=<ST>/` before `cycle=`; a key without it is federal, so federal
keys are what they were before states (ADR-0015). This is the one module that knows it.
"""

import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

# The silver tables of the canonical schema (spec §4).
SilverTable = Literal[
    "committee",
    "candidate",
    "candidate_committee_link",
    "race",
    "contributor",
    "contribution",
    "committee_transfer",
    "organization_receipt",
    "jfc_attribution",
    "independent_expenditure",
    "reported_total",
    "candidate_reported_total",
    "operating_expenditure",
    "electioneering_communication",
    "leadership_pac",
    "lobbyist_pac",
    "bundling_report",
    "raw_filing",
    "loan",
    "debt",
    "bundler",
    "ballot_measure",
    "ballot_measure_committee",
    "ballot_measure_spending",
]

# The state-only tables (CONTEXT.md): no federal build has them, since nothing federal is put to
# voters. A state's build lacks any table it has no model for, these too.
STATE_ONLY: frozenset[SilverTable] = frozenset(
    {"ballot_measure", "ballot_measure_committee", "ballot_measure_spending"}
)

# The backfill-pending tables (CONTEXT.md): the silver tables a live build may lack, because it
# was transformed before the table existed. A cycle whose build lacks one reads as having no rows
# of it, in gold (`load.gold`) and in a dataset snapshot (`publish.dataset`). A silver ticket adds
# its table here in the PR that creates it; a backfill that rebuilds every cycle empties it again
# (NEU-2180 emptied it, 2026-11-29). Each must be a dataset table and not a resolved one. Read it
# as `paths.BACKFILL_PENDING`, never imported by name, so a test can replace it.
# The four raw-filing tables stay: NEU-3158 and NEU-3312 rebuilt 2008-2026 only, and the live
# builds of 1980-2006 lack all four (checked 2026-12-23). They go once those cycles are rebuilt.
BACKFILL_PENDING: frozenset[SilverTable] = frozenset({"raw_filing", "loan", "debt", "bundler"})

# The held-out tables (CONTEXT.md): a state's build has them, built and checked every week, and
# nothing reads them yet, because gold and the site are not ready for a state's rows. The load
# leaves them out (`load.gold`), and so a dataset snapshot and `/v1/states` do; the API's itemized
# lists read a cycle as having no rows of one (`api.itemized`). Federal builds are unaffected. The
# ticket that shows the money empties the list: NEU-3144 for `operating_expenditure`. Read it as
# `paths.STATE_HELD_OUT`, never imported by name, so a test can replace it.
STATE_HELD_OUT: frozenset[SilverTable] = frozenset({"operating_expenditure"})

# One completion marker per pipeline step (spec §5.1), named for the state it records.
Step = Literal["extracted", "transformed", "resolved", "loaded", "published"]

# The resolution tables snapshotted to R2 at publish (spec §5.5).
ResolutionTable = Literal["crosswalk", "adjudication"]

# The jurisdiction a key, a marker and a live build belong to unless one is named.
FEDERAL = "US"

BUILD_ID_FORMAT = "%Y%m%dT%H%M%SZ"
_BUILD_ID = re.compile(r"\d{8}T\d{6}Z")
_BUILD_IN_KEY = re.compile(r"/build=(\d{8}T\d{6}Z)(?:/|$)")
_CYCLE_IN_KEY = re.compile(r"/cycle=(\d+)/")
_JURISDICTION = re.compile(r"[A-Z]{2}")
_JURISDICTION_IN_KEY = re.compile(r"/jurisdiction=([A-Z]{2})/")
_MODEL_KEY = re.compile(r"resolution/model/(\d{8}T\d{6}Z)\.json")
_DOWNLOAD_DATE = re.compile(r"/(\d{4}-\d{2}-\d{2})\.(?:zip|csv|json)\Z")

# Every completion marker of every cycle lives under here (`markers_dir`).
MARKERS_PREFIX = "markers/"

# Each cycle's live build, rewritten on every publish and rollback (`markers.read_live`).
LIVE_BUILDS = f"{MARKERS_PREFIX}live.json"

# Every saved Splink model (`resolution_model`).
MODEL_PREFIX = "resolution/model/"
# Each finished `resolve --full` run's record, under its model's version (`resolution_run`).
RUN_PREFIX = "resolution/run/"

# The DIME reference files resolution is scored against (ADR-0009).
DIME_PREFIX = "reference/dime/"

# `silver/contribution` is split into donor_id % 256 buckets (spec §3.4).
BUCKETS = 256


def format_build_id(started_at: datetime) -> str:
    """The `build_id` for a run that started at `started_at`: `YYYYMMDDTHHMMSSZ`, in UTC."""
    if started_at.tzinfo is None:
        raise ValueError("started_at must be timezone-aware")
    return started_at.astimezone(UTC).strftime(BUILD_ID_FORMAT)


def parse_build_id(build_id: str) -> datetime:
    """The run start a `build_id` encodes, as an aware UTC datetime."""
    _check_build_id(build_id)
    return datetime.strptime(build_id, BUILD_ID_FORMAT).replace(tzinfo=UTC)


def _check_build_id(build_id: str) -> None:
    # A `build_id` reaches these functions from `--build-id` on the command line; a malformed one
    # would otherwise write a build directory no reader ever resolves.
    if not _BUILD_ID.fullmatch(build_id):
        raise ValueError(f"build_id {build_id!r} is not YYYYMMDDTHHMMSSZ")


def _check_cycle(cycle: int) -> None:
    # Two-year cycles are named for their even closing year, in every jurisdiction.
    if cycle < 1 or cycle % 2:
        raise ValueError(f"cycle {cycle} is not an even year")


def check_jurisdiction(jurisdiction: str) -> None:
    """Raise `ValueError` unless `jurisdiction` is `US` or a state's two capital letters."""
    if not _JURISDICTION.fullmatch(jurisdiction):
        raise ValueError(f"jurisdiction {jurisdiction!r} is not two capital letters")


def _cycle_segment(cycle: int, jurisdiction: str) -> str:
    """`cycle=<c>/`, after `jurisdiction=<ST>/` for a state (ADR-0015)."""
    _check_cycle(cycle)
    check_jurisdiction(jurisdiction)
    state = "" if jurisdiction == FEDERAL else f"jurisdiction={jurisdiction}/"
    return f"{state}cycle={cycle}/"


def bronze_cycle_dir(cycle: int, jurisdiction: str = FEDERAL) -> str:
    """Every download of every file of one cycle: `bronze/cycle=<c>/`."""
    return f"bronze/{_cycle_segment(cycle, jurisdiction)}"


def bronze_dir(cycle: int, file: str, jurisdiction: str = FEDERAL) -> str:
    """Every download of one bulk file for one cycle: `bronze/cycle=<c>/<file>/`."""
    return f"{bronze_cycle_dir(cycle, jurisdiction)}{file}/"


def bronze_zip(cycle: int, file: str, download_date: date, jurisdiction: str = FEDERAL) -> str:
    """One bulk zip, as downloaded on `download_date`: `bronze/cycle=<c>/<file>/<date>.zip`."""
    return f"{bronze_dir(cycle, file, jurisdiction)}{download_date.isoformat()}.zip"


def bronze_csv(cycle: int, file: str, download_date: date, jurisdiction: str = FEDERAL) -> str:
    """One bulk CSV, as downloaded on `download_date`: `bronze/cycle=<c>/<file>/<date>.csv`.

    An undated file is kept under each cycle it is extracted for, like any other."""
    return f"{bronze_dir(cycle, file, jurisdiction)}{download_date.isoformat()}.csv"


def bronze_json(cycle: int, file: str, download_date: date, jurisdiction: str = FEDERAL) -> str:
    """One API response, as downloaded on `download_date`: `bronze/cycle=<c>/<file>/<date>.json`.

    Only a state has such files."""
    return f"{bronze_dir(cycle, file, jurisdiction)}{download_date.isoformat()}.json"


def bronze_archive_dir(archive: str, name: str) -> str:
    """Every download of one day of one FEC day archive: `bronze/<archive>/<name>/`.

    `name` is the day zip's own: `20240101`, `20240101_2` for the day's second zip, or the range
    zip's `19970620-20010201`."""
    return f"bronze/{archive}/{name}/"


def bronze_archive_zip(archive: str, name: str, download_date: date) -> str:
    """One day zip, as downloaded on `download_date`: `bronze/<archive>/<name>/<date>.zip`."""
    return f"{bronze_archive_dir(archive, name)}{download_date.isoformat()}.zip"


def bronze_paper_dir(file_num: int | None = None) -> str:
    """The paper filings of bronze: `bronze/paper/`, or every download of one, `bronze/paper/<file
    number>/` (`fec.paper`, NEU-3157). A paper filing is no cycle's and no day's: FEC numbers it
    as it numbers an electronic one, and it is fetched by that number."""
    return "bronze/paper/" if file_num is None else f"bronze/paper/{file_num}/"


def bronze_paper_filing(file_num: int, download_date: date) -> str:
    """One paper filing as downloaded on `download_date`: `bronze/paper/<number>/<date>.fec`."""
    return f"{bronze_paper_dir(file_num)}{download_date.isoformat()}.fec"


def parsed_paper_dir() -> str:
    """Every parse of the paper filings of bronze: `parsed/paper/` (`fec.raw_filings`). Every
    filing bronze holds is read together, unlike an archive's days: they are a few hundred small
    files, and what is read changes whenever one is added."""
    return "parsed/paper/"


def parsed_paper(download_date: date) -> str:
    """The Parquet read out of the paper filings of bronze, named for the download date of the
    newest of them: `parsed/paper/<date>/`."""
    return f"{parsed_paper_dir()}{download_date.isoformat()}/"


def parsed_archive_dir(archive: str) -> str:
    """Every parsed day of one FEC day archive: `parsed/<archive>/`. Raw filings read out of a
    day's bronze zip (`fec.raw_filings`), kept in R2 beside silver and in no cycle's build."""
    return f"parsed/{archive}/"


def parsed_dir(archive: str, name: str) -> str:
    """Every parse of one day of one FEC day archive: `parsed/<archive>/<name>/`."""
    return f"{parsed_archive_dir(archive)}{name}/"


def parsed_day(archive: str, name: str, download_date: date) -> str:
    """The Parquet read out of the day zip downloaded on `download_date`:
    `parsed/<archive>/<name>/<date>/`, named for the bronze object it was read from."""
    return f"{parsed_dir(archive, name)}{download_date.isoformat()}/"


def download_date_of(key: str) -> str:
    """The ISO download date a bronze key ends in, zip, CSV or JSON: `2026-11-02` for
    `bronze/cycle=2026/indiv/2026-11-02.zip`. Raises `ValueError` for any other key."""
    match = _DOWNLOAD_DATE.search(key)
    if match is None:
        raise ValueError(f"{key!r} is not a bronze file's key")
    return match.group(1)


def silver_cycle_dir(table: SilverTable, cycle: int, jurisdiction: str = FEDERAL) -> str:
    """Every build of one cycle of a silver table: `silver/<table>/cycle=<c>/`."""
    return f"silver/{table}/{_cycle_segment(cycle, jurisdiction)}"


def silver_partition(
    table: SilverTable, cycle: int, build_id: str, jurisdiction: str = FEDERAL
) -> str:
    """The directory holding one build of one cycle of a silver table."""
    _check_build_id(build_id)
    return f"{silver_cycle_dir(table, cycle, jurisdiction)}build={build_id}"


def silver_bucket(cycle: int, build_id: str, bucket: int, jurisdiction: str = FEDERAL) -> str:
    """One `donor_id % 256` bucket of a `silver/contribution` build, named in two-digit hex."""
    if not 0 <= bucket < BUCKETS:
        raise ValueError(f"bucket {bucket} is outside 0..{BUCKETS - 1}")
    partition = silver_partition("contribution", cycle, build_id, jurisdiction)
    return f"{partition}/bucket={bucket:02x}"


def rewrite_sentinel(cycle: int, build_id: str, jurisdiction: str = FEDERAL) -> str:
    """The object a donor_id rewrite of a `silver/contribution` build holds while it replaces the
    build's parts in R2 (`resolve.crosswalk`): while it exists, the parts are not to be read."""
    return f"{silver_partition('contribution', cycle, build_id, jurisdiction)}/_rewriting"


def part(index: int) -> str:
    """The file name of the `index`th Parquet part in a partition or bucket."""
    return f"part-{index:04d}.parquet"


def resolution_snapshot(build_id: str, table: ResolutionTable) -> str:
    """The snapshot of a resolution table taken when `build_id` was published."""
    _check_build_id(build_id)
    return f"resolution/build={build_id}/{table}.parquet"


def markers_dir(cycle: int, jurisdiction: str = FEDERAL) -> str:
    """Every marker of every build of one cycle: `markers/cycle=<c>/`."""
    return f"{MARKERS_PREFIX}{_cycle_segment(cycle, jurisdiction)}"


def marker(cycle: int, build_id: str, step: Step, jurisdiction: str = FEDERAL) -> str:
    """The completion marker `step` writes for one build of one cycle (spec §5.1)."""
    _check_build_id(build_id)
    return f"{markers_dir(cycle, jurisdiction)}build={build_id}/{step}.json"


def build_of(key: str) -> str | None:
    """The `build_id` in a silver or marker key's `build=` segment, or None if it has none.

    How a step lists the builds under a cycle prefix: `build_id`s are `YYYYMMDDTHHMMSSZ`, so
    sorting the results sorts them by run start.
    """
    match = _BUILD_IN_KEY.search(key)
    return match.group(1) if match else None


def cycle_of(key: str) -> int | None:
    """The cycle in a silver or marker key's `cycle=` segment, or None if it has none."""
    match = _CYCLE_IN_KEY.search(key)
    return int(match.group(1)) if match else None


def jurisdiction_of(key: str) -> str:
    """The jurisdiction of a bronze, silver or marker key: its `jurisdiction=` segment's, or
    `US` for a key with none. A listing of a whole tree holds every jurisdiction's keys."""
    match = _JURISDICTION_IN_KEY.search(key)
    return match.group(1) if match else FEDERAL


def resolution_model(version: str) -> str:
    """The trained Splink model `version`, as JSON: `resolution/model/<version>.json`.

    A model's version is the `build_id` of the `resolve --full` run that trained it, so key
    order is training order.
    """
    _check_build_id(version)
    return f"{MODEL_PREFIX}{version}.json"


def resolution_run(version: str) -> str:
    """What the `resolve --full` run that trained model `version` applied, as JSON:
    `resolution/run/<version>.json` (`resolve.runner.RunRecord`, NEU-2056)."""
    _check_build_id(version)
    return f"{RUN_PREFIX}{version}.json"


def _trial_dir(cycle: int, jurisdiction: str) -> str:
    return f"resolution/trial/{_cycle_segment(cycle, jurisdiction)}"


def resolution_trial_joins(cycle: int, jurisdiction: str) -> str:
    """What each contributor key of a state's cycle would join, by its last trial resolve
    (`resolve.runner.resolve_trial`): `resolution/trial/jurisdiction=<ST>/cycle=<c>/join.parquet`.
    It names people, so it stays in the private bucket."""
    return f"{_trial_dir(cycle, jurisdiction)}join.parquet"


def resolution_trial_record(cycle: int, jurisdiction: str) -> str:
    """What that trial ran with and its counts, as JSON, beside the joins:
    `…/trial.json` (`resolve.runner.TrialRecord`)."""
    return f"{_trial_dir(cycle, jurisdiction)}trial.json"


def _labels_dir(cycle: int, jurisdiction: str) -> str:
    return f"resolution/labels/{_cycle_segment(cycle, jurisdiction)}"


def resolution_samples_dir(cycle: int, jurisdiction: str) -> str:
    """Every sample drawn from the trials of a state's cycle (`resolution_sample`)."""
    return f"{_labels_dir(cycle, jurisdiction)}sample/"


def resolution_sample(cycle: int, jurisdiction: str, sample_id: str) -> str:
    """One join check's sampled pairs (`resolve.join_check.Sample`):
    `resolution/labels/jurisdiction=<ST>/cycle=<c>/sample/<id>.json`. It names people, so it stays
    in the private bucket."""
    return f"{resolution_samples_dir(cycle, jurisdiction)}{sample_id}.json"


def resolution_labels(cycle: int, jurisdiction: str) -> str:
    """The labels the join check's models have given the pairs of a state's cycle, whichever sample
    they were drawn in: `resolution/labels/jurisdiction=<ST>/cycle=<c>/model.json`. In the private
    bucket, as the samples are."""
    return f"{_labels_dir(cycle, jurisdiction)}model.json"


def model_version_of(key: str) -> str | None:
    """The version of the saved model at `key`, or None if `key` is not one."""
    match = _MODEL_KEY.fullmatch(key)
    return match.group(1) if match else None


def reference_dime_raw(version: str, cycle: int) -> str:
    """The DIME contribution file for `cycle` as downloaded:
    `reference/dime/v<version>/contribDB_<cycle>.csv.gz`."""
    _check_cycle(cycle)
    return f"{DIME_PREFIX}v{version}/contribDB_{cycle}.csv.gz"


def reference_dime(version: str, cycle: int) -> str:
    """The FEC individual rows of that file, slimmed:
    `reference/dime/v<version>/cycle=<cycle>/fec_individual.parquet`."""
    _check_cycle(cycle)
    return f"{DIME_PREFIX}v{version}/cycle={cycle}/fec_individual.parquet"


# The public dataset (spec §9), in the public bucket: one directory per snapshot, by its date,
# and `latest/`, a copy of the newest.
DATASET_PREFIX = "v1/"
DATASET_LATEST = f"{DATASET_PREFIX}latest/"
_SNAPSHOT_DIR = re.compile(rf"{DATASET_PREFIX}(\d{{4}}-\d{{2}}-\d{{2}})/")


def dataset_partition(table: SilverTable, cycle: int, jurisdiction: str = FEDERAL) -> str:
    """One silver table's cycle below a snapshot's directory: `<table>/cycle=<c>/`, after
    `jurisdiction=<ST>/` for a state, so `<table>/cycle=*/` is federal only (ADR-0015)."""
    return f"{table}/{_cycle_segment(cycle, jurisdiction)}"


def dataset_snapshot(snapshot_date: date) -> str:
    """One dataset snapshot's directory in the public bucket: `v1/<YYYY-MM-DD>/`."""
    return f"{DATASET_PREFIX}{snapshot_date.isoformat()}/"


def snapshot_date_of(prefix: str) -> date | None:
    """The date of the snapshot directory `prefix` (`v1/2026-11-22/`), or None when it is not
    one (`v1/latest/`, `v1/schema/`)."""
    match = _SNAPSHOT_DIR.fullmatch(prefix)
    if match is None:
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        # Shaped like a date and not one (`v1/2026-13-40/`): not a snapshot.
        return None


def local_path(data_dir: Path, key: str) -> Path:
    """Where the local cache keeps the object at `key`."""
    return data_dir / key


def scratch_dir(data_dir: Path) -> Path:
    """DuckDB's `temp_directory`. Local only: nothing in it outlives a run."""
    return data_dir / "scratch"


def resolution_dir(data_dir: Path) -> Path:
    """The Splink model and DuckDB working file. Local only: R2 keeps the snapshots."""
    return data_dir / "resolution"


def resolution_database(data_dir: Path) -> Path:
    """Resolution's DuckDB working file: the `contributor` keys it linked and their `cluster`s,
    which the crosswalk reads. Local only, rebuilt by every `resolve --full`."""
    return resolution_dir(data_dir) / "resolve.duckdb"
