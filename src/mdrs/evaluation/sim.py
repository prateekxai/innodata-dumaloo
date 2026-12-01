"""Simulated models (AGENT_PROMPT 8.2): seeded, deterministic stand-ins for real models.

Each reply is correct with a known probability (configs/sim.yaml), otherwise a realistic wrong
answer of a kind drawn from the error taxonomy: wrong device, missed hidden fault, redundancy
error, missing or extra topology, missed change. A few replies are format errors, truncated or
API failures, so every path of the pipeline is exercised. Everything a sim model "says" depends
only on (model, task id, condition), so runs are reproducible. Results are watermarked SIMULATED.
"""

from __future__ import annotations

import json
import math
import random
from typing import Any

from ..core.schema import SceneSpec, Task
from ..core.seeds import derive_seed
from ..families.datahall.solvers.s2_feeds import answer_if_failed
from .clients import CallContext, RawReply, Request

HERO_TERMS = ("A", "B", "C", "AB", "AC", "BC", "ABC")


def logistic(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def hero_logit(params: dict[str, Any], cell: str, level: str) -> float:
    a, b, c = int(cell[1]), int(cell[3]), int(cell[5])
    h = params["hero"]
    x = h["b0"] + h["bA"] * a + h["bB"] * b + h["bC"] * c
    x += h["bAB"] * a * b + h["bAC"] * a * c + h["bBC"] * b * c + h["bABC"] * a * b * c
    base, _, extra = level.partition("+")
    if "@" in base:  # dial sweep "crossings@L3": one dial moved, slope per level step from L2
        dial, lk = base.split("@")
        return x + float(params["dial_slope"].get(dial, 0.0)) * (int(lk[1]) - 2)
    x += float(params["level_shift"].get(base, 0.0))
    for part in filter(None, extra.split(",")):  # pilot escalation "L2+crossings@L3,led_px@L3"
        dial, lk = part.split("@")
        x += float(params["dial_slope"].get(dial, 0.0)) * (int(lk[1]) - 2)
    return x


def p_correct(params: dict[str, Any], task: Task, condition: str) -> float:
    """The probability that this sim model answers this task correctly (known by construction)."""
    if condition == "no_image":
        return float(params["no_image"])
    if condition == "text_only":
        return float(params["text_only"])
    if condition == "contrast":
        return float(params["contrast"])
    if task.template.startswith("hero"):
        return logistic(hero_logit(params, task.cell or "A0B0C0", task.level))
    if task.template.startswith("probe_"):
        p = float(params["probes"][task.template.removeprefix("probe_")])
        if task.cell == "A1B1C1":
            p = logistic(math.log(p / (1 - p)) + float(params["probe_all_on_shift"]))
        return p
    return float(params["supporting"].get(task.template, 0.5))


class SimModel:
    provider = "sim"

    def __init__(self, model_id: str, sim_cfg: dict[str, Any]) -> None:
        if model_id not in sim_cfg["models"]:
            raise ValueError(f"no sim parameters for {model_id!r} in configs/sim.yaml")
        self.id = self.model = model_id
        self.params = sim_cfg["models"][model_id]
        self.mix = sim_cfg["error_mix"]

    def complete(self, req: Request, ctx: CallContext) -> RawReply:
        task, condition = ctx.task, ctx.condition
        r = random.Random(derive_seed("sim", self.id, task.id, condition))
        u_fail = r.random()
        if u_fail < float(self.params["api_failure"]):
            return RawReply(text="", status="api_error", finish_reason=None, error="simulated 503", served_model=self.model)
        if u_fail < float(self.params["api_failure"]) + float(self.params["truncated"]):
            return RawReply(text='{"offline": ["R0', status="truncated", finish_reason="length", input_tokens=2600, output_tokens=64000, served_model=self.model)
        correct = r.random() < p_correct(self.params, task, condition)
        if r.random() < float(self.params["format_error"]):
            text = "I think the affected servers are the ones in the failed racks."
        else:
            value = task.answer.value if correct else self._wrong(task, ctx.scene, r)
            text = self._wrap(_as_reply(task, value), r)
        return RawReply(text=text, status="ok", finish_reason="stop", input_tokens=2600, output_tokens=900, served_model=self.model)

    def _wrap(self, obj: dict[str, Any], r: random.Random) -> str:
        body = json.dumps(obj)
        style = r.randrange(3)
        if style == 0:
            return body
        if style == 1:
            return f"After comparing the two snapshots and tracing the power paths:\n```json\n{body}\n```"
        return f"Answer: {body}"

    def _wrong(self, task: Task, scene: SceneSpec | None, r: random.Random) -> Any:
        v = task.answer.value
        if task.answer.type == "set_pair":
            if scene is not None:
                return _wrong_hero(scene, v, self.mix, r)
            # No scene to draw a realistic error from: drop one at-risk server or add an unknown one.
            risk = sorted(v["at_risk"])
            if risk and r.random() < 0.5:
                risk.remove(r.choice(risk))
            else:
                risk.append("R99-S99")
            return {"offline": list(v["offline"]), "at_risk": sorted(risk)}
        if task.answer.type == "label":
            if str(v).startswith("PDU-") and scene is not None:
                others = [p.id for p in scene.power.pdus if p.id != v]
                return r.choice(others)
            return "OK" if v != "OK" else "FAILED"
        if task.answer.type == "set":
            items = list(v)
            if items and r.random() < 0.7:
                items.remove(r.choice(items))
            else:
                items.append("R99-S99")
            return sorted(items)
        if task.answer.type in ("number", "integer"):
            return float(v) * r.choice([0.5, 1.5, 2.0]) + (1 if float(v) == 0 else 0)
        if task.answer.type == "point":
            x, y, w, h = task.answer.box or (0, 0, 1, 1)
            return {"x": x + w + 40, "y": y - 30}
        if task.answer.type == "verify":
            return {"cable": v["cable"], "two_feeds": not v["two_feeds"]}
        return v


def _wrong_hero(scene: SceneSpec, truth: dict[str, list[str]], mix: dict[str, float], r: random.Random) -> dict[str, list[str]]:
    kinds = list(mix)
    kind = r.choices(kinds, weights=[float(mix[k]) for k in kinds])[0]
    off, risk = set(truth["offline"]), set(truth["at_risk"])
    failed = [d for d, s in scene.timeline.t1.device_state.items() if s == "FAILED"]
    if kind == "wrong_device":
        others = [p.id for p in scene.power.pdus if p.id not in failed]
        alt = answer_if_failed(scene, r.choice(others))
        out = {"offline": list(alt.offline), "at_risk": list(alt.at_risk)}
    elif kind == "missed_change":
        alt = answer_if_failed(scene, None)
        out = {"offline": list(alt.offline), "at_risk": list(alt.at_risk)}
    elif kind == "hidden_fault_miss":
        pre = set(answer_if_failed(scene, None).at_risk)
        out = {"offline": sorted(off), "at_risk": sorted(risk - pre)}
    elif kind == "redundancy_error":
        if off:
            moved = r.choice(sorted(off))
            out = {"offline": sorted(off - {moved}), "at_risk": sorted(risk | {moved})}
        else:
            moved = r.choice(sorted(risk))
            out = {"offline": [moved], "at_risk": sorted(risk - {moved})}
    elif kind == "topology_missing":
        pdu = scene.pdu(failed[0])
        rack = r.choice(pdu.racks)
        out = {"offline": sorted(s for s in off if not s.startswith(rack)), "at_risk": sorted(s for s in risk if not s.startswith(rack))}
    else:  # topology_extra
        pdu = scene.pdu(failed[0])
        extra = [rk for rk in scene.racks if rk.id not in pdu.racks]
        rack = r.choice(extra)
        out = {"offline": sorted(off), "at_risk": sorted(risk | {s.id for s in rack.servers})}
    if set(out["offline"]) == off and set(out["at_risk"]) == risk:  # never accidentally right
        out = {"offline": sorted(off), "at_risk": sorted(risk)[1:] if risk else ["R99-S99"]}
    return out


def _as_reply(task: Task, value: Any) -> dict[str, Any]:
    keys = list(task.answer_format_example)
    if task.answer.type in ("set_pair", "point", "verify"):
        return dict(value)
    return {keys[0]: value}
