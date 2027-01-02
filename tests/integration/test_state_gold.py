"""A state's build loaded and published beside the federal fixture cycle (state foundation spec
§3.1, §3.4, NEU-3121): `load` and `publish --jurisdiction`, the live-build manifest,
`compare-gold` and the API over a gold holding the state (NEU-3122), against a small fake state
`XX` with no model for most silver tables."""

import shutil
from collections.abc import Generator, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, cast, get_args
from urllib.parse import urlsplit

import duckdb
import httpx2
import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from typer.testing import CliRunner, Result

from fundlens import cli, markers, paths, states
from fundlens.api.app import create_app
from fundlens.api.deps import get_page_size
from fundlens.api.routers import search
from fundlens.paths import SilverTable
from fundlens.publish import dataset
from fundlens.publish import gold as gold_publish
from fundlens.r2 import R2, Listed
from fundlens.settings import get_settings
from fundlens.transform.runner import literal
from fundlens.transform.state import canonical_columns
from tests import fec_fixture
from tests.integration import test_transform_ma as ma
from tests.integration.conftest import (
    REPO_ROOT,
    Snapshot,
    bucket_name,
    build_snapshot,
    cli_pointed_at,
    copy_files,
    empty_store,
    point_cli_at,
    restore,
    scratch_database,
)
from tests.integration.test_load import load, page
from tests.integration.test_resolve import MEMORY_LIMIT
from tests.integration.test_transform import BUILD

STATE_BUILD = "20261224T030000Z"
KINDS: tuple[states.MoneyKind, ...] = get_args(states.MoneyKind.__value__)
# The donor who gave most to a federal race: one whose name a federal page lists.
TOP_FEDERAL_DONOR = (
    "SELECT donor_id FROM gold.race_top_donor WHERE rank = 1 ORDER BY amount DESC, donor_id LIMIT 1"
)
RACE = "XX-2024-H-01"
COMMON: dict[str, Any] = {"cycle": 2024, "source": "xx", "jurisdiction": "XX"}


def state_rows(organization_key: str) -> dict[SilverTable, list[dict[str, Any]]]:
    """`XX`'s 2024: one candidate and their committee in one race, two people's gifts, and an
    organization the federal fixture lists too, under a spelling of the state's own with far more
    money."""
    gift: dict[str, Any] = COMMON | {
        "recipient_committee_id": "XX-1",
        "candidate_id": "XX-1",
        "entity_type": "IND",
        "is_self_funding": False,
        "is_other_line": False,
        "is_non_contribution_account": False,
        "date": date(2024, 5, 1),
    }
    return {
        "committee": [
            COMMON
            | {
                "committee_id": "XX-1",
                "name": "FRIENDS OF QUIMBY",
                "candidate_id": "XX-1",
                "designation": "P",
                "type": "H",
                "is_conduit": False,
            }
        ],
        "candidate": [
            COMMON
            | {
                "candidate_id": "XX-1",
                "name": "QUIMBY, JOE",
                "office": "H",
                "state": "XX",
                "district": "01",
                "race_id": RACE,
                "principal_committee_id": "XX-1",
            }
        ],
        "race": [
            {
                "race_id": RACE,
                "cycle": 2024,
                "jurisdiction": "XX",
                "office": "H",
                "state": "XX",
                "district": "01",
                "is_special": False,
                "slug": "xx/2024/house/01",
            }
        ],
        "contribution": [
            gift | {"source_record_id": 1, "contributor_key": "XX KEY 1", "amount": Decimal(400)},
            gift | {"source_record_id": 2, "contributor_key": "XX KEY 2", "amount": Decimal(600)},
        ],
        "organization_receipt": [
            COMMON
            | {
                "source_record_id": 3,
                "recipient_committee_id": "XX-1",
                "organization_key": organization_key,
                "organization_name": "THE STATE'S SPELLING",
                "amount": Decimal(10_000_000),
                "is_other_line": False,
                "is_non_contribution_account": False,
                "is_returned_cost": False,
                "date": date(2024, 5, 1),
            }
        ],
    }


def put_state_build(
    store: R2,
    tables: Mapping[SilverTable, Sequence[Mapping[str, Any]]],
    work: Path,
    *,
    build_id: str = STATE_BUILD,
    cycle: int = 2024,
) -> None:
    """`XX`'s silver partitions of `cycle` under the canonical columns, and their `transformed`
    marker, as `transform --jurisdiction XX` leaves them."""
    with duckdb.connect() as con:
        for table, rows in tables.items():
            columns = canonical_columns(REPO_ROOT / "docs" / "dataset", table)
            con.execute(
                f"CREATE TABLE {table} ({', '.join(f'"{name}" {kind}' for name, kind in columns)})"
            )
            for row in rows:
                names = ", ".join(f'"{name}"' for name in row)
                marks = ", ".join("?" for _ in row)
                con.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", list(row.values()))
            part = work / f"{table}.parquet"
            prefix = paths.silver_partition(table, cycle, build_id, "XX")
            # A resolved build's gifts are in their donors' buckets (`resolve.crosswalk`), and those
            # with no donor in any: here, the first.
            buckets = {row.get("donor_id", 0) % paths.BUCKETS for row in rows}
            if not any("donor_id" in row for row in rows):
                buckets.clear()
            bucket = f"coalesce(donor_id, 0) % {paths.BUCKETS}"
            for where, directory in [
                (f"{bucket} = {b}", paths.silver_bucket(cycle, build_id, b, "XX"))
                for b in sorted(buckets)
            ] or [("true", prefix)]:
                con.execute(
                    f"COPY (SELECT * FROM {table} WHERE {where}) TO '{part}' (FORMAT parquet)"
                )
                store.put(f"{directory}/{paths.part(0)}", part.read_bytes())
    now = paths.parse_build_id(build_id)
    markers.write(
        "transformed",
        store,
        cycle=cycle,
        build_id=build_id,
        started_at=now,
        finished_at=now,
        row_counts={table: len(rows) for table, rows in tables.items()},
        jurisdiction="XX",
    )


def cli_run(*args: str) -> Result:
    return CliRunner().invoke(cli.app, list(args))


def load_state(build_id: str = STATE_BUILD) -> Result:
    return cli_run("load", "--jurisdiction", "XX", "--cycle", "2024", "--build-id", build_id)


def publish(*args: str) -> None:
    result = cli_run("publish", *args)
    assert result.exit_code == 0, result.output


def rows(conninfo: str, query: str) -> list[dict[str, Any]]:
    with psycopg.connect(conninfo) as conn:
        return conn.cursor(row_factory=dict_row).execute(query.encode()).fetchall()


def _no_inputs(con: duckdb.DuckDBPyConnection, inputs: states.Inputs) -> None:
    raise AssertionError("nothing here transforms the state")


def register_state(env: pytest.MonkeyPatch) -> None:
    state = states.State("XX", name="Examplia", register=_no_inputs, kinds=frozenset(KINDS))
    env.setitem(states.STATES, "XX", state)


@pytest.fixture(scope="module")
def staged_state(
    federal_live: Snapshot,
    migrated_template: str,
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[Snapshot]:
    """`federal_live`, then `XX`'s build loaded into `gold_build`."""

    def steps(env: pytest.MonkeyPatch) -> None:
        register_state(env)
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        [listed] = rows(
            get_settings().database_url,
            "SELECT organization_key FROM gold.committee_top_organization"
            " ORDER BY committee_id, rank LIMIT 1",
        )
        store = R2.from_settings(get_settings())
        put_state_build(
            store,
            state_rows(listed["organization_key"]),
            tmp_path_factory.mktemp("state-silver"),
        )
        state = load_state()
        assert state.exit_code == 0, state.output

    yield from build_snapshot(
        "state-gold",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=federal_live,
    )


@pytest.fixture
def staged_db(
    staged_state: Snapshot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[str]:
    """A copy of `staged_state`'s database alone, for a test that reads Postgres and no more, with
    the CLI pointed at it and `XX` registered; its conninfo."""
    with scratch_database(template=staged_state.database) as conninfo:
        register_state(monkeypatch)
        point_cli_at(monkeypatch, conninfo=conninfo, data_dir=tmp_path)
        yield conninfo
        get_settings.cache_clear()


@pytest.fixture
def staged(
    staged_state: Snapshot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, store: R2
) -> Iterator[str]:
    """A copy of all of `staged_state`, bucket and `DATA_DIR` too, for a test that changes it;
    its database's conninfo."""
    with scratch_database(template=staged_state.database) as conninfo:
        register_state(monkeypatch)
        point_cli_at(monkeypatch, conninfo=conninfo, data_dir=tmp_path / "data")
        restore(staged_state, store=store, data_dir=tmp_path / "data", conninfo=conninfo)
        monkeypatch.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        yield conninfo
        get_settings.cache_clear()


def test_every_federal_table_equals_a_build_without_the_state(staged_db: str) -> None:
    result = cli_run("compare-gold")

    assert result.exit_code == 0, result.output


def test_the_state_has_its_own_rows_beside_the_federal_ones(staged_db: str) -> None:
    cycle = rows(staged_db, "SELECT * FROM gold_build.cycle WHERE jurisdiction = 'XX'")
    assert cycle == [
        {
            "jurisdiction": "XX",
            "cycle": 2024,
            "race_count": 1,
            "contribution_count": 2,
            "total_amount": Decimal("1000.00"),
        }
    ]
    for table, id_column in (("race", "race_id"), ("candidate", "candidate_id")):
        assert rows(
            staged_db, f"SELECT DISTINCT jurisdiction FROM gold_build.{table} ORDER BY 1"
        ) == [
            {"jurisdiction": "US"},
            {"jurisdiction": "XX"},
        ], id_column
    # Its gifts have no donor, which leaves federal donor counts as they were.
    assert rows(
        staged_db,
        "SELECT contributor_count, total_individual FROM gold_build.candidate_cycle"
        " WHERE candidate_id = 'XX-1'",
    ) == [{"contributor_count": None, "total_individual": Decimal("1000.00")}]
    assert rows(
        staged_db,
        "SELECT DISTINCT jurisdiction FROM gold_build.search_entity"
        " WHERE id IN ('XX-1', 'XX-2024-H-01')",
    ) == [{"jurisdiction": "XX"}]
    [meta] = rows(staged_db, "SELECT cycles, jurisdictions FROM gold_build.meta")
    assert meta["cycles"]["2024"]["build_id"] == BUILD
    entry: dict[str, Any] = {
        "build_id": STATE_BUILD,
        "source_dates": {},
        "tables": ["candidate", "committee", "contribution", "organization_receipt", "race"],
    }
    assert meta["jurisdictions"] == {"XX": {"2024": entry}}


def test_a_published_state_stays_in_the_next_federal_load_until_rolled_back(
    staged: str, store: R2
) -> None:
    publish("--jurisdiction", "XX", "--cycle", "2024")

    assert markers.read_live(store) == {2024: BUILD}
    assert markers.read_live(store, "XX") == {2024: STATE_BUILD}
    assert markers.exists("published", store, cycle=2024, build_id=STATE_BUILD, jurisdiction="XX")

    again = load()

    assert again.exit_code == 0, again.output
    [meta] = rows(staged, "SELECT jurisdictions FROM gold_build.meta")
    assert meta["jurisdictions"]["XX"]["2024"]["build_id"] == STATE_BUILD

    publish("--rollback")

    assert markers.read_live(store) == {2024: BUILD}
    assert markers.read_live(store, "XX") == {}


def test_publish_of_the_federal_cycle_refuses_a_staged_state_load(staged_db: str) -> None:
    result = cli_run("publish", "--cycle", "2024")

    assert result.exit_code == 1, result.output
    assert f"gold_build holds build {STATE_BUILD}" in result.output


def test_a_table_the_marker_names_but_r2_lacks_fails_the_load(staged: str, store: R2) -> None:
    store.delete_prefix(paths.silver_partition("contribution", 2024, STATE_BUILD, "XX") + "/")

    result = load_state()

    assert result.exit_code == 1, result.output
    assert (
        f"no silver contribution partition for build {STATE_BUILD} of XX 2024:"
        f" run `fundlens transform --jurisdiction XX --cycle 2024 --build-id {STATE_BUILD}`"
    ) in result.output


def test_a_held_out_table_of_a_states_build_is_left_out_of_the_load(
    staged: str, store: R2, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A table a state's build holds before gold is ready for it (`paths.STATE_HELD_OUT`)."""
    monkeypatch.setattr(paths, "STATE_HELD_OUT", frozenset({"organization_receipt"}))

    result = load_state()

    assert result.exit_code == 0, result.output
    assert store.list_keys(
        paths.silver_partition("organization_receipt", 2024, STATE_BUILD, "XX") + "/"
    )
    assert (
        rows(
            staged,
            "SELECT * FROM gold_build.committee_top_organization WHERE committee_id LIKE 'XX-%'",
        )
        == []
    )
    [meta] = rows(staged, "SELECT jurisdictions FROM gold_build.meta")
    tables = meta["jurisdictions"]["XX"]["2024"]["tables"]
    assert "contribution" in tables and "organization_receipt" not in tables


def test_a_state_build_with_no_races_written_says_to_run_seats(staged: str, store: R2) -> None:
    """`seats` writes them, so the `transformed` marker does not say they are missing."""
    store.delete_prefix(paths.silver_partition("race", 2024, STATE_BUILD, "XX") + "/")
    _forget_race(store)

    result = load_state()

    assert result.exit_code == 1, result.output
    assert (
        f"no silver race partition for build {STATE_BUILD} of XX 2024:"
        f" run `fundlens seats --jurisdiction XX --cycle 2024 --build-id {STATE_BUILD}`"
    ) in result.output


def _forget_race(store: R2) -> None:
    """The `transformed` marker as a state's transform writes it, without `race`."""
    marker = markers.read("transformed", store, cycle=2024, build_id=STATE_BUILD, jurisdiction="XX")
    assert marker is not None
    markers.write(
        "transformed",
        store,
        cycle=2024,
        build_id=STATE_BUILD,
        started_at=marker.started_at,
        finished_at=marker.finished_at,
        row_counts={t: rows for t, rows in marker.row_counts.items() if t != "race"},
        jurisdiction="XX",
    )


def test_a_state_does_not_load_before_a_federal_build_is_live(
    cli_env: Path, store: R2, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    register_state(monkeypatch)
    put_state_build(store, {"race": state_rows("X")["race"]}, tmp_path)

    result = load_state()

    assert result.exit_code == 1, result.output
    assert "no federal build is live" in result.output


@contextmanager
def api(conninfo: str, data_dir: Path) -> Generator[TestClient]:
    settings = get_settings().model_copy(update={"database_url": conninfo, "data_dir": data_dir})
    with TestClient(create_app(settings)) as client:
        yield client


def swap(conninfo: str) -> None:
    """The staged load, `XX` in it, made the live `gold`."""
    with psycopg.connect(conninfo, autocommit=True) as conn:
        gold_publish.swap(conn)


def federal_urls(conninfo: str) -> list[str]:
    """Every route the site had before states, over every id the live federal gold holds."""

    def ids(query: str) -> list[Any]:
        return [next(iter(row.values())) for row in rows(conninfo, query)]

    cycle = fec_fixture.CYCLE
    urls = [
        "/v1/cycles",
        f"/v1/cycles/{cycle}/races",
        f"/v1/reconciliation?cycle={cycle}",
        "/v1/payee-lookup?q=morrison",
    ]
    for slug in ids("SELECT slug FROM gold.race ORDER BY 1"):
        special = slug.endswith("-special")
        urls.append(f"/v1/races/{slug.removesuffix('-special')}{'?special=1' if special else ''}")
    for candidate_id in ids("SELECT candidate_id FROM gold.candidate ORDER BY 1"):
        urls.append(f"/v1/candidates/{candidate_id}")
        urls.append(f"/v1/candidates/{candidate_id}/contributions?cycle={cycle}")
    for committee_id in ids("SELECT committee_id FROM gold.committee ORDER BY 1"):
        urls.append(f"/v1/committees/{committee_id}")
        for itemized in ("contributions", "independent-expenditures", "expenditures"):
            urls.append(f"/v1/committees/{committee_id}/{itemized}?cycle={cycle}")
    for donor_id in ids("SELECT donor_id FROM gold.donor ORDER BY 1"):
        urls += [f"/v1/donors/{donor_id}", f"/v1/donors/{donor_id}/contributions"]
    urls += [f"/v1/payees/{each}" for each in ids("SELECT payee_id FROM gold.payee ORDER BY 1")]
    names = ids("SELECT DISTINCT name FROM gold.search_entity ORDER BY 1")
    urls += [str(httpx2.URL("/v1/search", params={"q": name[:100]})) for name in names]
    return urls


def test_each_existing_route_answers_as_it_did_without_the_state(
    staged_state: Snapshot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "data"
    shutil.copytree(staged_state.data_dir, data_dir)
    register_state(monkeypatch)
    with scratch_database(template=staged_state.database) as conninfo:
        urls = federal_urls(conninfo)

        def answers() -> dict[str, tuple[int, Any]]:
            with api(conninfo, data_dir) as client:
                got = {url: client.get(url) for url in urls}
            return {url: (response.status_code, response.json()) for url, response in got.items()}

        def listed() -> tuple[Any, Any]:
            """`/v1/states`, and the federal cycles `/v1/meta` names."""
            with api(conninfo, data_dir) as client:
                return client.get("/v1/states").json(), client.get("/v1/meta").json()["cycles"]

        without = answers()
        states_before, meta_before = listed()
        swap(conninfo)
        with_state = answers()
        states_after, meta_after = listed()

    assert {status for status, _ in without.values()} <= {200}
    changed: list[str] = []
    for url in urls:
        status, body = with_state[url]
        expected = without[url][1]
        if url.startswith("/v1/search"):
            # Search is where the two meet (spec §3.4): the state's matches join the list, and
            # the federal ones stay as they were, in order.
            federal = [row for row in body if row["jurisdiction"] != "XX"]
            expected = expected[: search.LIMIT - (len(body) - len(federal))]
            body = federal
        if (status, body) != (without[url][0], expected):
            changed.append(url)
    assert changed == []
    assert meta_after == meta_before
    assert states_before == []
    assert [state["code"] for state in states_after] == ["XX"]


@pytest.fixture(scope="module")
def state_client(
    staged_state: Snapshot, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[TestClient]:
    """A client of the API over a live `gold` holding `XX`, for the tests that only read."""
    with (
        scratch_database(template=staged_state.database) as conninfo,
        pytest.MonkeyPatch.context() as env,
    ):
        register_state(env)
        swap(conninfo)
        with api(conninfo, tmp_path_factory.mktemp("state-api")) as client:
            yield client


@pytest.fixture
def live_state(staged_db: str, tmp_path: Path) -> Iterator[tuple[str, TestClient]]:
    """A database of its own whose live `gold` holds `XX`, for a test that writes to it, and a
    client of the API over it."""
    swap(staged_db)
    with api(staged_db, tmp_path) as client:
        yield staged_db, client


def execute(conninfo: str, query: str, params: Sequence[Any] = ()) -> None:
    with psycopg.connect(conninfo, autocommit=True) as conn:
        conn.execute(query.encode(), params)


def test_a_state_id_has_its_page_and_jurisdiction(state_client: TestClient) -> None:
    client = state_client

    for path in ("committees", "candidates"):
        found = client.get(f"/v1/{path}/XX-1")
        assert (found.status_code, found.json()["jurisdiction"]) == (200, "XX"), path
        assert client.get(f"/v1/{path}/XX-999").status_code == 404, path
    matches = client.get("/v1/search", params={"q": "friends of quimby"}).json()
    assert ("XX-1", "XX") in [(row["id"], row["jurisdiction"]) for row in matches]
    assert {row["jurisdiction"] for row in matches if row["kind"] == "donor"} <= {None}


def test_a_page_answers_null_for_a_kind_the_state_has_not_loaded(state_client: TestClient) -> None:
    """`XX`'s build holds organizations' money, and no gift between committees or spending."""
    [committee] = state_client.get("/v1/committees/XX-1").json()["cycles"]
    [candidate] = state_client.get("/v1/candidates/XX-1").json()["cycles"]

    assert (committee["total_individual"], committee["total_from_organizations"]) == (
        1000,
        10_000_000,
    )
    for name in (
        "total_from_committees",
        "total_to_candidates",
        "total_returned_by_candidates",
        "total_non_contribution_account",
        "ie_total",
        "communication_cost_total",
        "party_coordinated_total",
        "outside_spending_total",
    ):
        assert committee[name] is None, name
    assert candidate["total_individual"] == 1000
    for name in ("total_committee", "total_jfc_transfers", "ie_support", "ie_oppose"):
        assert candidate[name] is None, name
    neither = {"support": None, "oppose": None}
    assert candidate["outside_spending"] == {
        "independent_expenditure": neither,
        "communication_cost": neither,
        "party_coordinated": None,
        "electioneering_communication": None,
    }


def test_a_states_rows_stay_out_of_federal_lists(live_state: tuple[str, TestClient]) -> None:
    conninfo, client = live_state
    execute(conninfo, "INSERT INTO gold.cycle VALUES ('XX', 2022, 0, 0, 0)")
    execute(
        conninfo,
        "INSERT INTO gold.reconciliation (committee_id, jurisdiction, cycle, measure, fundlens,"
        " reported, ratio) VALUES ('XX-1', 'XX', 2024, 'operating_expenditures', 2000000, 1, 2)",
    )

    listed = client.get("/v1/reconciliation", params={"cycle": 2024}).json()["rows"]

    assert "XX-1" not in {row["committee_id"] for row in listed}
    assert [row["cycle"] for row in client.get("/v1/cycles").json()] == [2024]
    assert client.get("/v1/cycles/2022/races").status_code == 404
    assert client.get("/v1/reconciliation", params={"cycle": 2022}).status_code == 404


def test_a_donors_cycles_say_whose_each_is(
    live_state: tuple[str, TestClient],
) -> None:
    conninfo, client = live_state
    [donor] = rows(conninfo, "SELECT donor_id FROM gold.donor_cycle ORDER BY donor_id LIMIT 1")
    execute(
        conninfo,
        "INSERT INTO gold.donor_cycle VALUES (%s, 'XX', 2024, 5, 1)",
        (donor["donor_id"],),
    )

    cycles = client.get(f"/v1/donors/{donor['donor_id']}").json()["cycles"]

    assert [row["jurisdiction"] for row in cycles if row["cycle"] == 2024] == ["US", "XX"]


def test_states_lists_what_each_live_state_holds(state_client: TestClient) -> None:
    assert state_client.get("/v1/states").json() == [
        {
            "code": "XX",
            "name": "Examplia",
            "cycles": [2024],
            "loaded": ["contribution", "organization_receipt"],
            "not_loaded": [
                "donor",
                "committee_transfer",
                "ballot_measure",
                "operating_expenditure",
                "independent_expenditure",
                "electioneering_communication",
            ],
            "source_date": None,
        }
    ]


def test_a_states_donors_are_loaded_once_its_races_have_them(
    live_state: tuple[str, TestClient],
) -> None:
    conninfo, client = live_state

    execute(
        conninfo,
        "INSERT INTO gold.race_top_donor (race_id, rank, donor_id, amount, candidates)"
        " VALUES (%s, 1, 1, 5, '[]')",
        (RACE,),
    )

    [state] = client.get("/v1/states").json()
    assert "donor" in state["loaded"]
    assert "donor" not in state["not_loaded"]
    assert "donor" in client.get("/v1/states/XX/cycles/2024").json()["loaded"]


def test_a_kind_is_loaded_only_when_every_cycle_holds_it(
    live_state: tuple[str, TestClient],
) -> None:
    conninfo, client = live_state
    held = {
        "2022": {
            "build_id": STATE_BUILD,
            "source_dates": {"reports": "2026-11-01"},
            "tables": ["contribution"],
        },
        "2024": {
            "build_id": STATE_BUILD,
            "source_dates": {"reports": "2026-12-01", "filers": "2026-12-03"},
            "tables": ["contribution", "operating_expenditure"],
        },
    }
    execute(conninfo, "UPDATE gold.meta SET jurisdictions = %s", (Jsonb({"XX": held}),))

    [state] = client.get("/v1/states").json()

    assert state["cycles"] == [2024, 2022]
    assert state["loaded"] == ["contribution"]
    assert state["source_date"] == "2026-12-03"


DOCS = REPO_ROOT / "docs" / "dataset"
BEFORE, AFTER = date(2026, 12, 20), date(2026, 12, 27)
STATE_GIFT = Decimal("5.00")


def take_snapshot(
    conninfo: str, store: R2, public: R2, *, day: date, data_dir: Path
) -> dataset.Snapshot:
    with psycopg.connect(conninfo, autocommit=True) as conn:
        return dataset.snapshot(
            conn,
            store,
            public,
            snapshot_date=day,
            data_dir=data_dir,
            overrides_path=REPO_ROOT / "resolution" / "overrides.yaml",
            docs_dir=DOCS,
            workers=4,
        )


@dataclass(frozen=True)
class StateSnapshots:
    """The public bucket holding two snapshots of one database: `BEFORE`, of the federal fixture
    alone, and `AFTER`, once `XX` is live. One donor of the second also gave `STATE_GIFT` in `XX`,
    as a donor will once state and federal giving are joined (spec §8)."""

    public: R2
    store: R2
    conninfo: str
    data_dir: Path
    joined_donor: int


@pytest.fixture(scope="module")
def state_snapshots(
    staged_state: Snapshot, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[StateSnapshots]:
    data_dir = tmp_path_factory.mktemp("state-dataset")
    store = empty_store(bucket_name("state-dataset"))
    public = empty_store(bucket_name("state-public"))
    try:
        copy_files(staged_state, store=store, data_dir=data_dir)
        with (
            scratch_database(template=staged_state.database) as conninfo,
            pytest.MonkeyPatch.context() as env,
        ):
            register_state(env)
            point_cli_at(env, conninfo=conninfo, data_dir=data_dir)
            env.setenv("R2_BUCKET", store.bucket)
            env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
            env.delenv("CLOUDFLARE_ZONE_ID", raising=False)
            get_settings.cache_clear()
            take_snapshot(conninfo, store, public, day=BEFORE, data_dir=data_dir)
            publish("--jurisdiction", "XX", "--cycle", "2024")
            [donor] = rows(conninfo, "SELECT min(donor_id) AS donor_id FROM gold.donor")
            execute(
                conninfo,
                "INSERT INTO gold.donor_cycle VALUES (%s, 'XX', 2024, %s, 1)",
                (donor["donor_id"], STATE_GIFT),
            )
            execute(
                conninfo,
                "UPDATE gold.donor SET total_all_cycles = total_all_cycles + %s"
                " WHERE donor_id = %s",
                (STATE_GIFT, donor["donor_id"]),
            )
            take_snapshot(conninfo, store, public, day=AFTER, data_dir=data_dir)
            yield StateSnapshots(public, store, conninfo, data_dir, donor["donor_id"])
    finally:
        get_settings.cache_clear()
        store.delete_prefix("")
        public.delete_prefix("")


def snapshot_manifest(public: R2, day: date) -> dataset.Manifest:
    return dataset.Manifest.model_validate_json(
        public.get(paths.dataset_snapshot(day) + dataset.MANIFEST)
    )


def test_a_states_files_sit_beside_the_federal_ones_which_do_not_change(
    state_snapshots: StateSnapshots,
) -> None:
    public = state_snapshots.public
    before, after = (snapshot_manifest(public, day) for day in (BEFORE, AFTER))

    assert before.jurisdictions == {}
    assert after.cycles == before.cycles
    # `donor` is shared, and its total does change.
    shared = {"donor"}
    assert {name: entry for name, entry in after.tables.items() if name not in shared} == {
        name: entry for name, entry in before.tables.items() if name not in shared
    }
    assert after.tables["donor"].rows == before.tables["donor"].rows

    assert list(after.jurisdictions) == ["XX"]
    state = after.jurisdictions["XX"]
    assert state.cycles == {2024: STATE_BUILD}
    assert {name: entry.rows for name, entry in state.tables.items()} == {
        "committee": 1,
        "candidate": 1,
        "race": 1,
        "contribution": 2,
        "organization_receipt": 1,
    }
    for name, entry in state.tables.items():
        assert [file.path for file in entry.files] == [
            f"{name}/jurisdiction=XX/cycle=2024/part-0000.parquet"
        ]
    root = paths.dataset_snapshot(AFTER)
    listed = [
        file.path
        for tables in (after.tables, state.tables)
        for entry in tables.values()
        for file in entry.files
    ]
    assert set(public.list_keys(root)) == {
        root + path for path in [*listed, after.overrides.path, dataset.MANIFEST]
    }
    assert f"{paths.DATASET_LATEST}contribution/jurisdiction=XX/cycle=2024/part-0000.parquet" in (
        public.list_keys(paths.DATASET_LATEST)
    )


def test_the_federal_cycle_glob_reads_federal_rows_only(state_snapshots: StateSnapshots) -> None:
    settings = get_settings()
    with duckdb.connect() as con:
        con.execute("LOAD httpfs")
        con.execute(
            f"CREATE SECRET minio (TYPE s3, KEY_ID {literal(settings.r2_access_key_id)},"
            f" SECRET {literal(settings.r2_secret_access_key.get_secret_value())},"
            f" ENDPOINT {literal(urlsplit(settings.r2_endpoint).netloc)}, URL_STYLE 'path',"
            " USE_SSL false, REGION 'auto')"
        )
        root = f"s3://{state_snapshots.public.bucket}/{paths.DATASET_LATEST}contribution"

        def counted(glob: str) -> list[tuple[Any, ...]]:
            return con.execute(
                "SELECT jurisdiction, count(*) FROM"
                " read_parquet(?, hive_partitioning = false, union_by_name = true)"
                " GROUP BY 1 ORDER BY 1",
                [f"{root}/{glob}"],
            ).fetchall()

        federal = fec_fixture.expected()["silver"]["contribution"]
        assert counted("cycle=*/*.parquet") == [("US", federal)]
        # And the recursive one the README gives for every jurisdiction.
        assert counted("**/*.parquet") == [("US", federal), ("XX", 2)]


def test_a_donors_total_federal_leaves_state_giving_out(state_snapshots: StateSnapshots) -> None:
    def totals(day: date) -> dict[int, tuple[Decimal, Decimal]]:
        local = state_snapshots.data_dir / f"donor-{day}.parquet"
        state_snapshots.public.download_to(paths.dataset_snapshot(day) + dataset.DONOR, local)
        with duckdb.connect() as con:
            found = con.execute(
                f"SELECT donor_id, total_all_cycles, total_federal FROM {literal(local)}"
            ).fetchall()
        return {donor_id: (every, federal) for donor_id, every, federal in found}

    before, after = totals(BEFORE), totals(AFTER)

    joined = state_snapshots.joined_donor
    every, federal = before[joined]
    assert after[joined] == (every + STATE_GIFT, federal)
    assert {donor: total for donor, total in after.items() if donor != joined} == {
        donor: total for donor, total in before.items() if donor != joined
    }


def test_a_state_table_the_load_held_but_r2_lacks_is_not_snapshotted(
    state_snapshots: StateSnapshots, monkeypatch: pytest.MonkeyPatch
) -> None:
    partition = paths.silver_partition("contribution", 2024, STATE_BUILD, "XX") + "/"
    list_objects = R2.list_objects

    def without(store: R2, prefix: str) -> list[Listed]:
        return [] if prefix == partition else list_objects(store, prefix)

    monkeypatch.setattr(R2, "list_objects", without)
    day = date(2027, 1, 3)

    with pytest.raises(dataset.BuildNotReady, match="of XX 2024 has no contribution"):
        take_snapshot(
            state_snapshots.conninfo,
            state_snapshots.store,
            state_snapshots.public,
            day=day,
            data_dir=state_snapshots.data_dir,
        )

    assert not state_snapshots.public.list_keys(paths.dataset_snapshot(day))


# A payment of MA-90002's, made to a payee the federal fixture's committees pay too.
[_PAYMENT] = [
    line
    for line in ma.fixture("report-items.txt").splitlines(keepends=True)
    if line.startswith(b"700039\t")
]
PAID_IN_BOTH = (_PAYMENT, _PAYMENT.replace(b"Example Print Shop", b"Blue Harbor Strategies LLC"))
BOTH = "BLUE HARBOR STRATEGIES"


@pytest.fixture(scope="module")
def staged_ma(
    federal_live: Snapshot,
    migrated_template: str,
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[Snapshot]:
    """`federal_live`, then Massachusetts' fixture transformed, its races written and its build
    loaded into `gold_build` (NEU-3129)."""

    def steps(env: pytest.MonkeyPatch) -> None:
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        settings = get_settings()
        store = R2.from_settings(settings)
        ma.put_bronze(store, edits={"report-items.txt": PAID_IN_BOTH})
        ma.transform(store, settings.data_dir)
        cycle = ("--jurisdiction", "MA", "--cycle", "2024", "--build-id", ma.BUILD)
        for command in (("seats", "--report", *cycle), ("load", *cycle)):
            result = cli_run(*command)
            assert result.exit_code == 0, result.output

    yield from build_snapshot(
        "ma-gold",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=federal_live,
    )


@pytest.fixture(scope="module")
def ma_gold(staged_ma: Snapshot) -> Iterator[str]:
    """A copy of `staged_ma`'s database, for the tests that only read it; its conninfo."""
    with scratch_database(template=staged_ma.database) as conninfo:
        yield conninfo


def test_massachusetts_moves_no_federal_table_but_the_payees_it_paid(
    ma_gold: str, tmp_path: Path
) -> None:
    """Payees are shared (state foundation spec §9), so `payee` and its search rows gain the ones
    Massachusetts alone paid, and the total of the one both did."""
    with cli_pointed_at(conninfo=ma_gold, data_dir=tmp_path):
        result = cli_run("compare-gold")

    report = dict(line.split(": ", 1) for line in result.stdout.splitlines())
    assert {table for table, line in report.items() if line != "equal"} == {
        "payee",
        "search_entity",
    }
    facts = "payee_id, payee_key, display_name, city, state, first_cycle, last_cycle"
    assert (
        rows(ma_gold, f"SELECT {facts} FROM gold.payee EXCEPT SELECT {facts} FROM gold_build.payee")
        == []
    )
    assert rows(
        ma_gold,
        "SELECT payee_key, new.total_all_cycles - old.total_all_cycles AS added"
        " FROM gold_build.payee AS new JOIN gold.payee AS old USING (payee_key)"
        " WHERE new.total_all_cycles <> old.total_all_cycles",
    ) == [{"payee_key": BOTH, "added": Decimal(45)}]
    assert rows(
        ma_gold,
        "SELECT payee_key FROM gold_build.payee WHERE payee_key NOT IN"
        " (SELECT payee_key FROM gold.payee) ORDER BY payee_key",
    ) == [
        {"payee_key": key}
        for key in (
            "EXAMPLE CARD PROCESSOR",
            "EXAMPLE PRINT SHOP",
            "EXAMPLETON SAVINGS BANK",
            "FRIENDS OF PAT EXAMPLE",
        )
    ]


def test_a_state_committees_spending_has_its_categories_and_top_payees(ma_gold: str) -> None:
    """MA-90001's money moved to savings and its two independent expenditures are not counted; two
    of its payments name nobody, so are in a category and no payee's."""
    spent = rows(
        ma_gold,
        "SELECT committee_id, total_operating_expenditures AS total FROM gold_build.committee_cycle"
        " WHERE committee_id LIKE 'MA-%' AND total_operating_expenditures IS NOT NULL"
        " ORDER BY committee_id",
    )
    categories = rows(
        ma_gold,
        "SELECT category, amount FROM gold_build.committee_spending_category"
        " WHERE committee_id = 'MA-90001' ORDER BY category",
    )
    payees = rows(
        ma_gold,
        "SELECT rank, payee_key, payee_id, amount FROM gold_build.committee_top_payee"
        " WHERE committee_id = 'MA-90001' ORDER BY rank",
    )

    assert [tuple(row.values()) for row in spent] == [
        ("MA-90001", 170),
        ("MA-90002", 57),
        ("MA-90003", 30),
        ("MA-90400", 300),
    ]
    assert [tuple(row.values()) for row in categories] == [
        ("mail", 75),
        ("other", 60),
        ("payroll", 35),
    ]
    assert [tuple(row.values()) for row in payees] == [
        (1, "EXAMPLE PRINT SHOP", page("EXAMPLE PRINT SHOP"), 75),
        # A person: named here, with no page.
        (2, "SAM SAMPLE", None, 35),
    ]


# A donor of `XX` alone, and a federal donor's gifts there: more than any spelling of theirs has.
STATE_ONLY_DONOR = 900_000_001
JOINED_GIFTS = (Decimal(50_000), Decimal(25))
JOINED_TOTAL = sum(JOINED_GIFTS)
# The gifts of the two keys the join guard left without a donor, by key: the first's two are one
# contributor of $300.
REFUSED_GIFTS = {"XX KEY 3": (Decimal(150), Decimal(150)), "XX KEY 4": (Decimal(40),)}


@dataclass(frozen=True)
class Joined:
    """`XX`'s build loaded into `gold_build` with its gifts resolved, beside the federal `gold`
    without it: two gifts are a federal donor's, `donor_id`, one another's, and `REFUSED_GIFTS`
    no donor's."""

    conninfo: str
    data_dir: Path
    donor_id: int


@pytest.fixture(scope="module")
def joined_state(
    federal_live: Snapshot, migrated_template: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Snapshot]:
    """`federal_live`, then `XX`'s build loaded with donors. The federal donor's second gift there
    has the record id and date of one of their federal gifts."""

    def steps(env: pytest.MonkeyPatch) -> None:
        register_state(env)
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        [top] = rows(get_settings().database_url, TOP_FEDERAL_DONOR)
        silver = paths.silver_partition("contribution", 2024, BUILD)
        files = paths.local_path(get_settings().data_dir, silver) / "**" / "*.parquet"
        twin = duckdb.execute(
            "SELECT source_record_id, date FROM read_parquet(?, hive_partitioning = false)"
            " WHERE donor_id = ? ORDER BY date DESC, source_record_id LIMIT 1",
            [str(files), top["donor_id"]],
        ).fetchone()
        assert twin is not None
        tables = state_rows("ACME")
        gift = tables["contribution"][0] | {"contributor_name": "Spelling of the State"}
        theirs = gift | {"donor_id": top["donor_id"]}
        tables["contribution"] = [
            theirs | {"amount": JOINED_GIFTS[0]},
            theirs | {"amount": JOINED_GIFTS[1], "source_record_id": twin[0], "date": twin[1]},
            gift
            | {
                "source_record_id": 2,
                "donor_id": STATE_ONLY_DONOR,
                "contributor_key": "XX KEY 2",
                "amount": Decimal(600),
            },
            *(
                gift | {"source_record_id": record, "contributor_key": key, "amount": amount}
                for record, (key, amount) in enumerate(
                    ((key, amount) for key, amounts in REFUSED_GIFTS.items() for amount in amounts),
                    start=1_000,
                )
            ),
            # The candidate's own money, from a key with no donor: no contributor's.
            gift
            | {
                "source_record_id": 2_000,
                "contributor_key": "XX KEY 5",
                "is_self_funding": True,
                "amount": Decimal(700),
            },
        ]
        put_state_build(
            R2.from_settings(get_settings()), tables, tmp_path_factory.mktemp("joined-silver")
        )
        result = load_state()
        assert result.exit_code == 0, result.output

    yield from build_snapshot(
        "joined-gold",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=federal_live,
    )


@pytest.fixture(scope="module")
def joined(joined_state: Snapshot) -> Iterator[Joined]:
    """For the tests that only read it."""
    with scratch_database(template=joined_state.database) as conninfo:
        [top] = rows(conninfo, TOP_FEDERAL_DONOR)
        yield Joined(conninfo, joined_state.data_dir, top["donor_id"])


@pytest.fixture(scope="module")
def joined_client(joined: Joined, joined_state: Snapshot) -> Iterator[TestClient]:
    """The API over `joined_state` once its load is live, a page of its gifts three rows."""
    with pytest.MonkeyPatch.context() as patch:
        register_state(patch)
        with scratch_database(template=joined_state.database) as conninfo:
            swap(conninfo)
            with api(conninfo, joined.data_dir) as client:
                cast(FastAPI, client.app).dependency_overrides[get_page_size] = lambda: 3
                yield client


def test_a_joined_donors_split_sums_to_their_total_and_keeps_the_federal_part(
    joined: Joined,
) -> None:
    where = f"WHERE donor_id = {joined.donor_id}"
    [alone] = rows(joined.conninfo, f"SELECT * FROM gold.donor {where}")
    [both] = rows(joined.conninfo, f"SELECT * FROM gold_build.donor {where}")
    split = {
        row["jurisdiction"]: row["amount"]
        for row in rows(joined.conninfo, f"SELECT * FROM gold_build.donor_jurisdiction {where}")
    }

    assert split == {"US": alone["total_all_cycles"], "XX": JOINED_TOTAL}
    assert both["total_all_cycles"] == sum(split.values())
    # Only what counts their giving moves: the name federal pages show does not.
    assert {column for column in both if both[column] != alone[column]} == {
        "total_all_cycles",
        "contributor_key_count",
    }


def test_a_state_gift_moves_no_federal_table(joined: Joined, tmp_path: Path) -> None:
    with cli_pointed_at(conninfo=joined.conninfo, data_dir=tmp_path):
        result = cli_run("compare-gold")

    report = dict(line.split(": ", 1) for line in result.stdout.splitlines())
    # The tables of the donor page and of search, where the jurisdictions meet (spec §3.4).
    assert {table for table, line in report.items() if line != "equal"} == {
        "donor",
        "donor_top_recipient",
        "search_entity",
    }


def test_a_states_top_donor_lists_fill_once_its_gifts_have_donors(joined: Joined) -> None:
    for table, where in (
        ("race_top_donor", f"race_id = '{RACE}'"),
        ("candidate_top_donor", "candidate_id = 'XX-1'"),
        ("committee_top_donor", "committee_id = 'XX-1'"),
    ):
        listed = rows(
            joined.conninfo,
            f"SELECT donor_id, amount FROM gold_build.{table} WHERE {where} ORDER BY rank",
        )
        assert [tuple(row.values()) for row in listed] == [
            (joined.donor_id, JOINED_TOTAL),
            (STATE_ONLY_DONOR, Decimal(600)),
        ], table


def test_a_gift_with_no_donor_counts_under_its_contributor_key(joined: Joined) -> None:
    """The two donors, and one contributor per refused key. The load has passed
    `gold_candidate_gift_size_total.sql`, which holds the buckets to `total_individual`."""
    [candidate] = rows(
        joined.conninfo,
        "SELECT contributor_count, total_individual FROM gold_build.candidate_cycle"
        " WHERE candidate_id = 'XX-1'",
    )
    buckets = {
        row["bucket"]: (row["amount"], row["donors"])
        for row in rows(
            joined.conninfo,
            "SELECT bucket, amount, donors FROM gold_build.candidate_gift_size"
            " WHERE candidate_id = 'XX-1'",
        )
    }

    assert candidate == {"contributor_count": 4, "total_individual": JOINED_TOTAL + 600 + 340}
    assert buckets == {
        "200_or_less": (40, 1),
        "under_500": (300, 1),
        "under_1000": (600, 1),
        "under_2000": (0, 0),
        "2000_or_more": (JOINED_TOTAL, 1),
    }


def test_a_donor_of_both_has_their_split_and_each_recipients_jurisdiction(
    joined: Joined, joined_client: TestClient
) -> None:
    donor = answer(joined_client, f"/v1/donors/{joined.donor_id}")

    [federal, state] = donor["jurisdictions"]
    assert (federal["jurisdiction"], state) == (
        "US",
        {
            "jurisdiction": "XX",
            "amount": float(JOINED_TOTAL),
            "contribution_count": len(JOINED_GIFTS),
        },
    )
    assert donor["total_all_cycles"] == federal["amount"] + state["amount"]
    # The fixture is one cycle, so a cycle's figures are the jurisdiction's.
    assert donor["cycles"] == [{"cycle": 2024} | split for split in donor["jurisdictions"]]
    given = {split["jurisdiction"]: 0.0 for split in donor["jurisdictions"]}
    for recipient in donor["top_recipients"]:
        given[recipient["jurisdiction"]] += recipient["amount"]
        assert recipient["recipient_id"].startswith("XX-") == (recipient["jurisdiction"] == "XX")
    assert given == {split["jurisdiction"]: split["amount"] for split in donor["jurisdictions"]}


def test_a_donor_of_one_jurisdiction_has_one_split(
    joined: Joined, joined_client: TestClient
) -> None:
    [federal_only] = rows(
        joined.conninfo,
        "SELECT donor_id FROM gold.donor WHERE total_all_cycles > 0"
        f" AND donor_id <> {joined.donor_id} ORDER BY donor_id LIMIT 1",
    )
    for donor_id, jurisdiction in ((federal_only["donor_id"], "US"), (STATE_ONLY_DONOR, "XX")):
        donor = answer(joined_client, f"/v1/donors/{donor_id}")

        [split] = donor["jurisdictions"]
        assert (split["jurisdiction"], split["amount"]) == (jurisdiction, donor["total_all_cycles"])
        assert {row["jurisdiction"] for row in donor["top_recipients"]} == {jurisdiction}
        gifts = answer(joined_client, f"/v1/donors/{donor_id}/contributions")["contributions"]
        assert {gift["jurisdiction"] for gift in gifts} == {jurisdiction}


def test_a_donors_gifts_page_across_both_jurisdictions(
    joined: Joined, joined_client: TestClient
) -> None:
    url = f"/v1/donors/{joined.donor_id}/contributions"
    gifts: list[dict[str, Any]] = []
    page: dict[str, Any] = {"next_cursor": None}
    while not gifts or page["next_cursor"]:
        cursor = {"cursor": page["next_cursor"]} if gifts else {}
        page = answer(joined_client, url, **cursor)
        gifts += page["contributions"]

    donor = answer(joined_client, f"/v1/donors/{joined.donor_id}")
    assert len(gifts) > 3
    for split in donor["jurisdictions"]:
        theirs = [g for g in gifts if g["jurisdiction"] == split["jurisdiction"]]
        assert len(theirs) == split["contribution_count"]
        assert sum(g["amount"] for g in theirs) == split["amount"]
    # Newest first whoever it was reported to; the two gifts of one id and date, by jurisdiction.
    assert [g["date"] for g in gifts] == sorted((g["date"] for g in gifts), reverse=True)
    ids = [g["source_record_id"] for g in gifts]
    [twin] = {each for each in ids if ids.count(each) == 2}
    at = ids.index(twin)
    assert [g["jurisdiction"] for g in gifts[at : at + 2]] == ["US", "XX"]


# What no state has, and what Massachusetts' build does not hold until its outside spending is
# loaded.
NOT_LOADED = (
    "total_jfc_transfers",
    "ie_support",
    "ie_oppose",
    "communication_cost_support",
    "communication_cost_oppose",
    "party_coordinated",
    "electioneering",
)


def test_a_state_race_totals_its_candidates_and_a_kind_not_loaded_is_null(ma_gold: str) -> None:
    """MA-90001's $125 of individuals' money is net of a $25 refund, and their $280 from
    committees of a $40 one. No candidate has filed for the 1st Suffolk seat."""
    money = f"total_individual, total_committee, {', '.join(NOT_LOADED)}"
    nulls = dict.fromkeys(NOT_LOADED)

    races = rows(
        ma_gold,
        f"SELECT slug, candidate_count, {money}, outside_spending_total,"
        " total_operating_expenditures FROM gold_build.race"
        " WHERE slug IN ('ma/2024/house/6th-worcester-special', 'ma/2024/house/1st-suffolk')"
        " ORDER BY slug",
    )
    candidates = rows(
        ma_gold,
        f"SELECT candidate_id, self_funding, {money}, total_operating_expenditures"
        " FROM gold_build.race_candidate"
        " WHERE race_id = 'MA-2024-H-349-special'",
    )

    assert races == [
        {
            "slug": "ma/2024/house/1st-suffolk",
            "candidate_count": 0,
            "total_individual": Decimal(0),
            "total_committee": Decimal(0),
            "outside_spending_total": None,
            "total_operating_expenditures": None,
        }
        | nulls,
        {
            "slug": "ma/2024/house/6th-worcester-special",
            "candidate_count": 1,
            "total_individual": Decimal(125),
            "total_committee": Decimal(280),
            "outside_spending_total": None,
            "total_operating_expenditures": Decimal(170),
        }
        | nulls,
    ]
    assert candidates == [
        {
            "candidate_id": "MA-90001",
            "self_funding": Decimal(1500),
            "total_individual": Decimal(125),
            "total_committee": Decimal(280),
            "total_operating_expenditures": Decimal(170),
        }
        | nulls
    ]


def test_a_race_says_which_of_its_candidates_were_on_the_ballot(ma_gold: str) -> None:
    listed = rows(
        ma_gold,
        "SELECT candidate_id, on_ballot FROM gold_build.race_candidate"
        " WHERE race_id LIKE 'MA-%' ORDER BY candidate_id",
    )

    assert [tuple(row.values()) for row in listed] == [
        ("MA-90001", None),
        ("MA-90002", True),
        ("MA-90003", None),
        ("MA-90006", False),
    ]
    assert rows(
        ma_gold,
        "SELECT DISTINCT on_ballot FROM gold_build.race_candidate WHERE race_id NOT LIKE 'MA-%'",
    ) == [{"on_ballot": None}]


def test_a_state_committees_totals_and_gifts_come_from_what_recipients_filed(ma_gold: str) -> None:
    committees = rows(
        ma_gold,
        "SELECT committee_id, total_individual, self_funding, total_from_committees,"
        " total_from_organizations, total_refunds, total_to_candidates, itemized_total, ie_total,"
        " total_non_contribution_account, total_other_lines, communication_cost_total,"
        " party_coordinated_total, outside_spending_total"
        " FROM gold_build.committee_cycle WHERE committee_id IN ('MA-90001', 'MA-90100')"
        " ORDER BY committee_id",
    )
    nulls = (None,) * 6

    assert [tuple(row.values()) for row in committees] == [
        ("MA-90001", 125, 1500, 280, 110, -25, 0, 260, *nulls),
        ("MA-90100", 30, 0, 0, 45, 0, 230, 75, *nulls),
    ]
    given = rows(
        ma_gold,
        "SELECT rank, committee_id, name, amount, kind FROM gold_build.race_top_committee"
        " WHERE race_id = 'MA-2024-H-349-special' ORDER BY rank",
    )
    assert [tuple(row.values()) for row in given] == [
        (1, "MA-90100", "Examplia Teachers PAC", 230, "contribution"),
        (2, "MA-90003", "Sample Senate Committee", 50, "contribution"),
    ]
    recipients = rows(
        ma_gold,
        "SELECT committee_id, recipient_kind, recipient_id, amount"
        " FROM gold_build.committee_top_recipient WHERE committee_id LIKE 'MA-%'"
        " ORDER BY committee_id, rank",
    )
    assert [tuple(row.values()) for row in recipients] == [
        ("MA-90003", "candidate", "MA-90001", 50),
        ("MA-90100", "candidate", "MA-90001", 230),
    ]
    organizations = rows(
        ma_gold,
        "SELECT name, amount FROM gold_build.committee_top_organization"
        " WHERE committee_id = 'MA-90001' ORDER BY rank",
    )
    assert [tuple(row.values()) for row in organizations] == [
        ("Exampleton Firefighters PAC", 60),
        ("Example Widgets LLC", 25),
        ("Friends of Pat Example", 15),
        ("Placeholder for Mayor", 10),
    ]


def test_a_state_candidates_reported_figures_name_their_own_reports(ma_gold: str) -> None:
    [reported] = rows(
        ma_gold,
        "SELECT reported_source_file, reported_receipts, reported_cash_on_hand_end, coverage"
        " FROM gold_build.candidate_cycle WHERE candidate_id = 'MA-90003'",
    )

    assert tuple(reported.values()) == ("year_end+bank", 100, 75, None)
    # OCPF gives no itemized figure to compare with, nor one of operating expenditures alone.
    assert rows(ma_gold, "SELECT * FROM gold_build.reconciliation WHERE jurisdiction <> 'US'") == []


def test_a_state_with_no_donor_ids_is_in_no_donor_table(ma_gold: str) -> None:
    for table, where in (
        ("donor_cycle", "jurisdiction <> 'US'"),
        ("donor_top_recipient", "recipient_id LIKE 'MA-%'"),
        ("race_top_donor", "race_id LIKE 'MA-%'"),
        ("committee_top_donor", "committee_id LIKE 'MA-%'"),
        ("candidate_gift_size", "candidate_id LIKE 'MA-%' AND donors IS NOT NULL"),
        ("candidate_cycle", "candidate_id LIKE 'MA-%' AND contributor_count IS NOT NULL"),
    ):
        assert rows(ma_gold, f"SELECT * FROM gold_build.{table} WHERE {where}") == [], table


def test_a_state_race_is_searched_by_the_words_of_its_slug(ma_gold: str) -> None:
    named = rows(
        ma_gold,
        "SELECT name FROM gold_build.search_entity WHERE id IN ('MA-2024-H-349-special',"
        " 'MA-2024-S-105', 'MA-2024-mayor-4007', 'MA-2024-governors_council-1108')"
        " ORDER BY name",
    )

    assert [row["name"] for row in named] == [
        "2024 MA Governors Council 8th District",
        "2024 MA House 6th Worcester special",
        "2024 MA Mayor Amesbury",
        "2024 MA Senate Cape and Islands",
    ]


def test_each_side_of_a_measure_has_its_committees_receipts_and_others_spending(
    ma_gold: str,
) -> None:
    """MA-90400 is for both measures, so its $403 is whole in each one's total. Nobody has a
    committee against the second. The load has passed `gold_ballot_measure_total.sql`."""
    measures = rows(
        ma_gold,
        "SELECT measure_id, title, raised_support, raised_oppose, in_kind_support, in_kind_oppose,"
        " spending_support, spending_oppose, committee_count_support, committee_count_oppose"
        " FROM gold_build.ballot_measure ORDER BY number",
    )
    committees = rows(
        ma_gold,
        "SELECT measure_id, side, committee_id, name, raised, in_kind, is_shared"
        " FROM gold_build.ballot_measure_committee ORDER BY measure_id, committee_id",
    )

    q1, q2 = "MA-2024-question-1", "MA-2024-question-2"
    assert [tuple(row.values()) for row in measures] == [
        (q1, "An Example Measure", 403, 150, 50, 0, 250, 0, 1, 1),
        (q2, "Another Example Measure", 403, 0, 50, 0, 0, 60, 1, 0),
    ]
    assert [tuple(row.values()) for row in committees] == [
        (q1, "support", "MA-90400", "Yes on Examples", 403, 50, True),
        (q1, "oppose", "MA-90401", "No on One Example", 150, 0, False),
        (q2, "support", "MA-90400", "Yes on Examples", 403, 50, True),
    ]


def test_a_measures_top_donors_are_its_sides_own(ma_gold: str) -> None:
    listed = rows(
        ma_gold,
        "SELECT measure_id, side, rank, kind, name, amount"
        " FROM gold_build.ballot_measure_top_donor ORDER BY measure_id, side, rank",
    )

    # The first's $450 is $400 of money and $50 in kind.
    assert [tuple(row.values()) for row in listed] == [
        ("MA-2024-question-1", "oppose", 1, "organization", "Example Workers Union, Inc.", 150),
        ("MA-2024-question-1", "support", 1, "organization", "Example Widgets LLC", 450),
        ("MA-2024-question-2", "support", 1, "organization", "Example Widgets LLC", 450),
    ]


def test_a_measure_is_searched_by_its_number_and_title(ma_gold: str) -> None:
    [found] = rows(
        ma_gold,
        "SELECT kind, jurisdiction, name, aliases, weight FROM gold_build.search_entity"
        " WHERE id = 'MA-2024-question-1'",
    )

    assert tuple(found.values()) == (
        "ballot_measure",
        "MA",
        "2024 MA Question 1: An Example Measure",
        "ma/2024/question/1",
        553,
    )


def test_searching_a_state_candidate_finds_them_with_their_jurisdiction(
    staged_ma: Snapshot, tmp_path: Path
) -> None:
    with scratch_database(template=staged_ma.database) as conninfo:
        swap(conninfo)
        with api(conninfo, tmp_path) as client:
            found = client.get("/v1/search", params={"q": "example, pat"}).json()

    assert ("candidate", "MA-90001", "Example, Pat", "MA") in [
        (row["kind"], row["id"], row["name"], row["jurisdiction"]) for row in found
    ]


@pytest.fixture(scope="module")
def ma_client(staged_ma: Snapshot) -> Iterator[TestClient]:
    """A client of the API over a live `gold` holding Massachusetts and the silver it was loaded
    from, for the tests that only read."""
    with scratch_database(template=staged_ma.database) as conninfo:
        swap(conninfo)
        with api(conninfo, staged_ma.data_dir) as client:
            yield client


def answer(client: TestClient, url: str, **params: Any) -> Any:
    response = client.get(url, params=params)
    assert response.status_code == 200, response.text
    return response.json()


# The fixture's two measures. MA-90400 is for both, so its $403, and $50 in kind, is whole in each.
YES = {"raised": 403, "in_kind": 50, "spending": 250, "committee_count": 1}
NO = {"raised": 150, "in_kind": 0, "spending": 0, "committee_count": 1}
MEASURE_2_SIDES = {
    "support": YES | {"spending": 0},
    "oppose": {"raised": 0, "in_kind": 0, "spending": 60, "committee_count": 0},
}
MEASURE_1 = {
    "measure_id": "MA-2024-question-1",
    "cycle": 2024,
    "number": 1,
    "title": "An Example Measure",
    "election_date": "2024-11-05",
}
MEASURE_2 = MEASURE_1 | {
    "measure_id": "MA-2024-question-2",
    "number": 2,
    "title": "Another Example Measure",
}


def test_a_states_cycle_has_its_totals_and_its_own_coverage(
    ma_client: TestClient, ma_gold: str
) -> None:
    [totals] = rows(
        ma_gold,
        "SELECT race_count, contribution_count, total_amount FROM gold_build.cycle"
        " WHERE jurisdiction = 'MA'",
    )

    assert answer(ma_client, "/v1/states/MA/cycles/2024") == {
        "state": "MA",
        "cycle": 2024,
        "race_count": totals["race_count"],
        "contribution_count": totals["contribution_count"],
        "total_amount": float(totals["total_amount"]),
        "loaded": [
            "contribution",
            "committee_transfer",
            "organization_receipt",
            "ballot_measure",
            "operating_expenditure",
        ],
        "not_loaded": [
            "donor",
            "independent_expenditure",
            "electioneering_communication",
        ],
        "source_date": "2026-12-25",
        "ballot_measures": [
            MEASURE_1 | {"support": YES, "oppose": NO},
            MEASURE_2 | MEASURE_2_SIDES,
        ],
    }


def test_a_cycles_coverage_is_its_own_builds_not_every_cycles(
    live_state: tuple[str, TestClient],
) -> None:
    conninfo, client = live_state
    held: dict[str, dict[str, Any]] = {
        "2022": {"build_id": STATE_BUILD, "source_dates": {}, "tables": ["contribution"]},
        "2024": {
            "build_id": STATE_BUILD,
            "source_dates": {"reports": "2026-12-01"},
            "tables": ["contribution", "operating_expenditure"],
        },
    }
    execute(conninfo, "UPDATE gold.meta SET jurisdictions = %s", (Jsonb({"XX": held}),))

    cycle = answer(client, "/v1/states/XX/cycles/2024")

    assert cycle["loaded"] == ["contribution", "operating_expenditure"]
    assert cycle["source_date"] == "2026-12-01"


def test_a_states_races_come_by_office_the_seats_it_elects_first(ma_client: TestClient) -> None:
    groups = answer(ma_client, "/v1/states/MA/cycles/2024/races")

    # No statewide office is up in 2024, and one mayor was on a ballot.
    assert [(group["office"], len(group["races"])) for group in groups] == [
        ("governors_council", 8),
        ("S", 40),
        ("H", 161),
        ("mayor", 1),
    ]
    council, _, house, mayors = (group["races"] for group in groups)
    assert [race["slug"] for race in council[:2]] == [
        "ma/2024/governors-council/1st-district",
        "ma/2024/governors-council/2nd-district",
    ]
    # A county's seats are together and in number order, whatever their codes: the 5th Barnstable's
    # is far from the 4th's, and the special follows the regular race for its seat.
    places = [race["slug"].removeprefix("ma/2024/house/") for race in house]
    assert places[:6] == [
        *(f"{number}-barnstable" for number in ("1st", "2nd", "3rd", "4th", "5th")),
        "barnstable-dukes-and-nantucket",
    ]
    regular = places.index("6th-worcester")
    assert places[regular : regular + 3] == [
        "6th-worcester",
        "6th-worcester-special",
        "7th-worcester",
    ]
    special = next(race for race in house if race["is_special"])
    assert (special["slug"], special["candidate_count"]) == (
        "ma/2024/house/6th-worcester-special",
        1,
    )
    assert (special["total_individual"], special["total_committee"]) == (125, 280)
    assert special["ie_support"] is None
    assert mayors[0]["slug"] == "ma/2024/mayor/amesbury"


def committee_on(committee_id: str, name: str, side: dict[str, int], *, shared: bool) -> Any:
    figures = {"raised": side["raised"], "in_kind": side["in_kind"]}
    return {"committee_id": committee_id, "name": name, "is_shared": shared} | figures


def organization_giving(key: str, name: str, amount: int) -> Any:
    ids = {"donor_id": None, "organization_key": key, "committee_id": None}
    return {"rank": 1, "kind": "organization", "name": name, "amount": amount} | ids


def test_a_measure_has_both_sides_with_their_committees_and_top_donors(
    ma_client: TestClient,
) -> None:
    yes = committee_on("MA-90400", "Yes on Examples", YES, shared=True)
    widgets = organization_giving("EXAMPLE WIDGETS", "Example Widgets LLC", 450)
    union = organization_giving("EXAMPLE WORKERS UNION", "Example Workers Union, Inc.", 150)

    assert answer(ma_client, "/v1/states/MA/measures/2024/1") == MEASURE_1 | {
        "state": "MA",
        "support": YES | {"committees": [yes], "top_donors": [widgets]},
        "oppose": NO
        | {
            "committees": [committee_on("MA-90401", "No on One Example", NO, shared=False)],
            "top_donors": [union],
        },
    }


def test_a_measure_nobody_opposes_has_an_empty_side_at_0(ma_client: TestClient) -> None:
    """But for what others spent against it. MA-90400 is marked shared here too."""
    measure = answer(ma_client, "/v1/states/MA/measures/2024/2")

    assert measure["oppose"] == MEASURE_2_SIDES["oppose"] | {"committees": [], "top_donors": []}
    [committee] = measure["support"]["committees"]
    assert (committee["committee_id"], committee["raised"], committee["is_shared"]) == (
        "MA-90400",
        403,
        True,
    )


def test_a_committee_lists_the_measures_it_is_on_with_its_side(ma_client: TestClient) -> None:
    def measures(committee_id: str) -> Any:
        [cycle] = answer(ma_client, f"/v1/committees/{committee_id}")["cycles"]
        return cycle["ballot_measures"]

    def on(measure: dict[str, Any], side: str) -> dict[str, Any]:
        return {name: measure[name] for name in ("measure_id", "number", "title")} | {"side": side}

    assert measures("MA-90400") == [on(MEASURE_1, "support"), on(MEASURE_2, "support")]
    assert measures("MA-90401") == [on(MEASURE_1, "oppose")]
    assert measures("MA-90001") == []


def test_a_measures_donors_of_each_kind_have_their_own_id_and_an_unfiled_committee_no_figures(
    live_state: tuple[str, TestClient],
) -> None:
    conninfo, client = live_state
    measure = "XX-2024-question-3"
    execute(
        conninfo,
        "INSERT INTO gold.ballot_measure (measure_id, jurisdiction, cycle, number, title,"
        " raised_support, committee_count_support, committee_count_oppose)"
        " VALUES (%s, 'XX', 2024, 3, 'A Measure', 5, 2, 0)",
        (measure,),
    )
    for committee, name, raised in (("XX-8", None, None), ("XX-9", "FILED", 5)):
        execute(
            conninfo,
            "INSERT INTO gold.ballot_measure_committee VALUES"
            " (%s, %s, 2024, 'support', %s, %s, NULL, false)",
            (measure, committee, name, raised),
        )
    for rank, kind, donor_id, committee_id, contributor_key in (
        (1, "donor", 7, None, None),
        (2, "committee", None, "XX-1", None),
        (3, "contributor", None, None, "A NAME|02139|A MILL|WEAVER"),
    ):
        execute(
            conninfo,
            "INSERT INTO gold.ballot_measure_top_donor (measure_id, side, rank, kind, donor_id,"
            " committee_id, contributor_key, name, amount)"
            " VALUES (%s, 'support', %s, %s, %s, %s, %s, 'A NAME', 5)",
            (measure, rank, kind, donor_id, committee_id, contributor_key),
        )

    support = answer(client, "/v1/states/XX/measures/2024/3")["support"]

    # Most raised first, one that has filed nothing last.
    assert [(c["committee_id"], c["name"], c["raised"]) for c in support["committees"]] == [
        ("XX-9", "FILED", 5),
        ("XX-8", None, None),
    ]
    assert (support["raised"], support["in_kind"], support["spending"]) == (5, None, None)
    assert [(d["kind"], d["donor_id"], d["committee_id"]) for d in support["top_donors"]] == [
        ("donor", 7, None),
        ("committee", None, "XX-1"),
        ("contributor", None, None),
    ]
    # Its contributor key, which has a ZIP code and an employer, stays out of the answer.
    assert support["top_donors"][2] == {
        "rank": 3,
        "kind": "contributor",
        "donor_id": None,
        "organization_key": None,
        "committee_id": None,
        "name": "A NAME",
        "amount": 5,
    }


@pytest.mark.parametrize("q", ["another example measure", "2024 ma question 2"])
def test_a_measure_is_found_by_its_title_or_number_with_its_path(
    ma_client: TestClient, q: str
) -> None:
    """Among every kind, as the site searches."""
    found = answer(ma_client, "/v1/search", q=q)

    assert (found[0]["kind"], found[0]["id"], found[0]["name"], found[0]["aliases"]) == (
        "ballot_measure",
        "MA-2024-question-2",
        "2024 MA Question 2: Another Example Measure",
        "ma/2024/question/2",
    )
    assert found[0]["jurisdiction"] == "MA"


def test_local_offices_follow_the_ones_the_state_elects(live_state: tuple[str, TestClient]) -> None:
    conninfo, client = live_state
    for race_id, office, district, slug in (
        ("XX-a", "mayor", "2", "xx/2024/mayor/ashby"),
        ("XX-b", "mayor", "1", "xx/2024/mayor/barre"),
        ("XX-c", "city_council", "3", "xx/2024/city-council/ashby"),
        ("XX-d", "statewide", "2", "xx/2024/statewide/auditor"),
        ("XX-e", "statewide", "1", "xx/2024/statewide/governor"),
        ("XX-f", "H", "2", "xx/2024/house/2nd-shelby"),
        ("XX-g", "H", "3", "xx/2024/house/10th-shelby"),
        ("XX-h", "H", "4", "xx/2024/house/1st-shelby"),
    ):
        execute(
            conninfo,
            "INSERT INTO gold.race (race_id, jurisdiction, cycle, office, state, district,"
            " is_special, slug, candidate_count, total_individual)"
            " VALUES (%s, 'XX', 2024, %s, 'XX', %s, false, %s, 0, 0)",
            (race_id, office, district, slug),
        )

    groups = answer(client, "/v1/states/XX/cycles/2024/races")

    assert [(group["office"], [r["slug"] for r in group["races"]]) for group in groups] == [
        ("statewide", ["xx/2024/statewide/governor", "xx/2024/statewide/auditor"]),
        (
            "H",
            [
                "xx/2024/house/01",
                "xx/2024/house/1st-shelby",
                "xx/2024/house/2nd-shelby",
                "xx/2024/house/10th-shelby",
            ],
        ),
        ("city_council", ["xx/2024/city-council/ashby"]),
        ("mayor", ["xx/2024/mayor/ashby", "xx/2024/mayor/barre"]),
    ]


def test_a_state_race_page_is_a_federal_ones_with_each_ballot_flag(ma_client: TestClient) -> None:
    race = answer(ma_client, "/v1/states/MA/races/2024/mayor/amesbury")
    federal = answer(ma_client, "/v1/races/2024/senate/MD")

    assert race.keys() == federal.keys()
    assert (race["race_id"], race["office"]) == ("MA-2024-mayor-4007", "mayor")
    assert {c["candidate_id"]: c["on_ballot"] for c in race["candidates"]} == {
        "MA-90002": True,
        "MA-90006": False,
    }
    assert race["candidates"][0].keys() - federal["candidates"][0].keys() == {"on_ballot"}


def test_a_state_race_where_nobody_is_flagged_says_unknown(ma_client: TestClient) -> None:
    race = answer(ma_client, "/v1/states/MA/races/2024/house/6th-worcester-special")

    [candidate] = race["candidates"]
    assert (candidate["candidate_id"], candidate["on_ballot"]) == ("MA-90001", None)
    assert (race["is_special"], race["total_individual"], race["total_committee"]) == (
        True,
        125,
        280,
    )
    assert [(c["committee_id"], c["amount"]) for c in race["top_committees"]] == [
        ("MA-90100", 230),
        ("MA-90003", 50),
    ]
    assert (race["outside_spending_total"], race["top_spenders"], race["top_donors"]) == (
        None,
        [],
        [],
    )
    empty = answer(ma_client, "/v1/states/MA/races/2024/house/1st-suffolk")
    assert (empty["candidate_count"], empty["candidates"]) == (0, [])


@pytest.mark.parametrize(
    ("path", "detail"),
    [
        ("NY/cycles/2024", "No state NY."),
        ("NY/cycles/2024/races", "No state NY."),
        ("NY/races/2024/house/1st-suffolk", "No state NY."),
        # Federal is no state.
        ("US/cycles/2024", "No state US."),
        ("MA/cycles/2022", "No cycle 2022 of MA."),
        ("MA/cycles/2022/races", "No cycle 2022 of MA."),
        ("MA/races/2024/house/99th-suffolk", "No race ma/2024/house/99th-suffolk."),
        ("MA/races/2022/house/1st-suffolk", "No race ma/2022/house/1st-suffolk."),
        ("NY/measures/2024/1", "No state NY."),
        ("MA/measures/2024/99", "No ballot measure 99 of MA in 2024."),
        ("MA/measures/2022/1", "No ballot measure 1 of MA in 2022."),
    ],
)
def test_an_unknown_state_cycle_race_or_measure_is_a_404(
    ma_client: TestClient, path: str, detail: str
) -> None:
    response = ma_client.get(f"/v1/states/{path}")

    assert (response.status_code, response.json()["detail"]) == (404, detail)


def test_a_state_code_is_its_two_capital_letters(ma_client: TestClient) -> None:
    assert ma_client.get("/v1/states/ma/cycles/2024").status_code == 422


def test_a_state_committees_and_candidates_gifts_page_from_the_states_silver(
    ma_client: TestClient, staged_ma: Snapshot
) -> None:
    partition = paths.silver_partition("contribution", 2024, ma.BUILD, "MA")
    expected = [
        str(record)
        for (record,) in duckdb.execute(
            "SELECT source_record_id FROM read_parquet(?) WHERE recipient_committee_id = ?"
            " ORDER BY date DESC NULLS LAST, source_record_id",
            [str(staged_ma.data_dir / partition / "*.parquet"), "MA-90001"],
        ).fetchall()
    ]
    app = cast(FastAPI, ma_client.app)
    app.dependency_overrides[get_page_size] = lambda: 2
    try:
        for url in (
            "/v1/committees/MA-90001/contributions",
            "/v1/candidates/MA-90001/contributions",
        ):
            gifts: list[dict[str, Any]] = []
            params: dict[str, Any] = {"cycle": 2024}
            while True:
                page = answer(ma_client, url, **params)
                gifts += page["contributions"]
                if page["next_cursor"] is None:
                    break
                assert len(page["contributions"]) == 2
                params["cursor"] = page["next_cursor"]
            assert [gift["source_record_id"] for gift in gifts] == expected, url
            # Their individuals' $125, net, and their own $1,500.
            assert sum(gift["amount"] for gift in gifts) == 1625, url
            assert {gift["donor_id"] for gift in gifts} == {None}, url
    finally:
        app.dependency_overrides.clear()
    assert len(expected) > 4


def test_a_payee_paid_in_both_jurisdictions_has_its_total_split_and_each_ones_payers(
    ma_client: TestClient,
) -> None:
    payee = answer(ma_client, f"/v1/payees/{page(BOTH)}")

    # The federal spelling and city, not Massachusetts'.
    assert (payee["display_name"], payee["city"]) == ("BLUE HARBOR STRATEGIES LLC", "BALTIMORE")
    assert payee["total_all_cycles"] == 10_545
    assert payee["jurisdictions"] == [
        {"jurisdiction": "US", "total": 10_500},
        {"jurisdiction": "MA", "total": 45},
    ]
    assert payee["cycles"] == [
        {"jurisdiction": "US", "cycle": 2024, "total": 10_500, "committee_count": 2},
        {"jurisdiction": "MA", "cycle": 2024, "total": 45, "committee_count": 1},
    ]
    assert [
        (p["jurisdiction"], p["rank"], p["committee_id"], p["candidate_id"], p["amount"])
        for p in payee["top_payers"]
    ] == [
        ("US", 1, "C00800103", "S4MD00103", 7500),
        ("US", 2, "C00800104", "S4MD00104", 3000),
        ("MA", 1, "MA-90002", "MA-90002", 45),
    ]


def test_a_person_a_state_committee_paid_is_looked_up_with_no_page(ma_client: TestClient) -> None:
    [found] = answer(ma_client, "/v1/payee-lookup", q="sam sample")

    assert (found["payee_key"], found["total"]) == ("SAM SAMPLE", 47)
    assert [(g["committee_id"], g["city"], g["amount"]) for g in found["groups"]] == [
        ("MA-90001", "Exampleton", 35),
        ("MA-90002", "Exampleton", 12),
    ]
    assert ma_client.get(f"/v1/payees/{page('SAM SAMPLE')}").status_code == 404


def test_a_state_committees_payments_are_listed_the_uncounted_ones_marked(
    ma_client: TestClient,
) -> None:
    listed = answer(ma_client, "/v1/committees/MA-90001/expenditures", cycle=2024, sort="amount")[
        "expenditures"
    ]

    assert [(row["amount"], row["counted"]) for row in listed] == [
        (500, False),
        (150, False),
        (75, True),
        (60, False),
        (40, True),
        (35, True),
        (20, True),
    ]
    assert [row["payee_id"] for row in listed if row["payee_key"] == "EXAMPLE PRINT SHOP"] == [
        page("EXAMPLE PRINT SHOP")
    ]


def test_a_state_committees_independent_expenditures_not_loaded_are_an_empty_page(
    ma_client: TestClient,
) -> None:
    """The build holds no independent expenditures."""
    empty = answer(ma_client, "/v1/committees/MA-90001/independent-expenditures", cycle=2024)
    assert empty == {"expenditures": [], "next_cursor": None}
    # The state's live cycles, not the federal ones.
    missing = ma_client.get("/v1/committees/MA-90001/contributions", params={"cycle": 2022})
    assert missing.status_code == 404


def test_every_state_candidate_and_committee_has_a_page(
    ma_client: TestClient, ma_gold: str
) -> None:
    """Whatever word its office is, and whichever kinds of report its figures add up."""
    offices: set[str | None] = set()
    for row in rows(
        ma_gold, "SELECT candidate_id FROM gold_build.candidate WHERE jurisdiction='MA'"
    ):
        offices.add(answer(ma_client, f"/v1/candidates/{row['candidate_id']}")["office"])
    files: set[str] = set()
    for row in rows(
        ma_gold, "SELECT committee_id FROM gold_build.committee WHERE jurisdiction='MA'"
    ):
        for cycle in answer(ma_client, f"/v1/committees/{row['committee_id']}")["cycles"]:
            if cycle["reported"] is not None:
                files.add(cycle["reported"]["source_file"])

    assert {"H", "S", "mayor", "city_council"} <= offices
    assert "year_end+bank" in files
