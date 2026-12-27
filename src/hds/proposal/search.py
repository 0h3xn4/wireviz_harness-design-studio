# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The search of Propose harnesses… (roadmap R222): which links go into one harness.

First the links that must share a harness are joined into nodes: those that pass one box
connector (one plug per box connector, for a kind that takes a box connector alone) and those
the person put together. Then nodes are merged while that makes the score of the whole grouping
better, goal by goal in the person's order (an earlier goal counts more than all later ones
together), and single nodes are moved between harnesses when that helps. The score of a grouping
is the sum of the scores of its harnesses, so a merge changes only the two harnesses it joins.

Two nodes are merged only when they share a block (a harness is one piece), share a kind, hold no
redundant pair and hold no link the person keeps alone. The search is fixed: the same project and
the same settings give the same grouping. It does not prove that no better grouping exists."""

from __future__ import annotations

import heapq
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from hds.proposal.links import (
    APART,
    FEWEST,
    ONE_TYPE,
    PLUGS,
    SUBSYSTEM,
    Inputs,
    Link,
    Settings,
    link_order,
)

Score = tuple[int, ...]
MAX_ROUNDS = 4  # merge and move rounds (each round stops early when nothing changes)


@dataclass(frozen=True)
class Node:
    """Links that must share a harness, and why (`why`: one sentence per reason)."""

    links: tuple[str, ...]
    why: tuple[str, ...] = ()
    alone: bool = False


class Union:
    """Union-find over link ids, with the reason of each join."""

    def __init__(self, ids: Iterable[str]) -> None:
        self.parent = {i: i for i in ids}
        self.why: dict[str, list[str]] = {}

    def find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, a: str, b: str, why: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            keep, gone = sorted((ra, rb), key=link_order)
            self.parent[gone] = keep
            self.why[keep] = [*self.why.get(keep, []), *self.why.pop(gone, [])]
        root = self.find(a)
        if why not in self.why.setdefault(root, []):
            self.why[root].append(why)

    def groups(self) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
        out: dict[str, list[str]] = {}
        for i in self.parent:
            out.setdefault(self.find(i), []).append(i)
        return [
            (tuple(sorted(v, key=link_order)), tuple(self.why.get(r, ())))
            for r, v in sorted(out.items(), key=lambda kv: link_order(min(kv[1], key=link_order)))
        ]


def forced_nodes(
    links: Sequence[Link], inputs: Inputs, settings: Settings, kind: str | None
) -> list[Node]:
    """The nodes of the links `links` (all of one kind `kind`, or every kind when None): the
    links that pass one box connector of a kind that takes it alone, and the person's pins."""
    by_id = {x.id: x for x in links}
    u = Union(by_id)
    plugs: dict[tuple[str, str], list[Link]] = {}
    for x in links:
        for e in x.ends:
            if e.plug is not None:
                plugs.setdefault(e.plug, []).append(x)
    for (block, conn), users in plugs.items():
        first = users[0]
        for other in users[1:]:
            shared = set(first.kinds) & set(other.kinds)
            if kind is not None:
                shared &= {kind}
            if shared & inputs.alone_kinds:
                u.join(
                    first.id,
                    other.id,
                    f"{first.id} and {other.id} both pass {block} {conn} (one plug per box "
                    "connector)",
                )
    for a, b in settings.together:
        if a in by_id and b in by_id:
            u.join(a, b, f"you put {a} with {b}")
    return [Node(ids, why, any(i in settings.alone for i in ids)) for ids, why in u.groups() if ids]


class Scorer:
    """The score of one harness (a set of links) for the person's goals, with a cache. The
    score lists one number per used goal, in their order, then a tie-breaker (the sum of the
    squared plug counts: of two equal groupings, the more even one)."""

    def __init__(
        self,
        links: Mapping[str, Link],
        node_of: Mapping[str, int],
        inputs: Inputs,
        settings: Settings,
        kind: str | None,
    ) -> None:
        self.links = links
        self.node_of = node_of
        self.goals = settings.used_goals()
        self.max_plugs = settings.max_plugs
        self.pairs = [(a.casefold(), b.casefold()) for a, b in inputs.pairs or ()]
        self.kind = kind
        self.cache: dict[frozenset[str], Score] = {}

    def zero(self) -> Score:
        return (0,) * (len(self.goals) + 1)

    def kinds_of(self, ids: Iterable[str]) -> list[str]:
        if self.kind is not None:
            return [self.kind]
        return sorted({k for i in ids for k in self.links[i].kinds})

    def score(self, ids: frozenset[str]) -> Score:
        got = self.cache.get(ids)
        if got is None:
            total = [0] * (len(self.goals) + 1)
            for k in self.kinds_of(ids):
                part = [self.links[i] for i in ids if k in self.links[i].kinds]
                if part:
                    for n, v in enumerate(self.row_score(part)):
                        total[n] += v
            got = tuple(total)
            self.cache[ids] = got
        return got

    def row_score(self, part: Sequence[Link]) -> list[int]:
        plugs = plug_count(part)
        out = []
        for g in self.goals:
            if g == FEWEST:
                out.append(1)
            elif g == APART:
                out.append(self.mixed_pairs(part))
            elif g == PLUGS:
                # the plugs beyond the limit, so that a harness over it does not grow further
                out.append(0 if self.max_plugs is None else max(0, plugs - self.max_plugs))
            elif g == ONE_TYPE:
                out.append(len({x.type for x in part}) - 1)
            elif g == SUBSYSTEM:
                out.append(int(crosses(part)))
        out.append(plugs * plugs)
        return out

    def mixed_pairs(self, part: Sequence[Link]) -> int:
        """The pairs of nodes in the harness whose categories the project keeps apart."""
        if not self.pairs:
            return 0
        by_node: dict[int, set[str]] = {}
        for x in part:
            by_node.setdefault(self.node_of[x.id], set()).update(x.categories)
        nodes = sorted(by_node)
        n = 0
        for a_i, a in enumerate(nodes):
            for b in nodes[a_i + 1 :]:
                ca, cb = by_node[a], by_node[b]
                if any((x in ca and y in cb) or (y in ca and x in cb) for x, y in self.pairs):
                    n += 1
        return n


def plug_count(part: Sequence[Link]) -> int:
    """The plugs of a harness of the links `part`: its box connectors, and one connector to
    fill in per link and block where an end has none (the worst case, so that a limit met now
    stays met once the connectors are chosen; Create writes one such connector each, PRW-03)."""
    known: set[tuple[str, str]] = set()
    open_ends: set[tuple[str, str]] = set()
    for x in part:
        for e in x.ends:
            if e.plug is not None:
                known.add(e.plug)
            else:
                open_ends.add((e.block, x.id))
    return len(known) + len(open_ends)


def crosses(part: Sequence[Link]) -> bool:
    """Whether the harness spans subsystems that no single link of it spans."""
    every = frozenset(s for x in part for s in x.subsystems)
    return not any(every <= x.subsystems for x in part)


def _sub(a: Score, b: Score) -> Score:
    return tuple(x - y for x, y in zip(a, b, strict=True))


def _add(a: Score, b: Score) -> Score:
    return tuple(x + y for x, y in zip(a, b, strict=True))


@dataclass
class _Group:
    ids: frozenset[str]
    nodes: list[int]
    blocks: frozenset[str]
    kinds: frozenset[str]
    alone: bool
    key: tuple[object, ...]


class Search:
    """One search over the links of one kind (or of every kind, `kind` None)."""

    def __init__(
        self, links: Sequence[Link], inputs: Inputs, settings: Settings, kind: str | None
    ) -> None:
        self.links = {x.id: x for x in links}
        self.nodes = forced_nodes(links, inputs, settings, kind)
        self.node_of = {i: n for n, node in enumerate(self.nodes) for i in node.links}
        self.scorer = Scorer(self.links, self.node_of, inputs, settings, kind)
        self.kind = kind
        self.redundant = self._redundant()
        self.groups: dict[int, _Group] = {}
        self._next = 0
        for n, _node in enumerate(self.nodes):
            self._add([n])

    def _redundant(self) -> set[frozenset[str]]:
        out: set[frozenset[str]] = set()
        for x in self.links.values():
            other = x.interface.redundant_with
            if other is not None and other in self.links:
                out.add(frozenset((x.id, other)))
        return out

    def _make(self, nodes: list[int]) -> _Group:
        ids = frozenset(i for n in nodes for i in self.nodes[n].links)
        return _Group(
            ids,
            sorted(nodes),
            frozenset(b for i in ids for b in self.links[i].blocks),
            frozenset(self.scorer.kinds_of(ids)),
            any(self.nodes[n].alone for n in nodes),
            link_order(min(ids, key=link_order)),
        )

    def _add(self, nodes: list[int]) -> int:
        g = self._make(nodes)
        gid = self._next
        self._next += 1
        self.groups[gid] = g
        return gid

    def score(self) -> Score:
        total = self.scorer.zero()
        for g in self.groups.values():
            total = _add(total, self.scorer.score(g.ids))
        return total

    def may_merge(self, a: _Group, b: _Group) -> bool:
        if a.alone or b.alone or not (a.blocks & b.blocks) or not (a.kinds & b.kinds):
            return False
        return not any(frozenset((x, y)) in self.redundant for x in a.ids for y in b.ids if x != y)

    def merge_delta(self, a: _Group, b: _Group) -> Score:
        s = self.scorer
        return _sub(_sub(s.score(a.ids | b.ids), s.score(a.ids)), s.score(b.ids))

    def _neighbours(self, gid: int) -> list[int]:
        g = self.groups[gid]
        return sorted(
            (h for h, other in self.groups.items() if h != gid and other.blocks & g.blocks),
            key=lambda h: self.groups[h].key,
        )

    def merge_all(self) -> bool:
        """Merge while a merge makes the score better, the best merge first."""
        zero = self.scorer.zero()
        heap: list[tuple[Score, tuple[object, ...], tuple[object, ...], int, int]] = []

        def push(a: int, b: int) -> None:
            ga, gb = self.groups[a], self.groups[b]
            if not self.may_merge(ga, gb):
                return
            d = self.merge_delta(ga, gb)
            if d < zero:
                first, second = sorted((a, b), key=lambda g: self.groups[g].key)
                heapq.heappush(
                    heap, (d, self.groups[first].key, self.groups[second].key, first, second)
                )

        ids = sorted(self.groups, key=lambda g: self.groups[g].key)
        for n, a in enumerate(ids):
            for b in ids[n + 1 :]:
                if self.groups[a].blocks & self.groups[b].blocks:
                    push(a, b)
        changed = False
        while heap:
            _d, _ka, _kb, a, b = heapq.heappop(heap)
            if a not in self.groups or b not in self.groups:
                continue
            nodes = self.groups.pop(a).nodes + self.groups.pop(b).nodes
            c = self._add(nodes)
            changed = True
            for h in self._neighbours(c):
                push(c, h)
        return changed

    def _connected(self, nodes: Sequence[int]) -> bool:
        """Whether the links of `nodes` form one piece through their blocks."""
        if not nodes:
            return True
        blocks = [
            frozenset(b for i in self.nodes[n].links for b in self.links[i].blocks) for n in nodes
        ]
        seen = {0}
        reach = set(blocks[0])
        grew = True
        while grew:
            grew = False
            for k, bs in enumerate(blocks):
                if k not in seen and bs & reach:
                    seen.add(k)
                    reach |= bs
                    grew = True
        return len(seen) == len(nodes)

    def move_all(self) -> bool:
        """Move single nodes to another harness (or out on their own) while that makes the
        score better."""
        zero = self.scorer.zero()
        changed = False
        for gid in sorted(self.groups, key=lambda g: self.groups[g].key):
            g = self.groups.get(gid)
            if g is None or len(g.nodes) < 2:
                continue
            for n in list(g.nodes):
                if self._try_move(gid, n, zero):
                    changed = True
                    break
        return changed

    def _try_move(self, gid: int, n: int, zero: Score) -> bool:
        g = self.groups[gid]
        rest = [m for m in g.nodes if m != n]
        if not self._connected(rest):
            return False
        s = self.scorer
        node_ids = frozenset(self.nodes[n].links)
        rest_ids = g.ids - node_ids
        base = _sub(_add(s.score(rest_ids), s.score(node_ids)), s.score(g.ids))
        best: tuple[Score, int | None] = (base, None)
        single = self._make([n])
        for h in self._neighbours(gid):
            other = self.groups[h]
            if h == gid or not self.may_merge(single, other):
                continue
            d = _sub(
                _add(s.score(rest_ids), s.score(other.ids | node_ids)),
                _add(s.score(g.ids), s.score(other.ids)),
            )
            if d < best[0]:
                best = (d, h)
        if not best[0] < zero:
            return False
        del self.groups[gid]
        self._add(rest)
        target = best[1]
        if target is None:
            self._add([n])
        else:
            nodes = self.groups.pop(target).nodes + [n]
            self._add(nodes)
        return True

    def run(self) -> list[tuple[frozenset[str], list[int]]]:
        """The grouping: each harness as its links and its nodes, in link order."""
        for _ in range(MAX_ROUNDS):
            merged = self.merge_all()
            moved = self.move_all()
            if not merged and not moved:
                break
        return [(g.ids, g.nodes) for g in sorted(self.groups.values(), key=lambda g: g.key)]
