"""Validation checks (architecture.md 9, rules.md 7). A task failing any check is rejected with a
reason; it is never counted as a model failure (rules.md 1.6).

Per-image checks run once per rendered image and are shared by every task on that image; per-task
checks run on each task; group checks run on each base scene's variants; set checks on a whole run.
"""

from __future__ import annotations

CHECK_ORDER = (
    "schema",
    "data_first",
    "solver_agreement",
    "render_matches_data",
    "legibility",
    "legibility_after_resize",
    "contrast",
    "crossings",
    "change_visibility",
    "invariance",
    "answer_not_in_question",
    "answer_balance",
    "dedup",
    "ocr_readback",
    "determinism",
)
