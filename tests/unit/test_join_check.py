"""The join check's parts (state foundation spec §8, ADR-0017, NEU-3135): the pairs it draws, which
of them a person labels, the file they fill in, and the score. The command over a trial is
`tests/integration/test_join_check.py`."""

import csv
import stat
from collections import Counter
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from fundlens.resolve import join_check
from fundlens.resolve.adjudicate import MAX_RECORDS_PER_SIDE, Decision, Record
from fundlens.resolve.join_check import (
    ANSWER_COLUMN,
    CheckError,
    Group,
    Label,
    ModelLabel,
    Pair,
    PersonLabel,
    Sample,
)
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
            SELECT unnest(['RARE5, PATRICIA|02139||', 'GONE, LEE|02139||', 'NEW, KIM|02139||'])
                AS contributor_key, 'RARE5' AS name_last, 50 AS amount_total,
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
                ('NEW, KIM|02139||', 'none', NULL, NULL, NULL)
            """
        )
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
    assert counts == {"joined": 601, "near_miss": 500, "without_records": 1}
    assert len({(pair.group, pair.donor_id) for pair in pairs}) == len(pairs)
    assert all((pair.probability or 0) < 0.95 for pair in pairs if pair.group == "near_miss")
    assert Counter(pair.group for pair in draw(tables)) == {"joined": 100, "near_miss": 100}
    # An exact join is a join like any other.
    assert {pair.outcome for pair in draw(tables)} == {"exact", "linked", "none"}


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


def by_model(pair: Pair, decision: Decision = "merge", confidence: float = 0.9) -> ModelLabel:
    return ModelLabel(
        pair=pair.id,
        model="m",
        prompt_version="v",
        decision=decision,
        confidence=confidence,
        reason="?",
        decided_at=NOW,
    )


def by_person(pair: Pair, label: Label) -> PersonLabel:
    return PersonLabel(pair=pair.id, label=label, answered_at=NOW)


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
    model = {
        p.id: by_model(p, "merge" if n < same else "unsure" if n == same else "split")
        for n, p in enumerate(joined)
    } | {p.id: by_model(p, "merge" if n < 30 else "split") for n, p in enumerate(missed)}

    scored = join_check.score(sample_of([*joined, *missed]), model, {})

    assert scored.precision == precision
    assert scored.interval == pytest.approx(interval, abs=1e-4)
    assert scored.passed is passed
    assert scored.joined == {"same": same, "different": 199 - same, "unsure": 1}
    assert scored.near_misses == {"same": 30, "different": 170}


def test_a_persons_label_wins_over_the_models() -> None:
    pairs = [pair(1), pair(2), pair(3), pair(4)]
    model = {
        pairs[0].id: by_model(pairs[0], "merge"),
        pairs[1].id: by_model(pairs[1], "split"),
        pairs[2].id: by_model(pairs[2], "unsure"),
        pairs[3].id: by_model(pairs[3], "merge"),
    }
    person = {
        pairs[0].id: by_person(pairs[0], "different"),
        pairs[1].id: by_person(pairs[1], "same"),
        pairs[2].id: by_person(pairs[2], "same"),
    }

    scored = join_check.score(sample_of(pairs), model, person)

    assert join_check.score(sample_of(pairs), model, {}).joined["same"] == 2
    assert scored.joined == {"different": 1, "same": 3}
    # Neither of the two the model was sure of; the unsure one was never a check on it.
    assert (scored.checked, scored.agreed) == (2, 0)


def test_a_person_labels_every_unsure_pair_and_fifty_of_the_rest() -> None:
    pairs = [pair(n, "joined" if n < 100 else "near_miss") for n in range(200)]
    # Twenty the model is unsure of: ten say so, ten are verdicts too weak to act on.
    model = {
        p.id: by_model(p, "unsure") if n < 10 else by_model(p, "merge", 0.7 if n < 20 else 0.9)
        for n, p in enumerate(pairs)
    }
    sample = sample_of(pairs)

    assigned = join_check.for_a_person(sample, model)

    ids = [p.id for p in assigned]
    assert len(set(ids)) == len(ids) == 70
    assert {p.id for p in pairs[:20]} <= set(ids)
    assert join_check.for_a_person(sample, model) == assigned
    other = join_check.for_a_person(sample_of(pairs, seed=2), model)
    assert {p.id for p in other} != set(ids)
    # Mixed, so that a place in the file says nothing of why the pair is there.
    assert {p.id for p in assigned[:20]} != {p.id for p in pairs[:20]}


# --- The file a person fills in ------------------------------------------------------------------


def exported(path: Path, pairs: Sequence[Pair]) -> list[dict[str, str]]:
    join_check.export(path, pairs)
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def fill(path: Path, rows: Sequence[dict[str, str]], answers: dict[str, str]) -> Path:
    """`rows` saved again with each pair's answer on its state's row, as a spreadsheet saves it."""
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, list(rows[0]))
        writer.writeheader()
        for row in rows:
            answer = answers.get(row["pair"], "") if row["side"] == "state" else ""
            writer.writerow(row | {ANSWER_COLUMN: answer})
    return path


def test_the_export_shows_both_sides_and_nothing_of_what_was_said_of_them(tmp_path: Path) -> None:
    path = tmp_path / "pairs.csv"

    rows = exported(path, [pair(1), pair(2, "near_miss")])

    assert [(row["pair"], row["side"], row["name"]) for row in rows if row["pair"]] == [
        (pair(1).id, "state", "DOE, S1"),
        (pair(1).id, "federal donor", "DOE, D1"),
        (pair(2).id, "state", "DOE, S2"),
        (pair(2).id, "federal donor", "DOE, D2"),
    ]
    assert rows[0]["place"] == "BOSTON MA 02138"
    assert all(row[ANSWER_COLUMN] == "" for row in rows)
    text = path.read_text()
    for said in ("0.96", "joined", "near", "linked", "merge"):
        assert said not in text
    # It names people.
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_a_donor_of_many_records_shows_the_one_that_tied_the_key_and_sums_the_rest(
    tmp_path: Path,
) -> None:
    # The matched key has the fewest dollars of all.
    donor = [record(f"DOE, D{n}|02138||", 100 + n) for n in range(2, MAX_RECORDS_PER_SIDE + 5)]
    rows = exported(tmp_path / "pairs.csv", [pair(1, donor=[*donor, record("DOE, D1|02138||")])])

    names = [row["name"] for row in rows if row["side"] == "federal donor"]
    assert names[0] == "DOE, D1"
    assert len(names) == MAX_RECORDS_PER_SIDE + 1
    assert names[-1] == "and 4 more records"


def test_an_export_never_replaces_a_file(tmp_path: Path) -> None:
    path = tmp_path / "pairs.csv"
    path.write_text("answers")

    with pytest.raises(FileExistsError):
        join_check.export(path, [pair(1)])

    assert path.read_text() == "answers"


def test_a_cell_a_donor_typed_is_never_a_formula(tmp_path: Path) -> None:
    typed = Record("DOE, J|02138||", "=1+1", "MA", "02138", "@ACME", None, 1, Decimal(1))

    rows = exported(tmp_path / "pairs.csv", [pair(1, donor=[typed])])

    assert (rows[1]["place"], rows[1]["employer"]) == ("'=1+1 MA 02138", "'@ACME")


def test_the_answers_are_read_back_by_pair_and_a_blank_is_none(tmp_path: Path) -> None:
    pairs = [pair(n) for n in range(5)]
    rows = exported(tmp_path / "pairs.csv", pairs)
    given = {pairs[0].id: "same", pairs[1].id: " Different", pairs[2].id: "U", pairs[3].id: "s"}

    answers = join_check.read_answers(fill(tmp_path / "answered.csv", rows, given))

    assert answers == {
        pairs[0].id: "same",
        pairs[1].id: "different",
        pairs[2].id: "unsure",
        pairs[3].id: "same",
    }


def test_an_answer_that_is_none_of_the_three_is_refused_without_quoting_it(tmp_path: Path) -> None:
    rows = exported(tmp_path / "pairs.csv", [pair(1)])
    path = fill(tmp_path / "answered.csv", rows, {pair(1).id: "DOE, S1"})

    with pytest.raises(CheckError, match="line 2 of .* same, different or unsure") as raised:
        join_check.read_answers(path)

    assert "DOE" not in str(raised.value)


def test_a_file_that_is_no_export_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "other.csv"
    path.write_text("name,amount\nDOE,1\n")

    with pytest.raises(CheckError, match="it is not an export"):
        join_check.read_answers(path)
