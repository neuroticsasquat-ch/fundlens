"""Every environment variable fundlens reads, in one place (spec §10.1).

Later tickets add their own settings here (Cloudflare, DeepInfra, telemetry, DuckDB limits)
rather than reading `os.environ` where they are used.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # A blank variable is an unset one: Coolify can hand a service an empty entry for a variable
    # the compose file only gives another service, and '' is no value for an int or a path.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str = Field(..., alias="DATABASE_URL")

    # R2 in prod, MinIO in dev and CI: the same S3 client, pointed at a different endpoint.
    r2_endpoint: str = Field(..., alias="R2_ENDPOINT")
    r2_access_key_id: str = Field(..., alias="R2_ACCESS_KEY_ID")
    r2_secret_access_key: SecretStr = Field(..., alias="R2_SECRET_ACCESS_KEY")
    r2_bucket: str = Field(default="fundlens-data", alias="R2_BUCKET")
    r2_public_bucket: str = Field(default="fundlens-public", alias="R2_PUBLIC_BUCKET")

    # Root of the local cache volumes (bronze/, silver/, scratch/, resolution/; spec §3.4).
    data_dir: Path = Field(default=Path("/data/fundlens"), alias="DATA_DIR")

    # The SQL the pipeline runs (spec §3.1): the repo's `sql/`, which the image copies to /app.
    sql_dir: Path = Field(default=Path("/app/sql"), alias="SQL_DIR")

    # The manual merges and splits `fundlens resolve` applies (spec §6.5, ADR-0005): the repo's
    # `resolution/overrides.yaml`, which the image copies to /app.
    overrides_path: Path = Field(
        default=Path("/app/resolution/overrides.yaml"), alias="OVERRIDES_PATH"
    )

    # The documentation `fundlens dataset --snapshot` publishes at `v1/` beside the snapshots
    # (spec §9): the repo's `docs/dataset/`, which the image copies to /app.
    dataset_docs_dir: Path = Field(default=Path("/app/docs/dataset"), alias="DATASET_DOCS_DIR")
    # How many objects a dataset snapshot hashes and copies at once, in each of its two passes
    # (NEU-2067). One at a time, the first full snapshot took 3h41m; the right number is the one
    # the prod re-time (docs/runbooks/dataset-launch.md) settles on.
    dataset_copy_workers: int = Field(default=16, ge=1, alias="DATASET_COPY_WORKERS")

    # DuckDB's limits in transform (spec §3.2, §3.4). The memory limit and thread count are set
    # on the worker alone (docker-compose.worker.yml), so the API's in-process DuckDB
    # never inherits them; unset, DuckDB picks its own. Spill under `scratch/` stops at 60 GB
    # unless set; the worker sets its own.
    duckdb_memory_limit: str | None = Field(default=None, alias="DUCKDB_MEMORY_LIMIT")
    duckdb_max_temp_directory_size: str = Field(
        default="60GB", alias="DUCKDB_MAX_TEMP_DIRECTORY_SIZE"
    )
    duckdb_threads: int | None = Field(default=None, alias="DUCKDB_THREADS")

    # Resolution (spec §6.3–§6.4). A predicted pair below the match threshold is never written;
    # pairs at or above the cluster threshold join their contributor keys into one cluster.
    # Both are tuned against DIME (spec §6.9, §13).
    resolve_match_threshold: float = Field(default=0.9, alias="RESOLVE_MATCH_THRESHOLD")
    resolve_cluster_threshold: float = Field(default=0.95, alias="RESOLVE_CLUSTER_THRESHOLD")
    # The state threshold a trial runs with (state foundation spec §8, ADR-0017): what a state's
    # contributor key needs to join a donor, instead of the cluster threshold. Unset, it is the one
    # the state's joins passed at, else the cluster threshold. Raised if a labelled sample of a
    # state's joins falls short. Only a trial reads it: a state is resolved at its own
    # `State.join_threshold`, and federal clusters read neither.
    resolve_state_threshold: float | None = Field(
        default=None, gt=0, le=1, alias="RESOLVE_STATE_THRESHOLD"
    )
    # The cluster cap (NEU-2122, ADR-0010): re-clustering leaves no cluster of more keys than
    # this. Tuned against DIME by `fundlens recluster` (docs/runbooks/refreshing-dime.md §8).
    resolve_max_cluster_keys: int = Field(default=200, ge=2, alias="RESOLVE_MAX_CLUSTER_KEYS")
    # The fewest contributor keys `resolve --full` estimates u and m from (`resolve.model.train`);
    # below it the model keeps its prior parameters. Real cycles hold millions of keys.
    resolve_min_training_keys: int = Field(default=100_000, alias="RESOLVE_MIN_TRAINING_KEYS")
    # The most pairs each of training's EM sessions estimates m from (`resolve.model.train`,
    # NEU-2333); a blocking rule that makes more is sampled down to about this many. Every cycle's
    # soundex and ZIP3 pairs, 2.6 billion, needed 190 GB of disk at once.
    resolve_em_max_pairs: float = Field(default=2e8, gt=0, alias="RESOLVE_EM_MAX_PAIRS")

    # Adjudication (spec §6.8): which ambiguous clusters a model is asked about, which model, and
    # with which prompt. The prompt's file stem is its version (`adjudicate_v1`), recorded with
    # every verdict. Time a model before changing it. The key is unset in dev and CI, where only
    # `adjudicate --dry-run` runs; secret because it is billed.
    deepinfra_api_key: SecretStr | None = Field(default=None, alias="DEEPINFRA_API_KEY")
    adjudicate_model: str = Field(default="deepseek-ai/DeepSeek-V4-Flash", alias="ADJUDICATE_MODEL")
    adjudicate_min_amount: int = Field(default=50_000, ge=0, alias="ADJUDICATE_MIN_AMOUNT")
    adjudicate_prompt_path: Path = Field(
        default=Path("/app/resolution/prompts/adjudicate_v1.md"), alias="ADJUDICATE_PROMPT_PATH"
    )
    # Requests in flight at once; each batch's verdicts are written as it returns.
    adjudicate_batch_size: int = Field(default=10, ge=1, alias="ADJUDICATE_BATCH_SIZE")

    # The join check's three labellers (state foundation spec §8, ADR-0017), asked with
    # adjudication's prompt: the first two label every pair, the third settles what they do not
    # agree on. By three developers, so that one's blind spot is not all three's.
    join_check_first_model: str = Field(
        default="deepseek-ai/DeepSeek-V4-Flash", alias="JOIN_CHECK_FIRST_MODEL"
    )
    join_check_second_model: str = Field(
        default="Qwen/Qwen3-235B-A22B-Instruct-2507", alias="JOIN_CHECK_SECOND_MODEL"
    )
    join_check_third_model: str = Field(default="zai-org/GLM-5.3", alias="JOIN_CHECK_THIRD_MODEL")

    # Where FEC publishes its bulk files (spec §4); a fake server's address in the tests.
    fec_bulk_url: str = Field(
        default="https://www.fec.gov/files/bulk-downloads", alias="FEC_BULK_URL"
    )

    # The public bucket behind FEC's daily archives (`fec.files.ARCHIVES`), listed and read by
    # key: `www.fec.gov` answered 0-byte bodies for 915 day zips under load (NEU-2181, Q1). A fake
    # server's address in the tests.
    fec_archive_url: str = Field(
        default="https://cg-519a459a-0ea3-42c2-b7bc-fa1143481f74.s3-us-gov-west-1.amazonaws.com",
        alias="FEC_ARCHIVE_URL",
    )

    # Where FEC serves a paper filing by its file number, `<url>/paper/posted/<FILE_NUM>.fec`
    # (`fec.paper`, NEU-3157). A fake server's address in the tests.
    fec_docquery_url: str = Field(default="https://docquery.fec.gov", alias="FEC_DOCQUERY_URL")

    # Where Massachusetts' regulator publishes its bulk zips, and its website's own API (state
    # foundation spec §4). A fake server's address in the tests.
    ocpf_bulk_url: str = Field(
        default="https://ocpf2.blob.core.windows.net/downloads/data2", alias="OCPF_BULK_URL"
    )
    ocpf_api_url: str = Field(default="https://api.ocpf.us", alias="OCPF_API_URL")

    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Zone purge at publish (spec §5.5, §10.2). Both unset in dev and CI, where there is no zone
    # and `publish` skips the purge. The token is the purge-only `fundlens-purge` token of
    # docs/runbooks/cloudflare-setup.md; secret because it clears the whole edge cache.
    cloudflare_zone_id: str | None = Field(default=None, alias="CLOUDFLARE_ZONE_ID")
    cloudflare_api_token: SecretStr | None = Field(default=None, alias="CLOUDFLARE_API_TOKEN")

    # Origins the API's CORS headers allow (spec §7.2): the SPA in prod, plus its local servers
    # in dev. A JSON list in the environment; the first is the one a request without an
    # `Origin` is answered for (`api.cors`).
    cors_origins: list[str] = Field(default=["https://fundlens.org"], alias="CORS_ORIGINS")

    # Telemetry (spec §10.3). All unset in dev and CI, where Sentry stays off and every Kuma push
    # is a no-op.
    # Secret because its key is what Bugsink accepts events on.
    sentry_dsn: SecretStr | None = Field(default=None, alias="SENTRY_DSN")
    # OTel reads these itself inside `opentelemetry-instrument`; they are read here only so
    # Sentry can report the same release and environment (`telemetry.resolve_telemetry`).
    otel_resource_attributes: str = Field(default="", alias="OTEL_RESOURCE_ATTRIBUTES")
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None, alias="OTEL_EXPORTER_OTLP_ENDPOINT"
    )
    # One Uptime Kuma push monitor per job family, a state's weekly build among them. Secret
    # because the token in the URL is the monitor's only credential (see
    # `logging.redact_push_token`).
    kuma_push_weekly: SecretStr | None = Field(default=None, alias="KUMA_PUSH_WEEKLY")
    kuma_push_publish: SecretStr | None = Field(default=None, alias="KUMA_PUSH_PUBLISH")
    kuma_push_state_ma: SecretStr | None = Field(default=None, alias="KUMA_PUSH_STATE_MA")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]
