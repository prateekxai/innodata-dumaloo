"""Regression tests for fixed bugs (rules.md 10.3)."""

from __future__ import annotations

import subprocess
import sys

import pytest

from mdrs.core.dials import level_dials
from mdrs.core.schema import Answer, Task
from mdrs.families.datahall.sampler import sample_scene
from mdrs.families.datahall.solvers.s1_graph import solve_s1
from mdrs.validators.group_checks import answer_balance


@pytest.mark.parametrize("level", ["L2", "L4"])
@pytest.mark.parametrize("seeds", [range(0, 10), range(100, 125)])
def test_answer_balance_holds_on_preregistered_windows(cfgs, level, seeds):
    """Bug: offline counts cycled by seed % 3 gave 40% (seeds 0-9) and 32% (100-124) empty sets."""
    tasks = []
    for seed in seeds:
        scene, _ = sample_scene(seed, level, level_dials(level, cfgs.datahall), cfgs.datahall, cfgs.generator_version)
        tasks.append(Task.model_construct(scene_id=scene.scene_id, template="hero_pdu_failure", answer=Answer(type="set_pair", value=solve_s1(scene).answer())))
    assert answer_balance(tasks, cfgs.datahall["answer_balance"]).status == "pass"


SCRIPT = """
from pathlib import Path
import sys
from mdrs.core.config import Configs
from mdrs.core.pipeline import GenerateRequest, generate
from mdrs.core.schema import CheckResult
from mdrs.validators import group_checks
group_checks.answer_balance = lambda tasks, cfg: CheckResult(status="fail", code="forced", reason="test")
s = generate(GenerateRequest((0,), cells=("A0B0C0",), probe_cells=(), determinism_share=0.0, ocr=False), Configs.load(), Path(sys.argv[1]))
print(s["accepted"], s["rejected"])
"""


@pytest.mark.browser
def test_set_level_rejection_is_recorded(tmp_path):
    """Bug: a task rejected only by a set-level check vanished from both tasks.jsonl and rejected.jsonl."""
    out = subprocess.run([sys.executable, "-c", SCRIPT, str(tmp_path)], capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split()[-2:] == ["0", "1"]
    assert (tmp_path / "rejected.jsonl").read_text().count('"forced"') == 1
