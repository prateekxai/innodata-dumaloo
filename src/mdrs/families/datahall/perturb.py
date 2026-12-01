"""Contrast twins (design.md 9, rules.md 6.8, phases.md P2-B3).

A twin changes exactly one scene fact: re-plug one unplugged cable, or make a different PDU fail.
An edit that does not change the hero answer is refused (ContrastRefused). Twins are separate
scenes (id `<scene>-twin`) rendered in the requested cells and validated like every other task;
`pairs.jsonl` links each twin to its original. A model that reads the image gets both right; one
that answers from priors gives the same answer to both.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...core.config import Configs
from ...core.hashing import read_json
from ...core.runio import read_jsonl, write_json, write_jsonl
from ...core.schema import DeviceState, Event, LogEntry, SceneSpec
from ...core.seeds import rng
from .solvers.s1_graph import solve_s1


class ContrastRefused(ValueError):
    """The edit does not change the answer, so it is not a contrast twin."""


@dataclass(frozen=True)
class Edit:
    kind: str  # "replug" or "move_failure"
    target: str  # "R03-S12:PSU1" or a PDU id
    description: str


def candidate_edits(scene: SceneSpec) -> list[Edit]:
    edits: list[Edit] = []
    for rack in scene.racks:
        for server in rack.servers:
            for psu in server.psus:
                if not psu.plugged:
                    edits.append(Edit("replug", f"{server.id}:{psu.id}", f"{server.id} {psu.id} cable re-plugged"))
    failed = solve_s1(scene).failed
    for pdu in sorted(scene.power.pdus, key=lambda p: p.id):
        if pdu.id not in failed:
            edits.append(Edit("move_failure", pdu.id, f"{pdu.id} fails instead of {', '.join(failed)}"))
    return edits


def apply_edit(scene: SceneSpec, edit: Edit) -> SceneSpec:
    """The twin scene; raises ContrastRefused if the hero answer does not change."""
    data = scene.model_dump(mode="json")
    data["scene_id"] = f"{scene.scene_id}-twin"
    if edit.kind == "replug":
        server_id, psu_id = edit.target.split(":")
        for rack in data["racks"]:
            for server in rack["servers"]:
                if server["id"] == server_id:
                    for psu in server["psus"]:
                        if psu["id"] == psu_id:
                            psu["plugged"] = True
    elif edit.kind == "move_failure":
        old = [d for d, s in scene.timeline.t1.device_state.items() if s == "FAILED" and d.startswith("PDU-")]
        t1: dict[str, DeviceState] = dict(scene.timeline.t1.device_state)
        for d in old:
            t1[d] = "OK"
        t1[edit.target] = "FAILED"
        data["timeline"]["t1"]["device_state"] = t1
        event = scene.timeline.events[0]
        data["timeline"]["events"] = [Event(time=event.time, device=edit.target, from_state="OK", to_state="FAILED").model_dump()]
        data["timeline"]["log"] = [
            (LogEntry(time=e.time, device=edit.target, message=e.message, severity=e.severity) if e.device in old else e).model_dump()
            for e in scene.timeline.log
        ]
    else:
        raise ValueError(f"unknown edit {edit.kind}")
    twin = SceneSpec.model_validate(data)
    if solve_s1(twin).same_answer(solve_s1(scene)):
        raise ContrastRefused(f"{edit.description} does not change the answer")
    return twin


def make_twin(scene: SceneSpec) -> tuple[SceneSpec, Edit]:
    """The first answer-changing edit, in a seeded order (hidden-fault re-plugs first)."""
    edits = candidate_edits(scene)
    replugs = [e for e in edits if e.kind == "replug"]
    moves = [e for e in edits if e.kind == "move_failure"]
    r = rng(scene.scene_seed, "contrast")
    r.shuffle(replugs)
    r.shuffle(moves)
    for edit in replugs + moves:
        try:
            return apply_edit(scene, edit), edit
        except ContrastRefused:
            continue
    raise ContrastRefused(f"{scene.scene_id}: no single edit changes the answer")


def generate_contrast(run_dir: Path, cells: tuple[str, ...], cfgs: Configs, progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Add contrast twins for every base scene of a run (tasks, pairs.jsonl, fingerprints)."""
    from ...core.pipeline import process_scene
    from ...core.schema import CheckResult, Task
    from ...render.browser import Renderer

    tasks = [Task.model_validate(row) for row in read_jsonl(run_dir / "tasks.jsonl")]
    rejected = [Task.model_validate(row) for row in read_jsonl(run_dir / "rejected.jsonl")]
    fingerprints = read_json(run_dir / "fingerprints.json")
    run_config = read_json(run_dir / "run_config.json")
    level_label = run_config.get("level_label", run_config["level"])
    base_ids = sorted({t.scene_id for t in tasks if t.template == "hero_pdu_failure"})
    pairs: list[dict[str, Any]] = []
    w, h, dsf = cfgs.canvas
    with Renderer(w, h, dsf, args=cfgs.render["browser"]["args"]) as renderer:
        for scene_id in base_ids:
            scene = SceneSpec.model_validate(read_json(run_dir / "scenes" / f"{scene_id}.json"))
            twin, edit = make_twin(scene)
            result = process_scene(twin, renderer, cfgs, run_dir, cells, (), level_label, True, template="hero_contrast")
            skip = CheckResult(status="skip", code="twin", reason="contrast twins are checked by solver agreement and rebuild")
            for task in result.finish({r.cell: skip for r in result.rendered}):
                (tasks if task.accepted else rejected).append(task)
                fingerprints[task.id] = result.fingerprint(task)
                original = f"{scene_id}-{task.cell}-hero"
                pairs.append({"id": f"{scene_id}-{task.cell}-pair", "a": original, "b": task.id, "change": edit.description, "kind": edit.kind})
            if progress:
                progress(f"{scene_id}: twin '{edit.description}'")
    write_jsonl(run_dir / "tasks.jsonl", sorted(tasks, key=lambda t: t.id))
    write_jsonl(run_dir / "rejected.jsonl", sorted(rejected, key=lambda t: t.id))
    write_jsonl(run_dir / "pairs.jsonl", pairs)
    write_json(run_dir / "fingerprints.json", dict(sorted(fingerprints.items())))
    return {"pairs": len(pairs), "accepted_twins": sum(1 for t in tasks if t.template == "hero_contrast")}
