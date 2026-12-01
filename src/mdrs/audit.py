"""Blind human audit (rules.md 7.5, phases.md P4-D1), adapted from vtf `evidence/audit.py`.

`build_audit_page` writes one self-contained HTML page: a stratified random sample of hero tasks
(the same number per trap cell) plus tasks a model got wrong, shuffled so the auditor cannot tell
them apart. For each task the auditor first types their own answer with the reference hidden, then
sees the reference and its derivation and marks it valid, wrong or ambiguous. Answers are kept in
the browser and downloaded as JSON; `import_audit_answers` scores them with the same parser and
scorer the models get, and writes audit_summary.json and hand_check.md.
"""

from __future__ import annotations

import base64
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from .core import traps
from .core.runio import read_jsonl, read_tasks, write_pretty
from .core.schema import ModelReply, Task
from .core.vtf_adapter import wilson
from .evaluation.scoring import score_reply

VERDICTS = ("valid", "wrong", "ambiguous")


def pick(tasks: list[Task], n: int, targeted: int, failed: set[str], seed: int = 0) -> list[tuple[Task, str]]:
    r = random.Random(seed)
    heroes = [t for t in tasks if t.template == "hero_pdu_failure"]
    by_cell: dict[str, list[Task]] = defaultdict(list)
    for t in heroes:
        by_cell[t.cell or "-"].append(t)
    per_cell = max(1, n // len(traps.ORDER))
    chosen: list[tuple[Task, str]] = []
    for cell in traps.ORDER:
        group = sorted(by_cell.get(cell, []), key=lambda t: t.id)
        r.shuffle(group)
        chosen += [(t, "random") for t in group[:per_cell]]
    picked = {t.id for t, _ in chosen}
    extra = sorted(t for t in failed if t not in picked)
    r.shuffle(extra)
    by_id = {t.id: t for t in tasks}
    chosen += [(by_id[i], "targeted") for i in extra[:targeted] if i in by_id]
    r.shuffle(chosen)
    return chosen


def build_audit_page(tasks_dir: Path, results_dir: Path | None, n: int, targeted: int, out: Path) -> Path:
    tasks = read_tasks(tasks_dir)
    failed: set[str] = set()
    if results_dir and (results_dir / "scores.jsonl").is_file():
        failed = {s["task_id"] for s in read_jsonl(results_dir / "scores.jsonl") if s["correct"] is False and s["condition"] == "image" and s["template"] == "hero_pdu_failure"}
    items = []
    for task, source in pick(tasks, n, targeted, failed):
        data = base64.b64encode((tasks_dir / task.images[0]).read_bytes()).decode("ascii")
        items.append({
            "id": task.id, "source": source, "template": task.template, "cell": task.cell,
            "image": f"data:image/png;base64,{data}", "question": task.question,
            "reference": task.answer.value, "trace": task.trace, "hero": task.template == "hero_pdu_failure",
        })
    out.mkdir(parents=True, exist_ok=True)
    page = PAGE.replace("__DATA__", json.dumps(items).replace("</", "<\\/")).replace("__KEY__", json.dumps(f"mdrs-audit:{tasks_dir.name}:{len(items)}"))
    path = out / "audit.html"
    path.write_text(page, encoding="utf-8")
    return path


def import_audit_answers(tasks_dir: Path, answers_file: Path, out: Path) -> dict[str, Any]:
    data = json.loads(answers_file.read_text(encoding="utf-8"))
    by_id = {t.id: t for t in read_tasks(tasks_dir)}
    rows = []
    for item in data.get("items", []):
        task = by_id.get(item.get("id"))
        if task is None or item.get("verdict") not in VERDICTS:
            continue
        if task.template == "hero_pdu_failure":
            split = lambda s: [x.strip() for x in str(s or "").replace(";", ",").split(",") if x.strip() and x.strip().lower() != "none"]  # noqa: E731
            raw = json.dumps({"offline": split(item.get("offline")), "at_risk": split(item.get("at_risk"))})
        else:
            key = next(iter(task.answer_format_example))
            raw = json.dumps({key: item.get("answer", "")})
        reply = ModelReply(model="human", provider="human", condition="image", task_id=task.id, raw=raw, status="ok", cache_key="-")
        score = score_reply(task, reply, None)
        rows.append({**{k: item.get(k) for k in ("id", "source", "verdict", "note", "seconds")}, "cell": task.cell, "template": task.template, "human_correct": bool(score.correct)})

    def stats(group: list[dict[str, Any]]) -> dict[str, Any]:
        counts = {v: sum(r["verdict"] == v for r in group) for v in VERDICTS}
        lo, hi = wilson(counts["valid"], len(group))
        right = sum(r["human_correct"] for r in group)
        hlo, hhi = wilson(right, len(group))
        return {"audited": len(group), **counts, "valid_rate_95ci": [round(lo, 4), round(hi, 4)], "human_correct": right, "human_accuracy_95ci": [round(hlo, 4), round(hhi, 4)]}

    random_rows = [r for r in rows if r["source"] == "random"]
    per_cell = {c: stats([r for r in random_rows if r["cell"] == c]) for c in traps.ORDER if any(r["cell"] == c for r in random_rows)}
    summary = {
        "reviewer": data.get("reviewer"),
        "random": stats(random_rows),
        "targeted": stats([r for r in rows if r["source"] == "targeted"]),
        "per_cell": per_cell,
        "invalid_references": [r for r in rows if r["verdict"] != "valid"],
    }
    out.mkdir(parents=True, exist_ok=True)
    write_pretty(out / "audit_results.json", {"reviewer": data.get("reviewer"), "items": rows})
    write_pretty(out / "audit_summary.json", summary)
    lines = ["# Hand check", "", f"Reviewer: {data.get('reviewer') or 'not given'}. Blind: answers were given before the reference was shown.", "",
             "| Task | Cell | Sample | Human answer correct | Verdict | Note |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['cell']} | {r['source']} | {'yes' if r['human_correct'] else 'no'} | {r['verdict']} | {(r.get('note') or '').replace('|', '/')} |" for r in rows]
    (out / "hand_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>MDRS DataHall blind audit</title>
<style>
:root { --bg:#fff; --fg:#1c1c1e; --muted:#5b6270; --line:#dcdfe4; --card:#f6f7f9; --accent:#2370cd; }
@media (prefers-color-scheme: dark) { :root { --bg:#151517; --fg:#ececef; --muted:#a1a1aa; --line:#2e2e33; --card:#1d1d20; --accent:#6aabf1; } }
* { box-sizing: border-box; } body { margin:0; background:var(--bg); color:var(--fg); font:15px/1.5 system-ui, sans-serif; }
main { max-width: 1200px; margin: 0 auto; padding: 16px; } .muted { color: var(--muted); }
.card { border:1px solid var(--line); background:var(--card); border-radius:10px; padding:12px; margin-top:10px; }
.imgwrap { overflow:auto; max-height: 70vh; border:1px solid var(--line); border-radius:8px; background:#fff; }
.imgwrap img { display:block; width: 1560px; max-width: none; }
label { display:block; margin:8px 0 2px; font-weight:600; } input, textarea { width:100%; font:inherit; padding:8px; border:1px solid var(--line); border-radius:8px; background:var(--bg); color:var(--fg); }
button { font:inherit; padding:8px 14px; border-radius:8px; border:1px solid var(--line); background:var(--bg); color:var(--fg); cursor:pointer; margin:8px 8px 0 0; }
button.primary { background:var(--accent); border-color:var(--accent); color:#fff; } pre { white-space:pre-wrap; background:var(--bg); padding:8px; border-radius:6px; }
.hidden { display:none; }
</style></head><body><main>
<h1>Blind audit</h1>
<p class="muted">Answer from the image first. The reference answer appears only after you save your answer. Progress is kept in this browser; download the results when done. Zoom the image by scrolling inside it.</p>
<label for="reviewer">Your name or initials</label><input id="reviewer" autocomplete="off">
<p id="progress" class="muted"></p>
<div id="task" class="card"></div>
<button id="download" class="primary">Download results</button>
</main>
<script>
const DATA = __DATA__; const KEY = __KEY__;
let state = {}; try { state = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { state = {}; }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} };
const reviewer = document.getElementById("reviewer"); reviewer.value = state.__reviewer || "";
reviewer.oninput = () => { state.__reviewer = reviewer.value; save(); };
function current() { return DATA.findIndex(d => !(state[d.id] && state[d.id].verdict)); }
function esc(s) { const d = document.createElement("div"); d.textContent = String(s); return d.innerHTML; }
function show() {
  const i = current(); const box = document.getElementById("task");
  document.getElementById("progress").textContent = `${DATA.filter(d => state[d.id] && state[d.id].verdict).length} of ${DATA.length} done`;
  if (i < 0) { box.innerHTML = "<p><b>All done.</b> Download the results and run: mdrs audit --import &lt;file&gt;</p>"; return; }
  const d = DATA[i]; const s = state[d.id] || {}; const started = Date.now();
  const fields = d.hero
    ? `<label>Offline servers (comma separated, or none)</label><input id="off" value="${esc(s.offline || "")}">
       <label>At-risk servers (comma separated)</label><textarea id="risk" rows="3">${esc(s.at_risk || "")}</textarea>`
    : `<label>Your answer</label><input id="ans" value="${esc(s.answer || "")}">`;
  box.innerHTML = `<p class="muted">Task ${i + 1} of ${DATA.length}</p><div class="imgwrap"><img src="${d.image}" alt="task image"></div>
    <p>${esc(d.question)}</p>${fields}<button id="saveans" class="primary">Save my answer and show the reference</button>
    <div id="ref" class="hidden"><h3>Reference</h3><pre>${esc(JSON.stringify(d.reference))}</pre><pre>${esc(d.trace.join("\n"))}</pre>
    <label>Is the reference valid?</label><button data-v="valid">Valid</button><button data-v="wrong">Wrong</button><button data-v="ambiguous">Ambiguous</button>
    <label>Note (optional)</label><input id="note"></div>`;
  document.getElementById("saveans").onclick = () => {
    const rec = state[d.id] || {}; rec.id = d.id; rec.source = d.source; rec.seconds = Math.round((Date.now() - started) / 1000);
    if (d.hero) { rec.offline = document.getElementById("off").value; rec.at_risk = document.getElementById("risk").value; }
    else { rec.answer = document.getElementById("ans").value; }
    state[d.id] = rec; save(); document.getElementById("ref").classList.remove("hidden");
  };
  box.querySelectorAll("button[data-v]").forEach(b => b.onclick = () => {
    const rec = state[d.id] || {}; rec.verdict = b.dataset.v; rec.note = document.getElementById("note").value; state[d.id] = rec; save(); show();
  });
}
document.getElementById("download").onclick = () => {
  const items = DATA.map(d => state[d.id]).filter(Boolean);
  const blob = new Blob([JSON.stringify({reviewer: state.__reviewer || "", items}, null, 2)], {type: "application/json"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "audit_answers.json"; a.click();
};
show();
</script></body></html>
"""
