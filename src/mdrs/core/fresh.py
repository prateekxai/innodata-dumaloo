"""`mdrs fresh --seed N`: build, validate and evaluate one new scene end to end (PID O8, live demo).

Generates the base and all-on cells of one scene (with probes), runs every check, then asks the
chosen models (mock by default; real models need --yes and keys) and prints the scores.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .config import Configs
from .pipeline import GenerateRequest, generate
from .traps import ALL_ON_CELL, BASE_CELL


def run_fresh(seed: int, models: tuple[str, ...], level: str, out: Path, yes: bool) -> dict[str, Any]:
    from ..evaluation.runner import EvalPlan, run_eval

    started = time.perf_counter()
    cfgs = Configs.load()
    req = GenerateRequest((seed,), level, None, None, (BASE_CELL, ALL_ON_CELL), (BASE_CELL, ALL_ON_CELL), 0.5, True, f"fresh-{seed}")
    summary = generate(req, cfgs, out)
    built = time.perf_counter() - started
    result: dict[str, Any] = {
        "seed": seed,
        "level": level,
        "folder": str(out),
        "accepted": summary["accepted"],
        "rejected": summary["rejected"],
        "rejection_reasons": summary["rejection_reasons"],
        "seconds_to_build_and_validate": round(built, 1),
    }
    if summary["accepted"]:
        evaluation = run_eval(EvalPlan(out, out / "results", models, ("image",), None, 4, yes), cfgs)
        result["models"] = {
            m: {"correct": v["correct"], "scored": v["scored"]} for m, v in evaluation["models"].items()
        }
    result["seconds_total"] = round(time.perf_counter() - started, 1)
    return result
