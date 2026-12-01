"""Plane geometry shared by the crossing planner, the `crossings` check and solver S3."""

from __future__ import annotations

import math
from collections.abc import Sequence

Point = tuple[float, float]
Seg = tuple[Point, Point]
Box = tuple[float, float, float, float]  # x, y, w, h


def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def intersection(s: Seg, t: Seg, eps: float = 1e-9) -> Point | None:
    """The proper intersection point of two segments (touching endpoints do not count)."""
    (p1, p2), (q1, q2) = s, t
    d1, d2 = _cross(q1, q2, p1), _cross(q1, q2, p2)
    d3, d4 = _cross(p1, p2, q1), _cross(p1, p2, q2)
    if ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and (
        (d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps)
    ):
        rx, ry = p2[0] - p1[0], p2[1] - p1[1]
        t_ = d1 / (d1 - d2)
        return (p1[0] + rx * t_, p1[1] + ry * t_)
    return None


def angle_deg(s: Seg, t: Seg) -> float:
    """Angle between two segments' lines, in degrees from 0 (parallel) to 90."""
    (a1, a2), (b1, b2) = s, t
    ux, uy = a2[0] - a1[0], a2[1] - a1[1]
    vx, vy = b2[0] - b1[0], b2[1] - b1[1]
    nu, nv = math.hypot(ux, uy), math.hypot(vx, vy)
    if nu == 0 or nv == 0:
        return 90.0
    c = abs(ux * vx + uy * vy) / (nu * nv)
    return math.degrees(math.acos(min(1.0, c)))


def point_segment_distance(p: Point, s: Seg) -> float:
    (a, b) = s
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def segment_distance(s: Seg, t: Seg) -> float:
    """Shortest distance between two segments (0 if they intersect)."""
    if intersection(s, t) is not None:
        return 0.0
    return min(
        point_segment_distance(s[0], t),
        point_segment_distance(s[1], t),
        point_segment_distance(t[0], s),
        point_segment_distance(t[1], s),
    )


def segments(points: Sequence[Point]) -> list[Seg]:
    return [(points[i], points[i + 1]) for i in range(len(points) - 1)]


def inside(p: Point, box: Box, tol: float = 0.0) -> bool:
    x, y, w, h = box
    return x - tol <= p[0] <= x + w + tol and y - tol <= p[1] <= y + h + tol


def center(box: Box) -> Point:
    x, y, w, h = box
    return (x + w / 2, y + h / 2)


def segment_hits_box(s: Seg, box: Box, shrink: float = 1.0) -> bool:
    """Whether a segment passes through the interior of a box (shrunk by `shrink` px)."""
    x, y, w, h = box
    x0, y0, x1, y1 = x + shrink, y + shrink, x + w - shrink, y + h - shrink
    if x1 <= x0 or y1 <= y0:
        return False
    if inside(s[0], (x0, y0, x1 - x0, y1 - y0)) or inside(s[1], (x0, y0, x1 - x0, y1 - y0)):
        return True
    edges: list[Seg] = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    return any(intersection(s, e) is not None for e in edges)
