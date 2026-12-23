"""The raw-filing reader against MinIO bronze (`fec.raw_filings.ensure_parsed`, spec §9, NEU-3153):
a day's zip read once into R2 and read again only when bronze's zip for it changes."""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import duckdb
import pytest

from fundlens import paths
from fundlens.fec import raw_filings
from fundlens.fec.raw_filings import ensure_parsed, register_electronic_filings, register_target
from fundlens.r2 import R2
from tests import fec_filings as fec

COMMITTEE = "C00100001"
SINCE = date(2023, 1, 1)


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as connection:
        connection.execute("SET preserve_insertion_order = false")
        yield connection


def one_filing(number: int, receipts: int = 1) -> bytes:
    lines = [fec.cover_f3x(COMMITTEE)]
    lines += [fec.schedule_a(COMMITTEE, f"A{n}", "10.00") for n in range(receipts)]
    return fec.day_zip({number: fec.filing_file("8.4", lines)})


def put_day(store: R2, name: str, body: bytes, downloaded: date = date(2026, 12, 1)) -> str:
    key = paths.bronze_archive_zip("electronic", name, downloaded)
    store.put(key, body)
    return key


def parsed_keys(store: R2) -> list[str]:
    return store.list_keys("parsed/")


def test_a_day_is_read_into_r2_once_and_read_again_only_when_its_zip_changes(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    put_day(store, "20240715", one_filing(1001))
    put_day(store, "20240716", one_filing(1002, receipts=2))
    seen: list[str] = []

    first = ensure_parsed(
        con, store, since=SINCE, work=tmp_path, on_day=lambda day: seen.append(day.name)
    )

    assert [(d.name, d.parsed_now) for d in first] == [("20240715", True), ("20240716", True)]
    assert seen == ["20240715", "20240716"]
    prefix = "parsed/electronic/20240715/2026-12-01/"
    assert parsed_keys(store)[:5] == [
        f"{prefix}census.parquet",
        f"{prefix}done.json",
        f"{prefix}filing.parquet",
        f"{prefix}schedule_a.parquet",
        f"{prefix}target.parquet",
    ]
    assert json.loads(store.get(f"{prefix}done.json"))["bronze_key"] == (
        "bronze/electronic/20240715/2026-12-01.zip"
    )
    # The box keeps nothing of it.
    assert not list(tmp_path.rglob("*.parquet")) and not list(tmp_path.rglob("*.zip"))
    held = {o.key: o.etag for o in store.list_objects("parsed/")}

    seen.clear()
    again = ensure_parsed(
        con, store, since=SINCE, work=tmp_path, on_day=lambda day: seen.append(day.name)
    )

    assert [(d.name, d.parsed_now) for d in again] == [("20240715", False), ("20240716", False)]
    assert seen == []
    assert {o.key: o.etag for o in store.list_objects("parsed/")} == held

    # FEC rewrote 20240716 and extract downloaded it again, as a new dated object beside the old.
    put_day(store, "20240716", one_filing(1002, receipts=3), downloaded=date(2026, 12, 8))
    after = ensure_parsed(
        con, store, since=SINCE, work=tmp_path, on_day=lambda day: seen.append(day.name)
    )

    assert [(d.name, d.parsed_now) for d in after] == [("20240715", False), ("20240716", True)]
    assert seen == ["20240716"]
    assert after[1].prefix == "parsed/electronic/20240716/2026-12-08/"
    # The older parse of the day is gone; the other day's is as it was.
    assert not any("20240716/2026-12-01" in key for key in parsed_keys(store))
    assert {o.key: o.etag for o in store.list_objects("parsed/electronic/20240715/")} == {
        key: etag for key, etag in held.items() if "20240715" in key
    }


def test_a_zip_replaced_under_the_same_key_is_read_again(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    put_day(store, "20240715", one_filing(1001))
    ensure_parsed(con, store, since=SINCE, work=tmp_path)
    # Downloaded again the same day: the key is the same, the bytes are not.
    put_day(store, "20240715", one_filing(1001, receipts=4))

    [day] = ensure_parsed(con, store, since=SINCE, work=tmp_path)

    assert day.parsed_now
    assert len(parsed_keys(store)) == 5
    with duckdb.connect() as reader:
        [(receipts,)] = reader.execute(
            "SELECT count(*) FROM read_parquet(?)",
            [str(store.download_to(f"{day.prefix}schedule_a.parquet", tmp_path / "a.parquet"))],
        ).fetchall()
    assert receipts == 4


def test_a_parse_that_died_before_its_marker_is_read_again(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    put_day(store, "20240715", one_filing(1001))
    [day] = ensure_parsed(con, store, since=SINCE, work=tmp_path)
    store.delete_keys([f"{day.prefix}done.json", f"{day.prefix}target.parquet"])

    [again] = ensure_parsed(con, store, since=SINCE, work=tmp_path)

    assert again.parsed_now
    assert f"{day.prefix}done.json" in parsed_keys(store)


def test_a_day_read_by_an_older_reader_is_read_again(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    put_day(store, "20240715", one_filing(1001))
    [day] = ensure_parsed(con, store, since=SINCE, work=tmp_path)
    marker = f"{day.prefix}done.json"
    record = json.loads(store.get(marker))
    # A marker written before the reader had a version names none (NEU-3311).
    del record["reader"]
    store.put(marker, json.dumps(record).encode(), content_type="application/json")

    [again] = ensure_parsed(con, store, since=SINCE, work=tmp_path)

    assert again.parsed_now
    assert json.loads(store.get(marker))["reader"] == raw_filings.READER_VERSION


def test_days_before_the_first_wanted_are_not_read(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    put_day(store, "20221231", one_filing(1))
    put_day(store, "19970620-20010201", one_filing(2))
    put_day(store, "20230101_2", one_filing(3))

    days = ensure_parsed(con, store, since=SINCE, work=tmp_path)

    assert [d.name for d in days] == ["20230101_2"]
    assert not any("20221231" in key or "1997" in key for key in parsed_keys(store))


def test_a_filing_in_two_day_zips_is_one_row_of_the_filing_table_the_first_days(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    put_day(store, "20240715", one_filing(1001))
    put_day(store, "20240716", one_filing(1001))
    put_day(store, "20240717", one_filing(1002))
    days = ensure_parsed(con, store, since=SINCE, work=tmp_path)

    rows = register_electronic_filings(con, store, days, work=tmp_path)

    assert rows == 2
    assert con.execute("SELECT filing, day FROM electronic_filing ORDER BY filing").fetchall() == [
        (1001, "20240715"),
        (1002, "20240717"),
    ]
    assert not list(tmp_path.rglob("*.parquet"))


def test_an_archive_with_no_day_in_bronze_is_an_empty_filing_table(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    days = ensure_parsed(con, store, since=SINCE, work=tmp_path)

    assert days == []
    assert register_electronic_filings(con, store, days, work=tmp_path) == 0
    assert [c[0] for c in con.execute("SELECT * FROM electronic_filing").description] == list(
        raw_filings.FILING_COLUMNS
    )


def test_the_target_records_are_a_view_over_the_days_files_and_a_filing_in_two_days_is_in_both(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    # NEU-3154: silver `loan` reads Schedule C's records through `electronic_target`.
    body = fec.filing_file(
        "8.4",
        [
            fec.cover_f3x(COMMITTEE),
            fec.loan(COMMITTEE, "L1", "5000.00", "4000.00"),
            fec.record("SC2", "SC2/10", {2: COMMITTEE, 3: "G1", 4: "L1", 5: "DOE", 17: "250.00"}),
            fec.debt(COMMITTEE, "D1", "75.50"),
        ],
    )
    put_day(store, "20240715", fec.day_zip({1001: body}))
    put_day(store, "20240716", fec.day_zip({1001: body}))
    put_day(store, "20240717", one_filing(1002))
    days = ensure_parsed(con, store, since=SINCE, work=tmp_path)

    assert register_target(con, store, days, work=tmp_path) == 3

    columns = [c[0] for c in con.execute("SELECT * FROM electronic_target").description or []]
    assert columns == list(raw_filings.TARGET_COLUMNS)
    assert con.execute(
        "SELECT day, filing, record_type, c3, c4, c19, c21, c17 FROM electronic_target"
        " WHERE record_type IN ('SC', 'SC2') ORDER BY day, record_type"
    ).fetchall() == [
        ("20240715", 1001, "SC", "L1", None, "5000.00", "4000.00", None),
        ("20240715", 1001, "SC2", "G1", "L1", None, None, "250.00"),
        ("20240716", 1001, "SC", "L1", None, "5000.00", "4000.00", None),
        ("20240716", 1001, "SC2", "G1", "L1", None, None, "250.00"),
    ]
    # Joined to the day the filing table names for it, as the model does, a record is read once.
    register_electronic_filings(con, store, days, work=tmp_path)
    assert con.execute(
        "SELECT count(*) FROM electronic_target AS t JOIN electronic_filing AS e"
        " ON e.filing = t.filing AND e.day = t.day WHERE t.record_type = 'SC'"
    ).fetchall() == [(1,)]


def test_an_archive_with_no_day_to_read_is_an_empty_target_table(
    store: R2, con: duckdb.DuckDBPyConnection, tmp_path: Path
) -> None:
    assert register_target(con, store, [], work=tmp_path) == 0
    assert con.execute("SELECT count(*) FROM electronic_target").fetchall() == [(0,)]
    assert [c[0] for c in con.execute("SELECT * FROM electronic_target").description or []] == list(
        raw_filings.TARGET_COLUMNS
    )
