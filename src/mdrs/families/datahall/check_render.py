"""Family pixel probes (architecture.md 9: `render_matches_data`, `change_visibility`).

Unlike solver S3, these probes know the scene: they check that every element the scene implies was
drawn where the layout record says, in the right color. Probes read pixels at layout boxes:

- every status cue (LED or icon) at 08:00 and 16:00 shows its device's state color;
- every PSU socket is filled with its feed color when plugged and white when unplugged;
- every cable starts inside its own outlet box; plugged cables end in their socket;
- an unplugged cable's plug hangs at least `unplugged_gap_px` from its socket;
- the strip letters sit on the side the trap-C orientation says (feed A left in the logical view).
"""

from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image

from ...core.geometry import center, inside
from ...core.schema import CheckResult, LayoutRecord, SceneSpec, TrapFlags
from .timeline import power_devices

STATE_KEYS = {"OK": "ok", "WARNING": "warning", "FAILED": "failed", "OFF": "off"}
MIN_CHANGED_PX = 12  # a changed status cue must differ in at least this many pixels
NOISE_PX = 4  # anti-aliasing noise allowed on an unchanged tile


def _rgb(hex_color: str) -> np.ndarray:
    h = hex_color.lstrip("#")
    return np.array([int(h[i : i + 2], 16) for i in (0, 2, 4)], dtype=float)


def _px(img: np.ndarray, x: float, y: float, r: int = 1) -> np.ndarray:
    xi, yi = int(x), int(y)
    patch = img[max(yi - r, 0) : yi + r + 1, max(xi - r, 0) : xi + r + 1].reshape(-1, 3).astype(float)
    return np.median(patch, axis=0)


def _close(a: np.ndarray, b: np.ndarray, tol: float = 40.0) -> bool:
    return float(np.linalg.norm(a - b)) <= tol


def _fail(code: str, reason: str) -> CheckResult:
    return CheckResult(status="fail", code=code, reason=reason)


def render_matches_data(
    scene: SceneSpec, traps: TrapFlags, layout: LayoutRecord, image: Image.Image, render_cfg: dict[str, Any]
) -> CheckResult:
    pal = render_cfg["palette"]
    gap_min = float(render_cfg["sizes"]["unplugged_gap_px"]) - 0.5
    img = np.asarray(image.convert("RGB"))
    by_id = {e.data_id: e for e in layout.elements}

    for when, snap in (("t0", scene.timeline.t0), ("t1", scene.timeline.t1)):
        for device, state in snap.device_state.items():
            cue_id = f"led:{device}@{when}" if traps.A else f"icon:{device}@{when}"
            cue = by_id.get(cue_id)
            if cue is None or not cue.visible:
                return _fail("missing_cue", f"{cue_id} is not drawn")
            x, y, w, h = cue.bbox
            pixel = _px(img, x + w / 2, y + h / 2) if traps.A else _px(img, x + 1.8, y + h / 2, r=0)
            want = _rgb(pal[STATE_KEYS[state]])
            if not _close(pixel, want):
                return _fail("wrong_state_color", f"{cue_id} shows {pixel.astype(int).tolist()}, expected {state}")

    for rack in scene.racks:
        strips = {f: by_id.get(f"strip:{rack.id}:{f}") for f in ("A", "B")}
        if strips["A"] is None or strips["B"] is None:
            return _fail("missing_strip", f"rack {rack.id} strips not drawn")
        a_left = strips["A"].bbox[0] < strips["B"].bbox[0]
        if a_left == bool(traps.C):
            return _fail("orientation", f"rack {rack.id}: feed A strip on the wrong side for cell {traps.cell}")
        for server in rack.servers:
            for psu in server.psus:
                key = f"{server.id}:{psu.id}"
                sock, cable = by_id.get(f"psu:{key}"), by_id.get(f"cable:{key}")
                outlet = by_id.get(f"outlet:{psu.pdu}:{psu.outlet:02d}")
                if sock is None or cable is None or outlet is None or not cable.points:
                    return _fail("missing_cable", f"{key}: socket, cable or outlet not drawn")
                own, other = strips[psu.feed], strips["B" if psu.feed == "A" else "A"]
                assert own is not None and other is not None
                sx = center(sock.bbox)[0]
                if abs(sx - center(own.bbox)[0]) >= abs(sx - center(other.bbox)[0]):
                    return _fail("socket_side", f"{key}: socket is not on its feed's side")
                if not inside(cable.points[0], outlet.bbox, tol=1.5):
                    return _fail("wrong_outlet", f"{key}: cable does not start at {psu.pdu} outlet {psu.outlet:02d}")
                scx, scy = center(sock.bbox)
                fill = _px(img, scx, scy)
                feed_color = _rgb(pal["feed_a"] if psu.feed == "A" else pal["feed_b"])
                if psu.plugged:
                    if not _close(fill, feed_color):
                        return _fail("socket_color", f"{key}: plugged socket shows {fill.astype(int).tolist()}")
                    if not inside(cable.points[-1], sock.bbox, tol=1.5):
                        return _fail("cable_end", f"{key}: plugged cable does not end in its socket")
                else:
                    if not bool(np.all(fill > 235)):
                        return _fail("socket_color", f"{key}: unplugged socket is not empty")
                    ex, ey = cable.points[-1]
                    if float(np.hypot(ex - scx, ey - scy)) < gap_min:
                        return _fail("plug_gap", f"{key}: plug hangs closer than {gap_min + 0.5:g}px to its socket")
    return CheckResult(status="pass")


def change_visibility(scene: SceneSpec, traps: TrapFlags, layout: LayoutRecord, image: Image.Image) -> CheckResult:
    """The failed device's cue visibly differs between the 08:00 and 16:00 panels; no other power
    device's tile changes; distractor changes never touch a power device's status (rules.md 6.7)."""
    power = set(power_devices(scene.power))
    for change in scene.timeline.distractor_changes:
        if change.element.startswith("status:") and change.element.split(":", 1)[1] in power:
            return _fail("distractor_on_status", f"distractor change touches {change.element}")
    by_id = {e.data_id: e for e in layout.elements}
    img = np.asarray(image.convert("RGB")).astype(np.int16)
    for device in sorted(power):
        before = scene.timeline.t0.device_state[device]
        after = scene.timeline.t1.device_state[device]
        t0, t1 = by_id.get(f"status:{device}@t0"), by_id.get(f"status:{device}@t1")
        if t0 is None or t1 is None:
            return _fail("missing_tile", f"{device} tile not drawn in both panels")
        x0, y0, w, h = (int(round(v)) for v in t0.bbox)
        x1, y1 = int(round(t1.bbox[0])), int(round(t1.bbox[1]))
        a = img[y0 - 1 : y0 + h + 1, x0 - 1 : x0 + w + 1]
        b = img[y1 - 1 : y1 + h + 1, x1 - 1 : x1 + w + 1]
        if a.shape != b.shape:
            return _fail("tile_geometry", f"{device} tiles differ in size")
        # Identical shapes at different x can differ by a pixel or two of edge anti-aliasing, so
        # only strong differences count, and an unchanged tile may show up to NOISE_PX of them.
        changed = int((np.abs(a - b).sum(axis=2) > 60).sum())
        if before != after and changed < MIN_CHANGED_PX:
            return _fail("change_invisible", f"{device} changed {before}->{after} but only {changed} px differ")
        if before == after and changed > NOISE_PX:
            return _fail("spurious_change", f"{device} did not change but {changed} px of its tile differ")
    return CheckResult(status="pass")
