"""`mdrs validate`: re-run every per-task check on a run folder from its files alone.

Loads each accepted task's scene JSON, image and layout record from disk and recomputes the checks,
so the stored validation is evidence anyone can re-derive. Determinism is covered by `mdrs rebuild`.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from PIL import Image

from ..core.config import Configs
from ..core.hashing import read_json
from ..core.runio import read_tasks
from ..core.schema import CheckResult, LayoutRecord, SceneSpec, Task
from ..families.datahall.check_render import change_visibility, render_matches_data
from ..families.datahall.solvers.s1_graph import solve_s1
from . import image_checks, task_checks


def _hero_like(task: Task) -> bool:
    return task.template.startswith(("hero", "probe"))


def recheck(task: Task, run_dir: Path, cfgs: Configs) -> dict[str, CheckResult]:
    scene_path = run_dir / "scenes" / f"{task.scene_id}.json"
    scene = SceneSpec.model_validate(read_json(scene_path))
    layout = LayoutRecord.model_validate(read_json(run_dir / task.layouts[0]))
    image = Image.open(run_dir / task.images[0]).convert("RGB")
    sizes, fair = cfgs.render["sizes"], cfgs.render["fairness"]
    canvas = (int(cfgs.render["canvas"]["width"]), int(cfgs.render["canvas"]["height"]))
    out = {
        "schema": task_checks.schema(task, run_dir, canvas),
        "data_first": task_checks.data_first(scene, scene_path, task.scene_hash),
        "answer_not_in_question": task_checks.answer_not_in_question(task),
        "legibility_after_resize": image_checks.legibility_after_resize(layout, task.depends_on, cfgs.models, cfgs.render),
        "contrast": image_checks.contrast(layout, image, task.depends_on, fair),
    }
    if _hero_like(task) and task.variant is not None:
        out["render_matches_data"] = render_matches_data(scene, task.variant, layout, image, cfgs.render)
        out["change_visibility"] = change_visibility(scene, task.variant, layout, image)
        expected = int(task.facets.get("crossings_drawn", "0"))
        out["crossings"], _ = image_checks.crossings(layout, fair, expected)
        out["legibility"] = image_checks.legibility(layout, task.depends_on, [], task.question, sizes, clean_text=True)
        if task.template.startswith("hero"):
            out["solver_agreement"], _ = task_checks.hero_agreement(scene, solve_s1(scene), layout, image)
        else:
            out["solver_agreement"] = task_checks.probe_agreement(task, scene, layout, image)
    return out


def revalidate_run(run_dir: Path, cfgs: Configs) -> dict[str, Any]:
    tasks = read_tasks(run_dir)
    failed: list[dict[str, Any]] = []
    counts: dict[str, Counter[str]] = {}
    for task in tasks:
        for name, result in recheck(task, run_dir, cfgs).items():
            counts.setdefault(name, Counter())[result.status] += 1
            if result.status == "fail":
                failed.append({"task": task.id, "check": name, "code": result.code, "reason": result.reason})
    return {
        "tasks": len(tasks),
        "failed": len(failed),
        "checks": {k: dict(v) for k, v in sorted(counts.items())},
        "failures": failed[:50],
    }
