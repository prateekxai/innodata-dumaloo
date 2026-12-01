"""`mdrs final-run`: the pre-registered final run (AGENT_PROMPT 8.3; docs/memory.md, D-019).

Sets (all at the level written by `mdrs pilot` to configs/final_run.yaml):
  - hero: base seeds 100-124 (25 scenes) x 8 variants; probes P1-P4 on A0B0C0 and A1B1C1;
    text-only and no-image on the 25 base scenes; contrast twins on A0B0C0 and A1B1C1;
  - supporting templates S1-S4, 40 tasks each;
  - dial sweep (crossings, led_px, racks) x L0-L4 x 8 scenes (seeds 200-207) on A1B1C1, for the
    first two models, only if its cost estimate fits within MDRS_MAX_COST_USD.
Every accepted task in these sets is reported; nothing is reselected after results exist.
Evaluation stops before spending past MDRS_MAX_COST_USD and resumes from the reply cache.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from ..core.config import Configs
from ..core.dials import sweep
from ..core.pipeline import GenerateRequest, generate
from ..core.runio import read_tasks
from ..core.schema import Dials
from ..evaluation.runner import EvalPlan, estimate_cost, plan_jobs, run_eval

HERO_SEEDS = tuple(range(100, 125))
SWEEP_SEEDS = tuple(range(200, 208))
SWEEP_DIALS = ("crossings", "led_px", "racks")
SUPPORTING_PER_TEMPLATE = 40


def final_models(cfgs: Configs, simulate: bool) -> list[str]:
    if simulate:
        return ["sim-strong", "sim-weak"]
    return [m["id"] for m in cfgs.models["models"] if m.get("enabled")]


def load_selection(cfgs: Configs, simulate: bool) -> dict[str, Any]:
    name = "final_run.sim.yaml" if simulate else "final_run.yaml"
    path = cfgs.directory / name
    if not path.is_file():
        if simulate:
            from .pilot import dials_for

            return {"label": "L2", "dials": dials_for({}, "L2", cfgs.datahall).model_dump()}
        raise SystemExit(f"{path} does not exist: run `mdrs pilot --yes` first (pre-registered calibration)")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def run_final(tasks_out: Path, results_out: Path, yes: bool, simulate: bool, skip_generate: bool) -> dict[str, Any]:
    cfgs = Configs.load()
    sel = load_selection(cfgs, simulate)
    dials, label = Dials(**sel["dials"]), str(sel["label"])
    models = final_models(cfgs, simulate)
    cap = float(os.environ["MDRS_MAX_COST_USD"]) if os.environ.get("MDRS_MAX_COST_USD") else None
    report: dict[str, Any] = {"level": label, "models": models, "simulated": simulate}

    if not skip_generate:
        from ..families.datahall.perturb import generate_contrast
        from ..families.datahall.supporting import generate_supporting

        req = GenerateRequest(HERO_SEEDS, "L2", dials, label, determinism_share=1.0, ocr=True, set_name="final")
        report["generate"] = generate(req, cfgs, tasks_out)
        report["contrast"] = generate_contrast(tasks_out, ("A0B0C0", "A1B1C1"), cfgs)
        report["supporting"] = generate_supporting(tasks_out, HERO_SEEDS, SUPPORTING_PER_TEMPLATE, cfgs)

    jobs = len(plan_jobs(read_tasks(tasks_out), None))
    entries = {m["id"]: m for m in cfgs.models["models"] + cfgs.models["offline_models"]}
    estimate = {m: estimate_cost(jobs, entries[m], cfgs) for m in models}
    report["estimate_usd"] = estimate
    if not simulate and not yes:
        report["note"] = "re-run with --yes to evaluate (tasks are generated and cached)"
        return report
    report["evaluate"] = run_eval(EvalPlan(tasks_out, results_out, tuple(models), None, cap, 4, True), cfgs)

    # Dial sweep: only within budget.
    sweep_models = models[:2]
    sweep_jobs = len(SWEEP_DIALS) * 5 * len(SWEEP_SEEDS)
    sweep_cost = sum(estimate_cost(sweep_jobs, entries[m], cfgs) for m in sweep_models)
    spent = float(report["evaluate"].get("spent_usd", 0) or 0)
    if cap is not None and not simulate and spent + sweep_cost > cap:
        report["sweep"] = {"skipped": f"estimated {sweep_cost:.2f} USD would exceed MDRS_MAX_COST_USD={cap}"}
        return report
    report["sweep"] = {}
    for dial in SWEEP_DIALS:
        for lvl_label, d in sweep(label if label in ("L0", "L1", "L2", "L3", "L4") else "L2", dial, cfgs.datahall):
            folder = tasks_out / "sweep" / lvl_label.replace("@", "-")
            if not skip_generate:
                generate(GenerateRequest(SWEEP_SEEDS, "L2", d, lvl_label, ("A1B1C1",), (), 0.125, True, f"sweep-{lvl_label}"), cfgs, folder)
            res_dir = results_out / f"sweep-{lvl_label.replace('@', '-')}"
            run_eval(EvalPlan(folder, res_dir, tuple(sweep_models), ("image",), cap, 4, True), cfgs)
            report["sweep"][lvl_label] = str(res_dir)
    return report
