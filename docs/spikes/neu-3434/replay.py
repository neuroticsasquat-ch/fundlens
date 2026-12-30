"""Steps 1 and 3: re-cluster every cycle's offending components by one rule, check what the rule
guarantees, and keep 2024's keys' clusters.

    replay.py baseline            today's rule: what every candidate is compared with
    replay.py <candidate>         one of `shared.CANDIDATES`

Reads `extract.py`'s file: every other component is one cluster under every rule. The file it
leaves, `variants/<name>.duckdb`, holds `cluster` for all of 2024's keys and no others.
"""

import json
import sys
import time

import shared

# isort: split
from common import VARIANTS, connect, settings, show, start, thresholds

from fundlens.memory import peak_resident_gib
from fundlens.resolve import cluster, model
from fundlens.transform.runner import literal


def main() -> None:
    start()
    [name] = sys.argv[1:]
    if name not in (shared.BASELINE, *shared.CANDIDATES):
        raise SystemExit(f"{name} is not one of {(shared.BASELINE, *shared.CANDIDATES)}")
    # Small batches, for the same reason. What a batch holds changes no result.
    cluster.BATCH_KEYS = 10_000
    if name in shared.ORDERS:
        cluster.recluster_component = shared.in_order(name)
    cap = shared.CAPS.get(name, settings().resolve_max_cluster_keys)
    VARIANTS.mkdir(parents=True, exist_ok=True)
    kept, full = VARIANTS / f"{name}.duckdb", VARIANTS / f"{name}.full.duckdb"
    for path in (kept, full):
        path.unlink(missing_ok=True)
    began = time.perf_counter()
    with connect(full) as con:
        # No output here depends on the order of its rows.
        con.execute("SET preserve_insertion_order = false")
        # The rest of the container is Python's: one component holds nine million vetoed pairs.
        con.execute("SET memory_limit = '2GB'")
        shared.attach_small(con)
        result = cluster.recluster(con, max_keys=cap, cluster_threshold=thresholds().cluster)
        wall, peak = time.perf_counter() - began, peak_resident_gib()
        [(vetoed,)] = con.execute(
            f"SELECT count(*) FROM ({cluster._vetoed_pairs('main.cluster')})",
            {"jw": model.FIRST_NAME_VETO_JW},
        ).fetchall()
        [(over,)] = con.execute(
            "SELECT count(*) FROM"
            " (SELECT 1 FROM main.cluster GROUP BY cluster_id HAVING count(*) > $cap)",
            {"cap": cap},
        ).fetchall()
        con.execute(f"ATTACH {literal(kept)} AS kept")
        con.execute(
            """
            CREATE TABLE kept.cluster AS
            SELECT home.contributor_key AS cluster_id, k.contributor_key
            FROM small.cycle_key AS k
            JOIN main.cluster AS c ON c.contributor_key = k.id
            JOIN small.key AS home ON home.id = c.cluster_id
            UNION ALL
            SELECT cluster_id, contributor_key FROM small.whole
            """
        )
        [(keys, clusters)] = con.execute(
            "SELECT count(*), count(DISTINCT cluster_id) FROM kept.cluster"
        ).fetchall()
    full.unlink()
    values = {
        "rule": name,
        "cap": cap,
        "summary": result.summary(),
        "keys_moved": result.keys_moved,
        "keys_of_2024": keys,
        "clusters_of_2024": clusters,
        "vetoed_pairs_in_a_cluster": vetoed,
        "clusters_over_the_cap": over,
        "largest": result.largest_after,
        "wall_s": round(wall, 1),
        "peak_gib": round(peak, 2),
    }
    (VARIANTS / f"{name}.json").write_text(json.dumps(values, default=str))
    show("replay", values)
    if vetoed or over:
        raise SystemExit("stop: the rule does not guarantee what re-clustering must")


if __name__ == "__main__":
    main()
