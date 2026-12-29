"""Release and environment for Bugsink, read from what OTel itself was given."""

from typing import Any

import pytest
import sentry_sdk
from pydantic import SecretStr

from fundlens import telemetry
from fundlens.settings import Settings, get_settings
from fundlens.telemetry import (
    hide_locals,
    init_sentry,
    known_release,
    parse_resource_attributes,
    pipeline_integrations,
    resolve_telemetry,
)

SHA = "0123456789abcdef0123456789abcdef01234567"
PROD_ATTRS = (
    f"service.name=fundlens-pipeline,deployment.environment=production,service.version={SHA}"
)


def _settings(**update: Any) -> Settings:
    return get_settings().model_copy(update=update)


def test_parse_resource_attributes_splits_pairs_and_percent_decodes() -> None:
    assert parse_resource_attributes("a=1, b = two%2Cparts ,,junk,c=") == {
        "a": "1",
        "b": "two,parts",
        "c": "",
    }


def test_release_and_environment_are_otels_own_resource_attributes() -> None:
    resolved = resolve_telemetry(PROD_ATTRS)

    assert resolved.release == SHA
    assert resolved.environment == "production"


def test_unset_attributes_fall_back_to_unknown_and_development() -> None:
    resolved = resolve_telemetry("service.name=fundlens-pipeline")

    assert resolved.release == "unknown"
    assert resolved.environment == "development"


def test_a_known_release_is_none_where_otel_names_none() -> None:
    assert known_release(PROD_ATTRS) == SHA
    assert known_release("service.name=fundlens-pipeline") is None


@pytest.fixture
def sdk_init(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def init(**kwargs: Any) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(telemetry.sentry_sdk, "init", init)
    return calls


def test_init_sentry_passes_the_resolved_pair_to_the_sdk(sdk_init: list[dict[str, Any]]) -> None:
    integrations = pipeline_integrations()

    init_sentry(
        _settings(
            sentry_dsn=SecretStr("https://key@bugsink.example/1"),
            otel_resource_attributes=PROD_ATTRS,
        ),
        integrations,
    )

    assert len(sdk_init) == 1
    assert sdk_init[0]["dsn"] == "https://key@bugsink.example/1"
    assert sdk_init[0]["release"] == SHA
    assert sdk_init[0]["environment"] == "production"
    assert sdk_init[0]["integrations"] == integrations


def test_init_sentry_without_a_dsn_leaves_the_sdk_alone(sdk_init: list[dict[str, Any]]) -> None:
    init_sentry(_settings(sentry_dsn=None), pipeline_integrations())

    assert sdk_init == []


def test_exporting_without_version_and_environment_warns(
    sdk_init: list[dict[str, Any]], caplog: pytest.LogCaptureFixture
) -> None:
    init_sentry(
        _settings(
            otel_exporter_otlp_endpoint="http://signoz:4318",
            otel_resource_attributes="service.name=fundlens-pipeline",
        ),
        pipeline_integrations(),
    )

    assert "lacks service.version or deployment.environment" in caplog.text


def test_a_crash_after_hide_locals_is_sent_without_its_local_variables() -> None:
    sent: list[Any] = []

    def crash() -> None:
        # Not spelled out: the source lines around a frame are sent too.
        donor = "SIOBUD"[::-1]
        raise ValueError(len(donor))

    def capture() -> dict[str, Any]:
        try:
            crash()
        except ValueError as exc:
            sentry_sdk.capture_exception(exc)
        return sent.pop()

    client = sentry_sdk.Client(dsn="https://key@bugsink.example/1", before_send=keep(sent))
    with sentry_sdk.isolation_scope() as scope:
        scope.set_client(client)
        assert "DUBOIS" in str(capture()["exception"])
        hide_locals()
        hidden = capture()

    assert "DUBOIS" not in str(hidden["exception"])
    assert hidden["exception"]["values"][0]["stacktrace"]["frames"][-1]["function"] == "crash"


def keep(sent: list[Any]) -> Any:
    """A `before_send` that puts each event in `sent` and sends nothing."""

    def before_send(event: Any, hint: Any) -> None:
        sent.append(event)

    return before_send
