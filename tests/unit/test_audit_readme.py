import json
from pathlib import Path

from mdrs.audit import import_audit_answers, pick
from mdrs.core.runio import write_jsonl
from mdrs.core.schema import Answer, Dials, Task, TrapFlags
from mdrs.readme import fill_readme

DIALS = Dials(racks=8, servers_per_rack=8, crossings=12, led_px=10, distractors=8, hidden_faults=2)


def _task(i: int, cell: str) -> Task:
    return Task(
        id=f"t{i}-{cell}", template="hero_pdu_failure", generator_version="t", base_seed=i, scene_id=f"s{i}",
        scene_hash="h", level="L2", dials=DIALS, variant=TrapFlags.from_cell(cell), cell=cell, presentation="composite",
        images=["images/x.png"], image_hashes=[], pixel_hashes=[], layouts=[], question="q",
        answer_format_example={"offline": ["R99-S01"], "at_risk": ["R98-S02"]},
        answer=Answer(type="set_pair", value={"offline": ["R01-S01"], "at_risk": ["R01-S03", "R02-S05"]}), depends_on=[], trace=["t"],
    )


def test_audit_sampling_is_stratified_and_import_scores(tmp_path: Path):
    tasks = [_task(i, c) for i in range(6) for c in ("A0B0C0", "A1B1C1")]
    chosen = pick(tasks, 4, 1, {"t5-A1B1C1"})
    cells = [t.cell for t, src in chosen if src == "random"]
    assert sorted({c for c in cells if c}) == ["A0B0C0", "A1B1C1"]
    write_jsonl(tmp_path / "tasks.jsonl", tasks)
    answers = {"reviewer": "QA", "items": [
        {"id": "t0-A0B0C0", "source": "random", "offline": "R01-S01", "at_risk": "R01-S03, R02-S05", "verdict": "valid"},
        {"id": "t1-A1B1C1", "source": "random", "offline": "none", "at_risk": "R01-S03", "verdict": "valid"},
        {"id": "t2-A1B1C1", "source": "targeted", "offline": "", "at_risk": "", "verdict": "ambiguous", "note": "hard"},
    ]}
    (tmp_path / "answers.json").write_text(json.dumps(answers))
    summary = import_audit_answers(tmp_path, tmp_path / "answers.json", tmp_path / "human")
    assert summary["random"]["audited"] == 2 and summary["random"]["human_correct"] == 1
    assert summary["per_cell"]["A0B0C0"]["human_correct"] == 1
    assert len(summary["invalid_references"]) == 1
    assert "| t0-A0B0C0 | A0B0C0 | random | yes | valid |" in (tmp_path / "human" / "hand_check.md").read_text()


def test_readme_fill_marks_simulated(tmp_path: Path):
    readme = tmp_path / "README.md"
    readme.write_text("x\n<!-- AUTOGEN:final -->\nold\n<!-- /AUTOGEN:final -->\n<!-- AUTOGEN:pilot -->\n<!-- /AUTOGEN:pilot -->\n")
    results = tmp_path / "results" / "final"
    results.mkdir(parents=True)
    (results / "analysis.json").write_text(json.dumps({"simulated": True, "models": {"m": {"factorial": {"cells": {"A0B0C0": {"acc": 0.9}}, "compounding": {"ABC": {"cr": {"value": 1.4, "lo": 1.1, "hi": 1.9}}}}}}}))
    fill_readme(readme, results, tmp_path / "pilot")
    text = readme.read_text()
    assert "SIMULATED DATA" in text and "| m | 90%" in text and "old" not in text
    assert "Pilot not run yet" in text
