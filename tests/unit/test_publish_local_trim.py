"""What publish deletes from the local silver (NEU-3160): the disk is a cache of R2 (ADR-0002)."""

from pathlib import Path

from fundlens import paths
from fundlens.paths import SilverTable
from fundlens.publish.gold import _trim_local  # pyright: ignore[reportPrivateUsage]

OLD, LIVE, NEWER = "20261101T000000Z", "20261108T000000Z", "20261115T000000Z"


def make(data_dir: Path, cycle: int, *builds: str) -> None:
    tables: tuple[SilverTable, ...] = ("contribution", "race")
    for table in tables:
        for build in builds:
            partition = data_dir / paths.silver_partition(table, cycle, build)
            partition.mkdir(parents=True)
            (partition / paths.part(0)).write_bytes(b"x")


def builds(data_dir: Path, cycle: int, table: str = "contribution") -> set[str]:
    cycle_dir = data_dir / "silver" / table / f"cycle={cycle}"
    return (
        {p.name.removeprefix("build=") for p in cycle_dir.iterdir()}
        if cycle_dir.is_dir()
        else set()
    )


def test_only_the_live_build_stays_when_newer_builds_are_not_kept(tmp_path: Path) -> None:
    make(tmp_path, 2026, OLD, LIVE, NEWER)

    deleted = _trim_local(tmp_path, {2026: LIVE}, keep_newer=False)

    assert deleted == 2
    assert builds(tmp_path, 2026) == {LIVE}
    assert builds(tmp_path, 2026, "race") == {LIVE}


def test_a_newer_build_stays_when_it_may_be_in_progress(tmp_path: Path) -> None:
    make(tmp_path, 2024, OLD, LIVE, NEWER)

    deleted = _trim_local(tmp_path, {2024: LIVE}, keep_newer=True)

    assert deleted == 1
    assert builds(tmp_path, 2024) == {LIVE, NEWER}


def test_a_cycle_without_a_live_build_is_left_alone(tmp_path: Path) -> None:
    make(tmp_path, 2022, OLD, NEWER)
    make(tmp_path, 2024, OLD, LIVE)

    deleted = _trim_local(tmp_path, {2024: LIVE}, keep_newer=False)

    assert deleted == 1
    assert builds(tmp_path, 2022) == {OLD, NEWER}
    assert builds(tmp_path, 2024) == {LIVE}


def test_an_empty_disk_is_nothing_to_trim(tmp_path: Path) -> None:
    assert _trim_local(tmp_path, {2026: LIVE}, keep_newer=False) == 0
