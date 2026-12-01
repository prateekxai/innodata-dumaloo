"""Reading and writing run folders. Files are the source of truth (rules.md 1.4).

    <run>/run_config.json        what was asked (seeds, level, cells, versions); no timestamps
    <run>/scenes/<scene>.json     canonical scene JSON (written before any image: data first)
    <run>/images/<variant>.png    rendered images
    <run>/layouts/<variant>.json  browser layout records
    <run>/tasks.jsonl             accepted tasks; rejected.jsonl rejected candidates with reasons
    <run>/summary.json, generation_log.json, validation_report.json, fingerprints.json
    <run>/run_log.json            timings and environment (not part of the fingerprints)
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .hashing import canonical_json, json_hash, write_canonical
from .schema import Task


def write_jsonl(path: Path, rows: Iterable[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(canonical_json(row) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_tasks(run_dir: Path, name: str = "tasks.jsonl") -> list[Task]:
    return [Task.model_validate(row) for row in read_jsonl(run_dir / name)]


def task_fingerprint(task: Task, layout_hashes: list[str]) -> dict[str, Any]:
    """Everything that must be byte-identical when the task is rebuilt from its seed."""
    return {
        "scene_hash": task.scene_hash,
        "image_hashes": task.image_hashes,
        "pixel_hashes": task.pixel_hashes,
        "layout_hashes": layout_hashes,
        "question_hash": json_hash(task.question),
        "answer_hash": json_hash(task.answer),
    }


def write_json(path: Path, value: Any) -> str:
    return write_canonical(path, value)


def write_pretty(path: Path, value: Any) -> None:
    """Human-readable JSON for logs (sorted keys, stable), not hashed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
