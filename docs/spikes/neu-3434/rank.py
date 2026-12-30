"""Step 4: every candidate against the replay on NEU-3101's labels, over 2024's keys, and the rank
the spec fixed before any result. Asks no model anything."""

import json

import shared

# isort: split
from attribute import CAUSES_FILE
from common import VARIANTS, WORK_FILE, connect, counted, share, show, start
from compare import joined

from fundlens.resolve.validate import DEFAULT_TOP, score
from fundlens.transform.runner import literal


def against_dime(name: str) -> dict[str, float | None]:
    with connect() as con:
        con.execute(f"ATTACH {literal(WORK_FILE)} AS work (READ_ONLY)")
        con.execute(f"ATTACH {literal(VARIANTS / f'{name}.duckdb')} AS v (READ_ONLY)")
        con.execute(
            "CREATE TEMP TABLE scored AS"
            " SELECT l.contributor_key, c.cluster_id AS donor_id, l.bonica_cid, l.amount"
            " FROM work.labelled AS l JOIN v.cluster AS c USING (contributor_key)"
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
    return {
        "precision": overall.precision,
        "recall": overall.recall,
        "precision_top": top.precision,
        "recall_top": top.recall,
    }


def changes(name: str) -> dict[str, int]:
    """The pairs of 2024 keys `name` newly joins and newly separates, and in how many clusters:
    the candidate's for joins, the replay's for separations."""
    found: dict[str, int] = {}
    with connect() as con:
        for alias, rule in (("base", shared.BASELINE), ("var", name)):
            con.execute(f"ATTACH {literal(VARIANTS / f'{rule}.duckdb')} AS {alias} (READ_ONLY)")
        for group, inside, outside in (("joined", "var", "base"), ("separated", "base", "var")):
            [(pairs, clusters)] = con.execute(
                f"""
                WITH
                    cell AS (
                        SELECT i.cluster_id AS unit, count(*) AS n
                        FROM {inside}.cluster AS i
                        JOIN {outside}.cluster AS o USING (contributor_key)
                        GROUP BY i.cluster_id, o.cluster_id
                    ),
                    unit AS (
                        SELECT (sum(n) ** 2 - sum(n ** 2)) / 2 AS pairs
                        FROM cell GROUP BY unit HAVING count(*) > 1
                    )
                SELECT coalesce(sum(pairs), 0)::BIGINT, count(*) FROM unit
                """
            ).fetchall()
            found |= {group: pairs, f"{group}_clusters": clusters}
    return found


def joins_by_dime(name: str) -> str:
    """Of the pairs `name` newly joins whose keys both carry a reference label, those with one
    label. For context: NEU-3101 found DIME wrong often."""
    with connect() as con:
        con.execute(f"ATTACH {literal(WORK_FILE)} AS work (READ_ONLY)")
        for alias, rule in (("base", shared.BASELINE), ("var", name)):
            con.execute(f"ATTACH {literal(VARIANTS / f'{rule}.duckdb')} AS {alias} (READ_ONLY)")
        # Pairs in a group, less those the replay had together already.
        [(right, joined_pairs)] = con.execute(
            """
            WITH
                cell AS (
                    SELECT v.cluster_id AS unit, b.cluster_id AS was, l.bonica_cid, count(*) AS n
                    FROM work.labelled AS l
                    JOIN var.cluster AS v USING (contributor_key)
                    JOIN base.cluster AS b USING (contributor_key)
                    GROUP BY ALL
                ),
                one AS (
                    SELECT sum(n) ** 2 - sum(n ** 2) AS twice FROM cell GROUP BY unit, bonica_cid
                ),
                was AS (SELECT unit, sum(n) AS n FROM cell GROUP BY unit, was),
                every AS (SELECT sum(n) ** 2 - sum(n ** 2) AS twice FROM was GROUP BY unit)
            SELECT
                (SELECT coalesce(sum(twice), 0) / 2 FROM one)::BIGINT,
                (SELECT coalesce(sum(twice), 0) / 2 FROM every)::BIGINT
            """
        ).fetchall()
    return share(right, joined_pairs)


def main() -> None:
    start()
    pairs, labels = shared.first_sample()
    causes: dict[str, str] = json.loads(CAUSES_FILE.read_text())
    distinct = list({pair.id: pair for pair in pairs}.values())
    replayed = joined(distinct, str(VARIANTS / f"{shared.BASELINE}.duckdb"), "cluster")
    show("baseline, DIME", against_dime(shared.BASELINE))
    # The pairs the replay parts, and those of each joined group it keeps together.
    apart = [p for p in {p.id: p for p in shared.parted(pairs)}.values() if p.id not in replayed]
    third = [p for p in apart if "third key's name" in causes[p.id] and labels[p.id] == "same"]
    kept = {
        group: [p for p in pairs if p.group == group and p.id in replayed]
        for group in ("wrong", "control")
    }
    show("the replay parts", counted(labels[p.id] for p in apart))
    for group, of in kept.items():
        show(f"the replay keeps, {group}", counted(labels[p.id] for p in of))
    scores: dict[str, int] = {}
    for name in shared.CANDIDATES:
        if not (VARIANTS / f"{name}.json").exists():
            continue
        together = joined(distinct, str(VARIANTS / f"{name}.duckdb"), "cluster")
        joins = counted(labels[p.id] for p in apart if p.id in together)
        show(f"{name}, parted pairs joined", joins)
        separated = {
            group: counted(labels[p.id] for p in of if p.id not in together)
            for group, of in kept.items()
        }
        for group, found in separated.items():
            show(f"{name}, {group} separated", found)
        show(
            f"{name}, one person parted by a third key's name",
            {"joined": sum(p.id in together for p in third), "of": len(third)},
        )
        show(
            f"{name}, shares",
            {
                "one_person_parted_pairs_joined": share(
                    joins["same"], sum(labels[p.id] == "same" for p in apart)
                ),
                "two_people_parted_pairs_joined": share(
                    joins["different"], sum(labels[p.id] == "different" for p in apart)
                ),
                "control_separated": share(
                    sum(separated["control"].values()), len(kept["control"])
                ),
                "wrong_separated": share(sum(separated["wrong"].values()), len(kept["wrong"])),
            },
        )
        show(f"{name}, all changes", changes(name))
        show(f"{name}, joins DIME calls one person", {"share": joins_by_dime(name)})
        show(f"{name}, DIME", against_dime(name))
        scores[name] = joins["same"] - joins["different"] - separated["control"]["same"]
        show(f"{name}, score", {"score": scores[name]})
    # A stable sort, so a tie keeps the spec's order.
    ranked = sorted((n for n in scores if scores[n] > 0), key=lambda n: -scores[n])
    show("ranked", {name: scores[name] for name in ranked})


if __name__ == "__main__":
    main()
