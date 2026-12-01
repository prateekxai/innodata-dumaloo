"""Per-task checks: schema, data_first, solver_agreement, answer_not_in_question (architecture.md 9)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PIL import Image

from ..core.hashing import json_hash, read_json
from ..core.schema import CheckResult, LayoutRecord, SceneSpec, Task
from ..families.datahall.solvers import HeroSolution
from ..families.datahall.solvers.s2_feeds import solve_s2
from ..families.datahall.solvers.s3_from_layout import Reading, S3Error, read_drawing, solve_s3

PASS = CheckResult(status="pass")


def _fail(code: str, reason: str) -> CheckResult:
    return CheckResult(status="fail", code=code, reason=reason)


def schema(task: Task, run_dir: Path, canvas: tuple[int, int]) -> CheckResult:
    """The task round-trips through its model; every image and layout file exists; images have the
    canvas size."""
    try:
        Task.model_validate_json(task.model_dump_json())
    except Exception as err:  # noqa: BLE001 - any validation error fails the check
        return _fail("invalid", str(err)[:200])
    for rel in task.images + task.layouts:
        if not (run_dir / rel).is_file():
            return _fail("missing_file", f"{rel} does not exist")
    for rel in task.images:
        with Image.open(run_dir / rel) as im:
            if im.size != canvas and task.template.startswith(("hero", "probe")):
                return _fail("canvas", f"{rel} is {im.size}, expected {canvas}")
    return PASS


def data_first(scene: SceneSpec, scene_path: Path, scene_hash: str) -> CheckResult:
    """The scene JSON exists, its hash is the task's, and it holds exactly the scene that was rendered."""
    if not scene_path.is_file():
        return _fail("no_scene_file", f"{scene_path.name} missing")
    stored = read_json(scene_path)
    if json_hash(stored) != scene_hash:
        return _fail("hash_changed", "scene file hash differs from the task's scene hash")
    if SceneSpec.model_validate(stored) != scene:
        return _fail("scene_differs", "scene file does not hold the rendered scene")
    return PASS


def hero_agreement(scene: SceneSpec, s1: HeroSolution, layout: LayoutRecord, image: Image.Image) -> tuple[CheckResult, HeroSolution | None]:
    """Solvers S1 (graph), S2 (feed matrix) and S3 (drawing) give the same hero answer."""
    s2 = solve_s2(scene)
    if not s1.same_answer(s2):
        return _fail("s1_s2", f"S1 {s1.answer()} != S2 {s2.answer()}"), None
    try:
        s3 = solve_s3(layout, image)
    except S3Error as err:
        return _fail("s3_unreadable", str(err)), None
    if not s1.same_answer(s3):
        return _fail("s1_s3", f"S3 read {s3.answer()} from the drawing; S1 gives {s1.answer()}"), s3
    return PASS, s3


def probe_agreement(task: Task, scene: SceneSpec, layout: LayoutRecord, image: Image.Image) -> CheckResult:
    """Each probe answer, computed from the scene, equals the same fact read back from the drawing."""
    try:
        reading: Reading = read_drawing(layout, image)
    except S3Error as err:
        return _fail("s3_unreadable", str(err))
    probe = task.params.get("probe")
    want = task.answer.value
    if probe == "P1":
        changed = sorted(d for d, s in reading.states_t1.items() if s != "OK" and d.startswith(("PDU-", "UPS-")))
        got: Any = changed[0] if len(changed) == 1 else changed
    elif probe == "P2":
        got = reading.states_t1.get(task.params["device"])
    elif probe == "P3":
        device = task.params["device"]
        racks = {r for (r, _f), p in reading.pdu_of_rack.items() if p == device}
        got = sorted(s for s in reading.feeds if s.split("-")[0] in racks)
    elif probe == "P4":
        got = sorted(s for s, fs in reading.feeds.items() if any(not plugged for _f, plugged in fs))
    else:
        return _fail("unknown_probe", str(probe))
    if got != want:
        return _fail("probe_mismatch", f"{probe}: drawing gives {got}, scene gives {want}")
    return PASS


_ID = re.compile(r"\b(R\d{2}-S\d{2}|PDU-[AB]\d+|UPS-[AB])\b")


def answer_not_in_question(task: Task) -> CheckResult:
    """No answer token appears in the question (rules.md 6.1); declared options are exempt."""
    value = task.answer.value
    tokens: set[str] = set()
    if isinstance(value, dict):
        for v in value.values():
            if isinstance(v, list):
                tokens.update(str(x) for x in v)
            elif isinstance(v, str):
                tokens.add(v)
    elif isinstance(value, list):
        tokens.update(str(x) for x in value)
    elif isinstance(value, str):
        tokens.add(value)
    tokens -= set(task.params.get("options", []))
    named = set(_ID.findall(task.question))
    leaked = sorted(t for t in tokens if t in named or (len(t) > 3 and re.search(rf"\b{re.escape(t)}\b", task.question)))
    if leaked:
        return _fail("answer_in_question", f"question contains {', '.join(leaked)}")
    return PASS
