"""`fundlens extract --jurisdiction MA` from a fake OCPF into MinIO bronze (state foundation spec
§4, NEU-3124)."""

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from fundlens import cli, markers, paths
from fundlens.fec import extract as fec_extract
from fundlens.fec.extract import DownloadError
from fundlens.load import gold as gold_load
from fundlens.r2 import R2
from fundlens.settings import get_settings
from fundlens.states import BadCycle, Extracted
from fundlens.states.ma.extract import BadFile, extract, newest_bronze
from tests import fake_ocpf
from tests.fake_bugsink import fake_bugsink
from tests.fake_fec import LAST_MODIFIED as SERVED
from tests.fake_ocpf import FakeOcpf, api_path, fixture, year_path
from tests.integration.conftest import TEST_BUCKET, leave_logging_alone

BUILD = "20261225T030000Z"
TODAY = date(2026, 12, 25)
NEXT_WEEK = date(2027, 1, 1)

# Every file of cycle 2024's bronze, as the spec's §4 catalogues them.
ZIPS = ("reports_2023", "reports_2024", "filers", "outside_spending")
RESPONSES = (
    *(f"{name}_{year}" for name in fake_ocpf.YEARLY_API for year in (2023, 2024)),
    "districts",
)


@pytest.fixture
def ocpf() -> Iterator[FakeOcpf]:
    with FakeOcpf().running() as fake:
        fake.publish(2024)
        yield fake


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, ocpf: FakeOcpf, tmp_path: Path) -> Iterator[Path]:
    """The CLI's settings at the fake OCPF, the test bucket and a scratch `DATA_DIR`."""
    monkeypatch.setattr(cli, "configure_logging", leave_logging_alone)
    # A CLI run retries with the real `sleep`: give it nothing to wait for.
    monkeypatch.setattr(fec_extract, "BACKOFF_SECONDS", 0.0)
    monkeypatch.setenv("OCPF_BULK_URL", ocpf.url)
    monkeypatch.setenv("OCPF_API_URL", ocpf.url)
    monkeypatch.setenv("R2_BUCKET", TEST_BUCKET)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def cli_extract(*more: str, cycle: int = 2024) -> Result:
    args = ["extract", "--jurisdiction", "MA", "--cycle", str(cycle), "--build-id", BUILD]
    return CliRunner().invoke(cli.app, [*args, *more])


def run_extract(
    ocpf: FakeOcpf,
    store: R2,
    data_dir: Path,
    *,
    today: date = TODAY,
    sleeps: list[float] | None = None,
) -> dict[str, Extracted]:
    settings = get_settings().model_copy(
        update={"ocpf_bulk_url": ocpf.url, "ocpf_api_url": ocpf.url}
    )
    results = extract(
        2024,
        store,
        build_id=BUILD,
        data_dir=data_dir,
        settings=settings,
        today=today,
        sleep=(sleeps if sleeps is not None else []).append,
    )
    return {result.file: result for result in results}


def bronze_key(file: str, day: date) -> str:
    suffix = "zip" if file in ZIPS else "json"
    return f"bronze/jurisdiction=MA/cycle=2024/{file}/{day.isoformat()}.{suffix}"


def test_the_cli_writes_every_file_of_the_catalogue_to_bronze_with_its_source_date(
    ocpf: FakeOcpf, store: R2, cli_env: Path
) -> None:
    before = date.today()

    result = cli_extract()

    assert result.exit_code == 0, result.output
    keys = store.list_keys("bronze/")
    day = date.fromisoformat(paths.download_date_of(keys[0]))
    assert before <= day <= date.today()
    assert sorted(keys) == sorted(bronze_key(file, day) for file in (*ZIPS, *RESPONSES))
    for file in ZIPS:
        assert store.metadata(bronze_key(file, day))["source-last-modified"] == SERVED
    # The invented year file has 18 reports, and 26 items, one with a newline in a quoted field.
    assert "reports_2024: downloaded" in result.output
    assert "reports.txt 18 rows, report-items.txt 26 rows" in result.output
    assert "districts: downloaded" in result.output
    # The coverage note's dates (`load`) come from the JSON files as from the zips.
    dates = gold_load._state_source_dates(store, 2024, "MA")  # pyright: ignore[reportPrivateUsage]
    assert dates == dict.fromkeys((*ZIPS, *RESPONSES), day.isoformat())
    marker = markers.read("extracted", store, cycle=2024, build_id=BUILD, jurisdiction="MA")
    assert marker is not None
    assert not markers.exists("extracted", store, cycle=2024, build_id=BUILD)
    # No state bronze stays on disk, and requests name no one.
    assert [path for path in cli_env.rglob("*") if path.is_file()] == []
    assert ocpf.agents == {"data-extract/1.0"}


def test_a_second_run_fetches_no_unchanged_zip_and_keeps_a_new_copy_of_each_response(
    ocpf: FakeOcpf, store: R2, tmp_path: Path
) -> None:
    run_extract(ocpf, store, tmp_path)
    ocpf.requests.clear()

    results = run_extract(ocpf, store, tmp_path, today=NEXT_WEEK)

    assert [path for path in ocpf.gets() if path.endswith(".zip")] == []
    for file in ZIPS:
        assert results[file] == Extracted(file, bronze_key(file, TODAY), downloaded=False)
    for file in RESPONSES:
        assert results[file].key == bronze_key(file, NEXT_WEEK)


@pytest.mark.parametrize(
    "body",
    [b"<html>down for maintenance</html>", b'{"reports": null}', b'{"reports": [{"cpfId": 1}]}'],
    ids=["not JSON", "no list of records", "a record without its fields"],
)
def test_a_broken_response_is_reported_and_the_earlier_copy_is_the_one_read(
    ocpf: FakeOcpf, store: R2, cli_env: Path, body: bytes
) -> None:
    file = "ballot_flags_county_2024"
    store.put(bronze_key(file, TODAY), fixture("ballot_flags.json"))
    ocpf.serve_path(api_path("ballot_flags_county", 2024), body)

    with fake_bugsink() as bugsink:
        result = cli_extract()

    assert result.exit_code == 0, result.output
    assert f"{file}: failed" in result.output
    assert newest_bronze(store, 2024, file) == bronze_key(file, TODAY)
    assert store.get(bronze_key(file, TODAY)) == fixture("ballot_flags.json")
    [event] = bugsink.events
    assert file in str(event["message"])
    assert markers.exists("extracted", store, cycle=2024, build_id=BUILD, jurisdiction="MA")


def test_an_api_that_answers_500_is_retried_then_reported(
    ocpf: FakeOcpf, store: R2, tmp_path: Path
) -> None:
    ocpf.failures["/districts"] = [500] * 5
    sleeps: list[float] = []

    results = run_extract(ocpf, store, tmp_path, sleeps=sleeps)

    assert sleeps == [2.0, 4.0, 8.0, 16.0]
    assert results["districts"].key is None
    assert "500" in str(results["districts"].problem)
    marker = markers.read("extracted", store, cycle=2024, build_id=BUILD, jurisdiction="MA")
    assert marker is not None
    assert marker.not_kept == ("districts",)
    assert store.list_keys("bronze/jurisdiction=MA/cycle=2024/districts/") == []


def _without_a_column(body: bytes) -> bytes:
    return body.replace(b"Record_Type_ID", b"Record_Type", 1)


@pytest.mark.parametrize(
    ("body", "error", "why"),
    [
        (b"not a zip", DownloadError, "not a zip"),
        (fake_ocpf.zip_of({"reports.txt": fixture("reports.txt")}), BadFile, "report-items.txt"),
        (
            fake_ocpf.zip_of(
                {
                    "reports.txt": fixture("reports.txt"),
                    "report-items.txt": _without_a_column(fixture("report-items.txt")),
                }
            ),
            BadFile,
            "Record_Type_ID",
        ),
    ],
    ids=["not a zip", "a member missing", "a column renamed"],
)
def test_a_broken_bulk_file_fails_the_step(
    ocpf: FakeOcpf,
    store: R2,
    tmp_path: Path,
    body: bytes,
    error: type[Exception],
    why: str,
) -> None:
    # The catalogue's first file, so nothing is fetched ahead of the failure.
    ocpf.serve_path(year_path(2023), body)

    with pytest.raises(error, match=why):
        run_extract(ocpf, store, tmp_path)

    assert store.list_keys("bronze/") == []
    assert not markers.exists("extracted", store, cycle=2024, build_id=BUILD, jurisdiction="MA")
    assert [path for path in tmp_path.rglob("*") if path.is_file()] == []


@pytest.mark.parametrize(
    ("cycle", "why"),
    [(2022, "2024"), (2025, "even"), (2032, "not begun")],
    ids=["before the first cycle built", "an odd year", "a cycle not begun"],
)
def test_a_cycle_the_state_does_not_extract_is_refused(
    cycle: int, why: str, ocpf: FakeOcpf, store: R2, cli_env: Path
) -> None:
    result = cli_extract(cycle=cycle)

    assert result.exit_code == 2, result.output
    assert why in result.output
    assert ocpf.requests == []


def test_a_cycle_not_begun_is_refused_by_the_step_itself(
    ocpf: FakeOcpf, store: R2, tmp_path: Path
) -> None:
    with pytest.raises(BadCycle):
        extract(
            2028,
            store,
            build_id=BUILD,
            data_dir=tmp_path,
            settings=get_settings(),
            today=TODAY,
        )


def test_one_file_alone_is_not_offered_for_a_state(
    ocpf: FakeOcpf, store: R2, cli_env: Path
) -> None:
    result = cli_extract("--file", "indiv")

    assert result.exit_code == 2, result.output
    assert ocpf.requests == []
