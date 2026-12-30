"""The document's counts that no step's script prints: what re-clustering parted, how far the
variants' fresh samples overlap, and what training learned of middle names. Counts alone."""

import json
from collections import Counter

from common import VARIANTS, counted, load_sample, pair_candidate, settle, share, show, start
from label import MODELS

from fundlens.resolve.join_check import Label


def first_name(contributor_key: str) -> str:
    """The first name of a key's `LAST, FIRST MIDDLE` part."""
    return contributor_key.split("|")[0].partition(", ")[2].partition(" ")[0]


def main() -> None:
    start()
    missed = [pair for pair in load_sample("first").pairs if pair.group.startswith("missed")]
    labels, _ = settle(
        list({pair.id: pair_candidate(pair) for pair in missed}.values()),
        MODELS,
    )
    parted: list[Label] = [labels[pair.id] for pair in missed if pair.one_component]
    show("missed pairs in one component", {"pairs": len(parted), **counted(parted)})
    show("of them one person", {"share": share(parted.count("same"), len(parted))})
    cut = [pair for pair in missed if pair.cause == "cut in re-clustering"]
    same_first = sum(
        first_name(pair.a.contributor_key) == first_name(pair.b.contributor_key) for pair in cut
    )
    show("cut directly", {"pairs": len(cut), "with_one_first_name": same_first})

    ids = {
        name: {(pair.group, pair.id) for pair in load_sample(name).pairs}
        for name in ("frequency", "both")
    }
    shared = Counter(group for group, _ in ids["frequency"] & ids["both"])
    show("pairs in both's sample and frequency's", dict(sorted(shared.items())))

    saved = json.loads((VARIANTS / "middle.model.json").read_text())
    [middle] = [c for c in saved["comparisons"] if c["output_column_name"] == "middle_name"]
    learned = {
        level["label_for_charts"]: round(level["m_probability"], 3)
        for level in middle["comparison_levels"]
        if not level.get("is_null_level")
    }
    show("middle names of one person's pairs of keys", learned)


if __name__ == "__main__":
    main()
