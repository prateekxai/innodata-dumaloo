"""Mutation suite (rules.md 7.4): each deliberate fault must be caught by the check meant for it.

1. LED drawn in the wrong color            -> render_matches_data, change_visibility, solver_agreement (S3)
2. cable drawn to the wrong outlet          -> render_matches_data
3. unplugged cable drawn as plugged         -> render_matches_data, solver_agreement (S3)
4. label removed, clipped or overlapped     -> legibility
5. rack mirrored without updating layout    -> render_matches_data
6. distractor change touching a status      -> change_visibility
7. contrast edit that does not flip answer  -> perturb refuses it
"""

from __future__ import annotations

import pytest
from PIL import Image, ImageOps

from mdrs.core.dials import level_dials
from mdrs.core.schema import DistractorChange, SceneSpec, TrapFlags
from mdrs.families.datahall.check_render import change_visibility, render_matches_data
from mdrs.families.datahall.elements import Mutation
from mdrs.families.datahall.html import render_html
from mdrs.families.datahall.perturb import ContrastRefused, Edit, apply_edit
from mdrs.families.datahall.rack_layout import AREA
from mdrs.families.datahall.render_spec import build_render_model
from mdrs.families.datahall.sampler import sample_scene
from mdrs.families.datahall.solvers.s1_graph import solve_s1
from mdrs.families.datahall.topology_layout import plan_topology
from mdrs.validators import image_checks, task_checks

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def scene(cfgs) -> SceneSpec:
    # seed 4 at L2: one offline server and a hidden fault, so every mutation has a target
    s, _ = sample_scene(4, "L2", level_dials("L2", cfgs.datahall), cfgs.datahall, cfgs.generator_version)
    return s


def _render(renderer, scene, cfgs, cell, *mutations):
    traps = TrapFlags.from_cell(cell)
    model = build_render_model(scene, traps, cfgs.render, plan_topology(scene, cfgs.render["fairness"]), tuple(mutations))
    res = renderer.render(render_html(model))
    return traps, res.layout("x.png"), res.image


def _unplugged(scene):
    return next(f"{s.id}:{p.id}" for r in scene.racks for s in r.servers for p in s.psus if not p.plugged)


def test_clean_render_passes_everything(renderer, cfgs, scene):
    traps, layout, image = _render(renderer, scene, cfgs, "A1B1C1")
    assert render_matches_data(scene, traps, layout, image, cfgs.render).status == "pass"
    assert change_visibility(scene, traps, layout, image).status == "pass"
    agree, _ = task_checks.hero_agreement(scene, solve_s1(scene), layout, image)
    assert agree.status == "pass"


@pytest.mark.parametrize("cell", ["A0B0C0", "A1B1C1"])
def test_wrong_state_color_is_caught(renderer, cfgs, scene, cell):
    failed = solve_s1(scene).failed[0]
    traps, layout, image = _render(renderer, scene, cfgs, cell, Mutation("state_override", failed, "OK"))
    r = render_matches_data(scene, traps, layout, image, cfgs.render)
    assert r.status == "fail" and r.code == "wrong_state_color"
    assert change_visibility(scene, traps, layout, image).code == "change_invisible"
    agree, _ = task_checks.hero_agreement(scene, solve_s1(scene), layout, image)
    assert agree.status == "fail"


def test_cable_to_wrong_outlet_is_caught(renderer, cfgs, scene):
    rack = next(r for r in scene.racks if len(r.servers) >= 2)
    a, b = rack.servers[0], rack.servers[1]
    traps, layout, image = _render(renderer, scene, cfgs, "A0B0C0", Mutation("cable_to_outlet", f"{a.id}:PSU1", b.id))
    r = render_matches_data(scene, traps, layout, image, cfgs.render)
    assert r.status == "fail" and r.code == "wrong_outlet"


def test_unplugged_drawn_plugged_is_caught(renderer, cfgs, scene):
    traps, layout, image = _render(renderer, scene, cfgs, "A0B0C1", Mutation("force_plugged", _unplugged(scene)))
    r = render_matches_data(scene, traps, layout, image, cfgs.render)
    assert r.status == "fail" and r.code in ("socket_color", "cable_end")
    agree, _ = task_checks.hero_agreement(scene, solve_s1(scene), layout, image)
    assert agree.status == "fail" and agree.code == "s1_s3"


@pytest.mark.parametrize(
    "kind,code",
    [("drop_label", "missing"), ("clip_label", "clipped"), ("overlap_label", "cluttered_image")],
)
def test_label_faults_are_caught(renderer, cfgs, scene, kind, code):
    sol = solve_s1(scene)
    target = sol.at_risk[0]
    neighbour = next(s for s in sol.at_risk if s != target and s.split("-")[0] == target.split("-")[0])
    traps, layout, _ = _render(renderer, scene, cfgs, "A0B0C0", Mutation(kind, target, neighbour))
    result = image_checks.legibility(layout, [f"label:{target}"], [], "q", cfgs.render["sizes"], clean_text=True)
    assert result.status == "fail" and result.code == code


def test_mirrored_rack_pixels_with_stale_layout_are_caught(renderer, cfgs, scene):
    traps, layout, image = _render(renderer, scene, cfgs, "A0B0C0")
    x, y, w, h = (int(v) for v in AREA)
    region = image.crop((x, y, x + w, y + h))
    mirrored: Image.Image = image.copy()
    mirrored.paste(ImageOps.mirror(region), (x, y))
    r = render_matches_data(scene, traps, layout, mirrored, cfgs.render)
    assert r.status == "fail"


def test_distractor_on_status_is_caught(renderer, cfgs, scene):
    traps, layout, image = _render(renderer, scene, cfgs, "A0B1C0")
    bad_pdu = next(p.id for p in scene.power.pdus if p.id not in solve_s1(scene).failed)
    changes = list(scene.timeline.distractor_changes) + [DistractorChange(element=f"status:{bad_pdu}", from_value="OK", to_value="WARNING")]
    mutated = scene.model_copy(update={"timeline": scene.timeline.model_copy(update={"distractor_changes": changes})})
    r = change_visibility(mutated, traps, layout, image)
    assert r.status == "fail" and r.code == "distractor_on_status"


def test_contrast_edit_that_does_not_flip_is_refused(scene):
    # Failing a PDU on a rack group with no servers would not flip; the simplest non-flipping edit
    # is failing the PDU that already failed again.
    already = solve_s1(scene).failed[0]
    with pytest.raises(ContrastRefused):
        apply_edit(scene, Edit("move_failure", already, "same PDU fails"))


def test_contrast_edit_that_flips_is_accepted(scene):
    twin = apply_edit(scene, Edit("replug", _unplugged(scene), "re-plug"))
    assert not solve_s1(twin).same_answer(solve_s1(scene))
    assert twin.scene_id.endswith("-twin")
