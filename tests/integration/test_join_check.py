"""`fundlens validate --jurisdiction XX` over a trial of the small fake state (state foundation spec
§8, ADR-0017): the sample and its labels in the bucket, which model is asked what, the exit code,
and no one named on the way."""

import json
import logging
from collections import Counter
from collections.abc import Iterator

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


FIRST, SECOND, THIRD = (
    Settings.model_fields[f"join_check_{role}_model"].default
    for role in ("first", "second", "third")
)


class Labeller:
    """A `Client` that is all three models: `says` holds each one's answers to the joined pair and
    to the near miss (`NAMESAKE`'s), and `asks` every request, by the model it was sent to."""

    def __init__(self, says: dict[str, tuple[Reply | Exception, Reply | Exception]]) -> None:
        self.says = says
        self.asks: list[tuple[str, Ask]] = []

    def complete(self, model: str, ask: Ask) -> Reply:
        self.asks.append((model, ask))
        joined, near_miss = self.says[model]
        answer = near_miss if key_of("namesake") in ask.keys else joined
        if isinstance(answer, Exception):
            raise answer
        return answer

    def asked(self, model: str) -> int:
        return sum(to == model for to, _ in self.asks)


@pytest.fixture(scope="module")
def tried(
    resolved_snapshot: Snapshot, migrated_template: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Snapshot]:
    """The state's trial over the resolved federal fixture: two keys joined to one donor, so one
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
    tried.store.delete_keys([paths.resolution_labels(2024, "XX")])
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


def test_two_models_label_every_pair_and_a_third_settles_what_they_do_not_agree_on(
    check_env: R2, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="fundlens")
    before = {listed.key: listed.etag for listed in check_env.list_objects("")}
    # They differ on the join, and both call the near miss two people.
    client = Labeller(
        {
            FIRST: (verdict("split"), verdict("split")),
            SECOND: (verdict("merge"), verdict("split")),
            THIRD: (verdict("merge"), verdict("merge")),
        }
    )
    use(monkeypatch, client)

    scored = validate()

    assert scored.exit_code == 0, scored.output
    assert "1 joined pairs" in scored.output and "1 near misses of 1" in scored.output
    assert f"first model {FIRST} adjudicate_v1: 0 same, 2 different, 0 unsure" in scored.output
    assert f"second model {SECOND} adjudicate_v1: 1 same, 1 different, 0 unsure" in scored.output
    assert f"third model {THIRD} adjudicate_v1: 1 same, 0 different, 0 unsure" in scored.output
    assert "the first two agreed on 1 of 2 pairs; the third settled 1" in scored.output
    assert "joined: 1 same, 0 different, 0 unsure" in scored.output
    assert "near misses: 0 same, 1 different, 0 unsure" in scored.output
    assert "precision 1.0000 of 1 joined pairs, 95% interval 0.2065 to 1.0000" in scored.output
    assert "passed: at least 0.95 is needed" in scored.output
    assert [client.asked(model) for model in (FIRST, SECOND, THIRD)] == [2, 2, 1]
    # Blind: the second and the third are sent what the first was, and nothing of its answer.
    texts = {(ask.fingerprint, ask.system, ask.user) for _, ask in client.asks}
    assert len(texts) == 2

    sample = stored_sample(check_env)
    assert Counter(pair.group for pair in sample.pairs) == {"joined": 1, "near_miss": 1}
    # The state's place in FEC's capitals, and the donor's own federal records.
    [joined] = sample.of("joined")
    assert joined.state.city == "ROCKVILLE"
    assert joined.donor and key_of("exact") in {r.contributor_key for r in joined.donor}

    # The same trial and seed are the same sample, and nothing is asked twice.
    again = validate()
    assert again.exit_code == 0, again.output
    assert stored_sample(check_env) == sample
    assert len(client.asks) == 5

    after = {listed.key: listed.etag for listed in check_env.list_objects("")}
    assert {key: tag for key, tag in after.items() if not key.startswith(LABELS)} == before
    said = "".join([scored.output, again.output, caplog.text])
    assert caplog.text
    assert not {name for name in SURNAMES if name in said.upper()}


def test_a_second_sample_holds_no_key_of_the_first(
    check_env: R2, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = (verdict("merge"), verdict("split"))
    use(monkeypatch, Labeller(dict.fromkeys((FIRST, SECOND, THIRD), good)))
    assert validate().exit_code == 0
    first = stored_sample(check_env)
    samples = paths.resolution_samples_dir(2024, "XX")
    [first_key] = check_env.list_keys(samples)

    fresh = validate("--seed", "2")

    [second_key] = set(check_env.list_keys(samples)) - {first_key}
    second = join_check.Sample.model_validate_json(check_env.get(second_key))
    try:
        assert fresh.exit_code == 0, fresh.output
        drawn = {pair.state.contributor_key for pair in first.pairs}
        # The donor's other join; the one near miss there is was the first's.
        assert len(second.pairs) == 1
        assert drawn.isdisjoint(pair.state.contributor_key for pair in second.pairs)
        assert second.left_out == len(drawn) == 2
        assert "2 keys left out: an earlier sample holds them" in fresh.output
        # The two joins and the near miss are all drawn: a third has nothing to check.
        third = validate("--seed", "3")
        assert third.exit_code == 1
        assert "joined no key that an earlier sample does not hold" in third.output
        # A stored sample is read back, not drawn again.
        assert validate().exit_code == 0
        assert join_check.Sample.model_validate_json(check_env.get(first_key)) == first
    finally:
        check_env.delete_keys([second_key])


def test_a_sample_short_of_the_mark_exits_non_zero(
    check_env: R2, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = Labeller(dict.fromkeys((FIRST, SECOND, THIRD), (verdict("split"), verdict("split"))))
    use(monkeypatch, client)

    result = validate()

    assert result.exit_code == 1, result.output
    assert "precision 0.0000 of 1 joined pairs" in result.output
    assert "failed: at least 0.95 is needed" in result.output
    # Nothing to settle, so the third is not asked.
    assert client.asked(THIRD) == 0


def test_a_pair_both_are_unsure_of_is_settled_and_an_unsure_third_counts_against(
    check_env: R2, monkeypatch: pytest.MonkeyPatch
) -> None:
    # One says so, and the other's verdict is too weak to act on.
    client = Labeller(
        {
            FIRST: (verdict("unsure"), verdict("split")),
            SECOND: (verdict("merge", 0.7), verdict("split")),
            THIRD: (verdict("unsure"), verdict("split")),
        }
    )
    use(monkeypatch, client)

    result = validate()

    assert result.exit_code == 1, result.output
    assert client.asked(THIRD) == 1
    assert "joined: 0 same, 0 different, 1 unsure" in result.output
    assert "precision 0.0000 of 1 joined pairs" in result.output


def test_a_model_that_gives_no_verdicts_stops_the_check_and_a_lone_one_is_asked_again(
    check_env: R2, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = (verdict("merge"), verdict("split"))
    no_verdict = Reply("Raymond Dubois, I think", 1, 1, None)
    client = Labeller({FIRST: (no_verdict, verdict("split")), SECOND: good, THIRD: good})
    use(monkeypatch, client)

    # Half the sample. The third would call the pair one person, and the check would pass.
    for _ in range(2):
        stopped = validate()
        assert stopped.exit_code == 1, stopped.output
        assert f"replies of {FIRST} were no verdict: not scored" in stopped.output
        assert "precision" not in stopped.output
    assert client.asked(THIRD) == 0

    # Few enough to go on, it is an unsure label, and never kept.
    monkeypatch.setattr(join_check, "MAX_INVALID_SHARE", 0.5)
    allowed = validate()
    assert allowed.exit_code == 0, allowed.output
    assert "0 same, 1 different, 1 unsure; 1 asked now, 1 invalid" in allowed.output
    client.says[FIRST] = good
    assert "1 same, 1 different, 0 unsure; 1 asked now, 0 invalid" in validate().output


def test_a_failed_request_keeps_the_other_labels_and_quotes_no_one(
    check_env: R2, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    good = (verdict("merge"), verdict("split"))
    failure = RequestFailed("HTTP 422", "input: DUBOIS, RAYMOND")
    client = Labeller({FIRST: (failure, verdict("split")), SECOND: good, THIRD: good})
    use(monkeypatch, client)

    failed = validate()

    assert failed.exit_code == 1, failed.output
    assert f"1 requests to {FIRST} failed: run this again" in failed.output
    assert "HTTP 422" in caplog.text
    assert "DUBOIS" not in (failed.output + caplog.text).upper()
    # The next run asks the first for the one with no label alone.
    client.says[FIRST] = good
    assert validate().exit_code == 0
    assert [client.asked(model) for model in (FIRST, SECOND, THIRD)] == [3, 2, 0]


def test_without_a_key_the_sample_is_drawn_and_the_labels_wait(
    check_env: R2, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(monkeypatch, None)

    result = validate()

    assert result.exit_code == 1, result.output
    assert "DEEPINFRA_API_KEY is not set, and 2 pairs have no label" in result.output
    assert len(stored_sample(check_env).pairs) == 2


def test_one_model_in_two_places_is_refused(check_env: R2, monkeypatch: pytest.MonkeyPatch) -> None:
    client = Labeller({})
    use(monkeypatch, client)
    monkeypatch.setenv("JOIN_CHECK_SECOND_MODEL", FIRST)
    get_settings.cache_clear()

    result = validate()

    assert result.exit_code == 1, result.output
    assert "must be three different ones" in result.output
    assert client.asks == []


def test_a_cycle_with_no_trial_says_to_run_one(
    check_env: R2, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(monkeypatch, None)

    result = CliRunner().invoke(cli.app, ["validate", "--jurisdiction", "XX", "--cycle", "2022"])

    assert result.exit_code == 1, result.output
    assert "run `fundlens resolve --jurisdiction XX --cycle 2022 --trial`" in result.output
