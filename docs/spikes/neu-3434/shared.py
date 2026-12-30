"""What NEU-3434's scripts share, over NEU-3101's `common`: the candidate rules, the parted pairs
and where the new samples go. Spec: docs/specs/NEU-3434-recluster-cuts.md.

As in NEU-3101, every sample and label names private individuals: they stay in the private bucket
and on the spike's volume, and the scripts print counts alone.
"""

import sys
from collections.abc import Callable, Iterable, Mapping, Set
from functools import partial
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "neu-3101"))

import common
import duckdb
from common import (
    ROOT,
    Sample,
    SpikePair,
    labels_store,
    load_sample,
    pair_candidate,
    settle,
)
from label import MODELS

from fundlens.resolve.cluster import recluster_component
from fundlens.resolve.join_check import Label
from fundlens.transform.runner import Limits, literal

PREFIX = "spike=neu-3434/"
# What `extract.py` takes from the working file's copy.
SMALL_FILE = ROOT / "small.duckdb"
# Under this ticket's 8 GB container. Other projects run on the same machine.
common.LIMITS = Limits(memory_limit="5GB", max_temp_directory_size="60GB", threads=2)

type Members = Mapping[str, str | None]
type Edge = tuple[str, str, float]


def bridge(name: str | None) -> bool:
    """A bridge key's first name: missing, or a single letter."""
    return name is None or len(name) == 1


def _same(members: Members, edge: Edge) -> bool:
    return members[edge[0]] is not None and members[edge[0]] == members[edge[1]]


def _bridged(members: Members, edge: Edge) -> bool:
    return bridge(members[edge[0]]) or bridge(members[edge[1]])


def _strength(members: Members, edge: Edge) -> float:
    return -edge[2]


# Spec §4 step 3's orders: what comes before the two keys, the weightiest first.
ORDERS: dict[str, tuple[Callable[[Members, Edge], float], ...]] = {
    "same_name_first": (_strength, lambda m, e: not _same(m, e)),
    "same_name_before_all": (lambda m, e: not _same(m, e), _strength),
    "bridges_last": (_bridged, _strength),
    "both_orders": (lambda m, e: 2 if _bridged(m, e) else int(not _same(m, e)), _strength),
}
CAPS = {"cap_500": 500, "cap_1000": 1_000}
# The order the spec lists them in, which settles a tied rank.
CANDIDATES = (*ORDERS, *CAPS)
BASELINE = "baseline"


def in_order(name: str) -> Callable[..., dict[str, str]]:
    """`recluster_component` taking its edges in the order `name`: the same function, given each
    edge's place in that order for its strength."""
    ranks = ORDERS[name]

    def variant(
        members: Members,
        edges: Iterable[Edge],
        vetoed: Set[frozenset[str]],
        max_keys: int,
        fixed: Mapping[str, str] | None = None,
    ) -> dict[str, str]:
        # A stable sort for each part, the lightest first: a tuple for each of the largest
        # component's millions of edges would not fit in memory.
        ordered = sorted(edges, key=lambda e: e[1])
        ordered.sort(key=lambda e: e[0])
        for rank in reversed(ranks):
            ordered.sort(key=partial(rank, members))
        placed = ((left, right, -float(at)) for at, (left, right, _) in enumerate(ordered))
        return recluster_component(members, placed, vetoed, max_keys, fixed)

    return variant


def attach_small(con: duckdb.DuckDBPyConnection) -> None:
    """`extract.py`'s tables, under the names `cluster` reads."""
    con.execute(f"ATTACH {literal(SMALL_FILE)} AS small (READ_ONLY)")
    for table in ("component", "edge", "contributor"):
        con.execute(f"CREATE TEMP VIEW {table} AS FROM small.{table}")


def first_sample() -> tuple[list[SpikePair], dict[str, Label]]:
    """NEU-3101's first sample and its stored labels, by pair id. Asks no model anything."""
    pairs = list(load_sample("first").pairs)
    labels, _ = settle(list({p.id: pair_candidate(p) for p in pairs}.values()), MODELS)
    return pairs, labels


def parted(pairs: Iterable[SpikePair]) -> list[SpikePair]:
    """The missed pairs re-clustering left in different clusters of one component."""
    return [pair for pair in pairs if pair.group.startswith("missed") and pair.one_component]


def direct(pair: SpikePair) -> bool:
    """Linkage matched the two keys themselves: an edge between them was refused."""
    return pair.cause == "cut in re-clustering"


def sample_key(name: str) -> str:
    return f"{PREFIX}sample/{name}.json"


def save_sample(sample: Sample) -> None:
    labels_store().put(sample_key(sample.name), sample.model_dump_json().encode())


def load_fresh(name: str) -> Sample:
    return Sample.model_validate_json(labels_store().get(sample_key(name)))
