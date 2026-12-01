"""`mdrs report`: report.html built only from result files (design.md 14, rules.md 9).

Sections: headline findings with intervals, 8-cell heatmaps, main effects, compounding forest plot,
GEE interaction terms, step funnel, perception versus reasoning, breaking points, error taxonomy,
supporting templates and contrast pairs, an example gallery with truth overlays, and methods
(validation table, exclusions, reuse, limitations). Every number names its source file. Results
from simulated models carry a "SIMULATED DATA, NOT REAL MODEL RESULTS" watermark; it disappears
only when every model in the results is a real model.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from PIL import Image

from ..core.hashing import read_json
from ..core.runio import read_jsonl, read_tasks
from ..core.schema import LayoutRecord, SceneSpec
from ..families.datahall.overlay import truth_overlay
from . import charts
from .charts import e, pct

WATERMARK = "SIMULATED DATA, NOT REAL MODEL RESULTS"
STYLE = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")


def _rel(target: Path, start: Path) -> str:
    return os.path.relpath(target, start).replace(os.sep, "/")


def headline(models: dict[str, Any]) -> list[str]:
    lines = []
    for m, a in models.items():
        f = a.get("factorial") or {}
        cells = f.get("cells", {})
        if not cells:
            continue
        base, allon = cells.get("A0B0C0", {}), cells.get("A1B1C1", {})
        s = (
            f"<b>{e(m)}</b>: {pct(base.get('acc'))} on the base cell (95% CI {pct(base.get('lo'))}–{pct(base.get('hi'))}) "
            f"versus {pct(allon.get('acc'))} with all three traps on ({pct(allon.get('lo'))}–{pct(allon.get('hi'))})."
        )
        effects = f.get("main_effects", {})
        if effects:
            worst = min(effects, key=lambda t: effects[t]["value"] if effects[t]["value"] is not None else 0)
            w = effects[worst]
            s += f" The costliest single trap is {worst} ({100 * (w['value'] or 0):+.1f} points, CI {100 * (w['lo'] or 0):+.1f} to {100 * (w['hi'] or 0):+.1f})."
        cr = f.get("compounding", {}).get("ABC", {}).get("cr", {})
        if cr.get("value") is not None:
            verdict = "compound" if (cr.get("lo") or 0) > 1 else "do not clearly compound"
            s += f" Traps {verdict}: CR(ABC) = {cr['value']:.2f} (CI {cr.get('lo') or 0:.2f}–{cr.get('hi') if cr.get('hi') is not None else float('inf'):.2f})."
        p = a.get("perception", {})
        if "A1B1C1" in p:
            s += f" On the all-on cell, {pct(p['A1B1C1']['perception_failure_rate']['acc'])} of scenes are perception failures (text-only right, image wrong)."
        lines.append(s)
    return lines


def _gallery(tasks_dir: Path, results_dir: Path, scores: list[dict[str, Any]], replies: list[dict[str, Any]], limit: int = 4) -> str:
    tasks = {t.id: t for t in read_tasks(tasks_dir)}
    picks = [t for t in tasks.values() if t.template == "hero_pdu_failure" and t.cell in ("A0B0C0", "A1B1C1")][: limit]
    overlays = results_dir / "overlays"
    overlays.mkdir(parents=True, exist_ok=True)
    cards = []
    by_task: dict[str, list[dict[str, Any]]] = {}
    for r in replies:
        if r["condition"] == "image":
            by_task.setdefault(r["task_id"], []).append(r)
    score_of = {(s["model"], s["task_id"], s["condition"]): s for s in scores}
    for t in picks:
        scene = SceneSpec.model_validate(read_json(tasks_dir / "scenes" / f"{t.scene_id}.json"))
        layout = LayoutRecord.model_validate(read_json(tasks_dir / t.layouts[0]))
        image = Image.open(tasks_dir / t.images[0])
        ov_path = overlays / f"{t.id}.png"
        truth_overlay(scene, layout, image).save(ov_path)
        rows = []
        for r in sorted(by_task.get(t.id, []), key=lambda r: r["model"]):
            s = score_of.get((r["model"], t.id, "image"), {})
            mark = '<span class="ok">correct</span>' if s.get("correct") else '<span class="bad">wrong</span>' if s.get("correct") is False else "excluded"
            rows.append(f"<li>{e(r['model'])}: {mark} {e(s.get('primary_error') or '')}<pre>{e(r['raw'][:400])}</pre></li>")
        cards.append(
            f'<div class="card"><h3>{e(t.id)}</h3>'
            f'<a href="{e(_rel(tasks_dir / t.images[0], results_dir))}"><img src="{e(_rel(tasks_dir / t.images[0], results_dir))}" alt="{e(t.id)} console image" loading="lazy"></a>'
            f'<p class="muted">Truth overlay (never shown to models):</p><img src="overlays/{e(ov_path.name)}" alt="truth overlay" loading="lazy">'
            f"<p>{e(t.question)}</p><p><b>Reference answer</b> (computed by solver S1, confirmed by S2 and S3):</p>"
            f"<pre>{e(json.dumps(t.answer.value))}</pre><ul>{''.join(rows)}</ul></div>"
        )
    return f'<div class="grid2">{"".join(cards)}</div>'


def _validation(tasks_dir: Path) -> str:
    report = read_json(tasks_dir / "validation_report.json") if (tasks_dir / "validation_report.json").is_file() else {}
    summary = read_json(tasks_dir / "summary.json") if (tasks_dir / "summary.json").is_file() else {}
    rows = "".join(
        f"<tr><td>{e(k)}</td><td>{v.get('pass', 0)}</td><td>{v.get('fail', 0)}</td><td>{v.get('skip', 0)}</td></tr>"
        for k, v in report.get("checks", {}).items()
    )
    return (
        f"<p>{summary.get('accepted', '?')} accepted of {summary.get('candidates', '?')} candidates "
        f"(acceptance {pct(summary.get('acceptance_rate'))}); rejection reasons: {e(json.dumps(report.get('rejection_reasons', {})))}.</p>"
        f"<table><thead><tr><th>Check</th><th>pass</th><th>fail</th><th>skip</th></tr></thead><tbody>{rows}</tbody></table>"
        f'<p class="source">Source: {e(tasks_dir / "validation_report.json")}</p>'
    )


def write_report(results_dir: Path, tasks_dir: Path) -> Path:
    analysis = read_json(results_dir / "analysis.json")
    models: dict[str, Any] = analysis["models"]
    names = sorted(models)
    simulated = bool(analysis.get("simulated", True))
    scores = read_jsonl(results_dir / "scores.jsonl")
    replies = read_jsonl(results_dir / "replies.jsonl")
    src = f'<p class="source">Source: {e(results_dir / "analysis.json")} (from {e(results_dir / "scores.jsonl")})</p>'
    parts: list[str] = []
    if simulated:
        parts.append(f'<div class="watermark" aria-hidden="true">{WATERMARK}</div><div class="banner">{WATERMARK}. These numbers come from seeded simulated models that exercise the pipeline; they say nothing about any real model.</div>')
    parts.append("<h1>MDRS DataHall: results report</h1>")
    parts.append(f'<p class="muted">Models: {e(", ".join(names))}. Every figure below is generated by code from the result files named under it.</p>')
    parts.append("<h2>Headline findings</h2><ul class='headline'>" + "".join(f"<li>{x}</li>" for x in headline(models)) + "</ul>" + src)

    parts.append("<h2>Accuracy per trap cell</h2><p class='muted'>Hero task, image condition. Correct means both the offline and the at-risk sets match exactly. Each cell shows accuracy and the 95% Wilson interval.</p>")
    for m in names:
        cells = models[m].get("factorial", {}).get("cells", {})
        if cells:
            parts.append(f"<h3>{e(m)}</h3>" + charts.heatmap(m, cells))
    parts.append(src)

    effects = {m: models[m].get("factorial", {}).get("main_effects", {}) for m in names}
    parts.append("<h2>Main effects</h2><p class='muted'>Mean accuracy with a trap on minus with it off, averaged over the other traps; 95% intervals from a cluster bootstrap by base scene (2,000 resamples).</p>" + charts.effect_bars(names, effects) + src)

    comp = {m: models[m].get("factorial", {}).get("compounding", {}) for m in names}
    parts.append("<h2>Compounding</h2><p class='muted'>CR(S) = predicted / observed accuracy, where predicted = base × Π(single-trap accuracy / base). CR above 1 means the traps together hurt more than independent traps would.</p>" + charts.forest(names, comp) + src)

    gee_rows = []
    for m in names:
        g = models[m].get("factorial", {}).get("gee", {})
        if "error" in g:
            gee_rows.append(f"<tr><td>{e(m)}</td><td colspan='4'>{e(g['error'])}</td></tr>")
        for term, v in g.items():
            if isinstance(v, dict):
                gee_rows.append(f"<tr><td>{e(m)}</td><td>{e(term)}</td><td>{v['coef']}</td><td>{v['lo']} to {v['hi']}</td><td>{v['p']}</td></tr>")
    parts.append("<h2>Interaction model</h2><p class='muted'>GEE logistic regression correct ~ A*B*C, exchangeable correlation within base scene. Negative interaction terms mean super-additive harm on the log-odds scale.</p>"
                 f"<table><thead><tr><th>Model</th><th>Term</th><th>Coefficient</th><th>95% CI</th><th>p</th></tr></thead><tbody>{''.join(gee_rows)}</tbody></table>" + src)

    parts.append("<h2>Step funnel</h2><p class='muted'>P1 which device changed, P2 its state, P3 which servers it feeds, P4 which cables are unplugged; each bar is accuracy given every earlier probe right.</p>")
    for i, m in enumerate(names):
        if models[m].get("funnel"):
            parts.append(f"<h3>{e(m)}</h3>" + charts.funnel_chart(m, models[m]["funnel"], i))
    parts.append(src)

    prow = []
    for m in names:
        p = models[m].get("perception", {})
        for cell, v in p.items():
            if isinstance(v, dict) and "n" in v and "perception_failure_rate" in v:
                prow.append([m, cell, v["n"], v.get("both_correct", 0), v.get("perception_failure", 0), v.get("reasoning_or_both", 0), v.get("image_only_correct", 0)])
        if "text_only_accuracy" in p:
            prow.append([m, "text-only accuracy", p["text_only_accuracy"]["n"], pct(p["text_only_accuracy"]["acc"]), "", "", ""])
            prow.append([m, "no-image accuracy", p["no_image_accuracy"]["n"], pct(p["no_image_accuracy"]["acc"]), "", "", ""])
    head = "".join(f"<th>{h}</th>" for h in ["Model", "Cell", "Scenes", "Both right", "Perception failure", "Reasoning (or both)", "Image right, text wrong"])
    body = "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in prow)
    parts.append(f"<h2>Perception versus reasoning</h2><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>" + src)

    parts.append("<h2>Breaking points</h2><p class='muted'>Hero accuracy on the all-on cell as one dial moves from L0 to L4; the dashed line is the 80% threshold.</p>" + charts.breaking_chart(names, {m: models[m].get("breaking_points", {}) for m in names}) + src)
    parts.append("<h2>Error taxonomy</h2><p class='muted'>Primary label of each wrong hero reply (design.md 12). Excluded replies (API failures, truncated, refusals, fallback-served) are never counted as wrong.</p>"
                 + charts.error_bars(names, {m: models[m].get("errors", {}) for m in names}))
    ex_rows = "".join(f"<tr><td>{e(m)}</td><td>{e(json.dumps(models[m].get('errors', {}).get('excluded', {})))}</td><td>{models[m].get('errors', {}).get('format_errors', 0)}</td><td>{models[m].get('errors', {}).get('state_misread', 0)}</td></tr>" for m in names)
    parts.append(f"<table><thead><tr><th>Model</th><th>Excluded replies</th><th>Format errors</th><th>State misread (P1 right, P2 wrong)</th></tr></thead><tbody>{ex_rows}</tbody></table>" + src)

    srow = []
    for m in names:
        for template, r in models[m].get("supporting", {}).items():
            srow.append(f"<tr><td>{e(m)}</td><td>{e(template)}</td><td>{pct(r['acc'])} ({r['correct']}/{r['n']}), CI {pct(r['lo'])}–{pct(r['hi'])}</td></tr>")
        c = models[m].get("contrast", {})
        if c.get("twins", {}).get("n"):
            srow.append(f"<tr><td>{e(m)}</td><td>contrast twins</td><td>twins {pct(c['twins']['acc'])}; both original and twin right {pct(c['both_correct']['acc'])} (n={c['both_correct']['n']})</td></tr>")
    parts.append(f"<h2>Supporting templates and contrast twins</h2><table><thead><tr><th>Model</th><th>Template</th><th>Accuracy</th></tr></thead><tbody>{''.join(srow)}</tbody></table>" + src)

    parts.append("<h2>Examples</h2>" + _gallery(tasks_dir, results_dir, scores, replies))
    parts.append("<h2>Methods and validation</h2><p>Answers are computed only from the scene JSON (solver S1, graph search) and confirmed by solver S2 (feed matrix) and solver S3 (read back from the rendered drawing's layout record and pixels). No model sets, checks or adjudicates a reference answer. Traps change presentation only: the 8 variants of a scene share one scene hash and one answer.</p>" + _validation(tasks_dir))
    parts.append("<h2>Reuse and limitations</h2><p>Pipeline patterns, grounding, dedup, OCR read-back, audit statistics and photo mode are reused from Plot Twist's Visual Task Factory (src/vtf, with permission; see docs/REUSE.md). Limitations are listed in the README.</p>")
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>MDRS DataHall report</title><style>{STYLE}</style></head><body><main>{''.join(parts)}</main></body></html>"
    )
    out = results_dir / "report.html"
    out.write_text(page, encoding="utf-8")
    return out
