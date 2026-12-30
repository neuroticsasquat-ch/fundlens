"""Steps 1 and 2: how many of the parted pairs the replay parts, and which rule parts each.

Re-clusters each parted pair's component again with the cap lifted, with the veto lifted, and once
more keeping every refused union, to say whose first name the veto refused. Counts alone; each
pair's cause is kept on the volume for `rank.py`.
"""

import json
from collections import Counter, defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import median

import shared

# isort: split
from common import ROOT, VARIANTS, SpikePair, connect, settings, show, start
from compare import joined

from fundlens.resolve import cluster, model
from fundlens.resolve.cluster import recluster_component
from fundlens.resolve.join_check import Label
from fundlens.resolve.model import nickname_pair_sql

CAUSES_FILE = ROOT / "causes.json"


@dataclass(frozen=True)
class Component:
    members: dict[str, str | None]
    nicknames: dict[str, list[str]]
    edges: list[shared.Edge]
    vetoed: set[frozenset[str]]


class Trace:
    """`recluster_component` again, keeping its refused unions, and the edges it joined by.

    `look` names refused edges to read at the moment each is refused: the names from the
    conflicting key on one side to the one on the other, along the edges joined so far."""

    def __init__(
        self, component: Component, max_keys: int, look: frozenset[tuple[str, str]] = frozenset()
    ) -> None:
        self.names = component.members
        self.parent = {key: key for key in component.members}
        self.tree: dict[str, list[str]] = defaultdict(list)
        self.refused: list[tuple[str, str, str]] = []
        self.paths: dict[tuple[str, str], list[str | None]] = {}
        partners: dict[str, set[str]] = defaultdict(set)
        for pair in component.vetoed:
            a, b = pair
            partners[a].add(b)
            partners[b].add(a)
        size = dict.fromkeys(component.members, 1)
        held = {k: set[str]() if n is None else {n} for k, n in component.members.items()}
        for left, right, _ in sorted(component.edges, key=lambda e: (-e[2], e[0], e[1])):
            a, b = self.root(left), self.root(right)
            if a == b:
                continue
            if size[a] + size[b] > max_keys:
                self.refused.append((left, right, "cap"))
                continue
            if any(not partners[n].isdisjoint(held[b]) for n in held[a] if n in partners):
                self.refused.append((left, right, "veto"))
                if (left, right) in look:
                    self.paths[left, right] = self.conflict(left, right, partners)
                continue
            if size[a] < size[b]:
                a, b = b, a
            self.parent[b] = a
            size[a] += size[b]
            held[a] |= held.pop(b)
            self.tree[left].append(right)
            self.tree[right].append(left)

    def root(self, key: str) -> str:
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def nearest(self, start: str) -> tuple[dict[str, tuple[int, str]], dict[str, str]]:
        """Each first name of `start`'s piece with its nearest key's distance and key, and the step
        back towards `start` from each key."""
        back, found = {start: start}, dict[str, tuple[int, str]]()
        queue = deque([(0, start)])
        while queue:
            distance, key = queue.popleft()
            name = self.names[key]
            if name is not None:
                found[name] = min(found.get(name, (distance, key)), (distance, key))
            for other in self.tree[key]:
                if other not in back:
                    back[other] = key
                    queue.append((distance + 1, other))
        return found, back

    def conflict(self, left: str, right: str, partners: dict[str, set[str]]) -> list[str | None]:
        near_left, back_left = self.nearest(left)
        near_right, back_right = self.nearest(right)
        _, end_left, end_right = min(
            (near_left[a][0] + near_right[b][0], near_left[a][1], near_right[b][1])
            for a in near_left
            for b in partners.get(a, ())
            if b in near_right
        )

        def walk(key: str, back: dict[str, str]) -> list[str]:
            steps = [key]
            while back[key] != key:
                key = back[key]
                steps.append(key)
            return steps

        keys = walk(end_left, back_left) + walk(end_right, back_right)[::-1]
        return [self.names[key] for key in keys]


def on_a_path(links: dict[str, set[str]], a: str, b: str) -> set[frozenset[str]]:
    """The links on some path from `a` to `b` that passes no node twice: the biconnected block
    holding a link between the two, found by a depth-first search whose first step is that link."""
    seen, low = {a: 0, b: 1}, {b: 1}
    stack: list[frozenset[str]] = []
    frames = [(b, "", iter(sorted(links[b])))]
    while frames:
        node, came_from, rest = frames[-1]
        for other in rest:
            if other == came_from:
                continue
            if other not in seen:
                seen[other] = low[other] = len(seen)
                stack.append(frozenset((node, other)))
                frames.append((other, node, iter(sorted(links[other]))))
                break
            if seen[other] < seen[node]:
                stack.append(frozenset((node, other)))
                low[node] = min(low[node], seen[other])
        else:
            frames.pop()
            if frames:
                parent = frames[-1][0]
                if low[node] >= seen[parent]:
                    # `node`'s side hangs off `parent` alone, so no path to `a` goes through it.
                    while stack.pop() != frozenset((parent, node)):
                        pass
                low[parent] = min(low[parent], low[node])
    return set(stack)


def find_components(pairs: Iterable[SpikePair]) -> tuple[dict[str, str], dict[str, str]]:
    """The id of each pair's keys, and the component of each id."""
    with connect() as con:
        shared.attach_small(con)
        rows = con.execute(
            "SELECT k.contributor_key, k.id, c.cluster_id"
            " FROM small.key AS k JOIN component AS c ON c.contributor_key = k.id"
            " WHERE k.contributor_key IN (SELECT unnest($keys::VARCHAR[]))",
            {"keys": [r.contributor_key for pair in pairs for r in (pair.a, pair.b)]},
        ).fetchall()
    return (
        {key: key_id for key, key_id, _ in rows},
        {key_id: cluster_id for _, key_id, cluster_id in rows},
    )


def load_component(cluster_id: str) -> Component:
    """One component, its strings shared: the largest holds nine million vetoed pairs."""
    with connect() as con:
        con.execute("SET memory_limit = '2GB'")
        shared.attach_small(con)
        con.execute(
            "CREATE TEMP TABLE held AS SELECT cluster_id, contributor_key FROM component"
            " WHERE cluster_id = $id",
            {"id": cluster_id},
        )
        members = con.execute(
            "SELECT contributor_key, first_name, first_name_nicknames"
            " FROM held JOIN contributor USING (contributor_key) ORDER BY contributor_key"
        ).fetchall()
        same = {text: text for key, name, _ in members for text in (key, name)}
        edges = [
            (same[left], same[right], probability)
            for left, right, probability in con.execute(
                "SELECT contributor_key_l, contributor_key_r, match_probability"
                " FROM edge JOIN held ON held.contributor_key = contributor_key_l"
            ).fetchall()
        ]
        found = con.execute(cluster._vetoed_pairs("held"), {"jw": model.FIRST_NAME_VETO_JW})
        vetoed: set[frozenset[str]] = set()
        while rows := found.fetchmany(100_000):
            vetoed |= {frozenset((same[a], same[b])) for _, a, b in rows}
    return Component(
        members={same[key]: name and same[name] for key, name, _ in members},
        nicknames={name: nicknames or [] for _, name, nicknames in members if name is not None},
        edges=edges,
        vetoed=vetoed,
    )


def nickname_pair(component: Component, a: str, b: str) -> bool:
    with connect() as con:
        [(linked,)] = con.execute(
            f"SELECT {nickname_pair_sql('a', 'aa', 'b', 'bb')}"
            " FROM (SELECT $a AS a, $aa::VARCHAR[] AS aa, $b AS b, $bb::VARCHAR[] AS bb)",
            {"a": a, "aa": component.nicknames[a], "b": b, "bb": component.nicknames[b]},
        ).fetchall()
    return linked


def reached(component: Component, path: list[str | None]) -> str:
    """How the two conflicting names, the ends of `path`, came to meet."""
    if len(path) == 2:
        return "third key's name: on the refused edge itself"
    if any(shared.bridge(name) for name in path[1:-1]):
        return "third key's name: through a bridge key"
    steps = [(a, b) for a, b in zip(path, path[1:], strict=False) if a and b and a != b]
    if any(nickname_pair(component, a, b) for a, b in steps):
        return "third key's name: through a nickname pair"
    return "third key's name: neither"


def attribute(
    component: Component, pairs: list[SpikePair], ids: dict[str, str], max_keys: int
) -> tuple[dict[str, str], dict[str, str]]:
    """Each of `pairs`' cause, by pair id, and what refused the edge between its own two keys, for
    those that have one. All are in `component` and parted by the replay."""
    members, edges, vetoed = component.members, component.edges, component.vetoed
    trace = Trace(component, max_keys)
    piece = {key: trace.root(key) for key in members}
    replayed = recluster_component(members, edges, vetoed, max_keys)
    if len(set(zip(piece.values(), (replayed[key] for key in piece), strict=True))) != len(
        set(piece.values())
    ) or len(set(piece.values())) != len(set(replayed.values())):
        raise SystemExit("stop: the trace is not recluster_component")
    no_cap = recluster_component(members, edges, vetoed, len(members) + 1)
    no_veto = recluster_component(members, edges, set(), max_keys)
    neither = recluster_component(members, edges, set(), len(members) + 1)
    links: dict[str, set[str]] = defaultdict(set)
    for left, right, _ in trace.refused:
        if piece[left] != piece[right]:
            links[piece[left]].add(piece[right])
            links[piece[right]].add(piece[left])
    causes: dict[str, str] = {}
    first: dict[str, tuple[str, str]] = {}
    refused_at = {(left, right): why for left, right, why in trace.refused}
    own = {
        pair.id: (ids[pair.a.contributor_key], ids[pair.b.contributor_key])
        for pair in pairs
        if shared.direct(pair)
    }
    for pair in pairs:
        a, b = ids[pair.a.contributor_key], ids[pair.b.contributor_key]
        if neither[a] != neither[b]:
            raise SystemExit("stop: a pair parted with neither rule")
        cap, veto = no_cap[a] == no_cap[b], no_veto[a] == no_veto[b]
        if cap:
            causes[pair.id] = "either" if veto else "cap"
            continue
        cause = "veto" if veto else "both needed"
        if frozenset((members[a], members[b])) in vetoed:
            causes[pair.id] = f"{cause}, own names"
            continue
        block = on_a_path(links, piece[a], piece[b])
        refusals = [
            (left, right, why)
            for left, right, why in trace.refused
            if frozenset((piece[left], piece[right])) in block
        ]
        vetoes = [(left, right) for left, right, why in refusals if why == "veto"]
        if not vetoes:
            causes[pair.id] = f"{cause}, no veto on a path"
            continue
        first[pair.id] = vetoes[0]
        causes[pair.id] = cause
    paths = Trace(component, max_keys, frozenset({*first.values(), *own.values()})).paths
    for pair_id, edge in first.items():
        causes[pair_id] += f", {reached(component, paths[edge])}"
    return causes, {
        pair_id: "cap" if refused_at[edge] == "cap" else reached(component, paths[edge])
        for pair_id, edge in own.items()
    }


def tabulate(title: str, rows: Iterable[tuple[str, Label]]) -> None:
    table: dict[str, Counter[str]] = defaultdict(Counter)
    for row, label in rows:
        table[row][label] += 1
    for row in sorted(table):
        found = table[row]
        show(
            f"{title}: {row}",
            {"pairs": found.total(), **{k: found[k] for k in ("same", "different", "unsure")}},
        )


def main() -> None:
    start()
    pairs, labels = shared.first_sample()
    pairs = list({pair.id: pair for pair in shared.parted(pairs)}.values())
    together = joined(pairs, str(VARIANTS / f"{shared.BASELINE}.duckdb"), "cluster")
    tabulate("parted pairs", (("all", labels[p.id]) for p in pairs))
    tabulate(
        "the replay",
        (
            ("joins (parted by attach)" if p.id in together else "parts", labels[p.id])
            for p in pairs
        ),
    )
    pairs = [pair for pair in pairs if pair.id not in together]
    ids, home = find_components(pairs)
    max_keys = settings().resolve_max_cluster_keys
    of: dict[str, list[SpikePair]] = defaultdict(list)
    for pair in pairs:
        of[home[ids[pair.a.contributor_key]]].append(pair)
    causes: dict[str, str] = {}
    own_edge: dict[str, str] = {}
    sizes: list[int] = []
    top: list[tuple[int, int]] = []
    tied: list[tuple[int, int]] = []
    for cluster_id, held in of.items():
        component = load_component(cluster_id)
        found, at_own_edge = attribute(component, held, ids, max_keys)
        causes |= found
        own_edge |= at_own_edge
        sizes.append(len(component.members))
        scores = Counter(probability for _, _, probability in component.edges)
        top.append((scores[max(scores)], len(component.edges)))
        tied.append((sum(n for n in scores.values() if n > 1), len(component.edges)))
    CAUSES_FILE.write_text(json.dumps(causes))
    tabulate("cause", ((causes[p.id].partition(",")[0], labels[p.id]) for p in pairs))
    for title, wanted in (("directly cut", True), ("chained", False)):
        chosen = [pair for pair in pairs if shared.direct(pair) is wanted]
        tabulate(title, ((causes[p.id], labels[p.id]) for p in chosen))
    tabulate(
        "directly cut, what refused the pair's own edge",
        ((own_edge[p.id], labels[p.id]) for p in pairs if p.id in own_edge),
    )

    show(
        "their components",
        {
            "components": len(sizes),
            "over_the_cap": sum(size > max_keys for size in sizes),
            "median_keys": median(sizes),
            "largest_keys": max(sizes),
            "edges": sum(edges for _, edges in top),
            "edges_at_the_top_score": round(sum(n for n, _ in top) / sum(e for _, e in top), 4),
            "median_share_at_the_top_score": round(median(n / e for n, e in top), 4),
            "edges_tied_with_another": round(sum(n for n, _ in tied) / sum(e for _, e in tied), 4),
        },
    )


if __name__ == "__main__":
    main()
