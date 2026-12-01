"""`mdrs pilot`: the pre-registered pilot and the automatic calibration rule (AGENT_PROMPT 8.3;
pre-registration in docs/memory.md, decision D-019).

Pilot: base seeds 0-9, cells A0B0C0 and A1B1C1, the first two enabled models from different labs,
conditions image and no_image, starting at L2.

Calibration rule (applied here, automatically):
  1. Walk the escalation path from L2: raise crossings, then led_px, then distractors, then racks
     (with servers_per_rack) to L3, one dial at a time; then the same to L4. Take the first
     configuration where (a) the best model scores >= 80% on the base cell and (b) at least one
     model scores <= 60% on the all-on cell.
  2. If the base cell is below 80% at L2, step down to L1, then L0, with the same two conditions.
  3. If no configuration satisfies both, select the one maximising (base - all-on) subject to
     base >= 80%, recorded as a documented deviation.
The selection is written to configs/final_run.yaml and appended to the decisions log.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from ..core.config import Configs
from ..core.dials import ESCALATION, mixed_level
from ..core.pipeline import GenerateRequest, generate
from ..core.runio import write_pretty
from ..core.schema import Dials
from ..evaluation.runner import EvalPlan, estimate_cost, run_eval

SEEDS = tuple(range(10))
CELLS = ("A0B0C0", "A1B1C1")
CONDITIONS = ("image", "no_image")


def escalation_path() -> list[tuple[str, dict[str, str]]]:
    """(label, dial -> level) from L2 upward, one dial at a time, in the pre-registered order."""
    path: list[tuple[str, dict[str, str]]] = [("L2", {})]
    current: dict[str, str] = {}
    for level in ("L3", "L4"):
        for dial in ESCALATION:
            current = {**current, dial: level}
            label = "L2+" + ",".join(f"{d}@{lv}" for d, lv in current.items())
            path.append((label, dict(current)))
    return path


def dials_for(levels: dict[str, str], base: str, cfg: dict[str, Any]) -> Dials:
    return mixed_level({**{d: base for d in Dials.model_fields}, **levels}, cfg)


def pilot_models(cfgs: Configs, simulate: bool) -> list[dict[str, Any]]:
    if simulate:
        offline = {m["id"]: m for m in cfgs.models["offline_models"]}
        return [offline["sim-strong"], offline["sim-weak"]]
    chosen, labs = [], set()
    for m in cfgs.models["models"]:
        if m.get("enabled") and m["lab"] not in labs:
            chosen.append(m)
            labs.add(m["lab"])
        if len(chosen) == 2:
            break
    return chosen


def _accuracies(summary: dict[str, Any], scores_path: Path) -> dict[str, dict[str, float | None]]:
    from ..evaluation.runner import load_scores

    scores = load_scores(scores_path)
    out: dict[str, dict[str, float | None]] = {}
    for model in sorted({s.model for s in scores}):
        row: dict[str, float | None] = {}
        for cell in CELLS:
            xs = [s for s in scores if s.model == model and s.cell == cell and s.condition == "image" and s.correct is not None]
            row[cell] = sum(bool(s.correct) for s in xs) / len(xs) if xs else None
        nb = [s for s in scores if s.model == model and s.condition == "no_image" and s.correct is not None]
        row["no_image"] = sum(bool(s.correct) for s in nb) / len(nb) if nb else None
        out[model] = row
    return out


def satisfied(acc: dict[str, dict[str, float | None]]) -> tuple[bool, bool]:
    base = max((a["A0B0C0"] or 0.0) for a in acc.values())
    allon = min((a["A1B1C1"] if a["A1B1C1"] is not None else 1.0) for a in acc.values())
    return base >= 0.80, allon <= 0.60


def run_pilot(out: Path, yes: bool, simulate: bool) -> dict[str, Any]:
    cfgs = Configs.load()
    models = pilot_models(cfgs, simulate)
    if len(models) < 2:
        raise SystemExit("the pilot needs two enabled models from different labs (configs/models.yaml)")
    jobs = len(SEEDS) * len(CELLS) + len(SEEDS)  # image on both cells + no_image on base scenes
    estimate = {m["id"]: estimate_cost(jobs, m, cfgs) for m in models}
    if not simulate and not yes:
        return {"estimate_usd_per_configuration": estimate, "note": "re-run with --yes to start; up to 9 configurations may be needed"}
    ids = tuple(m["id"] for m in models)
    tried: list[dict[str, Any]] = []

    def run(label: str, dials: Dials) -> dict[str, Any]:
        folder = out / label.replace("+", "_").replace(",", "_").replace("@", "-")
        generate(GenerateRequest(SEEDS, "L2", dials, label, CELLS, (), 0.0, True, f"pilot-{label}"), cfgs, folder)
        summary = run_eval(EvalPlan(folder, folder / "results", ids, CONDITIONS, None, 4, True), cfgs)
        acc = _accuracies(summary, folder / "results")
        base_ok, hard_ok = satisfied(acc)
        row = {"label": label, "dials": dials.model_dump(), "accuracy": acc, "base_ok": base_ok, "difficulty_ok": hard_ok}
        tried.append(row)
        return row

    selected: dict[str, Any] | None = None
    first = run("L2", dials_for({}, "L2", cfgs.datahall))
    if first["base_ok"]:
        if first["difficulty_ok"]:
            selected = first
        else:
            for label, levels in escalation_path()[1:]:
                row = run(label, dials_for(levels, "L2", cfgs.datahall))
                if row["base_ok"] and row["difficulty_ok"]:
                    selected = row
                    break
    else:
        for level in ("L1", "L0"):
            row = run(level, dials_for({}, level, cfgs.datahall))
            if row["base_ok"] and row["difficulty_ok"]:
                selected = row
                break
            if row["base_ok"]:
                break
    deviation = selected is None
    if selected is None:
        eligible = [r for r in tried if r["base_ok"]]
        pool = eligible or tried

        def gap(r: dict[str, Any]) -> float:
            accs = r["accuracy"].values()
            return max((a["A0B0C0"] or 0) for a in accs) - min((a["A1B1C1"] or 0) for a in accs)

        selected = max(pool, key=gap)
    final = {
        "label": selected["label"],
        "dials": selected["dials"],
        "selected_by": "calibration rule" if not deviation else "fallback: max(base - all-on) subject to base >= 80% (documented deviation)",
        "simulated": simulate,
        "pilot_models": list(ids),
        "seeds": list(range(100, 125)),
    }
    target = cfgs.directory / ("final_run.sim.yaml" if simulate else "final_run.yaml")
    target.write_text("# Written by `mdrs pilot` (calibration rule in docs/memory.md). Do not edit by hand.\n" + yaml.safe_dump(final, sort_keys=True), encoding="utf-8")
    report = {"tried": tried, "selected": final, "written": str(target)}
    write_pretty(out / "pilot_report.json", report)
    if not simulate:
        _log_decision(final, tried)
        Path("results/pilot").mkdir(parents=True, exist_ok=True)
        write_pretty(Path("results/pilot/pilot_report.json"), report)
    return report


def _log_decision(final: dict[str, Any], tried: list[dict[str, Any]]) -> None:
    memory = Path("docs/memory.md")
    if not memory.is_file():
        return
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    tried_txt = "; ".join(f"{t['label']} (base_ok={t['base_ok']}, difficulty_ok={t['difficulty_ok']})" for t in tried)
    line = (f"| D-PILOT | {stamp} | Final dial configuration {final['label']} selected by {final['selected_by']} | "
            f"{tried_txt} | Pre-registered calibration rule applied automatically by `mdrs pilot` | runbook |\n")
    text = memory.read_text(encoding="utf-8")
    anchor = "|---|---|---|---|---|---|\n"
    idx = text.find(anchor, text.find("## 3. Decisions log"))
    memory.write_text(text[: idx + len(anchor)] + line + text[idx + len(anchor):], encoding="utf-8")
