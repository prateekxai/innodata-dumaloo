"""Perception versus reasoning (architecture.md 12): on each base scene, compare the image reply
with the text-only oracle reply. Text right and image wrong is a perception failure; both wrong is
a reasoning failure (or both); image right and text wrong is reported as such."""

from __future__ import annotations

from collections import Counter
from typing import Any

from ..core.schema import Score
from .stats import rate


def perception_split(scores: list[Score], model: str) -> dict[str, Any]:
    mine = [s for s in scores if s.model == model and s.template == "hero_pdu_failure" and s.correct is not None]
    text = {s.scene_id: bool(s.correct) for s in mine if s.condition == "text_only"}
    out: dict[str, Any] = {}
    for cell in sorted({s.cell for s in mine if s.condition == "image" and s.cell}):
        counts: Counter[str] = Counter()
        for s in (x for x in mine if x.condition == "image" and x.cell == cell and x.scene_id in text):
            img, txt = bool(s.correct), text[s.scene_id]
            counts["both_correct" if img and txt else "perception_failure" if txt else "image_only_correct" if img else "reasoning_or_both"] += 1
        n = sum(counts.values())
        if n:
            out[cell] = {"n": n, **dict(sorted(counts.items())), "perception_failure_rate": rate(counts["perception_failure"], n)}
    no_image = [s for s in mine if s.condition == "no_image"]
    out["text_only_accuracy"] = rate(sum(text.values()), len(text))
    out["no_image_accuracy"] = rate(sum(bool(s.correct) for s in no_image), len(no_image))
    return out
