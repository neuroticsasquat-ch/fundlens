"""`fundlens resolve --jurisdiction XX --trial` on a small fake state beside the resolved federal
fixture (state foundation spec §8, ADR-0017, NEU-3134): what each of the state's contributor keys
would join, and nothing else changed."""

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import psycopg
import pytest
from typer.testing import Result

from fundlens import paths
from fundlens.r2 import R2
from fundlens.resolve import normalize, runner
from fundlens.settings import get_settings
from tests.integration.conftest import Snapshot, build_snapshot
from tests.integration.test_resolve import MEMORY_LIMIT, clusters, resolve
from tests.integration.test_state_gold import STATE_BUILD, put_state_build, register_state

# The federal fixture's DUBOIS, RAYMOND, of Rockville, MD, as the state's regulator reports him or
# people of his name: mixed case, and an employer and occupation no other row shares, so each row
# joins on its own evidence or not at all.
type People = dict[str, tuple[str, str, str, str, str]]
PEOPLE: People = {
    # Under the key the crosswalk already holds.
    "exact": ("Dubois, Raymond", "Rockville", "20850", "Astrax", "Engineer"),
    "other_employer": ("Dubois, Raymond", "Rockville", "20850", "Potomac Labs", "Chemist"),
    # The next ZIP over: his city is what makes this pair strong.
    "same_city": ("Dubois, Raymond", "Rockville", "20852", "Seneca Schools", "Teacher"),
    "nearby_city": ("Dubois, Raymond", "Bethesda", "20814", "Olney Books", "Librarian"),
    # Someone else of his name, across the state.
    "namesake": ("Dubois, Raymond", "Hagerstown", "21740", "Antietam Surveying", "Surveyor"),
    "newcomer": ("Fenwick, Rosalind", "Bethesda", "20814", "Cascade Biologics", "Chemist"),
}
RAISED = 0.999


def key_of(person: str, people: People = PEOPLE) -> str:
    name, _, zip_code, employer, occupation = people[person]
    return normalize.contributor_key(
        normalize.normalize_name(name).norm,
        zip_code,
        normalize.normalize_employer(employer),
        normalize.normalize_occupation(occupation),
    )


def contributor_rows(people: People = PEOPLE) -> list[dict[str, Any]]:
    """`people` as the state's transform writes its `contributor` table."""
    rows: list[dict[str, Any]] = []
    for person, (name, city, zip_code, employer, occupation) in people.items():
        normalized = normalize.normalize_name(name)
        rows.append(
            {
                "contributor_key": key_of(person, people),
                "name_raw": name,
                "name_first": normalized.first,
                "name_last": normalized.last,
                "zip5": zip_code,
                "city": city,
                "state": "MD",
                "employer_raw": employer,
                "employer_norm": normalize.normalize_employer(employer),
                "occupation_raw": occupation,
                "occupation_norm": normalize.normalize_occupation(occupation),
                "contribution_count": 1,
                "amount_total": 100,
                "attribution_count": 0,
                "first_cycle": 2024,
                "last_cycle": 2024,
            }
        )
    return rows


@dataclass(frozen=True)
class State:
    """Everything a trial must leave as it found it."""

    # `app.crosswalk`, `app.donor_redirect` and how many donor_ids were drawn.
    crosswalk: list[tuple[Any, ...]]
    redirects: list[tuple[Any, ...]]
    drawn: list[tuple[Any, ...]]
    # The working file's digest, and every object in R2 by its ETag.
    working_file: str
    objects: dict[str, str]


def state_of(store: R2) -> State:
    settings = get_settings()
    with psycopg.connect(settings.database_url) as conn:
        return State(
            conn.execute("SELECT * FROM app.crosswalk ORDER BY contributor_key").fetchall(),
            conn.execute("SELECT * FROM app.donor_redirect ORDER BY old_donor_id").fetchall(),
            conn.execute("SELECT last_value, is_called FROM app.donor_id_seq").fetchall(),
            hashlib.sha256(paths.resolution_database(settings.data_dir).read_bytes()).hexdigest(),
            {listed.key: listed.etag for listed in store.list_objects("")},
        )


@dataclass(frozen=True)
class Tried:
    """One trial: its output, joins by person, record, and the federal keys' clusters in the copy
    it linked against."""

    result: Result
    joins: dict[str, dict[str, Any]]
    record: runner.TrialRecord
    federal: dict[str, str]


def trial(store: R2, work: Path, people: People = PEOPLE) -> Tried:
    federal: dict[str, str] = {}
    write_joins = runner._write_joins  # pyright: ignore[reportPrivateUsage]

    def and_keep_clusters(con: duckdb.DuckDBPyConnection, *args: Any, **kwargs: Any) -> None:
        federal.update(
            con.execute(
                "SELECT contributor_key, cluster_id FROM cluster ANTI JOIN new_key"
                " USING (contributor_key)"
            ).fetchall()
        )
        write_joins(con, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(runner, "_write_joins", and_keep_clusters)
        result = resolve("--jurisdiction", "XX", "--cycle", "2024", "--trial")
    assert result.exit_code == 0, result.output
    local = store.download_to(paths.resolution_trial_joins(2024, "XX"), work / "join.parquet")
    person_of = {key_of(person, people): person for person in people}
    with duckdb.connect() as con:
        found = con.execute("SELECT * FROM read_parquet(?)", [str(local)])
        names = [column[0] for column in found.description or []]
        rows = [dict(zip(names, row, strict=True)) for row in found.fetchall()]
    assert len(rows) == len(people)
    record = runner.TrialRecord.model_validate_json(
        store.get(paths.resolution_trial_record(2024, "XX"))
    )
    return Tried(result, {person_of[row["contributor_key"]]: row for row in rows}, record, federal)


@dataclass(frozen=True)
class Trials:
    """A trial at the federal threshold, then one at `RAISED`."""

    before: State
    after: State
    first: Tried
    raised: Tried
    snapshot: Snapshot


@pytest.fixture(scope="module")
def trials(
    resolved_snapshot: Snapshot, migrated_template: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Trials]:
    seen: dict[str, Any] = {}

    def steps(env: pytest.MonkeyPatch) -> None:
        register_state(env)
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        store = R2.from_settings(get_settings())
        work = tmp_path_factory.mktemp("trial-files")
        put_state_build(store, {"contributor": contributor_rows()}, work)
        seen["before"] = state_of(store)
        seen["first"] = trial(store, work)
        env.setenv("RESOLVE_STATE_THRESHOLD", str(RAISED))
        get_settings.cache_clear()
        seen["raised"] = trial(store, work)
        seen["after"] = state_of(store)

    for snapshot in build_snapshot(
        "trial",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=resolved_snapshot,
    ):
        yield Trials(snapshot=snapshot, **seen)


def outcomes(tried: Tried) -> dict[str, str]:
    return {person: row["outcome"] for person, row in tried.joins.items()}


def test_a_trial_changes_nothing_but_its_own_two_objects(trials: Trials) -> None:
    before, after = trials.before, trials.after

    assert after.crosswalk == before.crosswalk
    assert after.redirects == before.redirects
    assert after.drawn == before.drawn
    assert after.working_file == before.working_file
    # Silver, federal and the state's, its markers and the live model are all in here.
    own = {paths.resolution_trial_joins(2024, "XX"), paths.resolution_trial_record(2024, "XX")}
    assert set(after.objects) - set(before.objects) == own
    assert {key: tag for key, tag in after.objects.items() if key not in own} == before.objects
    # The copy it linked against is gone.
    assert not list(paths.scratch_dir(trials.snapshot.data_dir).glob("trial-*"))


def test_each_key_joins_its_donor_or_none(trials: Trials) -> None:
    joins = trials.first.joins

    assert outcomes(trials.first) == {
        "exact": "exact",
        "other_employer": "linked",
        # The join guard's: the donor has no key of either ZIP5 (`test_join_guard`).
        "same_city": "refused",
        "nearby_city": "refused",
        "namesake": "none",
        "newcomer": "none",
    }
    [dubois] = {donor_id for key, donor_id, *_ in trials.before.crosswalk if key == key_of("exact")}
    assert {row["donor_id"] for row in joins.values()} == {dubois, None}
    # Two people of one name: scored, and kept apart as a near miss.
    namesake = joins["namesake"]
    assert namesake["near_miss_donor_id"] == dubois
    assert 0.9 <= namesake["near_miss_probability"] < 0.95
    assert joins["newcomer"]["near_miss_key"] is None


def test_a_states_mixed_case_city_agrees_with_fecs_capitals(trials: Trials) -> None:
    # The two differ from the donor alike but for the city, reported `Rockville` and `ROCKVILLE`.
    joins = trials.first.joins
    same, nearby = (joins[p]["match_probability"] for p in ("same_city", "nearby_city"))

    assert same > RAISED > nearby


def test_a_raised_state_threshold_drops_the_weaker_join_and_leaves_federal_clusters(
    trials: Trials,
) -> None:
    first, raised = trials.first, trials.raised

    assert outcomes(raised) == outcomes(first) | {"nearby_city": "none"}
    dropped, joined = raised.joins["nearby_city"], first.joins["nearby_city"]
    assert dropped["near_miss_donor_id"] == joined["donor_id"]
    assert dropped["near_miss_probability"] == joined["match_probability"]
    standing = clusters(trials.snapshot.data_dir)
    assert first.federal == raised.federal == standing


def test_the_record_and_the_output_count_the_joins_and_name_no_one(trials: Trials) -> None:
    record = trials.first.record
    assert (record.jurisdiction, record.cycle, record.build_id) == ("XX", 2024, STATE_BUILD)
    assert (record.keys, record.exact, record.linked, record.unjoined) == (6, 1, 1, 2)
    assert (record.refused_exact, record.refused_linked) == (0, 2)
    assert (record.donors, record.near_misses) == (1, 1)
    assert (record.match_threshold, record.state_threshold) == (0.9, 0.95)
    assert trials.raised.record.state_threshold == RAISED
    assert record.peak_memory_gib > 0

    output = trials.first.result.output
    assert "6 contributor keys: 1 exact joins, 1 linked, 2 joining no donor" in output
    assert "peak memory" in output
    for text in (output, record.model_dump_json()):
        assert "DUBOIS" not in text.upper()
        assert "FENWICK" not in text.upper()


def test_a_trial_of_a_cycle_never_transformed_says_to_transform(
    resolved_snapshot: Snapshot, monkeypatch: pytest.MonkeyPatch
) -> None:
    register_state(monkeypatch)
    monkeypatch.setenv("R2_BUCKET", resolved_snapshot.store.bucket)
    get_settings.cache_clear()
    try:
        result = resolve("--jurisdiction", "XX", "--cycle", "2022", "--trial")
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()

    assert result.exit_code == 1
    assert "run `fundlens transform --jurisdiction XX --cycle 2022`" in result.output
