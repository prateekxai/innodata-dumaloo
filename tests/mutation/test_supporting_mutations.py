"""Supporting templates: each has a mutation test (rules.md 5.9, 7.3). A drawing that contradicts the
data must make the template's second solver disagree with the data solver."""

from __future__ import annotations

import pytest

from mdrs.core.dials import level_dials
from mdrs.core.schema import Rack, TrapFlags
from mdrs.families.datahall.html import render_html
from mdrs.families.datahall.render_spec import build_render_model
from mdrs.families.datahall.sampler import sample_scene
from mdrs.families.datahall.solvers.s1_graph import solve_s1
from mdrs.families.datahall.supporting import (
    chart_data,
    chart_from_layout,
    count_from_layout,
    verify_from_layout,
)
from mdrs.families.datahall.supporting_render import chart_page, count_page, verify_page

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def scene(cfgs):
    s, _ = sample_scene(50_001, "L2", level_dials("L2", cfgs.datahall), cfgs.datahall, cfgs.generator_version)
    return s


def test_s1_chart_point_drawn_at_wrong_value(renderer, cfgs, scene):
    data = chart_data(scene, 7, deceptive=True)
    truth = round(data["values"]["16:00"] / data["values"]["08:00"], 3)
    clean = renderer.render(render_html(chart_page(scene, data, cfgs.render), "page.html.j2"))
    assert abs(chart_from_layout(clean.layout("x")) - truth) <= 0.01
    bad = renderer.render(render_html(chart_page(scene, data, cfgs.render, {"16:00": data["values"]["16:00"] + 10}), "page.html.j2"))
    assert abs(chart_from_layout(bad.layout("x")) - truth) > 0.05


def test_s2_count_drawn_differently_from_data(renderer, cfgs, scene):
    racks = [r for r in scene.racks if len(r.servers) >= 3][:3]
    server = racks[0].servers[0]
    drawn = renderer.render(render_html(count_page(scene, racks, server.id, 3, cfgs.render), "page.html.j2"))
    assert count_from_layout(drawn.layout("x"), racks[0].id, server.label) == 3
    assert count_from_layout(drawn.layout("x"), racks[0].id, server.label) != 4  # data saying 4 is caught


def test_s3_click_button_moved_off_its_row(renderer, cfgs, scene):
    model = build_render_model(scene, TrapFlags.from_cell("A0B0C0"), cfgs.render)
    device = solve_s1(scene).failed[0]
    for item in model.groups["footer"]:
        if item["attrs"].get("data-id") == f"ack:{device}":
            item["attrs"]["y"] = str(float(item["attrs"]["y"]) - 40)
    layout = renderer.render(render_html(model)).layout("x")
    row = next(e for e in layout.elements if e.data_id.startswith("log:device:") and e.text == device)
    same_row = [e for e in layout.elements if e.kind == "button" and abs((e.bbox[1] + e.bbox[3] / 2) - (row.bbox[1] + row.bbox[3] / 2)) < 5]
    button = layout.get(f"ack:{device}")
    assert not (len(same_row) == 1 and button is not None and same_row[0].bbox == button.bbox)


def test_s4_after_view_not_updated(renderer, cfgs, scene):
    rack = next(r for r in scene.racks if len(r.servers) >= 4)
    server = rack.servers[0]
    data = rack.model_dump(mode="json")
    data["servers"][0]["psus"][1]["plugged"] = not data["servers"][0]["psus"][1]["plugged"]
    after = Rack.model_validate(data)
    good = renderer.render(render_html(verify_page(scene, rack, after, cfgs.render), "page.html.j2"))
    assert verify_from_layout(good.layout("x"), good.image, server.id)["cable"] == f"{server.id}:PSU2"
    stale = renderer.render(render_html(verify_page(scene, rack, rack, cfgs.render), "page.html.j2"))
    assert verify_from_layout(stale.layout("x"), stale.image, server.id)["cable"] != f"{server.id}:PSU2"
