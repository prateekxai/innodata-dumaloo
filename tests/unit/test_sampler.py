import re

import pytest

from mdrs.core.dials import LEVELS, level_dials
from mdrs.core.seeds import rng
from mdrs.families.datahall.sampler import offline_target, partition, sample_scene
from mdrs.families.datahall.solvers.s1_graph import solve_s1
from mdrs.families.datahall.timeline import power_devices


@pytest.mark.parametrize("level", LEVELS)
def test_sampler_constraints(cfgs, level):
    dials = level_dials(level, cfgs.datahall)
    for seed in range(25):
        scene, _ = sample_scene(seed, level, dials, cfgs.datahall, cfgs.generator_version)
        t0, t1 = scene.timeline.t0.device_state, scene.timeline.t1.device_state
        changed = [d for d in power_devices(scene.power) if t0[d] != t1[d]]
        assert len(changed) == 1 and changed[0].startswith("PDU-") and t1[changed[0]] == "FAILED"
        assert all(t1[u.id] == "OK" for u in scene.power.ups)
        for rack in scene.racks:
            assert re.fullmatch(r"R\d{2}", rack.id)
            for server in rack.servers:
                assert re.fullmatch(rf"{rack.id}-S\d{{2}}", server.id)
                assert sum(not p.plugged for p in server.psus) <= 1, "never unplug both PSUs"
                assert [p.feed for p in server.psus] == ["A", "B"]
        for pdu in scene.power.pdus:
            outlets = [p.outlet for r in scene.racks for s in r.servers for p in s.psus if p.pdu == pdu.id]
            assert len(outlets) == len(set(outlets)) and max(outlets) <= pdu.outlets
            assert len(pdu.racks) >= 2
        for change in scene.timeline.distractor_changes:
            assert change.element.split(":", 1)[1] not in power_devices(scene.power)
        sol = solve_s1(scene)
        assert 0 < len(sol.affected) < len(scene.server_ids())
        assert len(sol.offline) == offline_target(seed, dials.hidden_faults, 3)
        assert len(sol.at_risk) >= 2
        hidden = sum(not p.plugged for r in scene.racks for s in r.servers for p in s.psus)
        assert hidden == dials.hidden_faults


def test_partition_respects_bounds():
    r = rng(7)
    for n in range(4, 25):
        sizes = partition(n, 2, 4, r)
        assert sum(sizes) == n and all(2 <= s <= 4 for s in sizes) and len(sizes) >= 2


def test_same_seed_same_scene(cfgs):
    dials = level_dials("L2", cfgs.datahall)
    a, _ = sample_scene(11, "L2", dials, cfgs.datahall, cfgs.generator_version)
    b, _ = sample_scene(11, "L2", dials, cfgs.datahall, cfgs.generator_version)
    assert a == b
