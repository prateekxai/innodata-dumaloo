"""Step funnel over probes P1-P4 (architecture.md 12): accuracy on probe k given probes 1..k-1
correct, the first failing step per (scene, cell), and hero accuracy once every probe is right."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from ..core.schema import Score
from .stats import rate

PROBES = ("P1", "P2", "P3", "P4")


def funnel(scores: list[Score], model: str) -> dict[str, Any]:
    by: dict[tuple[str, str], dict[str, bool | None]] = defaultdict(dict)
    for s in scores:
        if s.model != model or s.condition != "image" or s.cell is None:
            continue
        if s.template.startswith("probe_"):
            by[(s.scene_id, s.cell)][s.template.removeprefix("probe_")] = s.correct
        elif s.template == "hero_pdu_failure":
            by[(s.scene_id, s.cell)]["hero"] = s.correct
    out: dict[str, Any] = {}
    for cell in sorted({c for _, c in by}):
        groups = [v for (sc, c), v in by.items() if c == cell and all(v.get(p) is not None for p in PROBES)]
        if not groups:
            continue
        steps, first_fail = [], Counter()
        survivors = groups
        for p in PROBES:
            k = sum(bool(g[p]) for g in survivors)
            steps.append({"probe": p, "given_previous_correct": rate(k, len(survivors)), "unconditional": rate(sum(bool(g[p]) for g in groups), len(groups))})
            survivors = [g for g in survivors if g[p]]
        for g in groups:
            first = next((p for p in PROBES if not g[p]), "none")
            first_fail[first] += 1
        hero_after = [g for g in survivors if g.get("hero") is not None]
        out[cell] = {
            "scenes": len(groups),
            "steps": steps,
            "first_failing_step": dict(sorted(first_fail.items())),
            "hero_given_all_probes_correct": rate(sum(bool(g["hero"]) for g in hero_after), len(hero_after)),
        }
    return out
