"""Checks on one rendered image: legibility, legibility after provider resizing, contrast, crossing
fairness and OCR read-back (architecture.md 9). They read the browser layout record and pixels."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from typing import Any

import numpy as np
from PIL import Image

from ..core import vtf_adapter
from ..core.geometry import angle_deg, intersection, segment_distance, segment_hits_box, segments
from ..core.schema import CheckResult, LayoutElement, LayoutRecord

PASS = CheckResult(status="pass")
LINE_KINDS = {"polyline", "line"}


def _fail(code: str, reason: str) -> CheckResult:
    return CheckResult(status="fail", code=code, reason=reason)


def _elements(layout: LayoutRecord, ids: list[str]) -> list[LayoutElement]:
    wanted = set(ids)
    return [e for e in layout.elements if e.data_id in wanted]


def legibility(
    layout: LayoutRecord,
    depends_on: list[str],
    answer_labels: list[str],
    question: str,
    sizes: dict[str, Any],
    clean_text: bool,
) -> CheckResult:
    """vtf grounding (text >= 9 px, inside the image, not overlapped; optionally no text collisions
    anywhere) plus our floors: LEDs >= 6 px, ports and sockets >= 8 px, cable strokes >= 1.5 px."""
    found = {e.data_id for e in layout.elements}
    missing = [d for d in depends_on if d not in found]
    if missing:
        return _fail("missing", f"{len(missing)} required elements not drawn, e.g. {missing[0]}")
    deps = _elements(layout, depends_on)
    hidden = [e.data_id for e in deps if not e.visible]
    if hidden:
        return _fail("hidden", f"{hidden[0]} is not visible")
    box_ids = [e.data_id for e in deps if e.kind not in LINE_KINDS]
    result = vtf_adapter.grounding_check(
        layout,
        box_ids,
        answer_labels,
        question,
        min_font_px=float(sizes["min_text_px"]),
        min_mark_px=3.0,
        clean_text=clean_text,
    )
    if result.status == "fail":
        return result
    W, H = layout.viewport.width, layout.viewport.height
    for e in deps:
        x, y, w, h = e.bbox
        if e.kind == "led" and min(w, h) < float(sizes["min_led_px"]) - 0.01:
            return _fail("too_small", f"{e.data_id} is {min(w, h):.1f}px, under {sizes['min_led_px']}px")
        if e.kind in ("socket", "outlet") and min(w, h) < float(sizes["min_port_px"]) - 0.01:
            return _fail("too_small", f"{e.data_id} is {min(w, h):.1f}px, under {sizes['min_port_px']}px")
        if e.kind in LINE_KINDS:
            if (e.stroke_px or 0) < float(sizes["min_stroke_px"]) - 0.01:
                return _fail("too_thin", f"{e.data_id} stroke {e.stroke_px}px")
            if not e.points or any(not (0 <= px <= W and 0 <= py <= H) for px, py in e.points):
                return _fail("clipped", f"{e.data_id} leaves the image")
    return PASS


def legibility_after_resize(
    layout: LayoutRecord, depends_on: list[str], models_cfg: dict[str, Any], render_cfg: dict[str, Any]
) -> CheckResult:
    """Simulate each enabled provider's downscaling and re-measure what the question needs."""
    fair = render_cfg["fairness"]
    long_edge = max(layout.viewport.width, layout.viewport.height)
    deps = _elements(layout, depends_on)
    gap = float(render_cfg["sizes"]["unplugged_gap_px"])
    for model in models_cfg.get("models", []):
        if not model.get("enabled", False):
            continue
        limit = float(model.get("max_long_edge") or fair["default_max_long_edge"])
        scale = min(1.0, limit / long_edge)
        if scale >= 1.0:
            continue
        for e in deps:
            if e.kind == "text" and (e.font_px or 0) * scale < float(fair["min_text_px_after_resize"]):
                return _fail("too_small_after_resize", f"{model['id']}: {e.data_id} becomes {(e.font_px or 0) * scale:.1f}px")
            if e.kind == "led" and min(e.bbox[2:]) * scale < float(fair["min_led_px_after_resize"]):
                return _fail("too_small_after_resize", f"{model['id']}: {e.data_id} becomes {min(e.bbox[2:]) * scale:.1f}px")
        if gap * scale < 6.0:
            return _fail("too_small_after_resize", f"{model['id']}: unplugged gap becomes {gap * scale:.1f}px")
    return PASS


def _luminance(rgb: np.ndarray) -> float:
    c = rgb / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2])


def contrast_ratio(a: np.ndarray, b: np.ndarray) -> float:
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _hex(color: str) -> np.ndarray:
    h = color.lstrip("#")
    return np.array([int(h[i : i + 2], 16) for i in (0, 2, 4)], dtype=float)


def _ring(img: np.ndarray, box: tuple[float, float, float, float], pad: int = 2) -> np.ndarray:
    x, y, w, h = (int(round(v)) for v in box)
    x0, y0 = max(x - pad, 0), max(y - pad, 0)
    x1, y1 = min(x + w + pad, img.shape[1] - 1), min(y + h + pad, img.shape[0] - 1)
    ring = np.concatenate([img[y0, x0:x1], img[y1, x0:x1], img[y0:y1, x0], img[y0:y1, x1]])
    return np.median(ring.astype(float), axis=0)


def contrast(layout: LayoutRecord, image: Image.Image, depends_on: list[str], fair: dict[str, Any]) -> CheckResult:
    """Text the question needs >= 4.5:1 against its surroundings; LEDs >= 3:1 against their well."""
    img = np.asarray(image.convert("RGB"))
    by_id = {e.data_id: e for e in layout.elements}
    for e in _elements(layout, depends_on):
        if e.kind == "text" and e.fill:
            ratio = contrast_ratio(_hex(e.fill), _ring(img, e.bbox))
            if ratio < float(fair["min_text_contrast"]):
                return _fail("low_contrast", f"{e.data_id} contrast {ratio:.2f}:1")
        if e.kind == "led" and e.fill:
            well = by_id.get(e.data_id.replace("led:", "ledwell:", 1))
            if well is None:
                continue
            x, y, w, h = well.bbox
            bg = img[int(y) + 1, int(x) + 1].astype(float)
            ratio = contrast_ratio(_hex(e.fill), bg)
            if ratio < float(fair["min_led_contrast"]):
                return _fail("low_contrast", f"{e.data_id} contrast {ratio:.2f}:1 against its well")
    return PASS


def _edge_nodes(data_id: str) -> tuple[str, str]:
    src, dst = data_id.removeprefix("topo:edge:").split("->")
    return src, dst


def crossings(layout: LayoutRecord, fair: dict[str, Any], expected: int) -> tuple[CheckResult, dict[str, Any]]:
    """Topology fairness: crossings >= 30 degrees, non-crossing edges >= 6 px apart, no edge under
    another node's label, and the drawn count equals what the planner reported."""
    min_angle, min_par = float(fair["min_crossing_deg"]), float(fair["min_parallel_px"])
    edges = [e for e in layout.elements if e.data_id.startswith("topo:edge:") and e.points]
    labels = {e.data_id.removeprefix("topo:label:"): e.bbox for e in layout.elements if e.data_id.startswith("topo:label:")}
    count, worst_angle, worst_gap = 0, 90.0, float("inf")
    for a, b in combinations(edges, 2):
        na, nb = set(_edge_nodes(a.data_id)), set(_edge_nodes(b.data_id))
        if na & nb:
            continue
        assert a.points is not None and b.points is not None
        for sa in segments(a.points):
            for sb in segments(b.points):
                if intersection(sa, sb) is not None:
                    count += 1
                    worst_angle = min(worst_angle, angle_deg(sa, sb))
                else:
                    worst_gap = min(worst_gap, segment_distance(sa, sb))
    info = {"count": count, "min_angle": round(worst_angle, 2), "min_gap": round(worst_gap, 2) if worst_gap != float("inf") else None}
    if count and worst_angle < min_angle:
        return _fail("shallow_crossing", f"a crossing at {worst_angle:.1f} degrees (min {min_angle:g})"), info
    if worst_gap < min_par:
        return _fail("crowded_edges", f"two edges {worst_gap:.1f}px apart (min {min_par:g})"), info
    for e in edges:
        own = set(_edge_nodes(e.data_id))
        assert e.points is not None
        for seg in segments(e.points):
            for node, box in labels.items():
                if node not in own and segment_hits_box(seg, box):
                    return _fail("edge_under_label", f"{e.data_id} passes under the {node} label"), info
    if count != expected:
        return _fail("crossing_count", f"{count} crossings drawn, planner reported {expected}"), info
    return PASS, info


def ocr_readback(image: Image.Image, layout: LayoutRecord, text_ids: list[str], workers: int = 4, min_rate: float = 0.9) -> CheckResult:
    """vtf's Tesseract read-back of every text the question depends on (skipped without Tesseract).

    OCR is independent evidence of legibility, as in vtf (`evidence/ocr.py`): every miss is listed
    for a person to judge. A task fails only when fewer than `min_rate` of its labels read back,
    so a rare OCR-engine slip on one glyph pair cannot reject an otherwise legible task (D-040)."""
    if not vtf_adapter.tesseract_available():
        return CheckResult(status="skip", code="no_tesseract", reason="Tesseract is not installed here (runs in Docker)")
    items = [e for e in _elements(layout, text_ids) if e.kind == "text" and e.text]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda e: (e, vtf_adapter.ocr_label(image, e)), items))
    misses = [(e.data_id, e.text, got) for e, (got, ok) in results if not ok]
    listed = "; ".join(f"{d}: {want!r} read as {got!r}" for d, want, got in misses[:5])
    if items and (len(items) - len(misses)) / len(items) < min_rate:
        return _fail("ocr_miss", f"{len(misses)} of {len(items)} labels not read back: {listed}")
    note = f"{len(items) - len(misses)} of {len(items)} labels read back" + (f"; misses kept for review: {listed}" if misses else "")
    return CheckResult(status="pass", reason=note)
