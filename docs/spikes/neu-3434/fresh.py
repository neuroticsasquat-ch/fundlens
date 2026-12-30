"""Step 5: the winner's fresh sample, its labels, and the pass rule the spec fixed before a result.

fresh.py draw <candidate>             200 newly joined and 200 newly separated pairs, seed 4
fresh.py time <candidate> [<model>…]  ask each model about 20 of them, timed
fresh.py label <candidate>            label them all, and apply the pass rule
"""

import sys

import shared

# isort: split
import changed
from common import ask, counted, pair_candidate, settle, share, show, start
from label import MODELS, TIMED

from fundlens.resolve.join_check import wilson

SEED = 4
MIN_JOINED = 1_000
MIN_SEPARATED = 1_000
JOINS_RIGHT, JOINS_RIGHT_LOW = 0.90, 0.85


def draw(name: str) -> None:
    changed.SEED = SEED
    changed.save_sample = shared.save_sample
    changed.draw(name)
    sample = shared.load_fresh(name)
    show("drawn", {g: sum(p.group == g for p in sample.pairs) for g in ("joined", "separated")})


def label(name: str) -> None:
    sample = shared.load_fresh(name)
    candidates = list({pair.id: pair_candidate(pair) for pair in sample.pairs}.values())
    labels, agreed = settle(candidates, MODELS)
    found = {}
    for group, right in (("joined", "same"), ("separated", "different")):
        of = [pair.id for pair in sample.pairs if pair.group == group]
        found[group] = counted(labels[pair] for pair in of)
        show(
            f"{name}, newly {group}",
            {
                "right": share(found[group][right], len(of)),
                **{k: share(n, len(of)) for k, n in found[group].items()},
                "first_two_agreed": share(sum(pair in agreed for pair in of), len(of)),
            },
        )
    joins, drawn = found["joined"]["same"], sum(found["joined"].values())
    separations = found["separated"]
    rule = {
        "joins": bool(drawn)
        and joins / drawn >= JOINS_RIGHT
        and wilson(joins, drawn)[0] >= JOINS_RIGHT_LOW,
        "separations": separations["different"] > separations["same"]
        or sample.population["separated"] < MIN_SEPARATED,
        "enough_joined": sample.population["joined"] >= MIN_JOINED,
    }
    show(f"{name}, pass rule", {**rule, "passes": all(rule.values())})


def main() -> None:
    start()
    action, name, *models = sys.argv[1:]
    if action == "time":
        pairs = shared.load_fresh(name).pairs
        candidates = list({pair.id: pair_candidate(pair) for pair in pairs}.values())[:TIMED]
        for model in models or MODELS:
            show(model, counted(ask(model, candidates, of=TIMED).values()))
        return
    {"draw": draw, "label": label}[action](name)


if __name__ == "__main__":
    main()
