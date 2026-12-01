"""Crossing planner for trap C (design.md 6.3, AGENT_PROMPT stage 3 step 4).

With trap C on, PDU nodes are reordered relative to the status panel and joined to their racks by
straight edges. The planner searches PDU orders (seeded, deterministic) for one whose edges cross
exactly `target` times, with every crossing at `min_angle` degrees or more, crossings at least
`min_gap` px apart and away from the node rows, and non-crossing edges at least `min_spacing` px
apart. Both feeds are planned together; if no pair of orders hits the total exactly, the fair
pair closest to it is used and the actual count is recorded (the `crossings` facet reports what was drawn, never the request).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from itertools import combinations, permutations

from ...core.geometry import Point, Seg, angle_deg, intersection, segment_distance


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    seg: Seg


@dataclass(frozen=True)
class CrossingReport:
    count: int
    min_angle: float
    min_spacing: float
    min_gap: float
    points: tuple[Point, ...]

    def ok(self, min_angle: float, min_spacing: float, min_gap: float) -> bool:
        return (
            (self.count == 0 or self.min_angle >= min_angle)
            and self.min_spacing >= min_spacing
            and (len(self.points) < 2 or self.min_gap >= min_gap)
        )


def analyze(edges: list[Edge], row_margin: float = 10.0) -> CrossingReport:
    """Crossings among edges that share no endpoint; spacing among those that do not cross."""
    points: list[Point] = []
    min_angle, min_spacing = 90.0, float("inf")
    for a, b in combinations(edges, 2):
        if a.source == b.source or a.target == b.target:
            continue
        hit = intersection(a.seg, b.seg)
        if hit is not None:
            points.append(hit)
            min_angle = min(min_angle, angle_deg(a.seg, b.seg))
            ys = sorted([a.seg[0][1], a.seg[1][1]])
            if hit[1] < ys[0] + row_margin or hit[1] > ys[1] - row_margin:
                min_angle = 0.0  # a crossing hugging a node row reads as a junction: never fair
        else:
            min_spacing = min(min_spacing, segment_distance(a.seg, b.seg))
    gap = float("inf")
    for p, q in combinations(points, 2):
        gap = min(gap, ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5)
    return CrossingReport(
        count=len(points),
        min_angle=round(min_angle, 3),
        min_spacing=round(min_spacing, 3) if min_spacing != float("inf") else 999.0,
        min_gap=round(gap, 3) if gap != float("inf") else 999.0,
        points=tuple(points),
    )


def _count(order: list[str], groups: dict[str, list[str]], slot_x: list[float], rack_x: dict[str, float]) -> int:
    pos = {pdu: slot_x[i] for i, pdu in enumerate(order)}
    ends = [(pos[p], rack_x[r]) for p in order for r in groups[p]]
    owner = [p for p in order for _ in groups[p]]
    n = 0
    for i in range(len(ends)):
        for j in range(i + 1, len(ends)):
            if owner[i] != owner[j] and (ends[i][0] - ends[j][0]) * (ends[i][1] - ends[j][1]) < 0:
                n += 1
    return n


def edges_for(
    order: list[str],
    groups: dict[str, list[str]],
    slot_x: list[float],
    rack_x: dict[str, float],
    y_pdu: float,
    y_rack: float,
) -> list[Edge]:
    pos = {pdu: slot_x[i] for i, pdu in enumerate(order)}
    return [Edge(p, r, ((pos[p], y_pdu), (rack_x[r], y_rack))) for p in order for r in groups[p]]


def valid_orders(
    pdus: list[str],
    groups: dict[str, list[str]],
    slot_x: list[float],
    rack_x: dict[str, float],
    y_pdu: float,
    y_rack: float,
    r: random.Random,
    min_angle: float = 30.0,
    min_spacing: float = 6.0,
    min_gap: float = 6.0,
    tries: int = 2500,
) -> dict[int, tuple[list[str], CrossingReport]]:
    """Fair PDU orders found by a seeded search, one per distinct crossing count.

    Small feeds are enumerated exhaustively; larger ones are sampled, always including the clean
    order and the fully mirrored order. The first fair order found for a count is kept.
    """
    identity = sorted(pdus)
    found: dict[int, tuple[list[str], CrossingReport]] = {}
    if math.factorial(len(identity)) <= tries:
        pool: list[list[str]] = [list(o) for o in permutations(identity)]
    else:
        pool = [identity, identity[::-1]]
        seen = {tuple(identity), tuple(identity[::-1])}
        while len(pool) < tries:
            order = identity[:]
            r.shuffle(order)
            if tuple(order) not in seen:
                seen.add(tuple(order))
                pool.append(order)
    for order in pool:
        count = _count(order, groups, slot_x, rack_x)
        if count in found:
            continue
        report = analyze(edges_for(order, groups, slot_x, rack_x, y_pdu, y_rack))
        if report.ok(min_angle, min_spacing, min_gap):
            found[count] = (order, report)
    return found


def choose(
    options_a: dict[int, tuple[list[str], CrossingReport]],
    options_b: dict[int, tuple[list[str], CrossingReport]],
    target: int,
) -> tuple[tuple[list[str], CrossingReport], tuple[list[str], CrossingReport]]:
    """The pair of fair orders (feed A, feed B) whose total crossings is closest to `target`.

    Ties go to the more even split between feeds, then to fewer crossings.
    """
    best: tuple[tuple[int, int, int], int, int] | None = None
    for ca in sorted(options_a):
        for cb in sorted(options_b):
            key = (abs(ca + cb - target), abs(ca - cb), ca + cb)
            if best is None or key < best[0]:
                best = (key, ca, cb)
    assert best is not None  # the clean order (0 crossings) is always fair
    return options_a[best[1]], options_b[best[2]]
