"""Rack rear-view geometry (design.md 6.4).

Each rack: a 42U frame, 2U servers at their U positions, two PSU sockets per server, a vertical PDU
strip on each side with an outlet level with each server, and a cable from every socket to its
outlet, colored by feed. A plugged cable ends in its socket (socket filled in the feed color); an
unplugged cable hangs from its outlet with its plug at least `unplugged_gap_px` from the empty
socket (outline only). Trap C off: logical view, feed A strip and PSU1 on the left, large feed
letters. Trap C on: true rear view, everything mirrored (feed A on the right), smaller letters.
"""

from __future__ import annotations

import math
from typing import Any

from ...core.schema import PSU, Rack, SceneSpec, Server
from .elements import Element, Mutation, el, mutation_of, points_attr, text

PANEL = (786, 362, 768, 608)
AREA = (798.0, 394.0, 744.0, 568.0)  # x, y, w, h for the rack grid
STRIP_W, SOCKET, OUTLET, CABLE_SPAN = 9.0, 8.0, 8.0, 18.0


def grid(n: int) -> tuple[int, int]:
    """(columns, rows) for n racks."""
    if n <= 5:
        return n, 1
    return math.ceil(n / 2), 2


def _feed_color(feed: str, pal: dict[str, str]) -> str:
    return pal["feed_a"] if feed == "A" else pal["feed_b"]


def rack_elements(
    scene: SceneSpec,
    trap_c: int,
    pal: dict[str, str],
    sizes: dict[str, Any],
    mutations: tuple[Mutation, ...] = (),
    area: tuple[float, float, float, float] = AREA,
    panel: tuple[float, float, float, float] = PANEL,
    title: str = "Rack rear cabling",
    subtitle: str | None = None,
    id_prefix: str = "",
) -> list[Element]:
    """Rack rear views laid out in `area` (default: the console's rack panel). `id_prefix` lets one
    page hold several rack panels (S4 before/after) without repeating data-ids."""
    cols, rows = grid(len(scene.racks))
    ax, ay, aw, ah = area
    cw, ch = aw / cols, ah / rows
    if subtitle is None:
        subtitle = "True rear view (hot aisle)" if trap_c else "Logical view · Feed A on the left"
    px, py, pw, ph = panel
    out: list[Element] = [
        el("rect", x=px, y=py, width=pw, height=ph, rx=6, fill=pal["panel"], stroke=pal["border"]),
        text("title:racks", px + 12, py + 18, title, 13, "Inter", 600, pal["text"]),
        text(None, px + pw - 12, py + 18, subtitle, 10, "Inter", 400, pal["text_muted"], "end"),
    ]
    all_servers = {s.id: s for r in scene.racks for s in r.servers}
    label_pos: dict[str, tuple[float, float]] = {}
    for i, rack in enumerate(scene.racks):
        cx, cy = ax + (i % cols) * cw, ay + (i // cols) * ch
        out += _rack(rack, cx, cy, cw, ch, trap_c, pal, sizes, mutations, label_pos)
    # Mutation: a label drawn over another server's label (legibility must catch it).
    for m in mutations:
        if m.kind == "overlap_label" and m.value in label_pos and m.target in all_servers:
            x, y = label_pos[m.value]
            out.append(text(f"label:{m.target}", x + 3, y, all_servers[m.target].label, 9, "JetBrains Mono", 400, pal["text"], "middle"))
    if id_prefix:
        for item in out:
            if "data-id" in item["attrs"]:
                item["attrs"]["data-id"] = id_prefix + item["attrs"]["data-id"]
    return out


def _rack(
    rack: Rack,
    cx: float,
    cy: float,
    cw: float,
    ch: float,
    trap_c: int,
    pal: dict[str, str],
    sizes: dict[str, Any],
    mutations: tuple[Mutation, ...],
    label_pos: dict[str, tuple[float, float]],
) -> list[Element]:
    fx, fy, fw, fh = cx + 4, cy + 20, cw - 8, ch - 26
    out: list[Element] = [
        text(f"racktitle:{rack.id}", cx + cw / 2, cy + 10, rack.id, 11, "JetBrains Mono", 700, pal["text"], "middle"),
        el("rect", f"rack:{rack.id}", "rack", x=fx, y=fy, width=fw, height=fh, rx=2, fill=pal["rack_bg"], stroke=pal["rack_frame"], stroke_width=2),
    ]
    left_feed, right_feed = ("B", "A") if trap_c else ("A", "B")
    strip_top, strip_bot = fy + 19, fy + fh - 5
    strips = {left_feed: fx + 5, right_feed: fx + fw - 5 - STRIP_W}
    letter_px = 9 if trap_c else 11
    for feed, sx in strips.items():
        out.append(el("rect", f"strip:{rack.id}:{feed}", "strip", x=sx, y=strip_top, width=STRIP_W, height=strip_bot - strip_top, rx=1.5, fill=pal["strip"]))
        out.append(text(f"striplabel:{rack.id}:{feed}", sx + STRIP_W / 2, fy + 10, feed, letter_px, "Inter", 700, pal["text"], "middle"))

    u_top, u_bot = strip_top + 2, strip_bot - 2
    ppu = (u_bot - u_top) / rack.height_u
    body_x0 = strips[left_feed] + STRIP_W + CABLE_SPAN
    body_x1 = strips[right_feed] - CABLE_SPAN
    gap = float(sizes["unplugged_gap_px"])
    for server in rack.servers:
        y0 = u_bot - (server.u + server.height_u - 1) * ppu
        y1 = u_bot - (server.u - 1) * ppu
        ymid = round((y0 + y1) / 2)
        out.append(el("rect", f"server:{server.id}", "server", x=body_x0, y=y0 + 0.5, width=body_x1 - body_x0, height=y1 - y0 - 1, rx=1.5, fill=pal["server"], stroke=pal["off"], stroke_width=1))
        if mutation_of(mutations, "drop_label", server.id) is None:
            lx = (body_x0 + body_x1) / 2
            if mutation_of(mutations, "clip_label", server.id) is not None:
                lx = 1560 - 4.0
            label_pos[server.id] = (lx, ymid)
            out.append(text(f"label:{server.id}", lx, ymid, server.label, 9, "JetBrains Mono", 400, pal["text"], "middle"))
        for psu in server.psus:
            left = (psu.feed == left_feed)
            out += _psu(rack, server, psu, left, strips[psu.feed], ymid, body_x0, body_x1, gap, pal, mutations)
    return out


def _psu(
    rack: Rack,
    server: Server,
    psu: PSU,
    left: bool,
    strip_x: float,
    ymid: float,
    body_x0: float,
    body_x1: float,
    gap: float,
    pal: dict[str, str],
    mutations: tuple[Mutation, ...],
) -> list[Element]:
    color = _feed_color(psu.feed, pal)
    key = f"{server.id}:{psu.id}"
    plugged = psu.plugged or mutation_of(mutations, "force_plugged", key) is not None
    sock_x = body_x0 + 2 if left else body_x1 - 2 - SOCKET
    out_x = strip_x + (STRIP_W - OUTLET) / 2
    outlet_y = ymid
    redirect = mutation_of(mutations, "cable_to_outlet", key)
    if redirect is not None and redirect.value:
        # Draw the cable to the outlet level with another server (the drawing no longer matches).
        outlet_y = ymid + _offset_to(rack, server, redirect.value)
    inner = strip_x + STRIP_W if left else strip_x  # strip edge facing the servers
    sock_edge = sock_x if left else sock_x + SOCKET
    out: list[Element] = [
        el("rect", f"outlet:{psu.pdu}:{psu.outlet:02d}", "outlet", x=out_x, y=ymid - OUTLET / 2, width=OUTLET, height=OUTLET, rx=1, fill="#E8EAEE", stroke="#1F2328", stroke_width=1),
    ]
    d = 1 if left else -1
    if plugged:
        pts = [(inner, outlet_y), (sock_edge, ymid)]
        cable = el("polyline", f"cable:{key}", "polyline", points=points_attr(pts), fill="none", stroke=color, stroke_width=2)
        socket = el("rect", f"psu:{key}", "socket", x=sock_x, y=ymid - SOCKET / 2, width=SOCKET, height=SOCKET, rx=1, fill=color, stroke="#1F2328", stroke_width=1)
        out += [cable, socket]
    else:
        end_x = inner + d * 8.0
        end_y = outlet_y + 4.0
        sock_cx = sock_x + SOCKET / 2
        while math.hypot(sock_cx - end_x, ymid - end_y) < gap:  # keep the plug clear of the socket
            end_x -= d * 1.0
        pts = [(inner, outlet_y), (inner + d * 4.0, outlet_y), (end_x, end_y)]
        cable = el("polyline", f"cable:{key}", "polyline", points=points_attr(pts), fill="none", stroke=color, stroke_width=2, stroke_linejoin="round")
        plug = el("rect", f"plug:{key}", "plug", x=end_x - 2.5, y=end_y - 1.0, width=5, height=4, rx=1, fill=color, stroke="#1F2328", stroke_width=0.8)
        socket = el("rect", f"psu:{key}", "socket", x=sock_x, y=ymid - SOCKET / 2, width=SOCKET, height=SOCKET, rx=1, fill="#FFFFFF", stroke="#1F2328", stroke_width=1)
        out += [cable, plug, socket]
    return out


def _offset_to(rack: Rack, server: Server, other_id: str) -> float:
    others = [s for s in rack.servers if s.id == other_id]
    if not others:
        return 14.0
    return (server.u - others[0].u) * 4.0 or 14.0
