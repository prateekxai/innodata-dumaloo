"""RL environment export (architecture.md 18): one environment per task with its prompt, images
and an exact verifier, so tasks can train or evaluate agents. The verifier is our own scorer: a
reward of 1 only for an exactly correct answer, 0 otherwise (format errors included)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from ..core.runio import read_tasks, write_json, write_jsonl

VERIFIER = '''"""Exact verifier for one MDRS DataHall task. reward(reply_text) -> 1.0 or 0.0."""
import json
from pathlib import Path

from mdrs.core.schema import ModelReply, Task
from mdrs.evaluation.scoring import score_reply

TASK = Task.model_validate_json((Path(__file__).parent / "task.json").read_text())


def reward(reply_text: str) -> float:
    reply = ModelReply(model="agent", provider="rl", condition="image", task_id=TASK.id, raw=reply_text, status="ok", cache_key="-")
    return 1.0 if score_reply(TASK, reply, None).correct else 0.0
'''


def export_rl(tasks_dir: Path, out: Path) -> dict[str, Any]:
    tasks = read_tasks(tasks_dir)
    index = []
    for task in tasks:
        env = out / task.id
        env.mkdir(parents=True, exist_ok=True)
        for rel in task.images:
            shutil.copyfile(tasks_dir / rel, env / Path(rel).name)
        write_json(env / "task.json", task)
        (env / "verifier.py").write_text(VERIFIER, encoding="utf-8")
        index.append({"id": task.id, "template": task.template, "cell": task.cell, "images": [Path(r).name for r in task.images], "prompt": task.question})
    write_jsonl(out / "environments.jsonl", index)
    return {"environments": len(index), "folder": str(out)}
