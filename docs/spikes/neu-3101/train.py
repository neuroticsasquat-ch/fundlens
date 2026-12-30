"""Step 3: train one variant on 2024's keys alone, and cluster and re-cluster them, in a working
file of its own.

    train.py baseline|middle|frequency|both

The same as `resolve --full` up to its overrides, and never through it: it would write the
crosswalk, silver and a model to R2. Then DIME's precision and recall, for context only.
"""

import json
import shutil
import sys
import time

import splink.comparison_level_library as cll
import splink.comparison_library as cl
from common import (
    VARIANTS,
    WORK_FILE,
    connect,
    settings,
    show,
    start,
    thresholds,
)
from splink import DuckDBAPI, SettingsCreator

from fundlens.memory import peak_resident_gib
from fundlens.resolve import model
from fundlens.resolve.cluster import cluster, recluster
from fundlens.resolve.validate import DEFAULT_TOP, score
from fundlens.transform.runner import literal

NAMES = ("baseline", "middle", "frequency", "both")

# The contributor key's name part is `LAST, FIRST MIDDLE` (`normalize.Name.norm`): what follows the
# first name is the middle one.
MIDDLE_NAME = """
    CASE
        WHEN first_name IS NOT NULL AND last_name IS NOT NULL
            AND starts_with(
                split_part(contributor_key, '|', 1), last_name || ', ' || first_name || ' '
            )
        THEN nullif(
            substr(split_part(contributor_key, '|', 1), len(last_name) + len(first_name) + 4), ''
        )
    END
"""


def middle_name() -> cl.CustomComparison:
    return cl.CustomComparison(
        output_column_name="middle_name",
        comparison_levels=[
            cll.NullLevel("middle_name"),
            cll.ExactMatchLevel("middle_name").configure(m_probability=0.7, u_probability=0.05),
            # 'A' for 'ALLEN'.
            cll.CustomLevel(
                model.initial_pair_sql("middle_name_l", "middle_name_r"),
                label_for_charts="initial",
            ).configure(m_probability=0.25, u_probability=0.05),
            cll.ElseLevel().configure(m_probability=0.05, u_probability=0.9),
        ],
    )


def variant_settings(name: str) -> SettingsCreator:
    """`model.settings()` with the variant's one change; the baseline's is `main`'s own."""
    made = model.settings()
    if name in ("middle", "both"):
        made.comparisons = [*made.comparisons, middle_name()]
    if name in ("frequency", "both"):
        # Splink's term-frequency adjustment, on the exact level of each name: an agreement counts
        # for more the fewer 2024 keys carry the name.
        first, last = made.comparisons[:2]
        for comparison, column in ((first, "first_name"), (last, "last_name")):
            comparison.create_comparison_levels()[1].configure(tf_adjustment_column=column)
    return made


def main() -> None:
    start()
    [name] = sys.argv[1:]
    if name not in NAMES:
        raise SystemExit(f"{name} is not one of {NAMES}")
    config, limits = settings(), thresholds()
    VARIANTS.mkdir(parents=True, exist_ok=True)
    path = VARIANTS / f"{name}.duckdb"
    path.unlink(missing_ok=True)
    times: dict[str, float] = {}
    began = clock = time.perf_counter()

    def lap(phase: str) -> None:
        nonlocal clock
        times[phase] = round(time.perf_counter() - clock, 1)
        clock = time.perf_counter()
        show(f"{name} {phase}", {"s": times[phase], "peak_gib": round(peak_resident_gib(), 2)})

    with connect(path) as con:
        model.register(con)
        con.execute(f"ATTACH {literal(WORK_FILE)} AS work (READ_ONLY)")
        middle = f", {MIDDLE_NAME} AS middle_name" if name in ("middle", "both") else ""
        con.execute(f"CREATE TABLE contributor AS SELECT *{middle} FROM work.contributor")
        [(keys, middles)] = con.execute(
            f"SELECT count(*), count({MIDDLE_NAME}) FROM contributor"
        ).fetchall()
        lap("load")
        db_api = DuckDBAPI(con)
        linker = model.linker(db_api, "contributor", variant_settings(name))
        trained = model.train(
            linker,
            db_api,
            keys=keys,
            min_training_keys=config.resolve_min_training_keys,
            em_max_pairs=config.resolve_em_max_pairs,
        )
        linker.misc.save_model_to_json(str(VARIANTS / f"{name}.model.json"), overwrite=True)
        lap("train")
        cluster(linker, con, match_threshold=limits.match, cluster_threshold=limits.cluster)
        model.drop_scratch(db_api, model.PREDICTION_SCRATCH)
        lap("cluster")
        reclustered = recluster(
            con, max_keys=config.resolve_max_cluster_keys, cluster_threshold=limits.cluster
        )
        linker.table_management.delete_tables_created_by_splink_from_db()
        lap("recluster")
        con.execute(
            """
            CREATE TEMP TABLE scored AS
            SELECT l.contributor_key, c.cluster_id AS donor_id, l.bonica_cid, l.amount
            FROM work.labelled AS l JOIN cluster AS c USING (contributor_key)
            """
        )
        con.execute(
            f"""
            CREATE TEMP TABLE scored_top AS
            SELECT * FROM scored WHERE bonica_cid IN (
                SELECT bonica_cid FROM scored GROUP BY bonica_cid
                ORDER BY sum(amount) DESC, bonica_cid LIMIT {DEFAULT_TOP}
            )
            """
        )
        overall, top = score(con, "scored"), score(con, "scored_top")
        [(edges,)] = con.execute("SELECT count(*) FROM edge").fetchall()
        [(clusters,)] = con.execute("SELECT count(DISTINCT cluster_id) FROM cluster").fetchall()
        lap("score")
    shutil.rmtree(path.with_suffix(".duckdb.tmp"), ignore_errors=True)
    result = {
        "variant": name,
        "trained": trained,
        "keys": keys,
        "keys_with_a_middle_name": middles,
        "edges": edges,
        "clusters": clusters,
        "reclustered": reclustered.summary(),
        "precision": overall.precision,
        "recall": overall.recall,
        "precision_top": top.precision,
        "recall_top": top.recall,
        "wall_s": round(time.perf_counter() - began, 1),
        "phase_s": times,
        "peak_gib": round(peak_resident_gib(), 2),
    }
    (VARIANTS / f"{name}.json").write_text(json.dumps(result))
    show("result", result)


if __name__ == "__main__":
    main()
