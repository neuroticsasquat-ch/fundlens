"""Paper filings from a fake docquery into MinIO bronze, and read from there (`fec.paper`,
`fec.raw_filings.ensure_paper_parsed`; spec §9, ADR-0018, NEU-3157)."""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import duckdb
import pytest

from fundlens import paths
from fundlens.fec import raw_filings
from fundlens.fec.extract import SIZE
from fundlens.fec.paper import PaperFiling, extract_paper
from fundlens.fec.raw_filings import ensure_paper_parsed, register_electronic_filings
from fundlens.r2 import R2
from tests import fec_filings as fec
from tests.fake_fec import FakeFec

COMMITTEE = "C00519967"
TODAY = date(2026, 12, 21)
FILING = 1769604


@pytest.fixture
def docquery() -> Iterator[FakeFec]:
    with FakeFec().running() as fake:
        yield fake


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as connection:
        connection.execute("SET preserve_insertion_order = false")
        yield connection


def paper_body(*, end: str = "20240331", receipts: tuple[str, ...] = ("5000.00",)) -> bytes:
    lines = [fec.paper_cover_f3x(COMMITTEE, report="Q1", start="20240101", end=end)]
    lines += [fec.paper_schedule_a(COMMITTEE, amount) for amount in receipts]
    return fec.paper_filing_file(lines)


def serve(docquery: FakeFec, number: int, body: bytes) -> str:
    return docquery.serve_path(
        f"/paper/posted/{number}.fec", body, content_type="application/octet-stream"
    )


def fetch(
    docquery: FakeFec, store: R2, data_dir: Path, numbers: list[int], sleeps: list[float]
) -> list[PaperFiling]:
    return extract_paper(
        numbers,
        store,
        docquery_url=docquery.url,
        data_dir=data_dir,
        today=TODAY,
        sleep=sleeps.append,
    )


def test_a_paper_filing_is_fetched_by_number_into_bronze_as_downloaded_and_read_with_no_failed_cast(
    docquery: FakeFec, store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    body = paper_body()
    serve(docquery, FILING, body)

    results = fetch(docquery, store, tmp_path / "data", [FILING], [])

    key = f"bronze/paper/{FILING}/2026-12-21.fec"
    assert results == [PaperFiling(FILING, key)]
    assert store.get(key) == body
    assert store.metadata(key)[SIZE] == str(len(body))
    assert docquery.gets() == [f"/paper/posted/{FILING}.fec"]
    # Nothing stays on the box.
    assert not [path for path in (tmp_path / "data").rglob("*") if path.is_file()]

    seen: list[raw_filings.DayParse] = []
    day = ensure_paper_parsed(con, store, work=tmp_path / "work", on_day=seen.append)

    assert day is not None and day.parsed_now
    assert (day.name, day.prefix) == ("paper", "parsed/paper/2026-12-21/")
    assert [(r.filings, r.records, r.bad_amounts) for r in seen] == [(1, 3, 0)]
    assert not list((tmp_path / "work").rglob("*.fec"))
    # The filing is a row of `electronic_filing` with the day `paper` and no archive day.
    assert register_electronic_filings(con, store, [day], work=tmp_path / "work") == 1
    assert con.execute(
        "SELECT day, archive_day, filing, version, form, committee_id, report_code,"
        " coverage_through FROM electronic_filing"
    ).fetchall() == [
        ("paper", None, FILING, "P3.4", "F3XN", COMMITTEE, "Q1", date(2024, 3, 31)),
    ]


def test_a_number_docquery_has_no_paper_filing_for_is_left_and_the_others_fetched(
    docquery: FakeFec, store: R2, tmp_path: Path
) -> None:
    serve(docquery, 10, paper_body())
    serve(docquery, 12, paper_body())
    # 11 is an electronic filing (docquery answers 404 under `/paper/`); 13 answers 200 with a page
    # that is no filing.
    serve(docquery, 13, b"<html><body>Not found</body></html>")

    results = fetch(docquery, store, tmp_path, [10, 11, 12, 13], [])

    assert results == [
        PaperFiling(10, "bronze/paper/10/2026-12-21.fec"),
        PaperFiling(11, None),
        PaperFiling(12, "bronze/paper/12/2026-12-21.fec"),
        PaperFiling(13, None),
    ]
    assert sorted(store.list_keys("bronze/paper/")) == [
        "bronze/paper/10/2026-12-21.fec",
        "bronze/paper/12/2026-12-21.fec",
    ]
    # A miss is not retried: it is not a failure of the request.
    assert docquery.gets().count("/paper/posted/11.fec") == 1


def test_a_failed_request_is_tried_again_and_a_dead_server_fails_the_step(
    docquery: FakeFec, store: R2, tmp_path: Path
) -> None:
    serve(docquery, 20, paper_body())
    docquery.failures["/paper/posted/20.fec"] = [503, 503]
    sleeps: list[float] = []

    assert fetch(docquery, store, tmp_path, [20], sleeps) == [
        PaperFiling(20, "bronze/paper/20/2026-12-21.fec")
    ]
    assert sleeps == [2.0, 4.0]

    serve(docquery, 21, paper_body())
    docquery.failures["/paper/posted/21.fec"] = [500] * 5
    with pytest.raises(Exception, match="500"):
        fetch(docquery, store, tmp_path, [21], [])
    assert store.list_keys("bronze/paper/21/") == []


def test_the_paper_filings_of_bronze_are_read_into_r2_once_and_again_when_one_is_added(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    assert ensure_paper_parsed(con, store, work=tmp_path) is None

    store.put(paths.bronze_paper_filing(30, date(2026, 12, 1)), paper_body())
    store.put(paths.bronze_paper_filing(31, date(2026, 12, 1)), paper_body(end="20240630"))

    first = ensure_paper_parsed(con, store, work=tmp_path)

    assert first is not None and first.parsed_now
    prefix = "parsed/paper/2026-12-01/"
    assert first.prefix == prefix
    assert sorted(store.list_keys("parsed/")) == [
        f"{prefix}census.parquet",
        f"{prefix}done.json",
        f"{prefix}filing.parquet",
        f"{prefix}schedule_a.parquet",
        f"{prefix}target.parquet",
    ]
    assert json.loads(store.get(f"{prefix}done.json"))["filings"] == "2"
    held = {o.key: o.etag for o in store.list_objects("parsed/")}

    again = ensure_paper_parsed(con, store, work=tmp_path)

    assert again is not None and not again.parsed_now
    assert {o.key: o.etag for o in store.list_objects("parsed/")} == held

    # A marker written by an older reader, which names no version (NEU-3311): read again.
    marker = json.loads(store.get(f"{prefix}done.json"))
    del marker["reader"]
    store.put(f"{prefix}done.json", json.dumps(marker).encode(), content_type="application/json")
    reread = ensure_paper_parsed(con, store, work=tmp_path)
    assert reread is not None and reread.parsed_now

    # A filing fetched later is read with the rest, in a directory of its own date; the older goes.
    store.put(paths.bronze_paper_filing(32, date(2026, 12, 8)), paper_body(end="20240930"))
    third = ensure_paper_parsed(con, store, work=tmp_path)

    assert third is not None and third.parsed_now
    assert third.prefix == "parsed/paper/2026-12-08/"
    assert {key.rsplit("/", 2)[-2] for key in store.list_keys("parsed/")} == {"2026-12-08"}
    assert register_electronic_filings(con, store, [third], work=tmp_path / "again") == 3

    # The same filing fetched again (docquery changed it): the newest download is read.
    store.put(paths.bronze_paper_filing(32, date(2026, 12, 8)), paper_body(end="20241231"))
    fourth = ensure_paper_parsed(con, store, work=tmp_path)
    assert fourth is not None and fourth.parsed_now and fourth.prefix == third.prefix
    assert register_electronic_filings(con, store, [fourth], work=tmp_path / "once more") == 3
    assert con.execute(
        "SELECT coverage_through FROM electronic_filing WHERE filing = 32"
    ).fetchall() == [(date(2024, 12, 31),)]
