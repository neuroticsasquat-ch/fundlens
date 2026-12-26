"""`fundlens transform --jurisdiction MA` over the invented OCPF files of `tests/fixtures/ocpf/`, in
MinIO (state foundation spec §3.2, §6; NEU-3125), and `fundlens seats --jurisdiction MA` over the
same (NEU-3126)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import psycopg
import pytest
from typer.testing import CliRunner

from fundlens import cli, markers, paths, states
from fundlens.paths import SilverTable
from fundlens.r2 import R2
from fundlens.settings import get_settings
from fundlens.states.ma import seats
from fundlens.transform import state as state_transform
from fundlens.transform.runner import ChecksFailed, Limits
from tests.fake_ocpf import FILER_MEMBERS, YEAR_MEMBERS, fixture, zip_of
from tests.integration.conftest import REPO_ROOT, bucket_name, empty_store, point_cli_at

BUILD = "20261225T030000Z"
CYCLE = 2024

type Rows = dict[str, dict[str, object]]


# What each API response the transform reads holds: one mayor on 2023's ballot, and one special
# election in 2024.
RESPONSES = {
    f"ballot_flags_{office}_{year}": b'{"reports": []}'
    for office in ("statewide", "county", "council")
    for year in (2023, 2024)
} | {
    "ballot_flags_mayoral_2023": fixture("mayoral.json"),
    "ballot_flags_mayoral_2024": b"[]",
    "special_elections_2023": b"[]",
    "special_elections_2024": fixture("special_elections.json"),
}


def put_bronze(store: R2, *, edits: dict[str, tuple[bytes, bytes]] | None = None) -> None:
    """The cycle's year files, filers, ballot flags and special elections, as extract writes them.
    `edits` replaces bytes that must be there in the member it names."""

    def body(name: str) -> bytes:
        found = fixture(name)
        if name in (edits or {}):
            old, new = (edits or {})[name]
            assert old in found
            found = found.replace(old, new)
        return found

    zips = {"reports_2023": YEAR_MEMBERS, "reports_2024": YEAR_MEMBERS, "filers": FILER_MEMBERS}
    for file, members in zips.items():
        key = f"{paths.bronze_dir(CYCLE, file, 'MA')}2026-12-25.zip"
        store.put(key, zip_of({name: body(name) for name in members}))
    for file, response in RESPONSES.items():
        store.put(f"{paths.bronze_dir(CYCLE, file, 'MA')}2026-12-25.json", response)


def transform(store: R2, data_dir: Path) -> None:
    state_transform.transform(
        states.STATES["MA"],
        CYCLE,
        store,
        build_id=BUILD,
        data_dir=data_dir,
        sql_dir=REPO_ROOT / "sql",
        docs_dir=REPO_ROOT / "docs" / "dataset",
        limits=Limits("1GB", "1GB", 2),
    )


@pytest.fixture(scope="module")
def silver(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[SilverTable, Rows]]:
    """The fixture's silver tables, transformed once: each row by its committee's or candidate's
    id. Read only."""
    store = empty_store(bucket_name("transform-ma"))
    work = tmp_path_factory.mktemp("transform-ma")
    put_bronze(store)
    transform(store, work / "data")
    marker = markers.read("transformed", store, cycle=CYCLE, build_id=BUILD, jurisdiction="MA")
    assert marker is not None
    tables: dict[SilverTable, Rows] = {}
    keys: dict[SilverTable, str] = {
        "committee": "committee_id",
        "candidate": "candidate_id",
        "candidate_committee_link": "committee_id",
    }
    assert marker.row_counts.keys() == keys.keys()
    with duckdb.connect() as con:
        for table, key in keys.items():
            part = f"{paths.silver_partition(table, CYCLE, BUILD, 'MA')}/{paths.part(0)}"
            local = store.download_to(part, work / f"{table}.parquet")
            found = con.execute(
                "SELECT * FROM read_parquet(?, hive_partitioning = false)", [str(local)]
            )
            names = [column[0] for column in found.description or []]
            rows = [dict(zip(names, row, strict=True)) for row in found.fetchall()]
            tables[table] = {str(row[key]): row for row in rows}
            assert len(rows) == len(tables[table]) == marker.row_counts[table]
    yield tables
    store.delete_prefix("")


def test_every_filer_with_a_report_is_a_committee_of_its_kind(
    silver: dict[SilverTable, Rows],
) -> None:
    # 90200, a party committee that filed nothing in the cycle, is not one of its committees, nor
    # is 99999, the bank that filed reports for others.
    assert {key: (row["type"], row["designation"]) for key, row in silver["committee"].items()} == {
        "MA-90001": ("H", "P"),
        "MA-90002": ("CAND", "P"),
        "MA-90003": ("S", "P"),
        "MA-90004": ("CAND", "P"),
        "MA-90005": ("CAND", "P"),
        "MA-90006": ("CAND", "P"),
        "MA-90100": ("N", None),
        "MA-90300": ("SF", None),
        "MA-90301": ("SF", None),
    }


def test_a_candidate_and_their_committee_share_one_id(silver: dict[SilverTable, Rows]) -> None:
    assert silver["candidate"].keys() == {
        "MA-90001",
        "MA-90002",
        "MA-90003",
        "MA-90004",
        "MA-90005",
        "MA-90006",
    }
    for key, candidate in silver["candidate"].items():
        assert candidate["principal_committee_id"] == key
        assert silver["committee"][key]["candidate_id"] == key
        link = silver["candidate_committee_link"][key]
        assert (link["candidate_id"], link["designation"]) == (key, "P")


def test_a_filer_who_changed_district_mid_cycle_has_the_later_one(
    silver: dict[SilverTable, Rows],
) -> None:
    """90003 sought a House seat in 2023 and a Senate seat at the end of 2024. The filers file, and
    a 2024 report amended in 2026, name the statewide office they seek today."""
    candidate = silver["candidate"]["MA-90003"]

    assert (candidate["office"], candidate["district"]) == ("S", "105")
    assert silver["committee"]["MA-90003"]["name"] == "Sample Senate Committee"


def test_a_candidate_with_no_committee_gives_it_their_own_name(
    silver: dict[SilverTable, Rows],
) -> None:
    assert silver["committee"]["MA-90004"]["name"] == "Alex Specimen, Jr."
    candidate = silver["candidate"]["MA-90004"]
    assert candidate["name"] == "Specimen, Alex Jr."
    assert (candidate["office"], candidate["district"]) == ("city_council", "5035")


def test_a_party_is_its_fec_code_and_one_the_fec_has_no_code_for_is_other(
    silver: dict[SilverTable, Rows],
) -> None:
    # 90100 is a PAC the filers file calls Democratic.
    assert {key: row["party"] for key, row in silver["committee"].items()} == {
        "MA-90001": "DEM",
        "MA-90002": None,
        "MA-90003": "GR",
        "MA-90004": "OTH",
        "MA-90005": None,
        "MA-90006": None,
        "MA-90100": None,
        "MA-90300": None,
        "MA-90301": None,
    }


def test_a_segregated_fund_names_its_candidate_and_is_not_their_campaign(
    silver: dict[SilverTable, Rows],
) -> None:
    assert silver["committee"]["MA-90300"]["candidate_id"] == "MA-90003"
    assert silver["candidate_committee_link"]["MA-90300"]["designation"] == "U"


def test_a_segregated_fund_of_a_party_committee_names_no_candidate(
    silver: dict[SilverTable, Rows],
) -> None:
    assert silver["committee"]["MA-90301"]["candidate_id"] is None
    assert "MA-90301" not in silver["candidate_committee_link"]


@pytest.mark.parametrize(
    ("member", "old", "new", "check"),
    [
        (
            "all_filers.txt",
            b'90100\t"P"',
            b'90100\t"Q"',
            "silver_committee_account_type.sql",
        ),
        ("all_filers.txt", b"90100\t", b"90101\t", "silver_committee_account_type.sql"),
        ("reports.txt", b'"City Councilor"', b'"Dog Officer"', "silver_candidate_office.sql"),
    ],
    ids=["an account type", "a filer the filers file lacks", "an office"],
)
def test_a_value_the_maps_do_not_know_fails_the_build(
    store: R2, tmp_path: Path, member: str, old: bytes, new: bytes, check: str
) -> None:
    put_bronze(store, edits={member: (old, new)})

    with pytest.raises(ChecksFailed, match=check):
        transform(store, tmp_path)

    assert store.list_keys("silver/") == []


def test_a_transform_with_a_year_file_missing_says_to_extract(store: R2, tmp_path: Path) -> None:
    put_bronze(store)
    store.delete_prefix(paths.bronze_dir(CYCLE, "reports_2024", "MA"))

    with pytest.raises(FileNotFoundError, match="no reports_2024 in MA 2024's bronze"):
        transform(store, tmp_path)


def test_a_candidate_stands_in_the_race_for_their_latest_reports_seat(
    silver: dict[SilverTable, Rows],
) -> None:
    """90001 ran in the special for a House seat. 90002 was on Amesbury's 2023 ballot for mayor and
    90006, whose account names the same office, was not. 90004's city elected no council, and 90005
    is a mayoral account in a year its city did not vote: neither account makes a race."""
    stands = {key: (row["race_id"], row["on_ballot"]) for key, row in silver["candidate"].items()}

    assert stands == {
        "MA-90001": ("MA-2024-H-349-special", None),
        "MA-90002": ("MA-2024-mayor-4007", True),
        "MA-90003": ("MA-2024-S-105", None),
        "MA-90004": (None, None),
        "MA-90005": (None, None),
        "MA-90006": ("MA-2024-mayor-4007", False),
    }


@pytest.fixture
def seats_cli(
    store: R2, migrated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    """The CLI over the fixture's bronze and a migrated database; its `DATA_DIR`."""
    put_bronze(store)
    point_cli_at(monkeypatch, conninfo=migrated_db, data_dir=tmp_path, bucket=store.bucket)
    monkeypatch.setenv("SQL_DIR", str(REPO_ROOT / "sql"))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_seats_writes_the_races_and_records_the_accounts_in_none(
    store: R2, migrated_db: str, seats_cli: Path
) -> None:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    with psycopg.connect(migrated_db) as conn:
        conn.cursor().executemany(
            "INSERT INTO app.unmatched_filing VALUES (2024, %s, 'H', 'MA', '99', %s)",
            # The FEC's own, and a state filer who has a race now.
            [("H4MA99001", now), ("MA-90002", now)],
        )

    result = CliRunner().invoke(
        cli.app,
        ["seats", "--jurisdiction", "MA", "--cycle", "2024", "--report", "--build-id", BUILD],
    )

    assert result.exit_code == 0, result.output
    assert "H: 161 races (1 special)" in result.output
    assert "mayor: 1 races (0 special)" in result.output
    assert "unmatched: MA-90005 mayor MA-4016" in result.output
    assert "2 unmatched filings recorded" in result.output
    with psycopg.connect(migrated_db) as conn:
        recorded = conn.execute(
            "SELECT candidate_id, office, state, district FROM app.unmatched_filing ORDER BY 1"
        ).fetchall()
    assert recorded == [
        ("H4MA99001", "H", "MA", "99"),
        ("MA-90004", "city_council", "MA", "5035"),
        ("MA-90005", "mayor", "MA", "4016"),
    ]
    part = f"{paths.silver_partition('race', CYCLE, BUILD, 'MA')}/{paths.part(0)}"
    local = store.download_to(part, seats_cli / "race.parquet")
    with duckdb.connect() as con:
        found = con.execute(
            "SELECT race_id, slug FROM read_parquet(?, hive_partitioning = false)"
            " WHERE is_special OR office = 'mayor' ORDER BY race_id",
            [str(local)],
        ).fetchall()
    assert found == [
        ("MA-2024-H-349-special", "ma/2024/house/6th-worcester-special"),
        ("MA-2024-mayor-4007", "ma/2024/mayor/amesbury"),
    ]


def test_a_ballot_list_never_fetched_says_to_extract(store: R2, tmp_path: Path) -> None:
    """Without it the cycle would silently have no mayoral race."""
    put_bronze(store)
    store.delete_prefix(paths.bronze_dir(CYCLE, "ballot_flags_mayoral_2023", "MA"))

    with pytest.raises(FileNotFoundError, match="no ballot_flags_mayoral_2023 in MA 2024's bronze"):
        transform(store, tmp_path)


def test_a_cycle_not_begun_has_its_calendar_and_needs_no_lists(store: R2, tmp_path: Path) -> None:
    """OCPF answers no flags for a year not begun."""
    # The next even year at least two away, so neither of its years has begun.
    this_year = datetime.now(UTC).year
    cycle = this_year + 2 + this_year % 2
    with duckdb.connect() as con:
        seats.register(con, states.Inputs(store, cycle, tmp_path, tmp_path))
        [(races, specials)] = con.execute(
            "SELECT count(*), count(*) FILTER (is_special) FROM race"
        ).fetchall()

    assert (races, specials) == (214 if cycle % 4 == 2 else 208, 0)
