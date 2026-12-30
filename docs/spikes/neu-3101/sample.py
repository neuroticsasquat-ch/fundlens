"""Step 1: draw the first sample, 1,200 pairs of labelled keys, and store it."""

from common import (
    LIVE_FILE,
    WORK_FILE,
    Sample,
    SpikePair,
    chance_sql,
    connect,
    records,
    save_sample,
    show,
    start,
    thresholds,
)

from fundlens.resolve.diagnose import SAMPLE_MAX_KEYS
from fundlens.resolve.join_check import pair_id
from fundlens.resolve.validate import DEFAULT_TOP
from fundlens.transform.runner import literal

SEED = 1
SIZES = {"wrong": 400, "missed_top": 400, "missed_rest": 200, "control": 200}

# `model.BLOCKING_RULES`, over the live working file's records of the two keys.
BLOCKED = """(
    (a.last_name_soundex = b.last_name_soundex AND a.zip3 = b.zip3)
    OR (a.last_name = b.last_name AND a.first_initial = b.first_initial AND a.state = b.state)
    OR (a.employer_norm = b.employer_norm AND a.last_name = b.last_name)
)"""


def main() -> None:
    start()
    with connect() as con:
        con.execute(f"ATTACH {literal(WORK_FILE)} AS work (READ_ONLY)")
        con.execute(f"ATTACH {literal(LIVE_FILE)} AS run (READ_ONLY)")
        con.execute(
            """
            CREATE TEMP TABLE size AS
            SELECT cluster_id, count(*) AS keys FROM work.live_cluster GROUP BY cluster_id
            """
        )
        con.execute(
            f"""
            CREATE TEMP TABLE top AS
            SELECT bonica_cid FROM work.labelled GROUP BY bonica_cid
            ORDER BY sum(amount) DESC, bonica_cid LIMIT {DEFAULT_TOP}
            """
        )
        # Two labelled keys are one row of `labelled` each: a key DIME gives two people is two.
        con.execute(
            """
            CREATE TEMP TABLE pair AS
            SELECT
                CASE WHEN l.bonica_cid = r.bonica_cid THEN 'control' ELSE 'wrong' END AS side,
                l.donor_id AS unit, l.contributor_key AS key_a, r.contributor_key AS key_b,
                size.keys
            FROM work.labelled AS l
            JOIN work.labelled AS r
                ON r.donor_id = l.donor_id AND l.contributor_key < r.contributor_key
            JOIN size ON size.cluster_id = l.donor_id
            UNION ALL
            SELECT
                CASE WHEN l.bonica_cid IN (FROM top) THEN 'missed_top' ELSE 'missed_rest' END,
                l.bonica_cid, l.contributor_key, r.contributor_key, NULL
            FROM work.labelled AS l
            JOIN work.labelled AS r
                ON r.bonica_cid = l.bonica_cid AND l.contributor_key < r.contributor_key
                AND r.donor_id <> l.donor_id
            """
        )
        population = dict(
            con.execute("SELECT side, count(*) FROM pair GROUP BY side ORDER BY side").fetchall()
        )
        [(large,)] = con.execute(
            f"SELECT count(*) FROM pair WHERE side = 'wrong' AND keys > {SAMPLE_MAX_KEYS}"
        ).fetchall()
        population["wrong_over_50_keys"] = large
        con.execute(f"DELETE FROM pair WHERE side = 'wrong' AND keys > {SAMPLE_MAX_KEYS}")
        # In the order of the hash, one pair a cluster (or a reference label): a uniform draw that
        # passes over a cluster already drawn.
        con.execute(
            f"""
            CREATE TEMP TABLE drawn AS
            WITH
                hashed AS (SELECT *, {chance_sql("key_a", "key_b")} AS chance FROM pair),
                one AS (
                    SELECT * FROM hashed
                    QUALIFY row_number() OVER (PARTITION BY side, unit ORDER BY chance, key_a) = 1
                )
            SELECT *, row_number() OVER (PARTITION BY side ORDER BY chance, key_a) AS place
            FROM one
            """,
            {"seed": SEED},
        )
        chosen = [
            row
            for side, size in SIZES.items()
            for row in con.execute(
                "SELECT side, key_a, key_b FROM drawn WHERE side = $side AND place <= $size"
                " ORDER BY place",
                {"side": side, "size": size},
            ).fetchall()
        ]
        con.execute(
            "CREATE TEMP TABLE chosen AS SELECT unnest($a::VARCHAR[]) AS key_a,"
            " unnest($b::VARCHAR[]) AS key_b",
            {
                "a": [a for side, a, _ in chosen if side.startswith("missed")],
                "b": [b for side, _, b in chosen if side.startswith("missed")],
            },
        )
        causes = {
            (key_a, key_b): (cause, one)
            for key_a, key_b, cause, one in con.execute(
                f"""
                SELECT c.key_a, c.key_b,
                    CASE
                        WHEN ua.cluster_id = ub.cluster_id THEN 'split afterwards'
                        WHEN NOT coalesce({BLOCKED}, false) THEN 'never compared'
                        WHEN coalesce(e.match_probability, 0) < $threshold THEN 'scored too low'
                        WHEN pa.cluster_id = pb.cluster_id THEN 'cut in re-clustering'
                        ELSE 'not chained'
                    END,
                    pa.cluster_id = pb.cluster_id
                FROM chosen AS c
                JOIN run.contributor AS a ON a.contributor_key = c.key_a
                JOIN run.contributor AS b ON b.contributor_key = c.key_b
                JOIN run.component AS pa ON pa.contributor_key = c.key_a
                JOIN run.component AS pb ON pb.contributor_key = c.key_b
                JOIN run.unadjudicated AS ua ON ua.contributor_key = c.key_a
                JOIN run.unadjudicated AS ub ON ub.contributor_key = c.key_b
                LEFT JOIN run.edge AS e
                    ON e.contributor_key_l = c.key_a AND e.contributor_key_r = c.key_b
                """,
                {"threshold": thresholds().cluster},
            ).fetchall()
        }
        shown = records(con, "work.contributor", (k for _, a, b in chosen for k in (a, b)))
    pairs = tuple(
        SpikePair(
            id=pair_id(a, [b]),
            group=side,
            cause=causes[a, b][0] if (a, b) in causes else None,
            one_component=causes[a, b][1] if (a, b) in causes else None,
            a=shown[a],
            b=shown[b],
        )
        for side, a, b in chosen
    )
    save_sample(Sample(name="first", seed=SEED, population=population, pairs=pairs))
    show("population", population)
    show("drawn", {side: sum(pair.group == side for pair in pairs) for side in SIZES})
    show("distinct pairs", {"pairs": len({pair.id for pair in pairs})})


if __name__ == "__main__":
    main()
