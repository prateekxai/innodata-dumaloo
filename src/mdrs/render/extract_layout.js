// Layout extraction (architecture.md 7.4). Runs inside the page after document.fonts.ready.
// For every element with a data-id it reports what Chromium actually drew: the page box, the
// computed font size, fill and stroke colors, visibility and, for SVG polylines, polygons and
// lines, every point mapped to page pixels through getScreenCTM(). Output is sorted by data_id.
() => {
  const round = (v) => Math.round(v * 1000) / 1000;
  const toHex = (color) => {
    if (!color || color === "none" || color === "transparent") return null;
    const m = color.match(/rgba?\(([^)]+)\)/);
    if (!m) return color;
    const parts = m[1].split(",").map((s) => parseFloat(s.trim()));
    if (parts.length === 4 && parts[3] === 0) return null;
    return "#" + parts.slice(0, 3).map((v) => Math.round(v).toString(16).padStart(2, "0")).join("").toUpperCase();
  };
  const isVisible = (el, rect) => {
    if (rect.width <= 0 && rect.height <= 0) return false;
    let node = el;
    while (node && node.nodeType === 1) {
      const st = getComputedStyle(node);
      if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) return false;
      node = node.parentElement;
    }
    return true;
  };
  const svgPoints = (el) => {
    const ctm = el.getScreenCTM();
    if (!ctm) return null;
    const map = (x, y) => {
      const p = new DOMPoint(x, y).matrixTransform(ctm);
      return [round(p.x + window.scrollX), round(p.y + window.scrollY)];
    };
    const tag = el.tagName.toLowerCase();
    if (tag === "polyline" || tag === "polygon") {
      const out = [];
      for (let i = 0; i < el.points.numberOfItems; i++) {
        const p = el.points.getItem(i);
        out.push(map(p.x, p.y));
      }
      return out;
    }
    if (tag === "line") {
      return [map(el.x1.baseVal.value, el.y1.baseVal.value), map(el.x2.baseVal.value, el.y2.baseVal.value)];
    }
    return null;
  };
  const out = [];
  for (const el of document.querySelectorAll("[data-id]")) {
    const rect = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    const kind = el.getAttribute("data-kind") || el.tagName.toLowerCase();
    const isText = kind === "text" || kind === "button-text";
    const entry = {
      data_id: el.getAttribute("data-id"),
      kind: kind,
      bbox: [round(rect.x + window.scrollX), round(rect.y + window.scrollY), round(rect.width), round(rect.height)],
      visible: isVisible(el, rect),
      text: isText ? (el.textContent || "").replace(/\s+/g, " ").trim() : null,
      font_px: isText ? round(parseFloat(st.fontSize)) : null,
      fill: toHex(st.fill && st.fill !== "none" ? st.fill : (el instanceof SVGElement ? null : st.backgroundColor)),
      stroke: toHex(st.stroke),
      stroke_px: st.stroke && st.stroke !== "none" ? round(parseFloat(st.strokeWidth)) : null,
      points: el instanceof SVGElement ? svgPoints(el) : null,
    };
    out.push(entry);
  }
  out.sort((a, b) => (a.data_id < b.data_id ? -1 : a.data_id > b.data_id ? 1 : 0));
  return out;
}
