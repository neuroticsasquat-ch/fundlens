"""Step 5: how often adjudication's answers match three labellers that are none of them its model.

    adjudication.py draw                    select today's candidates and store 200
    adjudication.py time <model> …          ask each model about 20 of them, timed
    adjudication.py label <settling model>  ask adjudication's model, label, and apply the rule

Nothing is written to `app.adjudication`, and no verdict there is read.
"""

import sys
from decimal import Decimal

from common import (
    FIRST,
    LIVE,
    LIVE_FILE,
    PREFIX,
    SECOND,
    THIRD,
    ask,
    connect,
    counted,
    data_store,
    labels_store,
    settings,
    settle,
    share,
    show,
    start,
    stored_labels,
)
from pydantic import ConfigDict, TypeAdapter

from fundlens.resolve import adjudicate, overrides
from fundlens.resolve.adjudicate import APPLY_CONFIDENCE, Candidate
from fundlens.resolve.join_check import Label

SEED = 3
SIZE = 100
# Pair candidates scored at a time.
ROUND = 10_000
KEY = f"{PREFIX}sample/adjudication.json"
# An invalid stored sample must not quote a donor's record in its error.
CANDIDATES = TypeAdapter(tuple[Candidate, ...], config=ConfigDict(hide_input_in_errors=True))


def draw() -> None:
    """The sample `adjudicate.select` would give, by its own functions, without its running time.

    Over every cycle its two joins on `cluster_id IN (cluster_a, cluster_b)`, which DuckDB runs as
    nested loops, do not finish. So the pairs are taken in the sample's order, a round at a time,
    until enough of them lie in the band: the same pairs as scoring every one and then sampling.
    """
    config = settings()
    con = connect()
    con.execute(f"ATTACH '{LIVE_FILE}' AS run (READ_ONLY)")
    for table in ("unadjudicated", "contributor"):
        con.execute(f"CREATE VIEW {table} AS FROM run.{table}")
    adjudicate._candidates(
        con,
        min_amount=config.adjudicate_min_amount,
        excluded=overrides.load(config.overrides_path).keys(),
    )
    con.execute("ALTER TABLE held RENAME TO every_held")
    con.execute(
        """
        CREATE TEMP TABLE every_candidate AS
        SELECT *, row_number() OVER (
            PARTITION BY kind ORDER BY md5($seed || chr(10) || fingerprint)
        ) AS place
        FROM candidate
        """,
        {"seed": str(SEED)},
    )
    counts = dict(con.execute("SELECT kind, count(*) FROM candidate GROUP BY kind").fetchall())
    show("before the band", counts)
    saved = adjudicate._saved_model(data_store(), LIVE)

    def only(where: str) -> None:
        """Leave `candidate` and `held` with the candidates `where` picks and their keys."""
        con.execute(f"CREATE OR REPLACE TEMP TABLE candidate AS FROM every_candidate WHERE {where}")
        con.execute(
            """
            CREATE OR REPLACE TEMP TABLE held AS
            FROM every_held WHERE cluster_id IN (
                SELECT cluster_a FROM candidate UNION SELECT cluster_b FROM candidate
            )
            """
        )

    banded: dict[tuple[str, str], float] = {}
    scored = 0
    while len(banded) < SIZE and scored < counts["pair"]:
        only(f"kind = 'pair' AND place > {scored} AND place <= {scored + ROUND}")
        banded |= adjudicate._band_pairs(con, saved)
        scored = min(scored + ROUND, counts["pair"])
        show("round", {"pairs_scored": scored, "in_the_band": len(banded)})
    con.execute(
        "CREATE TEMP TABLE banded AS SELECT unnest($a::VARCHAR[]) AS cluster_a,"
        " unnest($b::VARCHAR[]) AS cluster_b, unnest($p::DOUBLE[]) AS probability",
        {"a": [a for a, _ in banded], "b": [b for _, b in banded], "p": list(banded.values())},
    )
    con.execute(
        f"""
        CREATE TEMP TABLE picked AS
        SELECT c.fingerprint, b.probability
        FROM every_candidate AS c
        LEFT JOIN banded AS b USING (cluster_a, cluster_b)
        WHERE (c.kind = 'cluster' AND c.place <= {SIZE}) OR (c.kind = 'pair'
            AND b.probability IS NOT NULL)
        QUALIFY row_number() OVER (PARTITION BY c.kind ORDER BY c.place) <= {SIZE}
        """
    )
    only("fingerprint IN (SELECT fingerprint FROM picked)")
    con.execute(
        "CREATE TEMP TABLE chosen AS SELECT c.*, p.probability"
        " FROM candidate AS c JOIN picked AS p USING (fingerprint)"
    )
    side_a, side_b = adjudicate._records(con, "A"), adjudicate._records(con, "B")
    drawn = tuple(
        Candidate(
            fingerprint,
            kind,
            Decimal(amount),
            probability,
            tuple(side_a[fingerprint]),
            tuple(side_b[fingerprint]),
        )
        for fingerprint, kind, amount, probability in con.execute(
            "SELECT fingerprint, kind, amount, probability FROM chosen ORDER BY kind, place"
        ).fetchall()
    )
    labels_store().put(KEY, CANDIDATES.dump_json(drawn))
    show(
        "candidates",
        {
            **counts,
            "pairs_scored": scored,
            "in_the_band": share(len(banded), scored),
            "drawn": {k: sum(c.kind == k for c in drawn) for k in ("cluster", "pair")},
        },
    )


def matches(rule: list[tuple[int, int]]) -> str:
    """Spec §4 step 6's rule, fixed before any result."""
    shares = [successes / total if total else 0.0 for successes, total in rule]
    if min(shares) >= 0.9:
        return "build"
    return "drop" if min(shares) < 0.75 else "leave"


def label(settling: str) -> None:
    candidates = CANDIDATES.validate_json(labels_store().get(KEY))
    ask(FIRST, candidates, of=len(candidates))
    labels, agreed = settle(candidates, (SECOND, THIRD, settling))
    show("first two agreed", {"share": share(len(agreed), len(candidates))})
    show("labels", counted(labels.values()))
    answers = stored_labels()
    rule: list[tuple[int, int]] = []
    held: dict[str, int] = {"unsure": 0, "under_the_confidence": 0, "no_verdict": 0}
    confident: dict[str, list[Candidate]] = {"merge": [], "split": []}
    for candidate in candidates:
        answer = answers.get((candidate.fingerprint, FIRST))
        if answer is None:
            held["no_verdict"] += 1
        elif answer.decision == "unsure":
            held["unsure"] += 1
        elif answer.confidence < APPLY_CONFIDENCE:
            held["under_the_confidence"] += 1
        else:
            confident[answer.decision].append(candidate)
    wanted: dict[str, Label] = {"merge": "same", "split": "different"}
    for decision, of in confident.items():
        # Only a pair's merge and a cluster's split change a donor.
        for kind in ("all", "cluster", "pair"):
            these = [c for c in of if kind in ("all", c.kind)]
            right = sum(labels[c.fingerprint] == wanted[decision] for c in these)
            unsure = sum(labels[c.fingerprint] == "unsure" for c in these)
            show(f"{decision}, {kind}", {"match": share(right, len(these)), "unsure": unsure})
            if kind == "all":
                rule.append((right, len(these)))
    show("answers not applied", held)
    show("adjudication", {"verdict": matches(rule)})


def main() -> None:
    start()
    action, *models = sys.argv[1:]
    if action == "draw":
        draw()
    elif action == "time":
        candidates = CANDIDATES.validate_json(labels_store().get(KEY))[:20]
        for model in models:
            show(model, counted(ask(model, candidates, of=len(candidates)).values()))
    else:
        [settling] = models
        label(settling)


if __name__ == "__main__":
    main()
