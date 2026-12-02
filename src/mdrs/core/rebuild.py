"""`mdrs rebuild`: regenerate a run from its run_config.json and compare fingerprints (rules.md 1.3).

Every scene hash, PNG hash, pixel hash, layout hash, question hash and answer hash must be
identical. Compare hashes only inside the pinned Docker image (rules.md 4.7).
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from .config import Configs
from .dials import level_dials
from .hashing import read_json
from .pipeline import GenerateRequest, generate
from .schema import Dials


def request_from_config(cfg: dict[str, Any], datahall: dict[str, Any]) -> GenerateRequest:
    dials = Dials(**cfg["dials"])
    level = cfg["level"]
    override = None if dials == level_dials(level, datahall) else dials
    return GenerateRequest(
        seeds=tuple(cfg["seeds"]),
        level=level,
        dials=override,
        level_label=cfg.get("level_label"),
        cells=tuple(cfg["cells"]),
        probe_cells=tuple(cfg["probe_cells"]),
        determinism_share=0.0,
        ocr=False,
        set_name=cfg.get("set", "run"),
    )


def compare_fingerprints(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    diffs: list[str] = []
    for task_id in sorted(set(a) | set(b)):
        if task_id not in a or task_id not in b:
            diffs.append(f"{task_id}: present in only one run")
            continue
        for key in sorted(set(a[task_id]) | set(b[task_id])):
            if a[task_id].get(key) != b[task_id].get(key):
                diffs.append(f"{task_id}: {key} differs")
    return diffs


def rebuild_run(run_dir: Path, work: Path | None = None) -> dict[str, Any]:
    cfgs = Configs.load()
    cfg = read_json(run_dir / "run_config.json")
    req = request_from_config(cfg, cfgs.datahall)
    with tempfile.TemporaryDirectory(prefix="mdrs-rebuild-") as tmp:
        target = work or Path(tmp) / "rebuilt"
        generate(req, cfgs, target)
        original = read_json(run_dir / "fingerprints.json")
        rebuilt = read_json(target / "fingerprints.json")
        diffs = compare_fingerprints(original, rebuilt)
        same_tasks = (run_dir / "tasks.jsonl").read_bytes() == (target / "tasks.jsonl").read_bytes()
    return {
        "run": str(run_dir),
        "tasks_compared": len(original),
        # Identical means every artifact fingerprint matches (scene, PNG bytes, pixels, layout,
        # question, answer). tasks.jsonl also stores validation statuses, which depend on the
        # environment (OCR is skipped without Tesseract), so it is reported, not required.
        "identical": not diffs and len(original) > 0,
        "tasks_jsonl_identical": same_tasks,
        "differences": diffs[:50],
    }
