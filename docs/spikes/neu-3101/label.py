"""Step 2: label a stored sample, and count the labels by group.

    label.py time <sample> [<model> …]   ask each model about 20 of its pairs, timed
    label.py <sample>                    label every pair, then count

A pair labelled the same person in `wrong`, or different people in `missed_*`, is DIME's error.
"""

import sys

from common import (
    FIRST,
    SECOND,
    THIRD,
    Sample,
    ask,
    counted,
    load_sample,
    pair_candidate,
    settle,
    share,
    show,
    start,
)

from fundlens.resolve.join_check import Label

TIMED = 20
MODELS = (FIRST, SECOND, THIRD)


def report(sample: Sample, labels: dict[str, Label], agreed: set[str]) -> None:
    for group in dict.fromkeys(pair.group for pair in sample.pairs):
        pairs = [pair for pair in sample.pairs if pair.group == group]
        found = counted(labels[pair.id] for pair in pairs)
        show(
            group,
            {
                "pairs": len(pairs),
                "first_two_agreed": share(sum(p.id in agreed for p in pairs), len(pairs)),
                "same": share(found["same"], len(pairs)),
                "different": share(found["different"], len(pairs)),
                "unsure": share(found["unsure"], len(pairs)),
            },
        )
        for cause in sorted({pair.cause for pair in pairs if pair.cause}):
            of = [pair for pair in pairs if pair.cause == cause]
            found = counted(labels[pair.id] for pair in of)
            show(
                f"  {group}, {cause}",
                {
                    "pairs": len(of),
                    "in_one_component": sum(bool(pair.one_component) for pair in of),
                    "same": share(found["same"], len(of)),
                    "different": share(found["different"], len(of)),
                    "unsure": found["unsure"],
                },
            )
    show(
        "first two agreed, all groups",
        {"share": share(sum(p.id in agreed for p in sample.pairs), len(sample.pairs))},
    )


def main() -> None:
    start()
    timing = sys.argv[1] == "time"
    sample = load_sample(sys.argv[2 if timing else 1])
    # Of a pair drawn in two groups, one question.
    candidates = list({pair.id: pair_candidate(pair) for pair in sample.pairs}.values())
    if timing:
        for model in sys.argv[3:] or MODELS:
            show(model, counted(ask(model, candidates[:TIMED], of=TIMED).values()))
        return
    labels, agreed = settle(candidates, MODELS)
    report(sample, labels, agreed)


if __name__ == "__main__":
    main()
