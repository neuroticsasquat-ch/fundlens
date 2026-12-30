"""The join check's parts (state foundation spec §8, ADR-0017, NEU-3135): the pairs it draws and
the score. The command over a trial is `tests/integration/test_join_check.py`."""

import json
from collections import Counter
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from decimal import Decimal

import duckdb
import pytest

from fundlens.resolve import join_check
from fundlens.resolve.adjudicate import Record
from fundlens.resolve.join_check import Group, Label, Pair, Sample
from fundlens.resolve.runner import TrialRecord

NOW = datetime(2026, 12, 29, tzinfo=UTC)
TRIAL = TrialRecord(
    jurisdiction="XX",
    cycle=2024,
    build_id="20261224T030000Z",
    model_version="20261101T030000Z",
    release=None,
    match_threshold=0.9,
    state_threshold=0.95,
    max_cluster_keys=200,
    keys=1,
    exact=1,
    linked=0,
    unjoined=0,
    linked_through_state_keys=0,
    near_misses=0,
    donors=1,
    seconds=1.0,
    peak_memory_gib=1.0,
)


# --- The draw ------------------------------------------------------------------------------------

# Donors 1-600 are joined and 601-1200 near misses, one state key each. One surname in six is
# SMITH and the rest are nobody else's; one donor in five gave $100,000 and the rest $100.
DONORS = 1200


@pytest.fixture(scope="module")
def tables() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as con:
        con.execute(
            f"""
            CREATE TABLE person AS
            SELECT n AS donor_id, if(n % 6 = 0, 'SMITH', 'RARE' || n) AS last_name,
                if(n % 5 = 0, 100000, 100)::DECIMAL(38, 2) AS amount_total
            FROM range(1, {DONORS + 1}) AS r(n)
            """
        )
        con.execute(
            """
            CREATE TABLE contributor AS
            SELECT last_name || ', PAT|0213' || donor_id || '||' AS contributor_key, last_name,
                'BOSTON' AS city, 'MA' AS state, '02138' AS zip5, NULL::VARCHAR AS employer_norm,
                NULL::VARCHAR AS occupation_norm, 1::DOUBLE AS contribution_count, amount_total
            FROM person
            """
        )
        con.execute(
            "CREATE TABLE known AS SELECT contributor_key, donor_id::BIGINT AS donor_id"
            " FROM contributor POSITIONAL JOIN person"
        )
        con.execute(
            """
            CREATE TABLE state_contributor AS
            SELECT last_name || ', PAT|0213' || donor_id || '|ACME|' AS contributor_key,
                last_name AS name_last, ' Boston' AS city, 'Ma' AS state, '02138' AS zip5,
                'ACME' AS employer_norm, NULL::VARCHAR AS occupation_norm,
                2::DOUBLE AS contribution_count, 50::DECIMAL(38, 2) AS amount_total, donor_id
            FROM person
            """
        )
        con.execute(
            """
            CREATE TABLE joined AS
            SELECT s.contributor_key,
                CASE WHEN donor_id > 600 THEN 'none' WHEN donor_id <= 100 THEN 'exact'
                    ELSE 'linked' END AS outcome,
                if(donor_id <= 600, donor_id, NULL)::BIGINT AS donor_id,
                if(donor_id BETWEEN 101 AND 600, 0.99, NULL) AS match_probability,
                if(donor_id BETWEEN 101 AND 600, k.contributor_key, NULL) AS matched_key,
                -- The last hundred were refused at a score that would have joined them.
                if(donor_id > 600, if(donor_id > 1100, 0.97, 0.93), NULL) AS near_miss_probability,
                if(donor_id > 600, k.contributor_key, NULL) AS near_miss_key,
                if(donor_id > 600, donor_id, NULL)::BIGINT AS near_miss_donor_id
            FROM state_contributor AS s JOIN known AS k USING (donor_id)
            """
        )
        # A second key of donor 5's, a join whose donor has no record left, and a newcomer.
        con.execute(
            """
            INSERT INTO state_contributor BY NAME
            SELECT unnest(['RARE5, PATRICIA|02139||', 'GONE, LEE|02139||', 'NEW, KIM|02139||',
                'RARE7, LEE|02139||']) AS contributor_key, 'RARE5' AS name_last, 50 AS amount_total,
                1 AS contribution_count
            """
        )
        con.execute(
            """
            INSERT INTO joined
                (contributor_key, outcome, donor_id, match_probability, matched_key)
            VALUES
                ('RARE5, PATRICIA|02139||', 'linked', 5, 0.96, 'RARE5, PAT|02135||'),
                ('GONE, LEE|02139||', 'exact', 9999, NULL, NULL),
                ('NEW, KIM|02139||', 'none', NULL, NULL, NULL),
                -- The join guard's: in neither half.
                ('RARE7, LEE|02139||', 'refused', 7, 0.99, 'RARE7, PAT|02137||')
            """
        )
        con.execute("CREATE TABLE drawn_before (contributor_key VARCHAR)")
        yield con


def draw(con: duckdb.DuckDBPyConnection, seed: int = 1, size: int = 200) -> list[Pair]:
    return join_check.draw(con, seed=seed, state_threshold=0.95, size=size)[0]


def test_the_same_seed_gives_the_same_pairs_and_another_seed_others(
    tables: duckdb.DuckDBPyConnection,
) -> None:
    first = draw(tables)

    assert draw(tables) == first
    assert {pair.id for pair in draw(tables, seed=2)} != {pair.id for pair in first}


def test_half_are_joins_and_half_near_misses_under_the_threshold_one_a_donor(
    tables: duckdb.DuckDBPyConnection,
) -> None:
    # As many as there are, so that a pair is left out only for a reason.
    pairs, counts = join_check.draw(tables, seed=1, state_threshold=0.95, size=10_000)

    assert Counter(pair.group for pair in pairs) == {"joined": 600, "near_miss": 500}
    assert counts == {"joined": 601, "near_miss": 500, "without_records": 1, "left_out": 0}
    assert len({(pair.group, pair.donor_id) for pair in pairs}) == len(pairs)
    assert all((pair.probability or 0) < 0.95 for pair in pairs if pair.group == "near_miss")
    assert Counter(pair.group for pair in draw(tables)) == {"joined": 100, "near_miss": 100}
    # An exact join is a join like any other.
    assert {pair.outcome for pair in draw(tables)} == {"exact", "linked", "none"}


def test_a_sample_holds_no_key_that_was_drawn_before(tables: duckdb.DuckDBPyConnection) -> None:
    before = {pair.state.contributor_key for pair in draw(tables)}
    tables.execute("INSERT INTO drawn_before SELECT unnest($keys)", {"keys": sorted(before)})
    try:
        pairs, counts = join_check.draw(tables, seed=2, state_threshold=0.95, size=10_000)
    finally:
        tables.execute("DELETE FROM drawn_before")

    assert len(before) == counts["left_out"] == 200
    assert before.isdisjoint(pair.state.contributor_key for pair in pairs)
    # Donor 5 has a second key: another key's pair with a donor drawn before can still be drawn.
    assert counts["joined"] + counts["near_miss"] == 1101 - 200


def test_the_sample_leans_to_common_surnames_and_large_totals(
    tables: duckdb.DuckDBPyConnection,
) -> None:
    pairs = draw(tables)

    smiths = sum("SMITH" in pair.state.contributor_key for pair in pairs)
    large = sum(pair.donor[0].amount == 100_000 for pair in pairs)
    # A sixth and a fifth of the pairs there are.
    assert smiths > len(pairs) / 3
    assert large > len(pairs) / 2
    # And yet not only those.
    assert any(
        "SMITH" not in pair.state.contributor_key and pair.donor[0].amount == 100 for pair in pairs
    )


def test_a_pair_holds_the_states_record_and_all_its_donors(
    tables: duckdb.DuckDBPyConnection,
) -> None:
    pair = next(pair for pair in draw(tables, size=10_000) if pair.donor_id == 102)

    assert pair.state == Record(
        "SMITH, PAT|0213102|ACME|", "BOSTON", "MA", "02138", "ACME", None, 2, Decimal(50)
    )
    assert [record.contributor_key for record in pair.donor] == ["SMITH, PAT|0213102||"]
    assert (pair.outcome, pair.probability, pair.matched_key) == (
        "linked",
        0.99,
        "SMITH, PAT|0213102||",
    )


# --- Labels and the score ------------------------------------------------------------------------


def record(key: str, amount: int = 1) -> Record:
    return Record(key, "BOSTON", "MA", "02138", "ACME", "CLERK", 1, Decimal(amount))


def pair(n: int, group: Group = "joined", donor: Sequence[Record] | None = None) -> Pair:
    return Pair(
        id=f"p-{n:016x}",
        group=group,
        outcome="linked" if group == "joined" else "none",
        donor_id=n,
        probability=0.96,
        matched_key=f"DOE, D{n}|02138||",
        state=record(f"DOE, S{n}|02138||"),
        donor=tuple(donor or [record(f"DOE, D{n}|02138||")]),
    )


def sample_of(pairs: Sequence[Pair], seed: int = 1) -> Sample:
    return Sample(
        id="abc",
        seed=seed,
        trial=TRIAL,
        joined_keys=1,
        near_miss_keys=1,
        without_records=0,
        pairs=tuple(pairs),
    )


def test_a_sample_stored_before_the_join_guard_still_loads() -> None:
    stored = sample_of([pair(1)]).model_dump(mode="json")
    del stored["left_out"]
    for name in [name for name in stored["trial"] if "refused" in name or "amount" in name]:
        del stored["trial"][name]

    read = Sample.model_validate_json(json.dumps(stored))

    assert read == sample_of([pair(1)])
    assert (read.left_out, read.trial.refused_exact, read.trial.amount_exact) == (0, 0, 0)


@pytest.mark.parametrize(
    ("successes", "total", "expected"),
    # Published values: Wilson's interval for 8 of 10, and for all and none of 10.
    [(8, 10, (0.4902, 0.9433)), (10, 10, (0.7225, 1.0)), (0, 10, (0.0, 0.2775))],
)
def test_the_wilson_interval(successes: int, total: int, expected: tuple[float, float]) -> None:
    assert join_check.wilson(successes, total) == pytest.approx(expected, abs=1e-4)


@pytest.mark.parametrize(
    ("same", "precision", "interval", "passed"),
    [(190, 0.95, (0.9104, 0.9726), True), (189, 0.945, (0.9042, 0.9690), False)],
)
def test_a_labelled_sample_scores_to_its_precision_and_interval(
    same: int, precision: float, interval: tuple[float, float], passed: bool
) -> None:
    joined = [pair(n) for n in range(200)]
    missed = [pair(n, "near_miss") for n in range(200, 400)]
    # Of the joined pairs not one person's, one is unsure: it counts against the share.
    pairs = [*joined, *missed]
    labels: dict[str, Label] = {p.id: "different" for p in pairs}
    labels |= dict.fromkeys((p.id for p in [*joined[:same], *missed[:30]]), "same")
    labels[joined[same].id] = "unsure"

    scored = join_check.score(sample_of(pairs), labels)

    assert scored.precision == precision
    assert scored.interval == pytest.approx(interval, abs=1e-4)
    assert scored.passed is passed
    assert scored.joined == {"same": same, "different": 199 - same, "unsure": 1}
    assert scored.near_misses == {"same": 30, "different": 170}
