"""The join check: `fundlens validate --jurisdiction <ST>` (state foundation spec §8, ADR-0017).

A state's gifts have no FEC ids, so DIME cannot score its joins as `validate` scores the federal
ones. Instead a sample of the last trial's joins (`runner.resolve_trial`) is labelled, by the
adjudication model and then by a person, and the share labelled one person must reach
`PASS_PRECISION` before a state's donors are public.

**Sample.** `SAMPLE_PAIRS` pairs of a state's contributor key and a federal donor, half joined (an
exact key among them, a join like any other) and half near misses: keys that join no donor, whose
best pair scored under the state threshold. Pairs refused at or above it are left out: no threshold
would join them. Drawn without replacement by a seeded hash, each pair weighted by the square root
of the keys sharing its surname times the square root of the dollars on its two sides, so common
names and large totals lead without being all there is. At most one pair a donor in each half: one
donor's many keys would otherwise be counted as so many separate findings.

A sample is stored with everything its labellers are shown, and read back while its trial stands:
the donors' records come from the working file, which the weekly run changes.

**Labels.** The model is asked as `fundlens adjudicate` asks it, with the same prompt, the state's
record as group A and the donor's as group B, and is told nothing of what linkage said. A verdict
under `APPLY_CONFIDENCE`, which adjudication would not act on, counts as unsure, as does a reply
that is not a verdict. A person then labels every pair the model is unsure of and `CHECKED_PAIRS`
of the rest, from a CSV that shows neither the model's answer nor linkage's. Their label wins.
Labels are kept by pair, not by sample, so a pair drawn again after a raised threshold keeps its
label, unless its donor has gained or lost a key since. They are not adjudications: none reaches
`app.adjudication`, so no resolve applies them.

**Score.** Precision is the plain share of the joined pairs labelled one person, so an unsure one
counts against it, with its 95% Wilson interval.

Everything here but its counts names people. The repo is public: samples and labels stay in the
private bucket, and nothing logged, raised or returned for printing holds a name.
"""

import csv
import hashlib
import json
import logging
import math
import os
import shutil
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

import duckdb
from psycopg import Connection
from psycopg.rows import TupleRow
from pydantic import BaseModel, ConfigDict

from fundlens import paths
from fundlens.r2 import R2
from fundlens.resolve import adjudicate, crosswalk
from fundlens.resolve.adjudicate import (
    APPLY_CONFIDENCE,
    Candidate,
    Client,
    Decision,
    Prompt,
    Record,
    RequestFailed,
    Verdict,
    Version,
)
from fundlens.resolve.cluster import cluster_fingerprint
from fundlens.resolve.crosswalk import CONTRIBUTOR_TABLE
from fundlens.resolve.runner import TrialRecord
from fundlens.resolve.validate import check_clusters
from fundlens.transform.runner import Limits, literal

log = logging.getLogger(__name__)

SAMPLE_PAIRS = 400
# How many of the pairs the model is sure of a person labels too.
CHECKED_PAIRS = 50
# The least share of the joined pairs that must be one person (ADR-0017).
PASS_PRECISION = 0.95
DEFAULT_SEED = 1
# The standard normal's 97.5th percentile: a 95% interval's.
_Z = 1.959963984540054

Group = Literal["joined", "near_miss"]
Label = Literal["same", "different", "unsure"]

_LABEL_OF: dict[Decision, Label] = {"merge": "same", "split": "different", "unsure": "unsure"}
_ANSWERS: dict[str, Label] = {
    "same": "same",
    "s": "same",
    "different": "different",
    "d": "different",
    "unsure": "unsure",
    "u": "unsure",
}

# The export's columns. The answer goes on a pair's first row, beside the state's record.
PAIR_COLUMN = "pair"
ANSWER_COLUMN = "answer: same, different or unsure"
_COLUMNS = (
    PAIR_COLUMN,
    ANSWER_COLUMN,
    "side",
    "name",
    "place",
    "employer",
    "occupation",
    "contributions",
    "dollars",
)


class CheckError(Exception):
    """The check cannot go on. Its text names no one."""


class _Stored(BaseModel):
    """An object under `resolution/labels/`. A failed parse does not quote what it read."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)


class Pair(_Stored):
    """One sampled pair: a state's contributor key and a federal donor, as labellers see them."""

    # `p-` and the start of the two sides' fingerprint, the one adjudication knows a candidate by:
    # the same keys on each side are the same pair in any sample. The prefix keeps a spreadsheet
    # from reading an id as a number.
    id: str
    group: Group
    # The trial's outcome for the key: `exact` or `linked` when joined, `none` for a near miss.
    outcome: Literal["exact", "linked", "none"]
    donor_id: int
    # Linkage's score, and the key it was scored against; None for an exact join's. Of a key joined
    # through another of the state's, that key, which is not one of the donor's.
    probability: float | None
    matched_key: str | None
    state: Record
    donor: tuple[Record, ...]


class Sample(_Stored):
    """A drawn sample, and what it was drawn from."""

    id: str
    seed: int
    trial: TrialRecord
    # The keys it was drawn from in each half.
    joined_keys: int
    near_miss_keys: int
    # Joins and near misses whose donor has no record in the working file, so nothing to label by.
    without_records: int
    pairs: tuple[Pair, ...]

    def of(self, group: Group) -> list[Pair]:
        return [pair for pair in self.pairs if pair.group == group]


class ModelLabel(_Stored):
    """The model's verdict on one pair, in adjudication's words."""

    pair: str
    model: str
    prompt_version: str
    decision: Decision
    confidence: float
    reason: str
    decided_at: datetime

    @property
    def label(self) -> Label:
        return _LABEL_OF[self.decision] if self.confidence >= APPLY_CONFIDENCE else "unsure"


class PersonLabel(_Stored):
    """A person's label of one pair."""

    pair: str
    label: Label
    answered_at: datetime


class _ModelLabels(_Stored):
    labels: tuple[ModelLabel, ...] = ()


class _PersonLabels(_Stored):
    labels: tuple[PersonLabel, ...] = ()


# --- The sample ----------------------------------------------------------------------------------


def pair_id(state_key: str, donor_keys: Iterable[str]) -> str:
    sides = [cluster_fingerprint([state_key]), cluster_fingerprint(donor_keys)]
    return f"p-{cluster_fingerprint(sides)[:16]}"


def draw(
    con: duckdb.DuckDBPyConnection, *, seed: int, state_threshold: float, size: int = SAMPLE_PAIRS
) -> tuple[list[Pair], dict[str, int]]:
    """At most `size` pairs, half joined and half near misses (the module docstring), and how many
    keys each half was drawn from, with those left out under `without_records`.

    Reads four tables of `con`: `joined` (the trial's `join.parquet`), `state_contributor` (its
    build's silver `contributor`), `known(contributor_key, donor_id)` (the crosswalk) and
    `contributor` (the working file's). The same tables and seed give the same pairs."""
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE pool AS
        SELECT contributor_key, 'joined' AS side, outcome, donor_id,
            match_probability AS probability, matched_key
        FROM joined WHERE outcome <> 'none'
        UNION ALL
        SELECT contributor_key, 'near_miss', outcome, near_miss_donor_id,
            near_miss_probability, near_miss_key
        FROM joined
        WHERE outcome = 'none' AND near_miss_probability < {state_threshold!r}::DOUBLE
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE donor_record AS
        SELECT m.donor_id, k.*
        FROM known AS m
        JOIN {CONTRIBUTOR_TABLE} AS k USING (contributor_key)
        WHERE m.donor_id IN (SELECT donor_id FROM pool)
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE weighed AS
        WITH
            donor AS (
                SELECT donor_id, sum(amount_total) AS amount FROM donor_record GROUP BY donor_id
            ),
            surname AS (
                SELECT last_name, count(*) AS keys FROM {CONTRIBUTOR_TABLE} GROUP BY last_name
            )
        SELECT p.*,
            sqrt(coalesce(n.keys, 1))
                * sqrt(greatest(s.amount_total + d.amount, 1)::DOUBLE) AS weight,
            -- Uniform on (0, 1], from the seed and the key alone.
            (md5_number_lower($seed::VARCHAR || chr(10) || p.contributor_key)::DOUBLE + 1)
                / 18446744073709551616 AS chance
        FROM pool AS p
        JOIN donor AS d USING (donor_id)
        JOIN state_contributor AS s USING (contributor_key)
        LEFT JOIN surname AS n ON n.last_name = s.name_last
        """,
        {"seed": seed},
    )
    # Weighted sampling without replacement: the smallest of exponential draws at each one's rate.
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE chosen AS
        WITH
            timed AS (SELECT *, -ln(chance) / weight AS arrival FROM weighed),
            one_a_donor AS (
                SELECT * FROM timed
                QUALIFY row_number() OVER (
                    PARTITION BY side, donor_id ORDER BY arrival, contributor_key
                ) = 1
            )
        SELECT * FROM one_a_donor
        QUALIFY row_number() OVER (PARTITION BY side ORDER BY arrival, contributor_key) <= $half
        """,
        {"half": size // 2},
    )
    donors: dict[int, list[Record]] = {}
    for donor_id, *fields in con.execute(
        """
        SELECT donor_id, contributor_key, city, state, zip5, employer_norm, occupation_norm,
            contribution_count, amount_total
        FROM donor_record WHERE donor_id IN (SELECT donor_id FROM chosen)
        ORDER BY donor_id, contributor_key
        """
    ).fetchall():
        donors.setdefault(donor_id, []).append(_record(*fields))
    pairs: list[Pair] = []
    # A state's places in FEC's capitals, as the trial linked them.
    for side, outcome, donor_id, probability, matched_key, *fields in con.execute(
        """
        SELECT c.side, c.outcome, c.donor_id, c.probability, c.matched_key,
            s.contributor_key, upper(trim(s.city)), upper(trim(s.state)), s.zip5, s.employer_norm,
            s.occupation_norm, s.contribution_count, s.amount_total
        FROM chosen AS c
        JOIN state_contributor AS s USING (contributor_key)
        ORDER BY c.side, c.arrival, c.contributor_key
        """
    ).fetchall():
        state = _record(*fields)
        pairs.append(
            Pair(
                id=pair_id(state.contributor_key, (r.contributor_key for r in donors[donor_id])),
                group=side,
                outcome=outcome,
                donor_id=donor_id,
                probability=probability,
                matched_key=matched_key,
                state=state,
                donor=tuple(donors[donor_id]),
            )
        )
    counts = dict(con.execute("SELECT side, count(*) FROM weighed GROUP BY side").fetchall())
    [(pooled,)] = con.execute("SELECT count(*) FROM pool").fetchall()
    counts["without_records"] = pooled - sum(counts.values())
    return pairs, counts


def _record(
    key: str,
    city: str | None,
    state: str | None,
    zip5: str | None,
    employer: str | None,
    occupation: str | None,
    contributions: float,
    amount: Decimal,
) -> Record:
    return Record(key, city, state, zip5, employer, occupation, int(contributions), Decimal(amount))


def load_sample(
    store: R2,
    *,
    jurisdiction: str,
    cycle: int,
    seed: int,
    data_dir: Path,
    limits: Limits,
    conn: Connection[TupleRow],
) -> Sample:
    """The sample `seed` gives of the last trial of `jurisdiction`'s `cycle`: the stored one, or
    drawn now and stored. `conn` is only read.

    Raises `CheckError` when there is no trial, or no join in it to label, and `FileNotFoundError`
    when there is no working file or the trial's build is gone."""
    trial_command = f"`fundlens resolve --jurisdiction {jurisdiction} --cycle {cycle} --trial`"
    try:
        joins = store.get(paths.resolution_trial_joins(cycle, jurisdiction))
        record = store.get(paths.resolution_trial_record(cycle, jurisdiction))
    except FileNotFoundError as exc:
        raise CheckError(f"no trial of {jurisdiction} {cycle}: run {trial_command}") from exc
    trial = TrialRecord.model_validate_json(record)
    # A trial has no id of its own, so its two objects are it.
    digest = hashlib.sha256()
    for part in (joins, record, str(seed).encode()):
        digest.update(hashlib.sha256(part).digest())
    sample_id = digest.hexdigest()[:12]
    key = paths.resolution_sample(cycle, jurisdiction, sample_id)
    if store.exists(key):
        return Sample.model_validate_json(store.get(key))

    database = paths.resolution_database(data_dir)
    check_clusters(database, (CONTRIBUTOR_TABLE,))
    prefix = paths.silver_partition("contributor", cycle, trial.build_id, jurisdiction)
    parts = store.list_keys(prefix + "/")
    if not parts:
        raise FileNotFoundError(
            f"the trial's build {trial.build_id} is no longer in silver: run {trial_command} again"
        )
    scratch = paths.scratch_dir(data_dir)
    work = scratch / f"join-check-{jurisdiction}-{cycle}"
    shutil.rmtree(work, ignore_errors=True)
    silver = work / "contributor"
    silver.mkdir(parents=True)
    try:
        (work / "join.parquet").write_bytes(joins)
        for index, part_key in enumerate(parts):
            store.download_to(part_key, silver / paths.part(index))
        with duckdb.connect(config=limits.duckdb_config(scratch)) as con:
            con.execute(f"ATTACH {literal(database)} AS run (READ_ONLY)")
            con.execute(f"CREATE VIEW {CONTRIBUTOR_TABLE} AS FROM run.{CONTRIBUTOR_TABLE}")
            for table, files in (
                ("joined", work / "join.parquet"),
                ("state_contributor", silver / "*.parquet"),
            ):
                con.execute(
                    f"CREATE TABLE {table} AS"
                    f" FROM read_parquet({literal(files)}, hive_partitioning = false)"
                )
            crosswalk.read_crosswalk(con, conn, table="known", work=work)
            pairs, counts = draw(con, seed=seed, state_threshold=trial.state_threshold)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    sample = Sample(
        id=sample_id,
        seed=seed,
        trial=trial,
        joined_keys=counts.get("joined", 0),
        near_miss_keys=counts.get("near_miss", 0),
        without_records=counts["without_records"],
        pairs=tuple(pairs),
    )
    if not sample.of("joined"):
        raise CheckError(f"the trial of {jurisdiction} {cycle} joined no key: nothing to check")
    store.put(key, sample.model_dump_json().encode())
    log.info("join check: drew sample %s, %d pairs", sample_id, len(pairs))
    return sample


# --- Labels --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Asked:
    """What asking the model took this time; no request when every pair had its label."""

    requests: int
    invalid: int
    # US dollars; None when the provider gave no estimate.
    cost: float | None


def _put_labels(store: R2, key: str, labels: _ModelLabels | _PersonLabels) -> None:
    store.put(key, labels.model_dump_json().encode())


def _describe(exc: Exception) -> str:
    # The provider's error body can quote the request, so it is not repeated.
    return exc.reason if isinstance(exc, RequestFailed) else type(exc).__name__


def label_by_model(
    store: R2,
    sample: Sample,
    *,
    client: Client | None,
    version: Version,
    prompt: Prompt,
    batch_size: int,
) -> tuple[dict[str, ModelLabel], Asked]:
    """`version`'s label of every pair of `sample`, by pair, asking for those it has not given
    before; each batch's are stored as it returns.

    Raises `CheckError` when a request failed, or when there is something to ask and no `client`;
    the labels already given are kept, and the next run asks for the rest."""
    trial = sample.trial
    key = paths.resolution_labels(trial.cycle, trial.jurisdiction, "model")
    stored = _ModelLabels.model_validate_json(store.get(key)).labels if store.exists(key) else ()
    # Every version's labels, in the order given: another model's are kept, and not read.
    kept = {(label.pair, label.model, label.prompt_version): label for label in stored}

    def current() -> dict[str, ModelLabel]:
        found = {
            pair.id: kept.get((pair.id, version.model, version.prompt_version))
            for pair in sample.pairs
        }
        return {pair: label for pair, label in found.items() if label is not None}

    def keep(verdicts: Sequence[tuple[str, Verdict]]) -> None:
        if not verdicts:
            return
        now = datetime.now(UTC)
        for pair, verdict in verdicts:
            kept[pair, version.model, version.prompt_version] = ModelLabel(
                pair=pair,
                model=version.model,
                prompt_version=version.prompt_version,
                decision=verdict.decision,
                confidence=verdict.confidence,
                reason=verdict.reason,
                decided_at=now,
            )
        _put_labels(store, key, _ModelLabels(labels=tuple(kept.values())))

    labelled = current()
    candidates = [_candidate(pair) for pair in sample.pairs if pair.id not in labelled]
    if not candidates:
        return labelled, Asked(0, 0, 0.0)
    if client is None:
        raise CheckError(
            f"DEEPINFRA_API_KEY is not set, and {len(candidates)} pairs have no label from"
            f" {version.model} yet"
        )
    result = adjudicate.ask_in_batches(
        candidates,
        client=client,
        model_name=version.model,
        prompt=prompt,
        batch_size=batch_size,
        record=keep,
        describe=_describe,
    )
    # Asked again at temperature 0 it would answer alike, so a person takes the pair.
    no_verdict = Verdict(decision="unsure", confidence=0, reason="The reply was not a verdict.")
    keep([(pair, no_verdict) for pair in result.invalid])
    if failed := sum(batch.failed for batch in result.batches):
        raise CheckError(f"{failed} requests to {version.model} failed: run this again")
    costs = [batch.cost for batch in result.batches if batch.cost is not None]
    return current(), Asked(
        len(candidates),
        len(result.invalid),
        sum(costs) if len(costs) == len(result.batches) else None,
    )


def _candidate(pair: Pair) -> Candidate:
    amount = pair.state.amount + sum((record.amount for record in pair.donor), Decimal(0))
    return Candidate(
        pair.id,
        "pair",
        amount,
        pair.probability,
        (pair.state,),
        pair.donor,
        pinned=_pinned(pair),
    )


def _pinned(pair: Pair) -> str:
    """The donor's key that ties the state's to it, listed however few its dollars: the donor may
    have more records than a labeller is shown."""
    return pair.matched_key or pair.state.contributor_key


def read_answers(path: Path) -> dict[str, Label]:
    """The answers in an export a person has filled in, by pair; a blank one is not given yet.

    Raises `CheckError` for a file that is not an export, an answer that is none of the three, or
    two answers to one pair."""
    answers: dict[str, Label] = {}
    try:
        # `utf-8-sig`: a spreadsheet may save a byte-order mark.
        with path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            if not {PAIR_COLUMN, ANSWER_COLUMN} <= set(reader.fieldnames or ()):
                raise CheckError(
                    f"{path} has no `{PAIR_COLUMN}` or no `{ANSWER_COLUMN}` column: it is not an"
                    " export of `--export`, or was not saved as CSV"
                )
            for row in reader:
                given = (row[ANSWER_COLUMN] or "").strip().casefold()
                if not given:
                    continue
                pair = (row[PAIR_COLUMN] or "").strip()
                label = _ANSWERS.get(given)
                if label is None or not pair:
                    # Not quoted: a slip of the spreadsheet may have put a name there.
                    raise CheckError(
                        f"line {reader.line_num} of {path}: the answer to a pair is same,"
                        " different or unsure"
                    )
                if answers.setdefault(pair, label) != label:
                    raise CheckError(f"line {reader.line_num} of {path}: a second, other answer")
    except (UnicodeDecodeError, csv.Error) as exc:
        raise CheckError(f"{path} is not a CSV in UTF-8") from exc
    return answers


def person_labels(
    store: R2, sample: Sample, answers: dict[str, Label] | None = None
) -> dict[str, PersonLabel]:
    """The person's label of each pair of `sample` that has one, by pair, after storing `answers`
    over any given before. An answer to a pair of an earlier sample of the cycle is stored too: the
    trial may have been run again since its export. One to a pair of no sample is refused with the
    rest: `CheckError`."""
    trial = sample.trial
    key = paths.resolution_labels(trial.cycle, trial.jurisdiction, "person")
    stored = _PersonLabels.model_validate_json(store.get(key)).labels if store.exists(key) else ()
    kept = {label.pair: label for label in stored}
    ids = {pair.id for pair in sample.pairs}
    if answers:
        unknown = answers.keys() - ids
        if unknown:
            for drawn in store.list_keys(
                paths.resolution_samples_dir(trial.cycle, trial.jurisdiction)
            ):
                earlier = Sample.model_validate_json(store.get(drawn))
                unknown -= {pair.id for pair in earlier.pairs}
        if unknown:
            raise CheckError(
                f"{len(unknown)} of {len(answers)} answers are to pairs in no sample of"
                f" {trial.jurisdiction} {trial.cycle}: the file is not this cycle's export"
            )
        now = datetime.now(UTC)
        for pair, label in answers.items():
            kept[pair] = PersonLabel(pair=pair, label=label, answered_at=now)
        _put_labels(store, key, _PersonLabels(labels=tuple(kept.values())))
    return {pair: label for pair, label in kept.items() if pair in ids}


def for_a_person(sample: Sample, model: dict[str, ModelLabel]) -> list[Pair]:
    """The pairs a person labels: every one the model is unsure of, and `CHECKED_PAIRS` of the rest
    by the sample's seed. In an order that says neither which is which nor which were joined."""

    def shuffled(purpose: str, pairs: Iterable[Pair]) -> list[Pair]:
        def place(pair: Pair) -> str:
            return hashlib.sha256(f"{purpose}\n{sample.seed}\n{pair.id}".encode()).hexdigest()

        return sorted(pairs, key=place)

    unsure = [pair for pair in sample.pairs if model[pair.id].label == "unsure"]
    sure = [pair for pair in sample.pairs if model[pair.id].label != "unsure"]
    return shuffled("order", unsure + shuffled("check", sure)[:CHECKED_PAIRS])


def export(path: Path, pairs: Sequence[Pair]) -> None:
    """Write `pairs` to the new file `path`, readable by its owner alone, for a person to label:
    each one's state record and then the donor's, as the model was shown them, and nothing of what
    the model or linkage said. Raises `FileExistsError` rather than write over answers."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(_COLUMNS)
        for pair in pairs:
            writer.writerow([pair.id, "", "state", *_cells(pair.state)])
            shown, rest = adjudicate.listed(pair.donor, _pinned(pair))
            for record in shown:
                writer.writerow([pair.id, "", "federal donor", *_cells(record)])
            if rest:
                writer.writerow(
                    [
                        pair.id,
                        "",
                        "federal donor",
                        f"and {len(rest)} more records",
                        *("", "", ""),
                        sum(record.contributions for record in rest),
                        f"{sum(record.amount for record in rest):.0f}",
                    ]
                )
            writer.writerow([""] * len(_COLUMNS))


def _cells(record: Record) -> list[str | int]:
    # One cell for the place: a spreadsheet would drop a ZIP's leading zero, and Massachusetts'
    # all have one.
    place = " ".join(part for part in (record.city, record.state, record.zip5) if part)
    text = (adjudicate.name_of(record), place, record.employer or "", record.occupation or "")
    # What a donor typed is never a spreadsheet's formula.
    safe = [f"'{cell}" if cell.startswith(("=", "+", "-", "@")) else cell for cell in text]
    return [*safe, record.contributions, f"{record.amount:.0f}"]


# --- The score -----------------------------------------------------------------------------------


def wilson(successes: int, total: int) -> tuple[float, float]:
    """The 95% Wilson score interval of the share `successes` of `total`, which, unlike the normal
    one, holds near 1, where a passing sample's share is."""
    share, z2 = successes / total, _Z * _Z
    centre = share + z2 / (2 * total)
    spread = _Z * math.sqrt(share * (1 - share) / total + z2 / (4 * total * total))
    scale = 1 + z2 / total
    return max(0.0, (centre - spread) / scale), min(1.0, (centre + spread) / scale)


@dataclass(frozen=True)
class JoinScore:
    """The labels counted. Counts only: it names no one."""

    joined: Counter[Label]
    near_misses: Counter[Label]
    # Of the joined pairs, the exact joins alone.
    exact: Counter[Label]
    # The pairs the model was sure of that a person labelled too, and those they labelled alike.
    checked: int
    agreed: int

    @property
    def precision(self) -> float:
        return self.joined["same"] / self.joined.total()

    @property
    def interval(self) -> tuple[float, float]:
        return wilson(self.joined["same"], self.joined.total())

    @property
    def passed(self) -> bool:
        return self.precision >= PASS_PRECISION


def score(
    sample: Sample, model: dict[str, ModelLabel], person: dict[str, PersonLabel]
) -> JoinScore:
    """`sample` scored by its labels, a person's over the model's."""

    def count(pairs: Iterable[Pair]) -> Counter[Label]:
        return Counter(
            person[pair.id].label if pair.id in person else model[pair.id].label for pair in pairs
        )

    sure = [p.id for p in sample.pairs if p.id in person and model[p.id].label != "unsure"]
    return JoinScore(
        joined=count(sample.of("joined")),
        near_misses=count(sample.of("near_miss")),
        exact=count(pair for pair in sample.of("joined") if pair.outcome == "exact"),
        checked=len(sure),
        agreed=sum(person[pair].label == model[pair].label for pair in sure),
    )


@dataclass(frozen=True)
class Checked:
    """What `check` found."""

    sample: Sample
    version: Version
    asked: Asked
    # The model's labels, counted over the sample.
    model: Counter[Label]
    # The pairs a person is to label, and those of them with no answer yet.
    assigned: int
    waiting: tuple[Pair, ...]
    score: JoinScore


def check(
    store: R2,
    *,
    jurisdiction: str,
    cycle: int,
    seed: int,
    answers: dict[str, Label] | None,
    data_dir: Path,
    limits: Limits,
    conn: Connection[TupleRow],
    client: Client | None,
    version: Version,
    prompt: Prompt,
    batch_size: int,
) -> Checked:
    """Draw or read back the sample, store `answers`, have the model label what it has not, and
    count the labels (the module docstring). The score is final only once `waiting` is empty."""
    sample = load_sample(
        store,
        jurisdiction=jurisdiction,
        cycle=cycle,
        seed=seed,
        data_dir=data_dir,
        limits=limits,
        conn=conn,
    )
    # Before the model is asked, which is billed: a file of the wrong sample stops here.
    person = person_labels(store, sample, answers)
    model, asked = label_by_model(
        store, sample, client=client, version=version, prompt=prompt, batch_size=batch_size
    )
    assigned = for_a_person(sample, model)
    result = Checked(
        sample=sample,
        version=version,
        asked=asked,
        model=Counter(label.label for label in model.values()),
        assigned=len(assigned),
        waiting=tuple(pair for pair in assigned if pair.id not in person),
        score=score(sample, model, person),
    )
    log.info(
        "join check: %s",
        json.dumps(
            {
                "sample": sample.id,
                "joined": result.score.joined,
                "near_misses": result.score.near_misses,
                "waiting": len(result.waiting),
            }
        ),
    )
    return result
