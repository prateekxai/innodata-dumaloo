"""Breaking points per dial (architecture.md 12): the first dial level at which hero accuracy
falls below the threshold (80%), from dial-sweep runs whose level label is "<dial>@L<k>"."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from ..core.schema import Score
from .stats import rate

THRESHOLD = 0.80
SWEEP_LABEL = re.compile(r"^[a-z_]+@L[0-4]$")


def breaking_points(scores: list[Score], model: str, threshold: float = THRESHOLD) -> dict[str, Any]:
    by: dict[str, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for s in scores:
        if s.model == model and s.template == "hero_pdu_failure" and s.condition == "image" and SWEEP_LABEL.match(s.level) and s.correct is not None:
            dial, lvl = s.level.split("@")
            by[dial][lvl].append(bool(s.correct))
    out: dict[str, Any] = {}
    for dial, levels in sorted(by.items()):
        curve = {lvl: rate(sum(v), len(v)) for lvl, v in sorted(levels.items())}
        broken = next((lvl for lvl, r in curve.items() if r["acc"] is not None and float(r["acc"]) < threshold), None)
        out[dial] = {"curve": curve, "breaking_level": broken, "threshold": threshold}
    return out
