"""What NEU-3101's scripts share: where the spike's files are, its two buckets, how a sample is
stored, and how a pair is labelled. Spec: docs/specs/NEU-3101-donor-pair-labels-spike.md.

Every sample and label names private individuals. They go to the private bucket `fundlens-labels`
and to the spike's volume; nothing here prints or logs one. The scripts print counts alone.
"""

import json
import logging
import os
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import duckdb
from pydantic import BaseModel, ConfigDict

from fundlens.r2 import R2
from fundlens.resolve import adjudicate
from fundlens.resolve.adjudicate import (
    Candidate,
    DeepInfraClient,
    Prompt,
    Record,
    RequestFailed,
    Verdict,
)
from fundlens.resolve.join_check import MAX_INVALID_SHARE, Label, ModelLabel, wilson
from fundlens.resolve.runner import Thresholds
from fundlens.settings import Settings
from fundlens.transform.runner import Limits

CYCLE = 2024
# The live model when the spike started, which the copied working file must carry.
LIVE_MODEL = "20261220T220707Z"

ROOT = Path("/spike")
# The live working file's copy is `LIVE/resolution/resolve.duckdb`, where `adjudicate.select`
# looks for it under a data directory. Never written.
LIVE = ROOT / "live"
LIVE_FILE = LIVE / "resolution" / "resolve.duckdb"
# What is read from `fundlens-data`, under the keys it has there.
DATA = ROOT / "data"
SCRATCH = ROOT / "scratch"
VARIANTS = ROOT / "variants"
# `contributor` (2024's keys as `resolve --full` loads them), `labelled` (`validate.label`'s, on the
# live clusters) and `live_cluster` (the live clusters of 2024's keys).
WORK_FILE = ROOT / "work.duckdb"

PREFIX = "spike=neu-3101/"
LABELS_KEY = f"{PREFIX}labels.json"

FIRST = "deepseek-ai/DeepSeek-V4-Flash"
SECOND = "Qwen/Qwen3-235B-A22B-Instruct-2507"
THIRD = "zai-org/GLM-5.3"
BATCH_SIZE = 40
# GLM-5.3 reasons past `adjudicate`'s own 120 s on a few candidates, however often it is asked.
adjudicate.TIMEOUT_SECONDS = 600.0

# Under the container's 24 GB, with room for Python beside DuckDB (spec §1.1). The task target caps
# the cores, below these threads.
LIMITS = Limits(memory_limit="18GB", max_temp_directory_size="200GB", threads=6)


def settings() -> Settings:
    """fundlens's settings at their defaults, which are production's for everything the spike
    reads: the thresholds, the cap, the training limits and adjudication's prompt and minimum."""
    return Settings(
        DATABASE_URL="unused",
        R2_ENDPOINT=os.environ["SPIKE_R2_ENDPOINT"],
        R2_ACCESS_KEY_ID="unused",
        R2_SECRET_ACCESS_KEY="unused",
        DEEPINFRA_API_KEY=os.environ["DEEPINFRA_API_KEY"],
    )


def _store(bucket: str, token: str) -> R2:
    keys = {
        "r2_access_key_id": os.environ[f"SPIKE_{token}_ACCESS_KEY_ID"],
        "r2_secret_access_key": os.environ[f"SPIKE_{token}_SECRET_ACCESS_KEY"],
    }
    secret = type(settings().r2_secret_access_key)(keys["r2_secret_access_key"])
    return R2.from_settings(
        settings().model_copy(
            update={
                "r2_access_key_id": keys["r2_access_key_id"],
                "r2_secret_access_key": secret,
            }
        ),
        bucket,
    )


def data_store() -> R2:
    """`fundlens-data`, by a token that can only read it."""
    return _store("fundlens-data", "DATA")


def labels_store() -> R2:
    return _store("fundlens-labels", "LABELS")


def thresholds() -> Thresholds:
    values = settings()
    return Thresholds(
        match=values.resolve_match_threshold, cluster=values.resolve_cluster_threshold
    )


def connect(path: Path | None = None, *, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    config = LIMITS.duckdb_config(SCRATCH)
    if path is None:
        return duckdb.connect(config=config)
    return duckdb.connect(path, read_only=read_only, config=config)


def start() -> None:
    """Log as fundlens does, without the libraries' own request logs."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    for noisy in ("botocore", "boto3", "s3transfer", "urllib3", "splink"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def show(title: str, values: Mapping[str, Any]) -> None:
    print(f"{title}: {json.dumps(values, default=str)}", flush=True)


# --- Samples -------------------------------------------------------------------------------------


class SpikePair(BaseModel):
    """Two contributor keys, each shown to the labellers as its own record; `a` the lower key."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    id: str
    group: str
    # A missed pair's (`sample.py`).
    cause: str | None = None
    one_component: bool | None = None
    a: Record
    b: Record


class Sample(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    name: str
    seed: int
    # Counts of what each group was drawn from.
    population: dict[str, int]
    pairs: tuple[SpikePair, ...]


def sample_key(name: str) -> str:
    return f"{PREFIX}sample/{name}.json"


def save_sample(sample: Sample) -> None:
    labels_store().put(sample_key(sample.name), sample.model_dump_json().encode())


def load_sample(name: str) -> Sample:
    return Sample.model_validate_json(labels_store().get(sample_key(name)))


def chance_sql(a: str, b: str) -> str:
    """A hash of `$seed` and the two keys, to order a uniform draw by."""
    return f"md5_number_lower($seed::VARCHAR || chr(10) || {a} || chr(10) || {b})"


RECORD_COLUMNS = (
    "contributor_key, city, state, zip5, employer_norm, occupation_norm, contribution_count,"
    " amount_total"
)


def records(con: duckdb.DuckDBPyConnection, table: str, keys: Iterable[str]) -> dict[str, Record]:
    """Each key's own record in `table`, as `fundlens adjudicate` shows one."""
    rows = con.execute(
        f"SELECT {RECORD_COLUMNS} FROM {table}"
        " WHERE contributor_key IN (SELECT unnest($keys::VARCHAR[]))",
        {"keys": sorted(set(keys))},
    ).fetchall()
    return {row[0]: Record(*row[:6], int(row[6]), Decimal(row[7])) for row in rows}


# --- Labels --------------------------------------------------------------------------------------


class _Labels(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    labels: tuple[ModelLabel, ...] = ()


def stored_labels() -> dict[tuple[str, str], ModelLabel]:
    """Every label given, by pair and model."""
    store = labels_store()
    if not store.exists(LABELS_KEY):
        return {}
    kept = _Labels.model_validate_json(store.get(LABELS_KEY)).labels
    return {(label.pair, label.model): label for label in kept}


def describe(exc: Exception) -> str:
    # The provider's error body can quote the request, so it is not repeated.
    return exc.reason if isinstance(exc, RequestFailed) else type(exc).__name__


def pair_candidate(pair: SpikePair) -> Candidate:
    return Candidate(pair.id, "pair", pair.a.amount + pair.b.amount, None, (pair.a,), (pair.b,))


def ask(model: str, candidates: Sequence[Candidate], *, of: int) -> dict[str, Label]:
    """`model`'s label of each candidate, asking for those it has not given, each batch's stored as
    it returns. A reply that is no verdict is unsure for this run and asked again by the next; past
    `MAX_INVALID_SHARE` of the `of` pairs being labelled, or on a failed request, it stops."""
    config = settings()
    prompt = Prompt.load(config.adjudicate_prompt_path)
    kept = stored_labels()
    todo = [c for c in candidates if (c.fingerprint, model) not in kept]
    store = labels_store()

    def record(verdicts: Sequence[tuple[str, Verdict]]) -> None:
        now = datetime.now(UTC)
        for pair, verdict in verdicts:
            kept[pair, model] = ModelLabel(
                pair=pair,
                model=model,
                prompt_version=prompt.version,
                decision=verdict.decision,
                confidence=verdict.confidence,
                reason=verdict.reason,
                decided_at=now,
            )
        if verdicts:
            store.put(LABELS_KEY, _Labels(labels=tuple(kept.values())).model_dump_json().encode())

    invalid: tuple[str, ...] = ()
    if todo:
        assert config.deepinfra_api_key is not None
        result = adjudicate.ask_in_batches(
            todo,
            client=DeepInfraClient(config.deepinfra_api_key.get_secret_value()),
            model_name=model,
            prompt=prompt,
            batch_size=BATCH_SIZE,
            record=record,
            describe=describe,
        )
        invalid = result.invalid
        costs = [batch.cost for batch in result.batches if batch.cost is not None]
        show(
            f"asked {model}",
            {
                "requests": len(todo),
                "invalid": len(invalid),
                "failed": sum(batch.failed for batch in result.batches),
                "tokens_in": sum(batch.prompt_tokens for batch in result.batches),
                "tokens_out": sum(batch.completion_tokens for batch in result.batches),
                "cost": round(sum(costs), 4),
                "p50_s": round(max(batch.p50_s for batch in result.batches), 1),
                "p95_s": round(max(batch.p95_s for batch in result.batches), 1),
                "wall_s": round(sum(batch.wall_s for batch in result.batches), 1),
            },
        )
        if failed := sum(batch.failed for batch in result.batches):
            raise SystemExit(f"{failed} requests to {model} failed: run this again")
        if len(invalid) > MAX_INVALID_SHARE * of:
            raise SystemExit(f"{len(invalid)} replies of {model} were no verdict: replace it")
    unsure: dict[str, Label] = dict.fromkeys(invalid, "unsure")
    return unsure | {
        c.fingerprint: kept[c.fingerprint, model].label
        for c in candidates
        if (c.fingerprint, model) in kept
    }


def settle(
    candidates: Sequence[Candidate], models: tuple[str, str, str]
) -> tuple[dict[str, Label], set[str]]:
    """Each candidate's label and those the first two agreed on: the label both gave when both said
    the same or both different, else the third model's, unsure included."""
    first = ask(models[0], candidates, of=len(candidates))
    second = ask(models[1], candidates, of=len(candidates))
    agreed = {c: label for c, label in first.items() if label == second[c] and label != "unsure"}
    third = ask(
        models[2], [c for c in candidates if c.fingerprint not in agreed], of=len(candidates)
    )
    return agreed | third, set(agreed)


def share(successes: int, total: int) -> str:
    """`successes` of `total`, with its 95% Wilson interval."""
    if not total:
        return "0 of 0"
    low, high = wilson(successes, total)
    return f"{successes} of {total}, {successes / total:.1%} ({low:.1%} to {high:.1%})"


def counted(labels: Iterable[Label]) -> dict[Label, int]:
    found = Counter(labels)
    order: tuple[Literal["same", "different", "unsure"], ...] = ("same", "different", "unsure")
    return {label: found[label] for label in order}
