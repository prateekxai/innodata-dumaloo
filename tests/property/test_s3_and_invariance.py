"""S3 (drawing) agrees with S1 on rendered scenes, and every variant of a scene keeps the scene hash
and the answer (phases.md P2 tests). Browser renders are slow, so the seed count is configurable:
MDRS_S3_SEEDS (default 6 per level here; CI's docker job runs more)."""

from __future__ import annotations

import os

import pytest

from mdrs.core import traps
from mdrs.core.dials import level_dials
from mdrs.core.hashing import json_hash
from mdrs.core.schema import TrapFlags
from mdrs.families.datahall.html import render_html
from mdrs.families.datahall.render_spec import build_render_model
from mdrs.families.datahall.sampler import sample_scene
from mdrs.families.datahall.solvers.s1_graph import solve_s1
from mdrs.families.datahall.solvers.s3_from_layout import solve_s3
from mdrs.families.datahall.topology_layout import plan_topology

pytestmark = pytest.mark.browser
N = int(os.environ.get("MDRS_S3_SEEDS", "6"))


@pytest.mark.parametrize("level", ["L0", "L2", "L4"])
def test_s3_agrees_with_s1(renderer, cfgs, level):
    dials = level_dials(level, cfgs.datahall)
    for seed in range(1000, 1000 + N):
        scene, _ = sample_scene(seed, level, dials, cfgs.datahall, cfgs.generator_version)
        plan = plan_topology(scene, cfgs.render["fairness"])
        cell = traps.ORDER[seed % len(traps.ORDER)]
        res = renderer.render(render_html(build_render_model(scene, TrapFlags.from_cell(cell), cfgs.render, plan)))
        assert solve_s3(res.layout("x.png"), res.image).same_answer(solve_s1(scene)), f"{level} seed {seed} {cell}"


def test_variants_share_scene_and_answer(renderer, cfgs):

    dials = level_dials("L2", cfgs.datahall)
    scene, _ = sample_scene(77, "L2", dials, cfgs.datahall, cfgs.generator_version)
    before = json_hash(scene)
    plan = plan_topology(scene, cfgs.render["fairness"])
    answers = set()
    for cell in traps.ORDER:
        res = renderer.render(render_html(build_render_model(scene, TrapFlags.from_cell(cell), cfgs.render, plan)))
        answers.add(json_hash(solve_s3(res.layout("x.png"), res.image).answer()))
    assert json_hash(scene) == before, "rendering must never change the scene"
    assert len(answers) == 1
