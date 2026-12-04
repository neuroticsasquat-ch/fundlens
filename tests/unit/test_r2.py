import pytest

from fundlens.r2 import R2, READ_TIMEOUT_SECONDS
from fundlens.settings import Settings

# botocore's own, which a server-side copy into the public bucket outlasted (NEU-2781).
BOTOCORE_READ_TIMEOUT = 60


def test_client_waits_longer_than_botocore_for_a_copy_to_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in {
        "DATABASE_URL": "postgresql://u:p@db:5432/fundlens",
        "R2_ENDPOINT": "http://minio:9000",
        "R2_ACCESS_KEY_ID": "key",
        "R2_SECRET_ACCESS_KEY": "hunter2",
    }.items():
        monkeypatch.setenv(name, value)

    client = R2.from_settings(Settings()).client  # pyright: ignore[reportCallIssue]

    # botocore sets its config's options as attributes at run time; its stubs name none of them.
    assert vars(client.meta.config)["read_timeout"] == READ_TIMEOUT_SECONDS
    assert READ_TIMEOUT_SECONDS > BOTOCORE_READ_TIMEOUT
