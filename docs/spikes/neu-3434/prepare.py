"""Step 0: check the tokens and the working file's copy, and build `work.duckdb`, as NEU-3101's
`fetch.py` does, writing its access check under this ticket's own prefix."""

import shared  # noqa: F401  (puts NEU-3101's scripts on the path)

# isort: split
import fetch
from botocore.exceptions import ClientError
from common import data_store, labels_store, show

from fundlens import paths

PROBE = f"{shared.PREFIX}access"


def check_tokens() -> None:
    """Each token reaches its own bucket alone, and the data one cannot write."""
    data, labels = data_store(), labels_store()
    data.list_dirs(paths.MARKERS_PREFIX)
    labels.put(PROBE, b"ok")
    labels.delete_keys([PROBE])
    for name, act in {
        "the data token writes to fundlens-labels": lambda: data.client.put_object(
            Bucket=labels.bucket, Key=PROBE, Body=b""
        ),
        "the data token writes to fundlens-data": lambda: data.client.put_object(
            Bucket=data.bucket, Key=PROBE, Body=b""
        ),
        "the labels token reads fundlens-data": lambda: labels.client.list_objects_v2(
            Bucket=data.bucket, MaxKeys=1
        ),
    }.items():
        try:
            act()
        except ClientError as exc:
            show("refused, as it should be", {name: exc.response["Error"]["Code"]})
        else:
            raise SystemExit(f"stop: {name}")


if __name__ == "__main__":
    fetch.check_tokens = check_tokens
    fetch.main()
