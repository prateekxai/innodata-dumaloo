"""Pages for the supporting templates (design.md 6.5, 9.3-9.6): the S1 trend chart, the S2
counterfactual rack and the S4 before/after rack panels. Same canvas, fonts and palette as the
console; every element a question depends on has a data-id."""

from __future__ import annotations

from typing import Any

from ...core.schema import Rack, SceneSpec
from .elements import Element, el, points_attr, text
from .rack_layout import rack_elements
from .render_spec import RenderModel


def _page(groups: dict[str, list[Element]], render_cfg: dict[str, Any], meta: dict[str, Any]) -> RenderModel:
    pal, canvas = render_cfg["palette"], render_cfg["canvas"]
    bg = [el("rect", x=0, y=0, width=canvas["width"], height=canvas["height"], fill=pal["bg"])]
    return RenderModel(width=int(canvas["width"]), height=int(canvas["height"]), palette=pal, groups={"background": bg, **groups}, meta=meta)


def header(scene: SceneSpec, title: str, pal: dict[str, str]) -> list[Element]:
    return [
        el("rect", x=0, y=0, width=1560, height=56, fill=pal["panel"]),
        text("title:site", 18, 20, f"{scene.site.name} · {scene.site.hall}", 16, "Inter", 600, pal["text"]),
        text("title:view", 18, 40, title, 11, "Inter", 400, pal["text_muted"]),
    ]


def chart_page(scene: SceneSpec, data: dict[str, Any], render_cfg: dict[str, Any], point_override: dict[str, float] | None = None) -> RenderModel:
    """S1: PDU load (%) from 08:00 to 16:00; honest axis from 0 or a truncated baseline."""
    pal = render_cfg["palette"]
    x0, y0, w, h = 160.0, 160.0, 1240.0, 760.0
    lo, hi, step = data["axis_min"], data["axis_max"], 5
    values = dict(data["values"])
    for k, v in (point_override or {}).items():
        values[k] = v

    def sy(v: float) -> float:
        return y0 + h - (v - lo) / (hi - lo) * h

    hours = list(values)
    sx = {hhmm: x0 + i * w / (len(hours) - 1) for i, hhmm in enumerate(hours)}
    out = [
        el("rect", x=100, y=90, width=1360, height=900, rx=8, fill=pal["panel"], stroke=pal["border"]),
        text("title:chart", 160, 122, f"{data['pdu']} load (%) between 08:00 and 16:00", 18, "Inter", 600, pal["text"]),
    ]
    v = lo
    while v <= hi + 1e-9:
        y = sy(v)
        out.append(el("line", x1=x0, y1=y, x2=x0 + w, y2=y, stroke="#E3E6EB", stroke_width=1))
        out.append(text(f"ytick:{int(v)}", x0 - 12, y, f"{int(v)}", 12, "JetBrains Mono", 400, pal["text"], "end"))
        v += step
    out.append(el("line", x1=x0, y1=y0 + h, x2=x0 + w, y2=y0 + h, stroke=pal["text_muted"], stroke_width=1.5))
    out.append(el("line", x1=x0, y1=y0, x2=x0, y2=y0 + h, stroke=pal["text_muted"], stroke_width=1.5))
    for hhmm in hours:
        out.append(text(f"xtick:{hhmm}", sx[hhmm], y0 + h + 22, hhmm, 12, "JetBrains Mono", 400, pal["text"], "middle"))
    pts = [(sx[k], sy(values[k])) for k in hours]
    out.append(el("polyline", "series:load", "polyline", points=points_attr(pts), fill="none", stroke=pal["feed_a"], stroke_width=2.5))
    for k in hours:
        out.append(el("circle", f"point:{k}", "point", cx=sx[k], cy=sy(values[k]), r=5, fill=pal["feed_a"], stroke="#FFFFFF", stroke_width=2))
    out.append(text(None, x0, y0 + h + 52, "Load in percent of rated capacity", 12, "Inter", 400, pal["text_muted"]))
    return _page({"header": header(scene, "PDU load trend", pal), "chart": out}, render_cfg, {"axis_min": lo})


def count_page(scene: SceneSpec, racks: list[Rack], target: str, n_psus: int, render_cfg: dict[str, Any]) -> RenderModel:
    """S2: three rack rear views; one server drawn with an unusual number of PSU sockets."""
    pal = render_cfg["palette"]
    view = scene.model_copy(update={"racks": racks})
    els = rack_elements(view, 0, pal, render_cfg["sizes"], area=(120.0, 120.0, 1320.0, 900.0), panel=(100.0, 80.0, 1360.0, 960.0), title="Rack rear view", subtitle="Feed A on the left")
    # Replace the target server's two sockets with n sockets in a row (counterfactual hardware).
    body = next(e for e in els if e["attrs"].get("data-id") == f"server:{target}")
    bx, by = float(body["attrs"]["x"]), float(body["attrs"]["y"])
    bw, bh = float(body["attrs"]["width"]), float(body["attrs"]["height"])
    keep = [e for e in els if not e["attrs"].get("data-id", "").startswith((f"psu:{target}:", f"cable:{target}:", f"plug:{target}:"))]
    size, gap = 8.0, 6.0
    start = bx + 4
    for i in range(n_psus):
        color = pal["feed_a"] if i % 2 == 0 else pal["feed_b"]
        keep.append(el("rect", f"psu:{target}:PSU{i + 1}", "socket", x=start + i * (size + gap), y=by + bh / 2 - size / 2, width=size, height=size, rx=1, fill=color, stroke="#1F2328", stroke_width=1))
    return _page({"header": header(scene, "Rack rear view", pal), "racks": keep}, render_cfg, {})


def verify_page(scene: SceneSpec, before: Rack, after: Rack, render_cfg: dict[str, Any]) -> RenderModel:
    """S4: the same rack before and after a technician's action, side by side (logical view)."""
    pal = render_cfg["palette"]
    out: list[Element] = []
    for prefix, rack, x, label in (("before:", before, 100.0, "Before the visit (08:00)"), ("after:", after, 800.0, "After the visit (16:00)")):
        view = scene.model_copy(update={"racks": [rack]})
        out += rack_elements(view, 0, pal, render_cfg["sizes"], area=(x + 150, 130.0, 360.0, 880.0), panel=(x, 90.0, 660.0, 960.0), title=label, subtitle="Feed A on the left", id_prefix=prefix)
    return _page({"header": header(scene, "Technician visit check", pal), "racks": out}, render_cfg, {})
