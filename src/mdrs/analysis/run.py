"""`mdrs analyze`: every statistic from scores.jsonl, written to analysis.json (rules.md 9)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.hashing import read_json
from ..core.runio import write_pretty
from ..core.schema import Score
from ..evaluation.runner import load_scores
from .breaking import breaking_points
from .errors import error_taxonomy
from .factorial import factorial_model
from .funnel import funnel
from .perception import perception_split
from .stats import rate


def supporting_accuracy(scores: list[Score], model: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for template in sorted({s.template for s in scores if s.template.startswith("s") and s.model == model}):
        rows = [s for s in scores if s.model == model and s.template == template and s.correct is not None]
        out[template] = rate(sum(bool(s.correct) for s in rows), len(rows))
    return out


def contrast_pairs(scores: list[Score], model: str, pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """Reading versus guessing: both the original and its twin right."""
    by = {(s.task_id, s.condition): s for s in scores if s.model == model}
    both = n = 0
    for pair in pairs:
        a, b = by.get((pair["a"], "image")), by.get((pair["b"], "contrast"))
        if a and b and a.correct is not None and b.correct is not None:
            n += 1
            both += int(bool(a.correct) and bool(b.correct))
    twins = [s for s in scores if s.model == model and s.condition == "contrast" and s.correct is not None]
    return {"twins": rate(sum(bool(s.correct) for s in twins), len(twins)), "both_correct": rate(both, n)}


def analyze_scores(scores: list[Score], resamples: int = 2000, pairs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    models: dict[str, Any] = {}
    for model in sorted({s.model for s in scores}):
        models[model] = {
            "factorial": factorial_model(scores, model, resamples),
            "funnel": funnel(scores, model),
            "perception": perception_split(scores, model),
            "breaking_points": breaking_points(scores, model),
            "errors": error_taxonomy(scores, model),
            "supporting": supporting_accuracy(scores, model),
            "contrast": contrast_pairs(scores, model, pairs or []),
        }
    return {"models": models}


def analyze_results(results_dir: Path, tasks_dir: Path, resamples: int = 2000) -> dict[str, Any]:
    scores = load_scores(results_dir)
    if not scores:
        raise ValueError(f"no scores in {results_dir}")
    pairs_path = tasks_dir / "pairs.jsonl"
    pairs = [__import__("json").loads(x) for x in pairs_path.read_text().splitlines() if x.strip()] if pairs_path.is_file() else []
    for extra in sorted(results_dir.glob("sweep*/scores.jsonl")):
        scores += load_scores(extra.parent)
    analysis = analyze_scores(scores, resamples, pairs)
    run_config = read_json(results_dir / "run_config.json") if (results_dir / "run_config.json").is_file() else {}
    analysis["simulated"] = bool(run_config.get("simulated", True))
    analysis["source"] = {"scores": str(results_dir / "scores.jsonl"), "replies": len(scores), "resamples": resamples}
    write_pretty(results_dir / "analysis.json", analysis)
    return {"analysis": str(results_dir / "analysis.json"), "models": sorted(analysis["models"]), "simulated": analysis["simulated"]}
