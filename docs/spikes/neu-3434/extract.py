"""Step 0's second half: take from the working file's copy what re-clustering can change, once.

Only an offending component (more keys than production's cap, or a vetoed pair) is ever rebuilt, and
a higher cap offends less, so every rule reads the same components: about a tenth of the keys. They
go to `small.duckdb` under `component`, `edge` (the joining edges) and `contributor`, the names
`recluster` reads, with each contributor key replaced by its place in key order: the same order, so
the same ties, at a fraction of the size. `key` maps them back. `whole` holds 2024's keys of every
other component, which is their cluster under every rule.

Components and keys are matched by their MD5 until they are few. (DuckDB's own `hash` gives two of
the 34 million keys one value.) Two keys sharing one would show in the counts, which are checked.
"""

import time

import shared

# isort: split
from common import LIVE_FILE, WORK_FILE, connect, settings, show, start, thresholds

from fundlens.memory import peak_resident_gib
from fundlens.resolve import cluster, model
from fundlens.transform.runner import literal


def main() -> None:
    start()
    shared.SMALL_FILE.unlink(missing_ok=True)
    began = time.perf_counter()

    def lap(what: str) -> None:
        wall = round(time.perf_counter() - began, 1)
        show(what, {"s": wall, "peak_gib": round(peak_resident_gib(), 2)})

    with connect(shared.SMALL_FILE) as con:
        con.execute("SET preserve_insertion_order = false")
        con.execute(f"ATTACH {literal(LIVE_FILE)} AS run (READ_ONLY)")
        con.execute(f"ATTACH {literal(WORK_FILE)} AS work (READ_ONLY)")
        con.execute(
            "CREATE TABLE placed AS SELECT md5_number(cluster_id) AS cluster_id,"
            " md5_number(contributor_key) AS contributor_key FROM run.component"
        )
        con.execute(
            "CREATE TABLE sized AS SELECT cluster_id, count(*) AS n"
            " FROM placed GROUP BY cluster_id HAVING count(*) > 1"
        )
        lap("components sized")
        con.execute(
            """
            CREATE TABLE named AS
            SELECT DISTINCT p.cluster_id, k.first_name, k.first_name_nicknames
            FROM run.contributor AS k
            JOIN (
                SELECT p.* FROM placed AS p SEMI JOIN sized USING (cluster_id)
            ) AS p ON p.contributor_key = md5_number(k.contributor_key)
            WHERE k.first_name IS NOT NULL
            """
        )
        # `_vetoed_pairs` joins components to `contributor`: here each name is its own key.
        con.execute(
            "CREATE TEMP TABLE contributor AS SELECT row_number() OVER () AS contributor_key,"
            " cluster_id AS home, first_name, first_name_nicknames FROM named"
        )
        con.execute(
            "CREATE TEMP VIEW name_component AS"
            " SELECT home AS cluster_id, contributor_key FROM contributor"
        )
        con.execute(
            "CREATE TABLE offending AS SELECT cluster_id FROM sized WHERE n > $cap UNION"
            f" SELECT DISTINCT cluster_id FROM ({cluster._vetoed_pairs('name_component')})",
            {"cap": settings().resolve_max_cluster_keys, "jw": model.FIRST_NAME_VETO_JW},
        )
        con.execute("DROP VIEW name_component")
        con.execute("DROP TABLE temp.contributor")
        lap("offending components found")
        con.execute(
            """
            CREATE TABLE key AS
            SELECT
                lpad((row_number() OVER (ORDER BY contributor_key))::VARCHAR, 8, '0') AS id,
                contributor_key, md5_number(contributor_key) AS hashed, cluster_id AS component
            FROM run.component
            WHERE md5_number(cluster_id) IN (FROM offending)
            """
        )
        con.execute(
            "CREATE TABLE component AS SELECT c.id AS cluster_id, k.id AS contributor_key"
            " FROM key AS k JOIN key AS c ON c.contributor_key = k.component"
        )
        con.execute(
            "CREATE TABLE contributor AS"
            " SELECT key.id AS contributor_key, k.first_name, k.first_name_nicknames"
            " FROM run.contributor AS k JOIN key ON key.hashed = md5_number(k.contributor_key)"
        )
        lap("keys taken")
        con.execute(
            """
            CREATE TABLE edge AS
            SELECT l.id AS contributor_key_l, r.id AS contributor_key_r, e.match_probability
            FROM run.edge AS e
            JOIN key AS l ON l.hashed = md5_number(e.contributor_key_l)
            JOIN key AS r ON r.hashed = md5_number(e.contributor_key_r)
            WHERE e.match_probability >= $threshold AND l.component = r.component
            """,
            {"threshold": thresholds().cluster},
        )
        lap("edges taken")
        con.execute(
            """
            CREATE TABLE whole AS
            SELECT c.cluster_id, c.contributor_key
            FROM run.component AS c
            WHERE md5_number(c.contributor_key) IN
                    (SELECT md5_number(contributor_key) FROM work.contributor)
                AND md5_number(c.cluster_id) NOT IN (FROM offending)
            """
        )
        # 2024's keys among the offending components', so no rule's run reads the work file.
        con.execute(
            "CREATE TABLE cycle_key AS SELECT id, contributor_key FROM key"
            " WHERE hashed IN (SELECT md5_number(contributor_key) FROM work.contributor)"
        )
        [(largest_whole,)] = con.execute(
            "SELECT max(n) FROM sized WHERE cluster_id NOT IN (FROM offending)"
        ).fetchall()
        counts = {
            name: con.execute(f"SELECT count(*) FROM {name}").fetchall()[0][0]
            for name in (
                "placed",
                "offending",
                "key",
                "component",
                "contributor",
                "edge",
                "whole",
                "cycle_key",
                "work.contributor",
            )
        }
        [(distinct,)] = con.execute("SELECT count(DISTINCT cluster_id) FROM component").fetchall()
        for scratch in ("placed", "sized", "named", "offending"):
            con.execute(f"DROP TABLE {scratch}")
        con.execute("CHECKPOINT")
    lap("done")
    show("extract", {**counts, "largest_component_left_whole": largest_whole})
    if (
        not counts["key"] == counts["component"] == counts["contributor"]
        or distinct != counts["offending"]
        or counts["whole"] + counts["cycle_key"] != counts["work.contributor"]
    ):
        raise SystemExit("stop: the extract's counts do not agree")


if __name__ == "__main__":
    main()
