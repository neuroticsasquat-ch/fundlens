"""The R2 and local path layout of spec §3.4."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from functools import partial
from pathlib import Path

import pytest

from fundlens import paths

BUILD = "20261102T030000Z"


@pytest.mark.parametrize(
    ("built", "expected"),
    [
        (
            paths.bronze_zip(2026, "indiv", date(2026, 11, 2)),
            "bronze/cycle=2026/indiv/2026-11-02.zip",
        ),
        (paths.bronze_dir(2024, "cm"), "bronze/cycle=2024/cm/"),
        (paths.silver_cycle_dir("contribution", 2024), "silver/contribution/cycle=2024/"),
        (paths.markers_dir(2026), "markers/cycle=2026/"),
        (
            f"{paths.silver_partition('committee', 2024, BUILD)}/{paths.part(0)}",
            f"silver/committee/cycle=2024/build={BUILD}/part-0000.parquet",
        ),
        (
            f"{paths.silver_bucket(2024, BUILD, 0)}/{paths.part(12)}",
            f"silver/contribution/cycle=2024/build={BUILD}/bucket=00/part-0012.parquet",
        ),
        (
            f"{paths.silver_bucket(2024, BUILD, 255)}/{paths.part(0)}",
            f"silver/contribution/cycle=2024/build={BUILD}/bucket=ff/part-0000.parquet",
        ),
        (
            paths.resolution_snapshot(BUILD, "crosswalk"),
            f"resolution/build={BUILD}/crosswalk.parquet",
        ),
        (
            paths.resolution_snapshot(BUILD, "adjudication"),
            f"resolution/build={BUILD}/adjudication.parquet",
        ),
        (paths.resolution_model(BUILD), f"resolution/model/{BUILD}.json"),
        (paths.resolution_run(BUILD), f"resolution/run/{BUILD}.json"),
        (
            paths.resolution_trial_joins(2024, "MA"),
            "resolution/trial/jurisdiction=MA/cycle=2024/join.parquet",
        ),
        (
            paths.resolution_trial_record(2024, "MA"),
            "resolution/trial/jurisdiction=MA/cycle=2024/trial.json",
        ),
        (
            paths.resolution_sample(2024, "MA", "0123456789ab"),
            "resolution/labels/jurisdiction=MA/cycle=2024/sample/0123456789ab.json",
        ),
        *[
            (
                paths.resolution_labels(2024, "MA", labeller),
                f"resolution/labels/jurisdiction=MA/cycle=2024/{labeller}.json",
            )
            for labeller in ("model", "person")
        ],
        (paths.reference_dime_raw("4.0", 2024), "reference/dime/v4.0/contribDB_2024.csv.gz"),
        (
            paths.reference_dime("4.0", 2024),
            "reference/dime/v4.0/cycle=2024/fec_individual.parquet",
        ),
        (paths.dataset_snapshot(date(2026, 11, 22)), "v1/2026-11-22/"),
        (paths.DATASET_LATEST, "v1/latest/"),
        *[
            (paths.marker(2026, BUILD, step), f"markers/cycle=2026/build={BUILD}/{step}.json")
            for step in ("extracted", "transformed", "resolved", "loaded", "published")
        ],
    ],
)
def test_builds_every_example_path_in_the_spec(built: str, expected: str) -> None:
    assert built == expected


# Every key that belongs to a jurisdiction: how to build it, the federal key, which must never
# change, and a state's form of it (ADR-0015).
JURISDICTION_KEYS: list[tuple[Callable[..., str], str, str]] = [
    (
        partial(paths.bronze_dir, 2024, "reports"),
        "bronze/cycle=2024/reports/",
        "bronze/jurisdiction=MA/cycle=2024/reports/",
    ),
    (
        partial(paths.bronze_zip, 2024, "reports", date(2026, 11, 2)),
        "bronze/cycle=2024/reports/2026-11-02.zip",
        "bronze/jurisdiction=MA/cycle=2024/reports/2026-11-02.zip",
    ),
    (
        partial(paths.bronze_csv, 2024, "reports", date(2026, 11, 2)),
        "bronze/cycle=2024/reports/2026-11-02.csv",
        "bronze/jurisdiction=MA/cycle=2024/reports/2026-11-02.csv",
    ),
    (
        partial(paths.silver_cycle_dir, "contribution", 2024),
        "silver/contribution/cycle=2024/",
        "silver/contribution/jurisdiction=MA/cycle=2024/",
    ),
    (
        partial(paths.silver_partition, "committee", 2024, BUILD),
        f"silver/committee/cycle=2024/build={BUILD}",
        f"silver/committee/jurisdiction=MA/cycle=2024/build={BUILD}",
    ),
    (
        partial(paths.silver_bucket, 2024, BUILD, 255),
        f"silver/contribution/cycle=2024/build={BUILD}/bucket=ff",
        f"silver/contribution/jurisdiction=MA/cycle=2024/build={BUILD}/bucket=ff",
    ),
    (
        partial(paths.rewrite_sentinel, 2024, BUILD),
        f"silver/contribution/cycle=2024/build={BUILD}/_rewriting",
        f"silver/contribution/jurisdiction=MA/cycle=2024/build={BUILD}/_rewriting",
    ),
    (
        partial(paths.bronze_cycle_dir, 2024),
        "bronze/cycle=2024/",
        "bronze/jurisdiction=MA/cycle=2024/",
    ),
    (
        partial(paths.markers_dir, 2024),
        "markers/cycle=2024/",
        "markers/jurisdiction=MA/cycle=2024/",
    ),
    (
        partial(paths.marker, 2024, BUILD, "transformed"),
        f"markers/cycle=2024/build={BUILD}/transformed.json",
        f"markers/jurisdiction=MA/cycle=2024/build={BUILD}/transformed.json",
    ),
]


@pytest.mark.parametrize(("key", "federal", "state"), JURISDICTION_KEYS)
def test_a_federal_key_is_as_it_was_and_a_states_names_it_before_the_cycle(
    key: Callable[..., str], federal: str, state: str
) -> None:
    assert key() == federal
    assert key(jurisdiction="US") == federal
    assert key(jurisdiction="MA") == state


@pytest.mark.parametrize("jurisdiction", ["ma", "", "MASS", "M/"])
def test_rejects_a_jurisdiction_that_is_not_two_capital_letters(jurisdiction: str) -> None:
    with pytest.raises(ValueError, match="jurisdiction"):
        paths.marker(2024, BUILD, "transformed", jurisdiction=jurisdiction)


@pytest.mark.parametrize(("key", "federal", "state"), JURISDICTION_KEYS)
def test_reads_the_jurisdiction_cycle_and_build_back_from_a_key(
    key: Callable[..., str], federal: str, state: str
) -> None:
    assert paths.jurisdiction_of(federal) == "US"
    assert paths.jurisdiction_of(state) == "MA"
    assert paths.cycle_of(state) == paths.cycle_of(federal)
    assert paths.build_of(state) == paths.build_of(federal)


@pytest.mark.parametrize(
    "started_at",
    [
        datetime(2026, 11, 2, 3, 0, 0, tzinfo=UTC),
        datetime(1980, 1, 1, 0, 0, 0, tzinfo=UTC),
        datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC),
    ],
)
def test_build_id_round_trips(started_at: datetime) -> None:
    build_id = paths.format_build_id(started_at)

    assert paths.parse_build_id(build_id) == started_at


def test_build_id_is_the_utc_time_of_run_start() -> None:
    # 03:00 box time in Berlin summer is 01:00 UTC; microseconds don't survive.
    started_at = datetime(2026, 7, 5, 3, 0, 0, 999, tzinfo=timezone(timedelta(hours=2)))

    assert paths.format_build_id(started_at) == "20260705T010000Z"


def test_build_id_needs_an_aware_datetime() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        paths.format_build_id(datetime(2026, 11, 2, 3, 0, 0))


@pytest.mark.parametrize("build_id", ["2026-11-02T03:00:00Z", "20261102T030000", "latest", ""])
def test_rejects_a_malformed_build_id(build_id: str) -> None:
    with pytest.raises(ValueError, match="YYYYMMDDTHHMMSSZ"):
        paths.marker(2026, build_id, "transformed")


@pytest.mark.parametrize("cycle", [2025, 0, -2])
def test_rejects_a_cycle_that_is_not_an_even_year(cycle: int) -> None:
    with pytest.raises(ValueError, match="even year"):
        paths.silver_partition("committee", cycle, BUILD)


@pytest.mark.parametrize(
    ("key", "build_id"),
    [
        (f"silver/committee/cycle=2024/build={BUILD}/part-0000.parquet", BUILD),
        (f"silver/contribution/cycle=2024/build={BUILD}/bucket=ff/part-0000.parquet", BUILD),
        (f"markers/cycle=2026/build={BUILD}/transformed.json", BUILD),
        (f"silver/committee/cycle=2024/build={BUILD}", BUILD),
        ("silver/committee/cycle=2024/", None),
        ("bronze/cycle=2026/indiv/2026-11-02.zip", None),
        # Not a build id: the segment has to be the whole `YYYYMMDDTHHMMSSZ`.
        ("silver/committee/cycle=2024/build=latest/part-0000.parquet", None),
    ],
)
def test_build_of_reads_the_build_segment_of_a_key(key: str, build_id: str | None) -> None:
    assert paths.build_of(key) == build_id


@pytest.mark.parametrize(
    ("key", "cycle"),
    [
        (f"markers/cycle=2026/build={BUILD}/transformed.json", 2026),
        (f"silver/contributor/cycle=1980/build={BUILD}/part-0000.parquet", 1980),
        ("bronze/cycle=2024/indiv/2026-11-02.zip", 2024),
        (paths.resolution_model(BUILD), None),
    ],
)
def test_cycle_of_reads_the_cycle_segment_of_a_key(key: str, cycle: int | None) -> None:
    assert paths.cycle_of(key) == cycle


def test_a_model_version_is_a_build_id() -> None:
    with pytest.raises(ValueError, match="not YYYYMMDDTHHMMSSZ"):
        paths.resolution_model("latest")
    with pytest.raises(ValueError, match="not YYYYMMDDTHHMMSSZ"):
        paths.resolution_run("latest")


@pytest.mark.parametrize(
    ("key", "version"),
    [
        (f"resolution/model/{BUILD}.json", BUILD),
        (f"resolution/model/{BUILD}.json.part", None),
        ("resolution/model/latest.json", None),
        (f"resolution/build={BUILD}/crosswalk.parquet", None),
    ],
)
def test_model_version_of_reads_a_saved_models_key(key: str, version: str | None) -> None:
    assert paths.model_version_of(key) == version


@pytest.mark.parametrize("built", [paths.reference_dime_raw, paths.reference_dime])
def test_a_dime_key_needs_an_even_cycle(built: Callable[[str, int], str]) -> None:
    with pytest.raises(ValueError, match="not an even year"):
        built("4.0", 2023)


@pytest.mark.parametrize("bucket", [-1, 256])
def test_rejects_a_bucket_outside_256(bucket: int) -> None:
    with pytest.raises(ValueError, match="outside 0..255"):
        paths.silver_bucket(2024, BUILD, bucket)


def test_the_local_cache_mirrors_the_r2_key() -> None:
    data_dir = Path("/data/fundlens")
    key = paths.bronze_zip(2026, "indiv", date(2026, 11, 2))

    assert paths.local_path(data_dir, key) == Path(
        "/data/fundlens/bronze/cycle=2026/indiv/2026-11-02.zip"
    )
    assert paths.scratch_dir(data_dir) == Path("/data/fundlens/scratch")
    assert paths.resolution_dir(data_dir) == Path("/data/fundlens/resolution")


@pytest.mark.parametrize(
    ("prefix", "expected"),
    [
        ("v1/2026-11-22/", date(2026, 11, 22)),
        ("v1/latest/", None),
        ("v1/schema/", None),
        ("v1/2026-11-22", None),
        ("v1/2026-13-40/", None),
        ("v2/2026-11-22/", None),
    ],
)
def test_snapshot_date_of_reads_only_a_snapshot_directory(
    prefix: str, expected: date | None
) -> None:
    assert paths.snapshot_date_of(prefix) == expected


def test_a_csvs_bronze_key_ends_in_csv() -> None:
    assert (
        paths.bronze_csv(2024, "committee_summary", date(2026, 11, 2))
        == "bronze/cycle=2024/committee_summary/2026-11-02.csv"
    )


def test_a_json_responses_bronze_key_ends_in_json() -> None:
    assert (
        paths.bronze_json(2024, "districts", date(2026, 11, 2), "MA")
        == "bronze/jurisdiction=MA/cycle=2024/districts/2026-11-02.json"
    )


@pytest.mark.parametrize(
    "key",
    [
        "bronze/cycle=2026/indiv/2026-11-02.zip",
        "bronze/cycle=2026/lobbyist/2026-11-02.csv",
        "bronze/jurisdiction=MA/cycle=2026/districts/2026-11-02.json",
    ],
)
def test_download_date_of_reads_a_bronze_keys_date(key: str) -> None:
    # What `load.gold` records as a file's source date: a bare ISO date, whatever the suffix.
    assert paths.download_date_of(key) == "2026-11-02"
    assert date.fromisoformat(paths.download_date_of(key)) == date(2026, 11, 2)


@pytest.mark.parametrize(
    "key", ["bronze/cycle=2026/indiv/", "bronze/cycle=2026/indiv/2026-11-02.zip.part"]
)
def test_download_date_of_refuses_any_other_key(key: str) -> None:
    with pytest.raises(ValueError, match="bronze"):
        paths.download_date_of(key)
