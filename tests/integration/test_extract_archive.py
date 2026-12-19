"""`fundlens extract-archive` from a fake FEC bucket into MinIO bronze (spec §9; NEU-3152)."""

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fundlens import cli
from fundlens.fec.archive import ExtractedDay, extract_archive, in_window, list_days
from fundlens.fec.extract import LAST_MODIFIED, SIZE, DownloadError
from fundlens.fec.files import ARCHIVES
from fundlens.r2 import R2
from fundlens.settings import get_settings
from tests.fake_fec import FakeFec, zipped
from tests.integration.conftest import TEST_BUCKET

ELECTRONIC = ARCHIVES["electronic"]
TODAY = date(2023, 2, 1)
LATER = date(2023, 2, 8)
EARLY = "Mon, 02 Jan 2023 06:00:00 GMT"
LATE = "Fri, 20 Jan 2023 06:00:00 GMT"


@pytest.fixture
def fec() -> Iterator[FakeFec]:
    with FakeFec().running() as fake:
        yield fake


def day_zip(name: str, filings: int = 1) -> bytes:
    return zipped("1.fec", "filing\n" * filings + name)


def run(
    fec: FakeFec,
    store: R2,
    data_dir: Path,
    *,
    today: date = TODAY,
    since: date | None = None,
    until: date | None = None,
    sleeps: list[float] | None = None,
) -> list[ExtractedDay]:
    return extract_archive(
        ELECTRONIC,
        store,
        bucket_url=fec.url,
        data_dir=data_dir,
        today=today,
        since=since,
        until=until,
        sleep=(sleeps if sleeps is not None else []).append,
    )


def bronze(store: R2) -> dict[str, str]:
    """Every bronze key with its ETag and upload time, both of which a re-upload changes."""
    listed = store.client.list_objects_v2(Bucket=store.bucket, Prefix="bronze/")
    return {
        obj["Key"]: f"{obj.get('ETag')}@{obj.get('LastModified')}"
        for obj in listed.get("Contents", [])
        if "Key" in obj
    }


def test_each_day_in_the_window_is_one_bronze_object_as_listed(
    fec: FakeFec, store: R2, tmp_path: Path
) -> None:
    bodies = {
        "20230101": day_zip("20230101"),
        "20230102": day_zip("20230102", 3),
        "20230102_2": day_zip("20230102_2"),
    }
    for name, body in bodies.items():
        fec.serve_day(name, body, last_modified=EARLY)
    # Outside the window: the day before it, and a range zip dated 1997.
    fec.serve_day("20221231")
    fec.serve_day("19970620-20010201")

    results = run(fec, store, tmp_path)

    keys = {name: f"bronze/electronic/{name}/2023-02-01.zip" for name in bodies}
    assert results == [ExtractedDay(name, key, downloaded=True) for name, key in keys.items()]
    assert sorted(bronze(store)) == sorted(keys.values())
    # The listing's count and bytes, read from the listing itself.
    listed = in_window(list_days(ELECTRONIC, fec.url), date(2023, 1, 1), TODAY)
    assert len(listed) == len(keys)
    assert sum(d.source.size for d in listed) == sum(
        store.client.head_object(Bucket=store.bucket, Key=k)["ContentLength"] for k in keys.values()
    )
    for name, key in keys.items():
        assert store.get(key) == bodies[name]
    assert store.metadata(keys["20230101"]) == {
        LAST_MODIFIED: "2023-01-02T06:00:00.000Z",
        SIZE: str(len(bodies["20230101"])),
    }
    # A day zip never stays on the box.
    assert not (tmp_path / "bronze").exists() or not list((tmp_path / "bronze").rglob("*.*"))


def test_a_second_run_downloads_nothing(fec: FakeFec, store: R2, tmp_path: Path) -> None:
    for name in ("20230101", "20230102"):
        fec.serve_day(name)
    run(fec, store, tmp_path)
    held = bronze(store)
    fetched = list(fec.gets())

    results = run(fec, store, tmp_path, today=LATER)

    assert [r.downloaded for r in results] == [False, False]
    assert bronze(store) == held
    assert fec.gets() == fetched


def test_a_day_whose_size_changes_is_downloaded_again_as_a_new_dated_object(
    fec: FakeFec, store: R2, tmp_path: Path
) -> None:
    fec.serve_day("20230101", day_zip("20230101"), last_modified=EARLY)
    fec.serve_day("20230102", day_zip("20230102"), last_modified=EARLY)
    run(fec, store, tmp_path)
    grown = day_zip("20230101", 5)
    fec.serve_day("20230101", grown, last_modified=EARLY)

    results = run(fec, store, tmp_path, today=LATER)

    assert results == [
        ExtractedDay("20230101", "bronze/electronic/20230101/2023-02-08.zip", downloaded=True),
        ExtractedDay("20230102", "bronze/electronic/20230102/2023-02-01.zip", downloaded=False),
    ]
    # Both downloads are kept, and the newer holds the grown day.
    assert sorted(bronze(store)) == [
        "bronze/electronic/20230101/2023-02-01.zip",
        "bronze/electronic/20230101/2023-02-08.zip",
        "bronze/electronic/20230102/2023-02-01.zip",
    ]
    assert store.get("bronze/electronic/20230101/2023-02-08.zip") == grown


def test_a_day_whose_last_modified_changes_at_the_same_size_is_downloaded_again(
    fec: FakeFec, store: R2, tmp_path: Path
) -> None:
    body = day_zip("20230101")
    fec.serve_day("20230101", body, last_modified=EARLY)
    run(fec, store, tmp_path)
    fec.serve_day("20230101", body, last_modified=LATE)

    again = run(fec, store, tmp_path, today=LATER)
    after = run(fec, store, tmp_path, today=date(2023, 2, 15))

    assert [r.downloaded for r in again] == [True]
    assert store.metadata("bronze/electronic/20230101/2023-02-08.zip")[LAST_MODIFIED] == (
        "2023-01-20T06:00:00.000Z"
    )
    # What bronze holds now is what FEC lists, so the next run leaves it.
    assert [r.downloaded for r in after] == [False]


def test_the_day_range_selects_the_days_to_extract(fec: FakeFec, store: R2, tmp_path: Path) -> None:
    for name in ("19970620-20010201", "20221231", "20230101", "20230102", "20230103", "20230102_2"):
        fec.serve_day(name)

    in_range = run(fec, store, tmp_path, since=date(2023, 1, 2), until=date(2023, 1, 2))
    first = run(fec, store, tmp_path, since=date(1997, 6, 20), until=date(1997, 6, 20))
    nothing = run(fec, store, tmp_path, since=date(2030, 1, 1), until=date(2030, 1, 2))

    assert [r.name for r in in_range] == ["20230102", "20230102_2"]
    assert [r.name for r in first] == ["19970620-20010201"]
    assert nothing == []


def test_the_window_ends_on_the_runs_day_by_default(
    fec: FakeFec, store: R2, tmp_path: Path
) -> None:
    for name in ("20230131", "20230201", "20230202"):
        fec.serve_day(name)

    assert [r.name for r in run(fec, store, tmp_path)] == ["20230131", "20230201"]


def test_a_range_that_ends_before_it_starts_is_refused(
    fec: FakeFec, store: R2, tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="is after"):
        run(fec, store, tmp_path, since=date(2023, 2, 2), until=date(2023, 2, 1))

    assert fec.requests == []


def test_a_listing_of_several_pages_is_read_to_its_end(
    fec: FakeFec, store: R2, tmp_path: Path
) -> None:
    fec.page_size = 2
    names = [f"202301{d:02d}" for d in range(1, 6)]
    for name in names:
        fec.serve_day(name)

    results = run(fec, store, tmp_path)

    assert [r.name for r in results] == names
    assert len(fec.listings()) == 3


def test_a_server_error_is_retried_with_backoff(fec: FakeFec, store: R2, tmp_path: Path) -> None:
    path = fec.serve_day("20230101")
    fec.failures[path] = [503, 503]
    sleeps: list[float] = []

    results = run(fec, store, tmp_path, sleeps=sleeps)

    assert [r.downloaded for r in results] == [True]
    assert sleeps == [2.0, 4.0]


def test_a_download_that_is_not_a_zip_is_refused_and_leaves_nothing(
    fec: FakeFec, store: R2, tmp_path: Path
) -> None:
    fec.serve_day("20230101", b"<html>an error page</html>")
    sleeps: list[float] = []

    with pytest.raises(DownloadError, match="not a zip"):
        run(fec, store, tmp_path, sleeps=sleeps)

    assert bronze(store) == {}
    assert not [p for p in (tmp_path / "bronze").rglob("*") if p.is_file()]


def test_a_cut_short_download_left_by_a_crashed_run_is_deleted(
    fec: FakeFec, store: R2, tmp_path: Path
) -> None:
    fec.serve_day("20230101")
    left = tmp_path / "bronze" / "electronic" / "20230101" / "2023-01-30.zip.part"
    left.parent.mkdir(parents=True)
    left.write_bytes(b"half")

    run(fec, store, tmp_path)

    assert not left.exists()


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, fec: FakeFec, tmp_path: Path) -> Iterator[Path]:
    """Point the CLI's settings at the fake bucket, the test bucket and a scratch `DATA_DIR`."""

    def leave_logging_alone(level: str) -> None:
        pass

    monkeypatch.setattr(cli, "configure_logging", leave_logging_alone)
    monkeypatch.setenv("FEC_ARCHIVE_URL", fec.url)
    monkeypatch.setenv("R2_BUCKET", TEST_BUCKET)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_the_cli_extracts_the_given_days_and_a_second_run_downloads_nothing(
    fec: FakeFec, store: R2, cli_env: Path
) -> None:
    for name in ("20230101", "20230102", "20230103"):
        fec.serve_day(name)
    args = ["extract-archive", "--since", "2023-01-02", "--until", "2023-01-03"]

    first = CliRunner().invoke(cli.app, args)
    second = CliRunner().invoke(cli.app, args)

    assert first.exit_code == 0, first.output
    assert "electronic: 2 days, 2 downloaded" in first.output
    assert second.exit_code == 0, second.output
    assert "electronic: 2 days, 0 downloaded" in second.output
    assert len(bronze(store)) == 2


@pytest.mark.parametrize(
    "args", [["--since", "yesterday"], ["--since", "2023-02-02", "--until", "2023-02-01"]]
)
def test_the_cli_rejects_a_bad_day_range_before_listing_anything(
    fec: FakeFec, store: R2, cli_env: Path, args: list[str]
) -> None:
    result = CliRunner().invoke(cli.app, ["extract-archive", *args])

    assert result.exit_code == 2
    assert fec.requests == []
