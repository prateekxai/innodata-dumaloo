"""Error taxonomy (design.md 12): primary error labels per cell, every applicable label, excluded
replies, and `state_misread` (probe P2 wrong while P1 right on the same scene and cell)."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from ..core.schema import Score


def error_taxonomy(scores: list[Score], model: str) -> dict[str, Any]:
    mine = [s for s in scores if s.model == model]
    hero = [s for s in mine if s.template == "hero_pdu_failure" and s.condition == "image"]
    primary: dict[str, Counter[str]] = defaultdict(Counter)
    every: Counter[str] = Counter()
    for s in hero:
        if s.correct is False and s.primary_error:
            primary[s.cell or "-"][s.primary_error] += 1
            every.update(s.error_labels)
    probes: dict[tuple[str, str], dict[str, bool | None]] = defaultdict(dict)
    for s in mine:
        if s.template in ("probe_P1", "probe_P2"):
            probes[(s.scene_id, s.cell or "")][s.template] = s.correct
    misread = sum(1 for v in probes.values() if v.get("probe_P1") is True and v.get("probe_P2") is False)
    excluded = Counter(s.excluded for s in mine if s.excluded)
    return {
        "primary_by_cell": {c: dict(v.most_common()) for c, v in sorted(primary.items())},
        "all_labels": dict(every.most_common()),
        "state_misread": misread,
        "excluded": dict(excluded),
        "format_errors": sum(s.parse_status == "format_error" for s in mine),
    }
