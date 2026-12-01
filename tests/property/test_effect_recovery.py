"""Effect recovery (AGENT_PROMPT stage 4 step 2): the analysis must recover known effects.

A simulated model with known per-cell accuracies (a saturated logistic model with a known
interaction, configs/sim.yaml) answers 400 synthetic base scenes x 8 cells. The analysis must
recover every cell accuracy, every main effect, every compounding ratio and every GEE coefficient
within its 95% interval. No images are needed: the sim model only reads the task's cell.
"""

from __future__ import annotations

import math

import numpy as np

from mdrs.analysis.factorial import COMBOS, SINGLE, factorial_model
from mdrs.core import traps
from mdrs.core.config import Configs
from mdrs.core.schema import Answer, Dials, ModelReply, Task, TrapFlags
from mdrs.evaluation.clients import CallContext, Request
from mdrs.evaluation.scoring import score_reply
from mdrs.evaluation.sim import SimModel, hero_logit, logistic

CFGS = Configs.load()
DIALS = Dials(racks=8, servers_per_rack=8, crossings=12, led_px=10, distractors=8, hidden_faults=2)
EXAMPLE = {"offline": ["R99-S01"], "at_risk": ["R98-S02"]}
N_SCENES = 400


def _task(scene: int, cell: str) -> Task:
    answer = {"offline": [f"R{scene % 20 + 1:02d}-S01"], "at_risk": [f"R{scene % 20 + 1:02d}-S03", "R02-S05"]}
    return Task(
        id=f"syn-{scene:04d}-{cell}-hero", template="hero_pdu_failure", generator_version="sim", base_seed=scene,
        scene_id=f"syn-{scene:04d}", scene_hash="h", level="L2", dials=DIALS, variant=TrapFlags.from_cell(cell), cell=cell,
        presentation="composite", images=[], image_hashes=[], pixel_hashes=[], layouts=[], question="q",
        answer_format_example=EXAMPLE, answer=Answer(type="set_pair", value=answer), depends_on=[], trace=[],
    )


def _scores(model_id: str):
    cfg = {**CFGS.sim, "models": {model_id: {**CFGS.sim["models"][model_id], "api_failure": 0, "truncated": 0, "format_error": 0}}}
    sim = SimModel(model_id, cfg)
    out = []
    for scene in range(N_SCENES):
        for cell in traps.ORDER:
            task = _task(scene, cell)
            raw = sim.complete(Request("s", "q"), CallContext(task, "image", None))
            reply = ModelReply(model=model_id, provider="sim", condition="image", task_id=task.id, raw=raw.text, status=raw.status, cache_key="k")
            out.append(score_reply(task, reply, None))
    return out, cfg["models"][model_id]


def test_analysis_recovers_known_effects():
    scores, params = _scores("sim-strong")
    fm = factorial_model(scores, "sim-strong", resamples=2000)
    true = {c: logistic(hero_logit(params, c, "L2")) for c in traps.ORDER}

    for cell, r in fm["cells"].items():
        assert r["lo"] <= true[cell] <= r["hi"], f"{cell}: true {true[cell]:.3f} outside [{r['lo']}, {r['hi']}]"

    for t in traps.TRAPS:
        on = np.mean([true[c] for c in traps.cells_with(t, True)])
        off = np.mean([true[c] for c in traps.cells_with(t, False)])
        eff = fm["main_effects"][t]
        assert eff["lo"] <= on - off <= eff["hi"], f"main effect {t}"

    base = true["A0B0C0"]
    for name, cell in COMBOS.items():
        pred = base * math.prod(true[SINGLE[t]] / base for t in name)
        cr = fm["compounding"][name]["cr"]
        assert cr["lo"] <= pred / true[cell] <= cr["hi"], f"compounding {name}: true {pred / true[cell]:.3f}"
    assert fm["compounding"]["ABC"]["cr"]["value"] > 1.0  # the configured interaction compounds

    gee = fm["gee"]
    h = params["hero"]
    expected = {"Intercept": h["b0"], "A": h["bA"], "B": h["bB"], "C": h["bC"], "A:B": h["bAB"], "A:C": h["bAC"], "B:C": h["bBC"], "A:B:C": h["bABC"]}
    for term, value in expected.items():
        assert gee[term]["lo"] <= value <= gee[term]["hi"], f"GEE {term}: true {value} outside [{gee[term]['lo']}, {gee[term]['hi']}]"


def test_null_model_shows_no_compounding():
    """With no trap effects at all, compounding ratios include 1 and main effects include 0."""
    cfg = {**CFGS.sim}
    flat = {**cfg["models"]["sim-strong"], "hero": {k: (1.2 if k == "b0" else 0.0) for k in cfg["models"]["sim-strong"]["hero"]}}
    CFGS.sim["models"]["sim-null"] = flat
    try:
        scores, _ = _scores("sim-null")
    finally:
        CFGS.sim["models"].pop("sim-null")
    fm = factorial_model(scores, "sim-null", resamples=2000)
    misses = 0
    for t in traps.TRAPS:
        eff = fm["main_effects"][t]
        # SE of a main effect here is about 0.015 (1,600 replies per side at p ~ 0.77): 4 SE bound.
        assert abs(eff["value"]) < 0.06, f"main effect {t} = {eff['value']} under the null"
        misses += not (eff["lo"] <= 0 <= eff["hi"])
    for name in COMBOS:
        cr = fm["compounding"][name]["cr"]
        assert abs(cr["value"] - 1) < 0.15, f"CR {name} = {cr['value']} under the null"
        misses += not (cr["lo"] <= 1 <= cr["hi"])
    # Seven 95% intervals: about one in three runs has one miss by chance; two or more would not.
    assert misses <= 1
