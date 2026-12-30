"""Step 3's figures: how each variant treats the first sample's labelled pairs.

Reads the labels `label.py` stored, and asks no model anything.
"""

from common import (
    VARIANTS,
    WORK_FILE,
    SpikePair,
    connect,
    load_sample,
    pair_candidate,
    settle,
    share,
    show,
    start,
)
from label import MODELS
from train import NAMES

from fundlens.transform.runner import literal


def joined(pairs: list[SpikePair], database: str, table: str) -> set[str]:
    """The ids of the pairs whose two keys share a cluster of `table` in the file `database`."""
    with connect() as con:
        con.execute(f"ATTACH {literal(database)} AS v (READ_ONLY)")
        found = dict(
            con.execute(
                f"SELECT contributor_key, cluster_id FROM v.{table}"
                " WHERE contributor_key IN (SELECT unnest($keys::VARCHAR[]))",
                {"keys": [r.contributor_key for pair in pairs for r in (pair.a, pair.b)]},
            ).fetchall()
        )
    return {
        pair.id for pair in pairs if found[pair.a.contributor_key] == found[pair.b.contributor_key]
    }


def main() -> None:
    start()
    pairs = list(load_sample("first").pairs)
    candidates = list({pair.id: pair_candidate(pair) for pair in pairs}.values())
    labels, _ = settle(candidates, MODELS)
    live = joined(pairs, str(WORK_FILE), "live_cluster")
    done = [name for name in NAMES if (VARIANTS / f"{name}.json").exists()]
    clusters = {"live": live} | {
        name: joined(pairs, str(VARIANTS / f"{name}.duckdb"), "cluster") for name in done
    }
    groups = list(dict.fromkeys(pair.group for pair in pairs))
    for name, together in clusters.items():
        for group in groups:
            of = [pair for pair in pairs if pair.group == group]
            same = [pair for pair in of if labels[pair.id] == "same"]
            different = [pair for pair in of if labels[pair.id] == "different"]
            show(
                f"{name}, {group}",
                {
                    "joins": f"{sum(p.id in together for p in of)} of {len(of)}",
                    "of_the_same": f"{sum(p.id in together for p in same)} of {len(same)}",
                    "of_the_different": (
                        f"{sum(p.id in together for p in different)} of {len(different)}"
                    ),
                },
            )
        if name != "live":
            alike = sum((pair.id in together) == (pair.id in live) for pair in pairs)
            show(f"{name} and live treat alike", {"pairs": share(alike, len(pairs))})


if __name__ == "__main__":
    main()
