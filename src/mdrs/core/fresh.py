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


def offline_fallback(models: tuple[str, ...], cfgs: Configs) -> tuple[tuple[str, ...], list[str]]:
    """Live-demo safety net (P6-A1): a real model without its key is replaced by the simulated
    model, and the substitution is reported, so the demo never stalls on a missing key or network."""
    from ..evaluation.clients import missing_keys

    entries = {m["id"]: m for m in cfgs.models["models"] + cfgs.models["offline_models"]}
    out, notes = [], []
    for m in models:
        entry = entries.get(m)
        if entry is not None and entry["provider"] not in ("mock", "sim") and missing_keys(entry["provider"]):
            notes.append(f"{m}: no key here, answered by sim-strong instead (offline fallback)")
            out.append("sim-strong")
        else:
            out.append(m)
    return tuple(dict.fromkeys(out)), notes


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
    models, notes = offline_fallback(models, cfgs)
    if notes:
        result["fallback"] = notes
    if summary["accepted"]:
        evaluation = run_eval(EvalPlan(out, out / "results", models, ("image",), None, 4, yes), cfgs)
        result["models"] = {
            m: {"correct": v["correct"], "scored": v["scored"]} for m, v in evaluation["models"].items()
        }
    result["seconds_total"] = round(time.perf_counter() - started, 1)
    return result
