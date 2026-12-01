"""Overlays for checking layout records by eye, and truth overlays for audit and showcase.

`draw_layout_overlay` outlines every element the browser reported (boxes, polyline points), so a
person can confirm the layout record matches the drawing (P0-B2). Truth overlays (design.md 13) are
built in `mdrs.families.datahall.overlay` on top of these helpers; they are never shown to models.
"""

from __future__ import annotations

from PIL import Image, ImageDraw

from ..core.schema import LayoutRecord

KIND_COLORS = {
    "text": (0, 120, 255),
    "led": (255, 0, 200),
    "polyline": (255, 120, 0),
    "line": (255, 120, 0),
}


def draw_layout_overlay(image: Image.Image, layout: LayoutRecord) -> Image.Image:
    out = image.convert("RGB").copy()
    draw = ImageDraw.Draw(out)
    for el in layout.elements:
        color = KIND_COLORS.get(el.kind, (0, 170, 90))
        x, y, w, h = el.bbox
        draw.rectangle([x, y, x + w, y + h], outline=color, width=1)
        if el.points:
            for px, py in el.points:
                draw.ellipse([px - 2, py - 2, px + 2, py + 2], outline=(220, 0, 0), width=1)
    return out
