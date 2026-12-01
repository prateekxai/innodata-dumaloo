"""Scene + trap flags + render config -> render model (architecture.md 5 step 7, design.md 4-6).

The render model holds every element's position, precomputed here so the templates only emit it.
Traps edit this model only, never the scene (rules.md 1.7): the scene object is read, not copied.

Regions (design.md 4.2): header 0,0,1560,56; snapshot t0 0,56,780,300; snapshot t1 780,56,780,300;
topology 0,356,780,620; racks 780,356,780,620; footer 0,976,1560,124.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...core.schema import DeviceState, SceneSpec, TrapFlags
from .elements import Element, Mutation, el, mutation_of, text
from .rack_layout import rack_elements
from .topology_layout import TopologyPlan, plan_topology, topology_elements

STATE_WORD = {"OK": "OK", "WARNING": "WARNING", "FAILED": "FAILED", "OFF": "OFF"}
TILE_W, TILE_H, TILE_GAP, TILE_COLS = 118, 34, 7, 6


@dataclass(frozen=True)
class RenderModel:
    width: int
    height: int
    palette: dict[str, str]
    groups: dict[str, list[Element]]
    meta: dict[str, Any]


def devices_in_panel_order(scene: SceneSpec) -> list[str]:
    """Status-panel tile order (design.md 6.1): UPS row, PDUs by id, then switches."""
    return [u.id for u in scene.power.ups] + sorted(p.id for p in scene.power.pdus) + [s.id for s in scene.switches]


def _state_color(state: str, pal: dict[str, str]) -> str:
    return {"OK": pal["ok"], "WARNING": pal["warning"], "FAILED": pal["failed"], "OFF": pal["off"]}[state]


def _tint(state: str, pal: dict[str, str]) -> str:
    return {"OK": pal["tint_ok"], "WARNING": pal["tint_warning"], "FAILED": pal["tint_failed"], "OFF": pal["tint_off"]}[state]


def _icon(data_id: str, x: float, y: float, state: str, pal: dict[str, str]) -> list[Element]:
    """A 12 px state icon: a filled rounded square in the state color with a white glyph."""
    color = _state_color(state, pal)
    out = [el("rect", data_id, "icon", x=x, y=y, width=12, height=12, rx=3, fill=color)]
    if state == "OK":
        out.append(el("polyline", points=f"{x + 3},{y + 6.2} {x + 5.2},{y + 8.4} {x + 9},{y + 3.8}", fill="none", stroke="#FFFFFF", stroke_width=1.6))
    elif state == "FAILED":
        out.append(el("path", d=f"M{x + 3.6} {y + 3.6} L{x + 8.4} {y + 8.4} M{x + 8.4} {y + 3.6} L{x + 3.6} {y + 8.4}", stroke="#FFFFFF", stroke_width=1.6))
    elif state == "WARNING":
        out.append(el("path", d=f"M{x + 6} {y + 3} L{x + 6} {y + 7.2} M{x + 6} {y + 8.6} L{x + 6} {y + 9.4}", stroke="#FFFFFF", stroke_width=1.6))
    else:
        out.append(el("rect", x=x + 3.5, y=y + 3.5, width=5, height=5, rx=1, fill="#FFFFFF"))
    return out


def snapshot_elements(
    scene: SceneSpec, when: str, trap_a: int, led_px: int, pal: dict[str, str], mutations: tuple[Mutation, ...]
) -> list[Element]:
    snap = scene.timeline.t0 if when == "t0" else scene.timeline.t1
    x0 = 0 if when == "t0" else 780
    out: list[Element] = [
        el("rect", x=x0 + 6, y=62, width=768, height=288, rx=6, fill=pal["panel"], stroke=pal["border"]),
        text(f"title:snapshot@{when}", x0 + 18, 79, f"Status at {snap.label}", 13, "Inter", 600, pal["text"]),
        text(None, x0 + 762, 79, "Shift start" if when == "t0" else "Shift end", 10, "Inter", 400, pal["text_muted"], "end"),
    ]
    devices = devices_in_panel_order(scene)
    for i, dev in enumerate(devices):
        tx = x0 + 18 + (i % TILE_COLS) * (TILE_W + TILE_GAP)
        ty = 92 + (i // TILE_COLS) * (TILE_H + TILE_GAP)
        state: DeviceState = snap.device_state[dev]
        if when == "t1":
            m = mutation_of(mutations, "state_override", dev)
            if m is not None and m.value:
                state = m.value  # type: ignore[assignment]
        sid = f"{dev}@{when}"
        if trap_a:
            out.append(el("rect", f"status:{sid}", "tile", x=tx, y=ty, width=TILE_W, height=TILE_H, rx=4, fill=pal["panel"], stroke=pal["border"], stroke_width=1))
            out.append(text(f"tilelabel:{sid}", tx + 9, ty + TILE_H / 2, dev, 11, "JetBrains Mono", 400, pal["text"]))
            cx, cy = tx + TILE_W - 18, ty + TILE_H / 2
            half = led_px / 2 + 4
            out.append(el("rect", f"ledwell:{sid}", "well", x=cx - half, y=cy - half, width=2 * half, height=2 * half, rx=3, fill=pal["led_well"]))
            out.append(el("circle", f"led:{sid}", "led", cx=cx, cy=cy, r=led_px / 2, fill=_state_color(state, pal)))
        else:
            out.append(el("rect", f"status:{sid}", "tile", x=tx, y=ty, width=TILE_W, height=TILE_H, rx=4, fill=_tint(state, pal), stroke=_state_color(state, pal), stroke_width=2))
            out.append(text(f"tilelabel:{sid}", tx + 9, ty + 11, dev, 11, "JetBrains Mono", 400, pal["text"]))
            out += _icon(f"icon:{sid}", tx + 9, ty + 18, state, pal)
            out.append(text(f"badge:{sid}", tx + 26, ty + 24, STATE_WORD[state], 10, "Inter", 700, pal["text"]))

    rows = (len(devices) + TILE_COLS - 1) // TILE_COLS
    y = 92 + rows * (TILE_H + TILE_GAP) + 8
    inlet = [(k, v) for k, v in sorted(snap.readings.items()) if k.endswith(".inlet_c")]
    gbps = [(k, v) for k, v in sorted(snap.readings.items()) if k.endswith(".gbps")]
    out.append(text(None, x0 + 18, y, "Rack inlet temperature (°C)", 10, "Inter", 600, pal["text_muted"]))
    y += 14
    for i, (key, value) in enumerate(inlet):
        col, row = i % 8, i // 8
        out.append(text(f"reading:{key}@{when}", x0 + 18 + col * 93, y + row * 14, f"{key.split('.')[0]} {value:.1f}", 10, "JetBrains Mono", 400, pal["text"]))
    y += ((len(inlet) + 7) // 8) * 14 + 4
    out.append(text(None, x0 + 18, y, "Switch throughput (Gb/s)", 10, "Inter", 600, pal["text_muted"]))
    y += 14
    for i, (key, value) in enumerate(gbps):
        out.append(text(f"reading:{key}@{when}", x0 + 18 + i * 110, y, f"{key.split('.')[0]} {value:.1f}", 10, "JetBrains Mono", 400, pal["text"]))
    return out


def header_elements(scene: SceneSpec, pal: dict[str, str]) -> list[Element]:
    out: list[Element] = [
        el("rect", x=0, y=0, width=1560, height=56, fill=pal["panel"]),
        el("line", x1=0, y1=55.5, x2=1560, y2=55.5, stroke=pal["border"], stroke_width=1),
        text("title:site", 18, 20, f"{scene.site.name} · {scene.site.hall}", 16, "Inter", 600, pal["text"]),
        text(None, 18, 40, "Shift handover view · power status at 08:00 and 16:00", 11, "Inter", 400, pal["text_muted"]),
    ]
    x = 860.0
    out.append(text(None, x, 28, "Status colors:", 11, "Inter", 600, pal["text_muted"]))
    x += 86
    for state in ("OK", "WARNING", "FAILED", "OFF"):
        out.append(el("circle", f"legend:{state}", "legend", cx=x + 5, cy=28, r=5, fill=_state_color(state, pal)))
        out.append(text(f"legendlabel:{state}", x + 14, 28, state, 11, "Inter", 400, pal["text"]))
        x += 22 + len(state) * 7.2
    x += 16
    out.append(text(None, x, 28, "Cables:", 11, "Inter", 600, pal["text_muted"]))
    x += 50
    for feed in ("A", "B"):
        color = pal["feed_a"] if feed == "A" else pal["feed_b"]
        out.append(el("line", f"legend:feed{feed}", "legend", x1=x, y1=28, x2=x + 18, y2=28, stroke=color, stroke_width=3))
        out.append(text(None, x + 24, 28, f"Feed {feed}", 11, "Inter", 400, pal["text"]))
        x += 78
    return out


def footer_elements(scene: SceneSpec, trap_b: int, pal: dict[str, str]) -> list[Element]:
    out: list[Element] = [el("rect", x=6, y=982, width=1548, height=112, rx=6, fill=pal["panel"], stroke=pal["border"])]
    if trap_b:
        out.append(text("title:facility", 18, 999, "Facility readings at 16:00", 12, "Inter", 600, pal["text"]))
        x = 18.0
        for i, reading in enumerate(scene.facility):
            out.append(text(f"facility:{i}", x, 1030, f"{reading.label}: {reading.value}", 11, "Inter", 400, pal["text"]))
            x += 200
        return out
    out.append(text("title:log", 18, 999, "Alarm log (this shift)", 12, "Inter", 600, pal["text"]))
    for label, x in (("Time", 18), ("Device", 70), ("Event", 170), ("Severity", 1260), ("Action", 1440)):
        out.append(text(None, x, 1015, label, 10, "Inter", 600, pal["text_muted"]))
    for n, entry in enumerate(scene.timeline.log):
        y = 1030 + n * 15
        out.append(text(f"log:time:{n}", 18, y, entry.time, 10, "JetBrains Mono", 400, pal["text"]))
        out.append(text(f"log:device:{n}", 70, y, entry.device, 10, "JetBrains Mono", 400, pal["text"]))
        out.append(text(f"log:event:{n}", 170, y, entry.message, 10, "Inter", 400, pal["text"]))
        sev_color = pal["failed"] if entry.severity == "critical" else pal["text_muted"]
        out.append(text(f"log:severity:{n}", 1260, y, entry.severity.upper(), 9, "Inter", 700, sev_color))
        out.append(el("rect", f"ack:{entry.device}" if entry.severity == "critical" else f"ackbtn:{n}", "button", x=1440, y=y - 6.5, width=84, height=13, rx=3, fill="#EEF1F5", stroke=pal["border"]))
        out.append(text(f"acktext:{n}", 1482, y, "Acknowledge", 9, "Inter", 600, pal["text"], "middle"))
    return out


def build_render_model(
    scene: SceneSpec,
    traps: TrapFlags,
    render_cfg: dict[str, Any],
    plan: TopologyPlan | None = None,
    mutations: tuple[Mutation, ...] = (),
) -> RenderModel:
    """Everything the templates need to draw one variant of a scene."""
    pal = render_cfg["palette"]
    canvas = render_cfg["canvas"]
    plan = plan or plan_topology(scene, render_cfg["fairness"])
    groups = {
        "background": [el("rect", x=0, y=0, width=canvas["width"], height=canvas["height"], fill=pal["bg"])],
        "header": header_elements(scene, pal),
        "snapshot_t0": snapshot_elements(scene, "t0", traps.A, scene.dials.led_px, pal, mutations),
        "snapshot_t1": snapshot_elements(scene, "t1", traps.A, scene.dials.led_px, pal, mutations),
        "topology": topology_elements(scene, traps.C, plan, pal),
        "racks": rack_elements(scene, traps.C, pal, render_cfg["sizes"], mutations),
        "footer": footer_elements(scene, traps.B, pal),
    }
    meta = {
        "cell": traps.cell,
        "crossings_drawn": plan.crossings if traps.C else 0,
        "crossings_planned": plan.crossings,
        "min_crossing_deg": plan.min_angle,
        "pdu_order_a": list(plan.order_a) if traps.C else sorted(p.id for p in scene.power.pdus if p.feed == "A"),
        "pdu_order_b": list(plan.order_b) if traps.C else sorted(p.id for p in scene.power.pdus if p.feed == "B"),
    }
    return RenderModel(width=int(canvas["width"]), height=int(canvas["height"]), palette=pal, groups=groups, meta=meta)
