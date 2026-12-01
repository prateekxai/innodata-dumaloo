"""Truth overlays (design.md 13): for audit and the showcase only, never shown to a model.

On top of a rendered variant: the failed PDU's tiles and topology node circled, its edges
highlighted, every empty (unplugged) socket circled, offline servers outlined in red and at-risk
servers in amber. Positions come from the browser layout record.
"""

from __future__ import annotations

from PIL import Image, ImageDraw

from ...core.schema import LayoutRecord, SceneSpec
from .solvers.s1_graph import solve_s1

RED, AMBER, MAGENTA = (214, 59, 59), (217, 154, 30), (200, 0, 160)


def truth_overlay(scene: SceneSpec, layout: LayoutRecord, image: Image.Image) -> Image.Image:
    sol = solve_s1(scene)
    out = image.convert("RGB").copy()
    draw = ImageDraw.Draw(out)
    by_id = {e.data_id: e for e in layout.elements}

    def box(data_id: str, color: tuple[int, int, int], pad: float = 3, width: int = 3) -> None:
        el = by_id.get(data_id)
        if el is not None:
            x, y, w, h = el.bbox
            draw.rectangle([x - pad, y - pad, x + w + pad, y + h + pad], outline=color, width=width)

    def ring(data_id: str, color: tuple[int, int, int], r: float = 9) -> None:
        el = by_id.get(data_id)
        if el is not None:
            x, y, w, h = el.bbox
            cx, cy = x + w / 2, y + h / 2
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=2)

    for device in sol.failed:
        for when in ("t0", "t1"):
            box(f"status:{device}@{when}", MAGENTA)
        box(f"topo:node:{device}", MAGENTA)
        for e in layout.elements:
            if e.data_id.startswith(f"topo:edge:{device}->") and e.points:
                draw.line([tuple(p) for p in e.points], fill=MAGENTA, width=4)
    for rack in scene.racks:
        for server in rack.servers:
            for psu in server.psus:
                if not psu.plugged:
                    ring(f"psu:{server.id}:{psu.id}", MAGENTA)
    for server_id in sol.offline:
        box(f"server:{server_id}", RED, pad=1, width=2)
    for server_id in sol.at_risk:
        box(f"server:{server_id}", AMBER, pad=1, width=2)
    return out
