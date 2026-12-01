"""Breakdown keys for analysis and the report (cell, dial levels, template)."""

from __future__ import annotations

from typing import Any

from ...core.schema import SceneSpec
from .solvers import HeroSolution


def facets(scene: SceneSpec, sol: HeroSolution, cell: str | None, meta: dict[str, Any], level_label: str) -> dict[str, str]:
    out = {
        "level": level_label,
        "racks": str(scene.dials.racks),
        "servers_per_rack": str(scene.dials.servers_per_rack),
        "led_px": str(scene.dials.led_px),
        "distractors": str(scene.dials.distractors),
        "hidden_faults": str(scene.dials.hidden_faults),
        "crossings_target": str(scene.dials.crossings),
        "offline_size": str(len(sol.offline)),
        "at_risk_size": str(len(sol.at_risk)),
        "failed_feed": sol.failed[0][4] if sol.failed else "-",
    }
    if cell is not None:
        out.update({"cell": cell, "A": cell[1], "B": cell[3], "C": cell[5]})
        out["crossings_drawn"] = str(meta.get("crossings_drawn", 0))
    return out
