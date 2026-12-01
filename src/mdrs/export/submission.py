"""The flat submission view of a task folder: tasks.jsonl in the organizers' Track 2 layout
(task_id, image, question, answer, answer_type + seed, generator version, checks), as a sanity
check against the NYC format checker. Our native records are kept in tasks_full.jsonl.

answer_type mapping: hero set_pair -> sequence [offline, at_risk]; label -> label; set -> sequence
(sorted ids; an empty set is written as ["none"]); number -> number with tolerance_abs (stated in
the question); integer -> integer; point (S3 click) -> sequence [x, y] with answer_box; verify (S4)
-> sequence [cable, two_feeds]."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from ..core.runio import read_tasks, write_jsonl
from ..core.schema import Task


def flat(task: Task) -> dict[str, Any]:
    a = task.answer
    row: dict[str, Any] = {
        "task_id": task.id,
        "image": task.images[0],
        "question": task.question,
        "question_type": task.template,
        "seed": task.base_seed,
        "generator_version": task.generator_version,
        "scene_id": task.scene_id,
        "scene_hash": task.scene_hash,
        "data": f"scenes/{task.scene_id}.json",
        "cell": task.cell,
        "level": task.level,
        "checks": {k: v.status for k, v in task.validation.items()},
    }
    if a.type == "set_pair":
        row.update(answer=[a.value["offline"], a.value["at_risk"]], answer_type="sequence", answer_object=a.value)
    elif a.type == "label":
        row.update(answer=str(a.value), answer_type="label")
    elif a.type == "set":
        row.update(answer=list(a.value) or ["none"], answer_type="sequence")
    elif a.type == "number":
        row.update(answer=float(a.value), answer_type="number", tolerance_abs=a.tolerance)
    elif a.type == "integer":
        row.update(answer=int(a.value), answer_type="integer")
    elif a.type == "point":
        row.update(answer=[a.value["x"], a.value["y"]], answer_type="sequence", answer_box=list(a.box or ()))
    elif a.type == "verify":
        row.update(answer=[a.value["cable"], a.value["two_feeds"]], answer_type="sequence", answer_object=a.value)
    return row


def export_submission(tasks_dir: Path, out: Path) -> dict[str, Any]:
    tasks = read_tasks(tasks_dir)
    if out != tasks_dir:
        out.mkdir(parents=True, exist_ok=True)
        for sub in ("images", "scenes", "layouts"):
            if (tasks_dir / sub).is_dir():
                shutil.copytree(tasks_dir / sub, out / sub, dirs_exist_ok=True)
    full = out / "tasks_full.jsonl"
    if not full.is_file() or out != tasks_dir:
        shutil.copyfile(tasks_dir / "tasks.jsonl", full)
    write_jsonl(out / "tasks.jsonl", [flat(t) for t in tasks])
    return {"tasks": len(tasks), "folder": str(out), "native": str(full)}
