"""Group and set checks: invariance across a scene's variants, dedup across scenes, answer balance
across a run (architecture.md 9, rules.md 6.4)."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from ..core.hashing import json_hash
from ..core.schema import CheckResult, Task

PASS = CheckResult(status="pass")


def _fail(code: str, reason: str) -> CheckResult:
    return CheckResult(status="fail", code=code, reason=reason)


def invariance(tasks: list[Task]) -> dict[str, CheckResult]:
    """Per task: every variant of its scene with the same template has the same scene hash and answer."""
    groups: dict[tuple[str, str], list[Task]] = defaultdict(list)
    for t in tasks:
        groups[(t.scene_id, t.template)].append(t)
    out: dict[str, CheckResult] = {}
    for group in groups.values():
        hashes = {t.scene_hash for t in group}
        answers = {json_hash(t.answer) for t in group}
        if len(hashes) > 1:
            result = _fail("scene_hash_varies", f"{len(hashes)} scene hashes across {len(group)} variants")
        elif len(answers) > 1:
            result = _fail("answer_varies", f"{len(answers)} answers across {len(group)} variants")
        else:
            result = CheckResult(status="pass", reason=f"{len(group)} variants share scene hash and answer")
        for t in group:
            out[t.id] = result
    return out


def dedup(image_hashes: dict[str, tuple[str, str, int]], max_hamming: int = 8) -> dict[str, CheckResult]:
    """Per image key: no near-copy (vtf dhash) of an image of a *different* base scene in the same cell.
    `image_hashes` maps image key -> (scene_id, cell, dhash). Variants of one scene differ only by
    their traps, so they are compared only with other scenes."""
    out: dict[str, CheckResult] = {}
    keys = sorted(image_hashes)
    for key in keys:
        scene, cell, h = image_hashes[key]
        twin = next(
            (
                other
                for other in keys
                if other != key
                and image_hashes[other][0] != scene
                and image_hashes[other][1] == cell
                and (image_hashes[other][2] ^ h).bit_count() <= max_hamming
            ),
            None,
        )
        out[key] = _fail("near_duplicate", f"near-copy of {twin}") if twin else PASS
    return out


def answer_balance(hero_tasks: list[Task], cfg: dict[str, Any]) -> CheckResult:
    """Set-level balance of hero answers (rules.md 6.4; interpretation in decision D-018):
    no server id in more than 10% of offline sets, no offline-set size in more than 40% of tasks,
    empty offline sets at most 30%. Measured per base scene (variants share an answer)."""
    by_scene = {t.scene_id: t for t in hero_tasks}
    n = len(by_scene)
    if n < int(cfg["min_tasks_for_balance"]):
        return CheckResult(status="skip", code="too_few", reason=f"{n} base scenes (< {cfg['min_tasks_for_balance']})")
    sizes: Counter[int] = Counter()
    ids: Counter[str] = Counter()
    at_risk_ids: Counter[str] = Counter()
    for t in by_scene.values():
        offline = t.answer.value["offline"]
        sizes[len(offline)] += 1
        ids.update(offline)
        at_risk_ids.update(t.answer.value["at_risk"])
    empty = sizes[0] / n
    if empty > float(cfg["max_empty_offline_share"]) + 1e-9:
        return _fail("empty_offline", f"{empty:.0%} of scenes have an empty offline set")
    size, count = sizes.most_common(1)[0]
    if count / n > float(cfg["max_size_share"]) + 1e-9:
        return _fail("size_share", f"offline size {size} in {count / n:.0%} of scenes")
    if ids:
        top, c = ids.most_common(1)[0]
        if c / n > float(cfg["max_id_share_offline"]) + 1e-9 and c > 2:
            return _fail("id_share", f"{top} offline in {c / n:.0%} of scenes")
    top_risk = at_risk_ids.most_common(1)[0] if at_risk_ids else ("-", 0)
    return CheckResult(
        status="pass",
        reason=f"{n} scenes; offline sizes {dict(sorted(sizes.items()))}; most frequent at-risk id "
        f"{top_risk[0]} in {top_risk[1] / n:.0%} of scenes (reported, not capped)",
    )
