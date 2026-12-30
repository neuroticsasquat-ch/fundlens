"""Step 4: the pairs a variant newly joins and newly separates against the baseline, a fresh sample
of each, its labels, and the verdict.

    changed.py draw <variant>     count both sets and store the sample
    changed.py label <variant>    label it, and apply spec §4 step 6's rule
"""

import sys

from common import (
    VARIANTS,
    WORK_FILE,
    Sample,
    SpikePair,
    chance_sql,
    connect,
    load_sample,
    pair_candidate,
    records,
    save_sample,
    settle,
    share,
    show,
    start,
)
from label import MODELS

from fundlens.resolve.join_check import pair_id, wilson
from fundlens.transform.runner import literal

SEED = 2
SIZE = 200
MIN_CHANGED = 1_000


def draw(name: str) -> None:
    population: dict[str, int] = {}
    drawn: list[tuple[str, str, str]] = []
    with connect() as con:
        con.execute(f"ATTACH {literal(WORK_FILE)} AS work (READ_ONLY)")
        for alias, variant in (("base", "baseline"), ("var", name)):
            con.execute(f"ATTACH {literal(VARIANTS / f'{variant}.duckdb')} AS {alias} (READ_ONLY)")
        # Joined: together in the variant, apart in the baseline. Separated: the reverse.
        for group, inside, outside in (("joined", "var", "base"), ("separated", "base", "var")):
            con.execute(
                f"""
                CREATE OR REPLACE TEMP TABLE placed AS
                SELECT i.cluster_id AS unit, o.cluster_id AS other, i.contributor_key
                FROM {inside}.cluster AS i JOIN {outside}.cluster AS o USING (contributor_key)
                WHERE i.cluster_id IN (
                    SELECT i.cluster_id
                    FROM {inside}.cluster AS i JOIN {outside}.cluster AS o USING (contributor_key)
                    GROUP BY i.cluster_id HAVING count(DISTINCT o.cluster_id) > 1
                )
                """
            )
            con.execute(
                """
                CREATE OR REPLACE TEMP TABLE pair AS
                SELECT a.unit, a.contributor_key AS key_a, b.contributor_key AS key_b
                FROM placed AS a
                JOIN placed AS b
                    ON b.unit = a.unit AND b.contributor_key > a.contributor_key
                    AND b.other <> a.other
                """
            )
            [(size, units)] = con.execute(
                "SELECT count(*), count(DISTINCT unit) FROM pair"
            ).fetchall()
            population |= {group: size, f"{group}_clusters": units}
            drawn += [
                (group, a, b)
                for a, b in con.execute(
                    f"""
                    WITH hashed AS (
                        SELECT *, {chance_sql("key_a", "key_b")} AS chance FROM pair
                    ), one AS (
                        SELECT * FROM hashed
                        QUALIFY row_number() OVER (PARTITION BY unit ORDER BY chance, key_a) = 1
                    )
                    SELECT key_a, key_b FROM one ORDER BY chance, key_a LIMIT {SIZE}
                    """,
                    {"seed": SEED},
                ).fetchall()
            ]
        shown = records(con, "work.contributor", (k for _, a, b in drawn for k in (a, b)))
    pairs = tuple(
        SpikePair(id=pair_id(a, [b]), group=group, a=shown[a], b=shown[b]) for group, a, b in drawn
    )
    save_sample(Sample(name=name, seed=SEED, population=population, pairs=pairs))
    show(f"{name} changes", population)


def verdict(changed: int, right: dict[str, tuple[int, int]]) -> str:
    """Spec §4 step 6's rule, fixed before any result."""
    if any(not total for _, total in right.values()):
        return "leave"
    intervals = [wilson(successes, total) for successes, total in right.values()]
    if any(high < 0.5 for _, high in intervals):
        return "drop"
    if all(low > 0.5 for low, _ in intervals) and changed >= MIN_CHANGED:
        return "build"
    return "leave"


def label(name: str) -> None:
    sample = load_sample(name)
    candidates = list({pair.id: pair_candidate(pair) for pair in sample.pairs}.values())
    labels, agreed = settle(candidates, MODELS)
    right: dict[str, tuple[int, int]] = {}
    for group, wanted in (("joined", "same"), ("separated", "different")):
        found = [labels[pair.id] for pair in sample.pairs if pair.group == group]
        right[group] = (sum(label == wanted for label in found), len(found))
        opposite = "different" if wanted == "same" else "same"
        show(
            f"{name}, newly {group}",
            {
                "right": share(*right[group]),
                "wrong": share(sum(label == opposite for label in found), len(found)),
                "unsure": sum(label == "unsure" for label in found),
                "first_two_agreed": sum(
                    pair.id in agreed for pair in sample.pairs if pair.group == group
                ),
            },
        )
    changed = sample.population["joined"] + sample.population["separated"]
    show(f"{name}", {"changed": changed, "verdict": verdict(changed, right)})


def main() -> None:
    start()
    action, name = sys.argv[1:]
    {"draw": draw, "label": label}[action](name)


if __name__ == "__main__":
    main()
