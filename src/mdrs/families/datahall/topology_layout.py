"""Power topology diagram geometry (design.md 6.3).

Rows, top to bottom: UPS-A, feed-A PDUs, racks, feed-B PDUs, UPS-B. Trap C off: an orthogonal
tree with PDUs centered over their own racks, in status-panel order, so nothing crosses. Trap C on:
PDUs reordered by the crossing planner and joined to their racks by straight edges that cross the
planned number of times, each crossing at 30 degrees or more. The failed PDU is drawn exactly like
the others: its state is only in the status panels.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...core.schema import SceneSpec
from ...core.seeds import rng
from .crossing import choose, valid_orders
from .elements import Element, el, points_attr, text

PANEL = (6, 362, 768, 608)
X0, WIDTH = 18.0, 744.0
UPS_A_Y, PDU_A_Y, RACK_Y, PDU_B_Y, UPS_B_Y = 410.0, 482.0, 667.0, 852.0, 934.0
UPS_W, UPS_H, PDU_W, PDU_H, RACK_H = 76.0, 24.0, 64.0, 22.0, 20.0


@dataclass(frozen=True)
class TopologyPlan:
    order_a: tuple[str, ...]
    order_b: tuple[str, ...]
    crossings: int
    min_angle: float


def rack_positions(scene: SceneSpec) -> dict[str, float]:
    pitch = WIDTH / len(scene.racks)
    return {r.id: X0 + pitch * (i + 0.5) for i, r in enumerate(scene.racks)}


def _slots(n: int) -> list[float]:
    pitch = WIDTH / n
    return [X0 + pitch * (i + 0.5) for i in range(n)]


def plan_topology(scene: SceneSpec, fairness: dict[str, Any]) -> TopologyPlan:
    """The trap-C PDU orders for a scene (seeded by the scene, so every C1 variant shares it)."""
    rack_x = rack_positions(scene)
    options = {}
    for feed in ("A", "B"):
        pdus = [p.id for p in scene.power.pdus if p.feed == feed]
        groups = {p.id: p.racks for p in scene.power.pdus if p.feed == feed}
        y_pdu, y_rack = (PDU_A_Y + PDU_H / 2, RACK_Y - RACK_H / 2) if feed == "A" else (
            PDU_B_Y - PDU_H / 2,
            RACK_Y + RACK_H / 2,
        )
        options[feed] = valid_orders(
            pdus,
            groups,
            _slots(len(pdus)),
            rack_x,
            y_pdu,
            y_rack,
            rng(scene.scene_seed, "topology", feed),
            min_angle=float(fairness["min_crossing_deg"]),
            min_spacing=float(fairness["min_parallel_px"]),
        )
    (order_a, rep_a), (order_b, rep_b) = choose(options["A"], options["B"], scene.dials.crossings)
    angles = [rep.min_angle for rep in (rep_a, rep_b) if rep.count]
    return TopologyPlan(
        order_a=tuple(order_a),
        order_b=tuple(order_b),
        crossings=rep_a.count + rep_b.count,
        min_angle=min(angles) if angles else 90.0,
    )


def _node(node_id: str, cx: float, cy: float, w: float, h: float, label: str, pal: dict[str, str]) -> list[Element]:
    return [
        el(
            "rect",
            f"topo:node:{node_id}",
            "node",
            x=cx - w / 2,
            y=cy - h / 2,
            width=w,
            height=h,
            rx=3,
            fill=pal["panel"],
            stroke=pal["text_muted"],
            stroke_width=1.2,
        ),
        text(f"topo:label:{node_id}", cx, cy, label, 10, "JetBrains Mono", 400, pal["text"], "middle"),
    ]


def topology_elements(scene: SceneSpec, trap_c: int, plan: TopologyPlan, pal: dict[str, str]) -> list[Element]:
    rack_x = rack_positions(scene)
    pitch = WIDTH / len(scene.racks)
    rack_w = min(46.0, pitch - 8)
    out: list[Element] = []
    edges: list[Element] = []
    ups_x = X0 + WIDTH / 2

    for feed in ("A", "B"):
        pdus = [p for p in scene.power.pdus if p.feed == feed]
        color = pal["feed_a"] if feed == "A" else pal["feed_b"]
        top = feed == "A"
        ups_y = UPS_A_Y if top else UPS_B_Y
        pdu_y = PDU_A_Y if top else PDU_B_Y
        if trap_c:
            order = plan.order_a if top else plan.order_b
            slot = dict(zip(order, _slots(len(order)), strict=True))
            pdu_x = {p.id: slot[p.id] for p in pdus}
        else:
            pdu_x = {p.id: sum(rack_x[r] for r in p.racks) / len(p.racks) for p in pdus}
        sign = 1 if top else -1  # direction from UPS toward the racks
        ups_edge_y = ups_y + sign * UPS_H / 2
        pdu_near_ups = pdu_y - sign * PDU_H / 2
        pdu_near_rack = pdu_y + sign * PDU_H / 2
        rack_near = RACK_Y - sign * RACK_H / 2
        bus1 = (ups_edge_y + pdu_near_ups) / 2
        bus2 = (pdu_near_rack + rack_near) / 2
        for p in pdus:
            px = pdu_x[p.id]
            if trap_c:
                pts = [(ups_x, ups_edge_y), (px, pdu_near_ups)]
            else:
                pts = [(ups_x, ups_edge_y), (ups_x, bus1), (px, bus1), (px, pdu_near_ups)]
            edges.append(_edge(f"topo:edge:{p.ups}->{p.id}", pts, color))
            for rack_id in p.racks:
                rx = rack_x[rack_id]
                if trap_c:
                    pts = [(px, pdu_near_rack), (rx, rack_near)]
                else:
                    pts = [(px, pdu_near_rack), (px, bus2), (rx, bus2), (rx, rack_near)]
                edges.append(_edge(f"topo:edge:{p.id}->{rack_id}", pts, color))
        out += _node(f"UPS-{feed}", ups_x, ups_y, UPS_W, UPS_H, f"UPS-{feed}", pal)
        for p in pdus:
            out += _node(p.id, pdu_x[p.id], pdu_y, PDU_W, PDU_H, p.id, pal)
    for r in scene.racks:
        out += _node(r.id, rack_x[r.id], RACK_Y, rack_w, RACK_H, r.id, pal)

    frame = [
        el("rect", x=PANEL[0], y=PANEL[1], width=PANEL[2], height=PANEL[3], rx=6, fill=pal["panel"], stroke=pal["border"]),
        text("title:topology", 18, 380, "Power topology", 13, "Inter", 600, pal["text"]),
        text(None, 762, 380, "Feed A above the racks · Feed B below", 10, "Inter", 400, pal["text_muted"], "end"),
    ]
    return frame + edges + out  # edges first so nodes sit on top of line ends


def _edge(data_id: str, pts: list[tuple[float, float]], color: str) -> Element:
    return el(
        "polyline",
        data_id,
        "polyline",
        points=points_attr(pts),
        fill="none",
        stroke=color,
        stroke_width=1.6,
        stroke_linejoin="round",
    )
