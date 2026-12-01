from mdrs.core.dials import level_dials
from mdrs.families.datahall.sampler import sample_scene
from mdrs.families.datahall.topology_layout import plan_topology


def test_planner_hits_targets_fairly(cfgs):
    fair = cfgs.render["fairness"]
    for level in ("L2", "L3"):
        dials = level_dials(level, cfgs.datahall)
        for seed in range(8):
            scene, _ = sample_scene(seed, level, dials, cfgs.datahall, cfgs.generator_version)
            plan = plan_topology(scene, fair)
            assert plan.crossings == dials.crossings
            assert plan.min_angle >= fair["min_crossing_deg"]


def test_plan_is_deterministic(cfgs):
    dials = level_dials("L2", cfgs.datahall)
    scene, _ = sample_scene(9, "L2", dials, cfgs.datahall, cfgs.generator_version)
    assert plan_topology(scene, cfgs.render["fairness"]) == plan_topology(scene, cfgs.render["fairness"])
