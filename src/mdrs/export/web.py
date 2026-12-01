"""Static JSON for the web showcase (rules.md 13.3: the site works without the API).

Writes web/public/data/: index.json (runs, models, headline), tasks.json (task list with filters),
task/<id>.json (record, replies, overlays) and copies images and truth overlays."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from PIL import Image

from ..core.hashing import read_json
from ..core.runio import read_jsonl, read_tasks, write_pretty
from ..core.schema import LayoutRecord, SceneSpec
from ..families.datahall.overlay import truth_overlay


def export_web(tasks_dir: Path, results_dir: Path, out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    (out / "img").mkdir(exist_ok=True)
    (out / "overlay").mkdir(exist_ok=True)
    (out / "task").mkdir(exist_ok=True)
    tasks = read_tasks(tasks_dir)
    scores = read_jsonl(results_dir / "scores.jsonl")
    replies = read_jsonl(results_dir / "replies.jsonl")
    analysis = read_json(results_dir / "analysis.json") if (results_dir / "analysis.json").is_file() else {"models": {}}
    by_task: dict[str, list[dict[str, Any]]] = {}
    for r, s in zip(replies, scores, strict=False):
        by_task.setdefault(r["task_id"], []).append({"model": r["model"], "condition": r["condition"], "raw": r["raw"][:2000], "correct": s["correct"], "error": s.get("primary_error"), "excluded": s.get("excluded")})
    listing = []
    for t in tasks:
        name = Path(t.images[0]).name
        if not (out / "img" / name).is_file():
            shutil.copyfile(tasks_dir / t.images[0], out / "img" / name)
        overlay = None
        if t.template in ("hero_pdu_failure", "hero_contrast"):
            overlay = f"overlay/{name}"
            if not (out / overlay).is_file():
                scene = SceneSpec.model_validate(read_json(tasks_dir / "scenes" / f"{t.scene_id}.json"))
                layout = LayoutRecord.model_validate(read_json(tasks_dir / t.layouts[0]))
                truth_overlay(scene, layout, Image.open(tasks_dir / t.images[0])).save(out / overlay)
        model_rows = [r for r in by_task.get(t.id, []) if r["condition"] in ("image", "contrast")]
        listing.append({
            "id": t.id, "template": t.template, "cell": t.cell, "level": t.level, "scene": t.scene_id,
            "image": f"img/{name}", "models": {r["model"]: r["correct"] for r in model_rows},
        })
        write_pretty(out / "task" / f"{t.id}.json", {
            "id": t.id, "template": t.template, "cell": t.cell, "level": t.level, "scene": t.scene_id,
            "question": t.question, "answer": t.answer.value, "answer_type": t.answer.type,
            "trace": t.trace, "image": f"img/{name}", "overlay": overlay, "facets": t.facets,
            "validation": {k: v.status for k, v in t.validation.items()}, "replies": by_task.get(t.id, []),
        })
    run_config = read_json(results_dir / "run_config.json") if (results_dir / "run_config.json").is_file() else {}
    write_pretty(out / "tasks.json", listing)
    write_pretty(out / "index.json", {
        "simulated": bool(analysis.get("simulated", run_config.get("simulated", True))),
        "models": sorted(analysis.get("models", {})),
        "analysis": analysis.get("models", {}),
        "tasks": len(listing),
        "templates": sorted({t["template"] for t in listing}),
    })
    return {"tasks": len(listing), "folder": str(out)}
