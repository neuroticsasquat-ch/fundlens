from pathlib import Path

import pytest
from pydantic import ValidationError

from fundlens.settings import Settings

REQUIRED = {
    "DATABASE_URL": "postgresql://u:p@db:5432/fundlens",
    "R2_ENDPOINT": "http://minio:9000",
    "R2_ACCESS_KEY_ID": "key",
    "R2_SECRET_ACCESS_KEY": "hunter2",
}

OPTIONAL = (
    "R2_BUCKET",
    "R2_PUBLIC_BUCKET",
    "DATA_DIR",
    "SQL_DIR",
    "OVERRIDES_PATH",
    "DUCKDB_MEMORY_LIMIT",
    "DUCKDB_MAX_TEMP_DIRECTORY_SIZE",
    "DUCKDB_THREADS",
    "DATASET_COPY_WORKERS",
    "LOG_LEVEL",
    "RESOLVE_MATCH_THRESHOLD",
    "RESOLVE_CLUSTER_THRESHOLD",
    "RESOLVE_STATE_THRESHOLD",
    "RESOLVE_MIN_TRAINING_KEYS",
    "RESOLVE_EM_MAX_PAIRS",
    "RESOLVE_MAX_CLUSTER_KEYS",
    "DEEPINFRA_API_KEY",
    "ADJUDICATE_MODEL",
    "ADJUDICATE_MIN_AMOUNT",
    "ADJUDICATE_PROMPT_PATH",
    "ADJUDICATE_BATCH_SIZE",
    "JOIN_CHECK_FIRST_MODEL",
    "JOIN_CHECK_SECOND_MODEL",
    "JOIN_CHECK_THIRD_MODEL",
    "CLOUDFLARE_ZONE_ID",
    "CLOUDFLARE_API_TOKEN",
    "SENTRY_DSN",
    "OTEL_RESOURCE_ATTRIBUTES",
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "KUMA_PUSH_WEEKLY",
    "KUMA_PUSH_PUBLISH",
    "KUMA_PUSH_STATE_MA",
    "OCPF_BULK_URL",
    "OCPF_API_URL",
)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in (*REQUIRED, *OPTIONAL):
        monkeypatch.delenv(name, raising=False)
    for name, value in REQUIRED.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def test_reads_required_values_and_applies_defaults(env: pytest.MonkeyPatch) -> None:
    settings = Settings()  # pyright: ignore[reportCallIssue]

    assert settings.database_url == REQUIRED["DATABASE_URL"]
    assert settings.r2_endpoint == REQUIRED["R2_ENDPOINT"]
    assert settings.r2_secret_access_key.get_secret_value() == "hunter2"
    assert settings.r2_bucket == "fundlens-data"
    assert settings.r2_public_bucket == "fundlens-public"
    assert settings.data_dir == Path("/data/fundlens")
    assert settings.sql_dir == Path("/app/sql")
    assert settings.overrides_path == Path("/app/resolution/overrides.yaml")
    assert settings.duckdb_memory_limit is None
    assert settings.duckdb_max_temp_directory_size == "60GB"
    assert settings.duckdb_threads is None
    assert settings.dataset_copy_workers == 16
    assert settings.ocpf_bulk_url == "https://ocpf2.blob.core.windows.net/downloads/data2"
    assert settings.ocpf_api_url == "https://api.ocpf.us"
    assert settings.log_level == "INFO"
    # Spec §6.4's thresholds, until DIME tunes them.
    assert settings.resolve_match_threshold == 0.9
    assert settings.resolve_cluster_threshold == 0.95
    assert settings.resolve_min_training_keys == 100_000
    assert settings.resolve_em_max_pairs == 2e8
    # Spec §6.8's adjudication: no key in dev, so nothing is sent.
    assert settings.deepinfra_api_key is None
    assert settings.adjudicate_model == "deepseek-ai/DeepSeek-V4-Flash"
    assert settings.adjudicate_min_amount == 50_000
    assert settings.adjudicate_prompt_path == Path("/app/resolution/prompts/adjudicate_v1.md")
    assert settings.adjudicate_batch_size == 10
    # No zone in dev: publish skips the purge.
    assert settings.cloudflare_zone_id is None
    assert settings.cloudflare_api_token is None
    # Telemetry is off until the deploy sets it.
    assert settings.sentry_dsn is None
    assert settings.otel_resource_attributes == ""
    assert settings.otel_exporter_otlp_endpoint is None
    assert settings.kuma_push_weekly is None
    assert settings.kuma_push_publish is None
    assert settings.kuma_push_state_ma is None


def test_the_join_checks_models_are_by_three_developers(env: pytest.MonkeyPatch) -> None:
    settings = Settings()  # pyright: ignore[reportCallIssue]

    assert settings.join_check_second_model == "Qwen/Qwen3-235B-A22B-Instruct-2507"
    # ADR-0017: one developer's blind spot must not be all three's. A model's id is
    # `<developer>/<model>`.
    developers = {
        model.split("/")[0]
        for model in (
            settings.join_check_first_model,
            settings.join_check_second_model,
            settings.join_check_third_model,
        )
    }
    assert len(developers) == 3


def test_secrets_are_not_rendered(env: pytest.MonkeyPatch) -> None:
    env.setenv("KUMA_PUSH_WEEKLY", "https://kuma.example/api/push/s3cr3tTok")
    env.setenv("SENTRY_DSN", "https://dsnK3y@bugsink.example/1")
    env.setenv("CLOUDFLARE_API_TOKEN", "cfPurg3Tok")
    env.setenv("DEEPINFRA_API_KEY", "d1Key")

    settings = Settings()  # pyright: ignore[reportCallIssue]

    assert "hunter2" not in repr(settings)
    assert "s3cr3tTok" not in repr(settings)
    assert "dsnK3y" not in repr(settings)
    assert "cfPurg3Tok" not in repr(settings)
    assert "d1Key" not in repr(settings)


def test_missing_database_url_fails(env: pytest.MonkeyPatch) -> None:
    env.delenv("DATABASE_URL")

    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings()  # pyright: ignore[reportCallIssue]


def test_a_blank_variable_is_unset(env: pytest.MonkeyPatch) -> None:
    # Coolify hands a service a blank entry for a variable it has in its UI but the compose file
    # gives another service (DUCKDB_THREADS reached `api` as '', 2026-10-30): a crash on every
    # command if blank were a value.
    for name in OPTIONAL:
        env.setenv(name, "")

    settings = Settings()  # pyright: ignore[reportCallIssue]

    assert settings.duckdb_threads is None
    assert settings.duckdb_memory_limit is None
    assert settings.r2_bucket == "fundlens-data"
    assert settings.data_dir == Path("/data/fundlens")
    assert settings.cloudflare_zone_id is None
    assert settings.sentry_dsn is None


def test_a_snapshot_copies_at_least_one_object_at_a_time(env: pytest.MonkeyPatch) -> None:
    env.setenv("DATASET_COPY_WORKERS", "0")

    with pytest.raises(ValidationError, match="DATASET_COPY_WORKERS"):
        Settings()  # pyright: ignore[reportCallIssue]
