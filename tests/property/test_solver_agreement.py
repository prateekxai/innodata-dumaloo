"""S1 (graph) equals S2 (feed matrix) on 1,000 random seeds across all levels (phases.md P1-A4)."""

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from mdrs.core.config import Configs
from mdrs.core.dials import LEVELS, level_dials
from mdrs.families.datahall.sampler import sample_scene
from mdrs.families.datahall.solvers.s1_graph import solve_s1
from mdrs.families.datahall.solvers.s2_feeds import solve_s2

CFGS = Configs.load()


@settings(max_examples=1000, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
@given(seed=st.integers(min_value=0, max_value=10**7), level=st.sampled_from(LEVELS))
def test_s1_equals_s2(seed, level):
    scene, _ = sample_scene(seed, level, level_dials(level, CFGS.datahall), CFGS.datahall, CFGS.generator_version)
    assert solve_s1(scene).same_answer(solve_s2(scene))


@settings(max_examples=200, deadline=None, derandomize=True)
@given(seed=st.integers(min_value=0, max_value=10**7), level=st.sampled_from(LEVELS), device=st.integers(0, 30))
def test_s1_equals_s2_under_any_failure(seed, level, device):
    """Agreement also holds for what-if states (any PDU or UPS failing)."""
    scene, _ = sample_scene(seed, level, level_dials(level, CFGS.datahall), CFGS.datahall, CFGS.generator_version)
    devices = [u.id for u in scene.power.ups] + [p.id for p in scene.power.pdus]
    states = {d: "OK" for d in scene.timeline.t0.device_state}
    states[devices[device % len(devices)]] = "FAILED"
    assert solve_s1(scene, states).same_answer(solve_s2(scene, states))  # type: ignore[arg-type]
