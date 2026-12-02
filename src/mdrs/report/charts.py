"""Inline SVG charts for report.html, generated from analysis.json (rules.md 9.6: figures come from
result files by code). Colors follow the validated reference palette (categorical slots in fixed
order, a one-hue sequential ramp); every chart ships a legend for 2+ series, native <title>
tooltips on its marks, and a table view (the light-mode relief rule)."""

from __future__ import annotations

import html
from typing import Any

SEQ = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
SLOTS = 8
CELL_GRID = [["A0B0C0", "A1B0C0", "A0B1C0", "A1B1C0"], ["A0B0C1", "A1B0C1", "A0B1C1", "A1B1C1"]]


def e(text: Any) -> str:
    return html.escape(str(text))


def pct(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def series_var(i: int) -> str:
    return f"var(--series-{i % SLOTS + 1})"


def _svg(w: int, h: int, label: str, body: str) -> str:
    return f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="{e(label)}">{body}</svg>'


def table(headers: list[str], rows: list[list[Any]]) -> str:
    head = "".join(f"<th>{e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f'<details class="tv"><summary>Table view</summary><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></details>'


def legend(names: list[str]) -> str:
    if len(names) < 2:
        return ""
    items = "".join(f'<span class="lg"><i style="background:{series_var(i)}"></i>{e(n)}</span>' for i, n in enumerate(names))
    return f'<div class="legend">{items}</div>'


def heatmap(model: str, cells: dict[str, dict[str, Any]]) -> str:
    """The 8 cells as a 2 x 4 grid (columns A/B on-off, rows C off/on), one-hue ramp by accuracy."""
    w, h, x0, y0, cw, ch = 520, 190, 70, 34, 110, 66
    parts = []
    for j, label in enumerate(["A off · B off", "A on · B off", "A off · B on", "A on · B on"]):
        parts.append(f'<text x="{x0 + j * cw + cw / 2}" y="22" class="axis" text-anchor="middle">{label}</text>')
    for i, row in enumerate(CELL_GRID):
        parts.append(f'<text x="{x0 - 10}" y="{y0 + i * ch + ch / 2 + 4}" class="axis" text-anchor="end">C {"on" if i else "off"}</text>')
        for j, cell in enumerate(row):
            r = cells.get(cell, {})
            acc = r.get("acc")
            idx = min(len(SEQ) - 1, int((acc or 0) * (len(SEQ) - 1)))
            step = SEQ[idx] if acc is not None else "var(--surface-2)"
            # dark ink up to #257de0 (>= 4.5:1); white only from #2370cd (about 5:1) upward
            ink = "#ffffff" if acc is not None and idx >= 8 else "#191919"
            x, y = x0 + j * cw, y0 + i * ch
            tip = f"{cell}: {pct(acc)} ({r.get('correct', 0)}/{r.get('n', 0)}), 95% Wilson {pct(r.get('lo'))}–{pct(r.get('hi'))}"
            parts.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cw - 2}" height="{ch - 2}" rx="4" fill="{step}"><title>{e(tip)}</title></rect>')
            # inline style: the cell's own ink must win over the stylesheet's text colors
            parts.append(f'<text x="{x + cw / 2}" y="{y + 30}" text-anchor="middle" class="val" style="fill:{ink}">{pct(acc)}</text>')
            parts.append(f'<text x="{x + cw / 2}" y="{y + 48}" text-anchor="middle" class="small" style="fill:{ink}">{pct(r.get("lo"))}–{pct(r.get("hi"))}</text>')
    rows = [[c, pct(cells[c]["acc"]), f"{cells[c]['correct']}/{cells[c]['n']}", f"{pct(cells[c]['lo'])}–{pct(cells[c]['hi'])}"] for c in sum(CELL_GRID, []) if c in cells]
    return _svg(w, h, f"{model}: hero accuracy per trap cell", "".join(parts)) + table(["Cell", "Accuracy", "Correct", "95% Wilson"], rows)


def effect_bars(models: list[str], effects: dict[str, dict[str, Any]]) -> str:
    """Main effect of each trap (accuracy with the trap on minus off), per model, with bootstrap CIs."""
    traps = ["A", "B", "C"]
    names = {"A": "A: color-only state cue", "B": "B: no alarm log", "C": "C: crossing topology + rear view"}
    w, row_h, x0, x1 = 640, 22, 220, 590
    h = 30 + len(traps) * (len(models) * row_h + 14)
    lo = min([-0.6] + [effects[m][t]["lo"] or 0 for m in models for t in traps if effects.get(m)])
    hi = max([0.1] + [effects[m][t]["hi"] or 0 for m in models for t in traps if effects.get(m)])

    def sx(v: float) -> float:
        return x0 + (v - lo) / (hi - lo) * (x1 - x0)

    parts = [f'<line x1="{sx(0)}" x2="{sx(0)}" y1="16" y2="{h - 6}" class="ref"/>', f'<text x="{sx(0)}" y="12" class="small" text-anchor="middle">0</text>']
    y = 26
    rows = []
    for t in traps:
        parts.append(f'<text x="8" y="{y + 12}" class="axis">{e(names[t])}</text>')
        for i, m in enumerate(models):
            eff = effects.get(m, {}).get(t)
            if not eff or eff["value"] is None:
                continue
            v, a, b = eff["value"], eff["lo"] or eff["value"], eff["hi"] or eff["value"]
            left, right = min(sx(0), sx(v)), max(sx(0), sx(v))
            tip = f"{m}, trap {t}: {100 * v:+.1f} points (95% CI {100 * a:+.1f} to {100 * b:+.1f})"
            parts.append(f'<rect x="{left}" y="{y + 4}" width="{max(1.0, right - left)}" height="{row_h - 8}" rx="3" fill="{series_var(i)}"><title>{e(tip)}</title></rect>')
            parts.append(f'<line x1="{sx(a)}" x2="{sx(b)}" y1="{y + row_h / 2}" y2="{y + row_h / 2}" class="whisker"/>')
            label_x = sx(0) + 6 if v <= 0 else sx(0) - 6  # on the clear side of the zero line
            parts.append(f'<text x="{label_x}" y="{y + row_h / 2 + 4}" class="small" text-anchor="{"start" if v <= 0 else "end"}">{100 * v:+.1f}</text>')
            rows.append([m, t, f"{100 * v:+.1f}", f"{100 * a:+.1f} to {100 * b:+.1f}"])
            y += row_h
        y += 14
    return legend(models) + _svg(w, h, "Main effect of each trap on hero accuracy", "".join(parts)) + table(["Model", "Trap", "Effect (points)", "95% cluster bootstrap"], rows)


def forest(models: list[str], comp: dict[str, dict[str, Any]]) -> str:
    """Compounding ratio CR = predicted / observed accuracy per trap set, with bootstrap CIs; >1 compounds."""
    combos = ["AB", "AC", "BC", "ABC"]
    w, row_h, x0, x1 = 640, 20, 110, 620
    h = 30 + len(combos) * (len(models) * row_h + 12)
    vals = [comp[m][c]["cr"][k] for m in models for c in combos if comp.get(m) for k in ("lo", "hi") if comp[m][c]["cr"][k] is not None]
    top = min(4.0, max([1.6] + vals))

    def sx(v: float) -> float:
        return x0 + min(v, top) / top * (x1 - x0)

    parts = [f'<line x1="{sx(1)}" x2="{sx(1)}" y1="16" y2="{h - 6}" class="ref"/>', f'<text x="{sx(1)}" y="12" class="small" text-anchor="middle">CR = 1 (independent)</text>']
    y, rows = 24, []
    for c in combos:
        parts.append(f'<text x="8" y="{y + 12}" class="axis">traps {c}</text>')
        for i, m in enumerate(models):
            cr = comp.get(m, {}).get(c, {}).get("cr")
            if not cr or cr["value"] is None:
                y += row_h
                continue
            a, b = cr["lo"] if cr["lo"] is not None else cr["value"], cr["hi"] if cr["hi"] is not None else top
            cy = y + row_h / 2
            tip = f"{m}, {c}: CR {cr['value']:.2f} (95% CI {a:.2f}–{b:.2f})"
            parts.append(f'<line x1="{sx(a)}" x2="{sx(b)}" y1="{cy}" y2="{cy}" stroke="{series_var(i)}" stroke-width="2"/>')
            parts.append(f'<circle cx="{sx(cr["value"])}" cy="{cy}" r="5" fill="{series_var(i)}" stroke="var(--surface-1)" stroke-width="2"><title>{e(tip)}</title></circle>')
            rows.append([m, c, f"{cr['value']:.2f}", f"{a:.2f}–{b:.2f}"])
            y += row_h
        y += 12
    return legend(models) + _svg(w, h, "Compounding ratio per trap combination", "".join(parts)) + table(["Model", "Traps", "CR", "95% cluster bootstrap"], rows)


def funnel_chart(model: str, fun: dict[str, Any], slot: int) -> str:
    """Accuracy on probe k given probes 1..k-1 correct, base and all-on cells side by side."""
    steps = ["P1", "P2", "P3", "P4", "hero"]
    labels = {"P1": "P1 which device changed", "P2": "P2 its state", "P3": "P3 servers it feeds", "P4": "P4 unplugged cables", "hero": "hero | all probes right"}
    cells = [c for c in ("A0B0C0", "A1B1C1") if c in fun]
    w, x0, bw = 640, 190, 200
    h = 24 + len(steps) * 24
    parts, rows = [], []
    for j, cell in enumerate(cells):
        cx = x0 + j * (bw + 30)
        parts.append(f'<text x="{cx}" y="14" class="axis">{"base cell" if cell == "A0B0C0" else "all traps on"}</text>')
        values = [s["given_previous_correct"] for s in fun[cell]["steps"]] + [fun[cell]["hero_given_all_probes_correct"]]
        for i, (step, r) in enumerate(zip(steps, values, strict=True)):
            y = 22 + i * 24
            if j == 0:
                parts.append(f'<text x="8" y="{y + 13}" class="axis">{e(labels[step])}</text>')
            acc = r.get("acc") or 0
            tip = f"{cell} {step}: {pct(r.get('acc'))} of {r.get('n')}"
            parts.append(f'<rect x="{cx}" y="{y + 2}" width="{max(1.0, acc * bw)}" height="16" rx="3" fill="{series_var(slot)}"><title>{e(tip)}</title></rect>')
            parts.append(f'<text x="{cx + acc * bw + 4}" y="{y + 14}" class="small">{pct(r.get("acc"))} (n={r.get("n")})</text>')
            rows.append([cell, step, pct(r.get("acc")), r.get("n")])
    return _svg(w, h, f"{model}: step funnel", "".join(parts)) + table(["Cell", "Step", "Accuracy given earlier steps right", "n"], rows)


def breaking_chart(models: list[str], breaking: dict[str, dict[str, Any]]) -> str:
    """Hero accuracy along each swept dial (small multiples), with the 80% breaking threshold."""
    dials = sorted({d for m in models for d in breaking.get(m, {})})
    if not dials:
        return '<p class="muted">No dial sweep in these results.</p>'
    pw, ph, gap = 200, 150, 16
    w, h = len(dials) * (pw + gap), ph + 40
    parts, rows = [], []
    for k, dial in enumerate(dials):
        ox = k * (pw + gap) + 34
        parts.append(f'<text x="{ox}" y="14" class="axis">{e(dial)}</text>')
        sy = lambda v: 24 + (1 - v) * (ph - 30)  # noqa: E731
        parts.append(f'<line x1="{ox}" x2="{ox + pw - 40}" y1="{sy(0.8)}" y2="{sy(0.8)}" class="ref"/>')
        for t in (0, 0.5, 1):
            parts.append(f'<text x="{ox - 4}" y="{sy(t) + 4}" class="small" text-anchor="end">{int(t * 100)}%</text>')
        for li in range(5):
            parts.append(f'<text x="{ox + li * (pw - 40) / 4}" y="{ph + 10}" class="small" text-anchor="middle">L{li}</text>')
        for i, m in enumerate(models):
            curve = breaking.get(m, {}).get(dial, {}).get("curve", {})
            pts = [(ox + int(lv[1]) * (pw - 40) / 4, sy(r["acc"])) for lv, r in sorted(curve.items()) if r["acc"] is not None]
            if pts:
                parts.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{series_var(i)}" stroke-width="2"/>')
                for (x, y), (lv, r) in zip(pts, sorted(curve.items()), strict=False):
                    parts.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{series_var(i)}" stroke="var(--surface-1)" stroke-width="2"><title>{e(f"{m} {dial} {lv}: {pct(r["acc"])} (n={r["n"]})")}</title></circle>')
                    rows.append([m, dial, lv, pct(r["acc"]), r["n"]])
            brk = breaking.get(m, {}).get(dial, {}).get("breaking_level")
            rows.append([m, dial, "breaking level", brk or "none (stays at or above 80%)", ""])
    return legend(models) + _svg(w, h, "Breaking points per dial", "".join(parts)) + table(["Model", "Dial", "Level", "Accuracy", "n"], rows)


TAXONOMY = ["format_error", "missed_change", "wrong_device", "redundancy_error", "hidden_fault_miss", "topology_missing", "topology_extra", "other_wrong"]


def error_bars(models: list[str], errors: dict[str, dict[str, Any]]) -> str:
    """Primary error labels of wrong hero replies, one stacked bar per model (2px gaps between segments)."""
    w, x0, bw, row = 640, 120, 480, 28
    h = 16 + len(models) * row
    parts, rows = [], []
    for i, m in enumerate(models):
        totals: dict[str, int] = {}
        for counts in errors.get(m, {}).get("primary_by_cell", {}).values():
            for k, v in counts.items():
                totals[k] = totals.get(k, 0) + v
        n = sum(totals.values()) or 1
        y, x = 8 + i * row, float(x0)
        parts.append(f'<text x="8" y="{y + 14}" class="axis">{e(m)}</text>')
        for j, label in enumerate(TAXONOMY):
            c = totals.get(label, 0)
            if not c:
                continue
            seg = c / n * bw
            parts.append(f'<rect x="{x}" y="{y}" width="{max(1.0, seg - 2)}" height="18" rx="2" fill="{series_var(j)}"><title>{e(f"{m}: {label} {c} ({100 * c / n:.0f}%)")}</title></rect>')
            x += seg
            rows.append([m, label, c, f"{100 * c / n:.0f}%"])
    return legend(TAXONOMY) + _svg(w, h, "Error taxonomy of wrong hero replies", "".join(parts)) + table(["Model", "Primary error", "Replies", "Share"], rows)
