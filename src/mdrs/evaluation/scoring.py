"""Typed scoring and the hero error taxonomy (architecture.md 11.3-11.4, design.md 12).

Hero: correct only if both sets match exactly; per-set Jaccard, missing and extra ids are stored.
Wrong hero replies get every applicable error label and one primary label (first in TAXONOMY order).
`api_failure` and `truncated` replies are excluded from accuracy and never scored as wrong.
"""

from __future__ import annotations

from typing import Any

from ..core.schema import Answer, ModelReply, SceneSpec, Score, Task
from ..families.datahall.solvers.s2_feeds import answer_if_failed
from .parser import Parsed, parse_reply

TAXONOMY = (
    "format_error",
    "missed_change",
    "wrong_device",
    "redundancy_error",
    "hidden_fault_miss",
    "topology_missing",
    "topology_extra",
    "other_wrong",
)
EXCLUDED = ("api_failure", "truncated", "refusal", "fallback")


def jaccard(a: set[str], b: set[str]) -> float:
    return 1.0 if not a and not b else len(a & b) / len(a | b)


def hero_labels(scene: SceneSpec, truth: dict[str, list[str]], got: dict[str, list[str]]) -> list[str]:
    """Every error label that applies to a wrong hero answer (design.md 12)."""
    t_off, t_risk = set(truth["offline"]), set(truth["at_risk"])
    g_off, g_risk = set(got["offline"]), set(got["at_risk"])
    labels: list[str] = []
    none = answer_if_failed(scene, None)
    if g_off == set(none.offline) and g_risk == set(none.at_risk):
        labels.append("missed_change")
    failed = [d for d, s in scene.timeline.t1.device_state.items() if s == "FAILED"]
    true_aff = t_off | t_risk
    got_aff = g_off | g_risk
    for pdu in scene.power.pdus:
        if pdu.id in failed:
            continue
        alt = answer_if_failed(scene, pdu.id)
        alt_aff = set(alt.offline) | set(alt.at_risk)
        if (g_off == set(alt.offline) and g_risk == set(alt.at_risk)) or (
            got_aff and jaccard(got_aff, alt_aff) > jaccard(got_aff, true_aff) and jaccard(got_aff, alt_aff) >= 0.5
        ):
            labels.append("wrong_device")
            break
    if (t_off & g_risk) or (t_risk & g_off):
        labels.append("redundancy_error")
    pre_existing = set(none.at_risk)  # single-feed before the shift, whatever fails
    if (pre_existing & t_risk) - got_aff:
        labels.append("hidden_fault_miss")
    if true_aff - got_aff:
        labels.append("topology_missing")
    if got_aff - true_aff:
        labels.append("topology_extra")
    return labels or ["other_wrong"]


def _correct(answer: Answer, parsed: dict[str, Any], task: Task) -> tuple[bool, dict[str, Any]]:
    v = answer.value
    if answer.type == "set_pair":
        off, risk = set(parsed["offline"]), set(parsed["at_risk"])
        details = {
            "jaccard_offline": round(jaccard(off, set(v["offline"])), 4),
            "jaccard_at_risk": round(jaccard(risk, set(v["at_risk"])), 4),
            "missing": sorted((set(v["offline"]) | set(v["at_risk"])) - (off | risk)),
            "extra": sorted((off | risk) - (set(v["offline"]) | set(v["at_risk"]))),
        }
        return off == set(v["offline"]) and risk == set(v["at_risk"]), details
    key = next(iter(task.answer_format_example))
    got = parsed[key]
    if answer.type == "label":
        return str(got) == str(v).upper(), {}
    if answer.type == "set":
        g, w = set(got), set(v)
        return g == w, {"jaccard": round(jaccard(g, w), 4), "missing": sorted(w - g), "extra": sorted(g - w)}
    if answer.type in ("number", "integer"):
        tol = answer.tolerance or 0.0
        return abs(float(got) - float(v)) <= tol + 1e-9, {"error": round(float(got) - float(v), 6)}
    if answer.type == "point":
        assert answer.box is not None
        x, y, w, h = answer.box
        px, py = float(parsed["x"]), float(parsed["y"])
        return x <= px <= x + w and y <= py <= y + h, {"distance_to_center": round(((px - x - w / 2) ** 2 + (py - y - h / 2) ** 2) ** 0.5, 2)}
    if answer.type == "verify":
        ok_cable = str(parsed["cable"]) == str(v["cable"]).upper()
        ok_feeds = bool(parsed["two_feeds"]) == bool(v["two_feeds"])
        return ok_cable and ok_feeds, {"cable_correct": ok_cable, "two_feeds_correct": ok_feeds}
    raise ValueError(f"unknown answer type {answer.type}")


def score_reply(task: Task, reply: ModelReply, scene: SceneSpec | None, requested_model: str | None = None) -> Score:
    """Score one reply. Excluded from accuracy (rules.md 8.3-8.4): API failures, truncated replies,
    refusals, and replies served by a fallback model instead of the model under test."""
    base: dict[str, Any] = {
        "task_id": task.id,
        "model": reply.model,
        "condition": reply.condition,
        "template": task.template,
        "scene_id": task.scene_id,
        "cell": task.cell,
        "level": task.level,
    }
    if reply.status == "api_error":
        return Score(**base, parse_status="excluded", parsed=None, correct=None, excluded="api_failure", error_labels=["api_failure"])
    if reply.status == "truncated":
        return Score(**base, parse_status="excluded", parsed=None, correct=None, excluded="truncated", error_labels=["truncated"])
    if reply.status == "refusal":
        return Score(**base, parse_status="excluded", parsed=None, correct=None, excluded="refusal", error_labels=["refusal"])
    if requested_model and reply.served_model and not reply.served_model.startswith(requested_model):
        return Score(**base, parse_status="excluded", parsed=None, correct=None, excluded="fallback", error_labels=["fallback"], details={"served_model": reply.served_model})
    parsed: Parsed = parse_reply(reply.raw, task.answer_format_example)
    if parsed.value is None:
        return Score(**base, parse_status="format_error", parsed=None, correct=False, primary_error="format_error", error_labels=["format_error"], details={"error": parsed.error})
    correct, details = _correct(task.answer, parsed.value, task)
    labels: list[str] = []
    if not correct:
        if task.answer.type == "set_pair" and scene is not None:
            labels = hero_labels(scene, task.answer.value, parsed.value)
        else:
            labels = ["wrong_answer"]
    primary = next((t for t in TAXONOMY if t in labels), labels[0] if labels else None)
    return Score(**base, parse_status=parsed.status, parsed=parsed.value, correct=correct, primary_error=primary, error_labels=labels, details=details)  # type: ignore[arg-type]
