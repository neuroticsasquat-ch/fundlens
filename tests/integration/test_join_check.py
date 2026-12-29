"""`fundlens validate --jurisdiction XX` over a trial of the small fake state (state foundation spec
§8, ADR-0017, NEU-3135): the sample and its labels in the bucket, the round trip through a person's
file, the exit code, and no one named on the way."""

import csv
import json
import logging
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pytest
from psycopg.conninfo import make_conninfo
from typer.testing import CliRunner, Result

from fundlens import cli, paths
from fundlens.r2 import R2
from fundlens.resolve import adjudicate as adjudication
from fundlens.resolve import join_check
from fundlens.resolve.adjudicate import Ask, Reply, RequestFailed
from fundlens.settings import Settings, get_settings
from tests.integration.conftest import Snapshot, build_snapshot, point_cli_at
from tests.integration.test_resolve import MEMORY_LIMIT, resolve
from tests.integration.test_state_gold import put_state_build, register_state
from tests.integration.test_trial import PEOPLE, contributor_rows, key_of

LABELS = "resolution/labels/"
# Every surname of the fixture's people, which nothing printed or logged may hold.
SURNAMES = {name.split(",")[0].upper() for name, *_ in PEOPLE.values()}


def verdict(decision: str, confidence: float = 0.9) -> Reply:
    # A model's reason names people.
    reason = "Raymond Dubois is one man."
    content = json.dumps({"decision": decision, "confidence": confidence, "reason": reason})
    return Reply(content, 500, 20, 0.0001)


class Labeller:
    """A `Client` answering a pair by whether the state's key is `NAMESAKE`'s, a near miss, or one
    that joined; `asks` is every request it was sent."""

    def __init__(self, joined: Reply | Exception, near_miss: Reply | Exception) -> None:
        self.joined, self.near_miss = joined, near_miss
        self.asks: list[Ask] = []

    def complete(self, model: str, ask: Ask) -> Reply:
        self.asks.append(ask)
        answer = self.near_miss if key_of("namesake") in ask.keys else self.joined
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture(scope="module")
def tried(
    resolved_snapshot: Snapshot, migrated_template: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Snapshot]:
    """The state's trial over the resolved federal fixture: four keys joined to one donor, so one
    joined pair, and one near miss."""

    def steps(env: pytest.MonkeyPatch) -> None:
        register_state(env)
        env.setenv("DUCKDB_MEMORY_LIMIT", MEMORY_LIMIT)
        get_settings.cache_clear()
        store = R2.from_settings(get_settings())
        work = tmp_path_factory.mktemp("join-check-files")
        put_state_build(store, {"contributor": contributor_rows()}, work)
        result = resolve("--jurisdiction", "XX", "--cycle", "2024", "--trial")
        assert result.exit_code == 0, result.output

    yield from build_snapshot(
        "join-check",
        tmp_path_factory,
        template=migrated_template,
        steps=steps,
        parent=resolved_snapshot,
    )


@pytest.fixture
def check_env(tried: Snapshot, monkeypatch: pytest.MonkeyPatch) -> Iterator[R2]:
    """The CLI pointed at the trial, with no label given yet. The check only reads what is there
    and writes under `LABELS`, so the tests share it, and the sample the first of them draws."""
    labellers: tuple[paths.Labeller, ...] = ("model", "person")
    tried.store.delete_keys([paths.resolution_labels(2024, "XX", who) for who in labellers])
    conninfo = make_conninfo(get_settings().database_url, dbname=tried.database)
    point_cli_at(monkeypatch, conninfo=conninfo, data_dir=tried.data_dir, bucket=tried.store.bucket)
    register_state(monkeypatch)
    yield tried.store
    monkeypatch.undo()
    get_settings.cache_clear()


def use(monkeypatch: pytest.MonkeyPatch, client: Labeller | None) -> None:
    def client_for(settings: Settings) -> Labeller | None:
        return client

    monkeypatch.setattr(adjudication, "client_for", client_for)


def validate(*args: str) -> Result:
    return CliRunner().invoke(
        cli.app,
        ["validate", "--jurisdiction", "XX", "--cycle", "2024", *args],
        env={"COLUMNS": "200"},
    )


def stored_sample(store: R2) -> join_check.Sample:
    [key] = store.list_keys(f"{LABELS}jurisdiction=XX/cycle=2024/sample/")
    return join_check.Sample.model_validate_json(store.get(key))


def answer_all(path: Path, answer: str) -> None:
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]))
        writer.writeheader()
        for row in rows:
            given = answer if row["side"] == "state" else ""
            writer.writerow(row | {join_check.ANSWER_COLUMN: given})


def test_the_check_from_the_draw_to_a_pass_names_no_one(
    check_env: R2, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="fundlens")
    before = {listed.key: listed.etag for listed in check_env.list_objects("")}
    # The model denies the join and is unsure of the near miss; a person is asked about both.
    client = Labeller(verdict("split"), verdict("unsure"))
    use(monkeypatch, client)
    path = tmp_path / "pairs.csv"

    first = validate("--export", str(path))

    assert first.exit_code == 0, first.output
    assert "1 joined pairs" in first.output and "1 near misses of 1" in first.output
    assert "0 same, 1 different, 1 unsure; 2 asked now" in first.output
    assert "person: 0 of 2 pairs labelled" in first.output
    assert "wrote 2 pairs" in first.output
    sample = stored_sample(check_env)
    assert Counter(pair.group for pair in sample.pairs) == {"joined": 1, "near_miss": 1}
    # The state's place in FEC's capitals, and the donor's own federal records.
    [joined] = sample.of("joined")
    assert joined.state.city in {"ROCKVILLE", "BETHESDA"}
    assert joined.donor and key_of("exact") in {r.contributor_key for r in joined.donor}

    unanswered = validate()
    assert unanswered.exit_code == 1, unanswered.output
    assert "not scored: 2 pairs are waiting for a person" in unanswered.output

    # Their answer to the joined pair is the one that counts.
    answer_all(path, "same")
    scored = validate("--answers", str(path))

    assert scored.exit_code == 0, scored.output
    assert "2 of 2 pairs labelled" in scored.output
    assert "joined: 1 same, 0 different, 0 unsure" in scored.output
    assert "1 of 1 were the same person" in scored.output
    assert "of 1 pairs the model was sure of, a person agreed on 0" in scored.output
    assert "precision 1.0000 of 1 joined pairs, 95% interval 0.2065 to 1.0000" in scored.output
    assert "passed: at least 0.95 is needed" in scored.output
    # The same trial and seed are the same sample, and nothing is asked twice.
    assert stored_sample(check_env) == sample
    assert len(client.asks) == 2
    nothing_left = validate("--export", str(tmp_path / "more.csv"))
    assert nothing_left.exit_code == 0, nothing_left.output
    assert "no pair is waiting for a person" in nothing_left.output
    assert not (tmp_path / "more.csv").exists()

    after = {listed.key: listed.etag for listed in check_env.list_objects("")}
    assert {key: tag for key, tag in after.items() if not key.startswith(LABELS)} == before
    said = "".join([*(r.output for r in (first, unanswered, scored, nothing_left)), caplog.text])
    assert caplog.text
    assert not {name for name in SURNAMES if name in said.upper()}


def test_a_sample_short_of_the_mark_exits_non_zero(
    check_env: R2, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    use(monkeypatch, Labeller(verdict("merge"), verdict("split")))
    path = tmp_path / "pairs.csv"
    assert validate("--export", str(path)).exit_code == 0
    answer_all(path, "different")

    result = validate("--answers", str(path))

    assert result.exit_code == 1, result.output
    assert "precision 0.0000 of 1 joined pairs" in result.output
    assert "failed: at least 0.95 is needed" in result.output


def test_a_reply_that_is_no_verdict_goes_to_a_person_and_is_not_asked_again(
    check_env: R2, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = Labeller(Reply("Raymond Dubois, I think", 1, 1, None), verdict("split"))
    use(monkeypatch, client)

    first = validate("--export", str(tmp_path / "pairs.csv"))
    again = validate("--export", str(tmp_path / "again.csv"))

    assert first.exit_code == again.exit_code == 0, first.output + again.output
    assert "0 same, 1 different, 1 unsure; 2 asked now, 1 invalid" in first.output
    assert "0 asked now" in again.output
    assert len(client.asks) == 2


def test_a_failed_request_keeps_the_other_labels_and_quotes_no_one(
    check_env: R2, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    client = Labeller(RequestFailed("HTTP 422", "input: DUBOIS, RAYMOND"), verdict("split"))
    use(monkeypatch, client)

    failed = validate()

    assert failed.exit_code == 1, failed.output
    assert "1 requests to deepseek-ai/DeepSeek-V4-Flash failed: run this again" in failed.output
    assert "HTTP 422" in caplog.text
    assert "DUBOIS" not in (failed.output + caplog.text).upper()
    # The next run asks for the one with no label alone.
    client.joined = verdict("merge")
    assert "1 asked now" in validate().output
    assert len(client.asks) == 3


def test_without_a_key_the_sample_is_drawn_and_the_labels_wait(
    check_env: R2, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(monkeypatch, None)

    result = validate()

    assert result.exit_code == 1, result.output
    assert "DEEPINFRA_API_KEY is not set, and 2 pairs have no label" in result.output
    assert len(stored_sample(check_env).pairs) == 2


def test_answers_to_an_earlier_sample_are_kept_and_not_counted_in_this_one(
    check_env: R2, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    use(monkeypatch, Labeller(verdict("merge"), verdict("split")))
    path = tmp_path / "pairs.csv"
    assert validate("--export", str(path)).exit_code == 0
    # As a trial run again before the answers came back leaves it: a pair this sample lacks.
    sample = stored_sample(check_env)
    old = sample.pairs[0].model_copy(update={"id": "p-0123456789abcdef"})
    earlier = paths.resolution_sample(2024, "XX", "earlier")
    check_env.put(earlier, sample.model_copy(update={"pairs": (old,)}).model_dump_json().encode())
    path.write_text(f"pair,{json.dumps(join_check.ANSWER_COLUMN)}\n{old.id},same\n")
    try:
        result = validate("--answers", str(path))
    finally:
        check_env.delete_keys([earlier])

    assert "person: 0 of 2 pairs labelled" in result.output
    assert old.id in check_env.get(paths.resolution_labels(2024, "XX", "person")).decode()


def test_answers_to_no_sample_are_refused_before_the_model_is_asked(
    check_env: R2, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = Labeller(verdict("merge"), verdict("split"))
    use(monkeypatch, client)
    path = tmp_path / "pairs.csv"
    path.write_text(f"pair,{json.dumps(join_check.ANSWER_COLUMN)}\np-0123456789abcdef,same\n")

    result = validate("--answers", str(path))

    assert result.exit_code == 1, result.output
    assert "1 of 1 answers are to pairs in no sample of XX 2024" in result.output
    assert client.asks == []
    assert not check_env.exists(paths.resolution_labels(2024, "XX", "person"))


def test_a_cycle_with_no_trial_says_to_run_one(
    check_env: R2, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(monkeypatch, None)

    result = CliRunner().invoke(cli.app, ["validate", "--jurisdiction", "XX", "--cycle", "2022"])

    assert result.exit_code == 1, result.output
    assert "run `fundlens resolve --jurisdiction XX --cycle 2022 --trial`" in result.output
