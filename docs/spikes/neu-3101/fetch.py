"""Step 0: copy what the spike reads from `fundlens-data`, and build `work.duckdb` from it.

The live working file's copy is already at `common.LIVE_FILE`, streamed from the worker (the
document's § How to re-run).
Reads `fundlens-data` by a token that can only read, and checks that it can.
"""

import duckdb
from botocore.exceptions import ClientError
from common import (
    CYCLE,
    DATA,
    LIVE_FILE,
    LIVE_MODEL,
    SCRATCH,
    WORK_FILE,
    connect,
    data_store,
    labels_store,
    show,
    start,
)

from fundlens import paths
from fundlens.resolve import model, runner
from fundlens.resolve.validate import label, newest_resolved
from fundlens.transform.runner import literal

TABLES = {"contributor", "edge", "component", "cluster", "unadjudicated"}


def check_tokens() -> None:
    """Each token reaches its own bucket alone, and the data one cannot write."""
    data, labels = data_store(), labels_store()
    data.list_dirs(paths.MARKERS_PREFIX)
    labels.put("spike=neu-3101/access", b"ok")
    labels.delete_keys(["spike=neu-3101/access"])
    for name, act in {
        "the data token writes to fundlens-labels": lambda: data.client.put_object(
            Bucket=labels.bucket, Key="spike=neu-3101/access", Body=b""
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


def main() -> None:
    start()
    check_tokens()
    store = data_store()
    live = model.live_version(store)
    if live != LIVE_MODEL:
        raise SystemExit(f"the live model is {live}, not {LIVE_MODEL}")
    with duckdb.connect(LIVE_FILE, read_only=True) as con:
        tables = {t for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
        [(stamp,)] = con.execute("SELECT model_version FROM resolved_with").fetchall()
        if not tables >= TABLES or stamp != live:
            raise SystemExit(f"the working file's copy holds {tables}, resolved with {stamp}")
    build = newest_resolved(store, CYCLE)
    if build is None:
        raise SystemExit("no resolved build of 2024")
    show("inputs", {"live_model": live, "build": build})
    store.download_to(
        paths.resolution_model(live), paths.local_path(DATA, paths.resolution_model(live))
    )
    WORK_FILE.unlink(missing_ok=True)
    work = SCRATCH / "label"
    work.mkdir(parents=True, exist_ok=True)
    with connect(WORK_FILE) as con:
        model.register(con)
        partition = runner._local_partition(store, CYCLE, build, data_dir=DATA)
        keys = runner._load_contributors(con, [partition])
        rows, matched = label(
            con,
            store,
            cycle=CYCLE,
            build_id=build,
            data_dir=DATA,
            work=work,
            clusters=LIVE_FILE,
        )
        for table in ("silver", "bronze", "dime", "fec", "matched"):
            con.execute(f"DROP TABLE {table}")
        con.execute(f"ATTACH {literal(LIVE_FILE)} AS run (READ_ONLY)")
        con.execute(
            "CREATE TABLE live_cluster AS SELECT cluster_id, contributor_key FROM run.cluster"
            " WHERE contributor_key IN (SELECT contributor_key FROM contributor)"
        )
        [(clustered,)] = con.execute("SELECT count(*) FROM live_cluster").fetchall()
        con.execute("DETACH run")
        [(labelled,)] = con.execute("SELECT count(*) FROM labelled").fetchall()
    show(
        "work file",
        {
            "contributor_keys": keys,
            "in_a_live_cluster": clustered,
            "contributions": rows,
            "matched": matched,
            "labelled_keys": labelled,
        },
    )


if __name__ == "__main__":
    main()
