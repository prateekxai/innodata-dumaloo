"""Orchestration: seed -> scene -> variants -> images -> tasks -> checks -> run folder
(architecture.md 5). Data first: each scene is written and hashed before its first render."""

from __future__ import annotations

import platform
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from .. import __version__
from ..families.datahall.check_render import change_visibility, render_matches_data
from ..families.datahall.facets import facets
from ..families.datahall.html import render_html
from ..families.datahall.questions import QuestionSpec
from ..families.datahall.questions.hero import hero_question
from ..families.datahall.questions.probes import probe_questions
from ..families.datahall.render_spec import build_render_model
from ..families.datahall.sampler import sample_scene
from ..families.datahall.solvers import HeroSolution
from ..families.datahall.solvers.s1_graph import solve_s1
from ..families.datahall.topology_layout import TopologyPlan, plan_topology
from ..render.browser import Renderer
from ..validators import CHECK_ORDER, group_checks, image_checks, task_checks
from . import traps as trapmod
from . import vtf_adapter
from .config import Configs
from .dials import level_dials
from .hashing import json_hash, pixel_hash, sha256_bytes, write_canonical
from .runio import task_fingerprint, write_json, write_jsonl, write_pretty
from .schema import CheckResult, Dials, LayoutRecord, SceneSpec, Task, TrapFlags

Progress = Callable[[str], None]
# Dedup hashes the content that varies between scenes (topology and rack panels): every console
# shares the same panel skeleton, so a whole-image dhash flags different scenes as copies (D-037).
DEDUP_REGION = (0, 356, 1560, 976)


@dataclass(frozen=True)
class GenerateRequest:
    seeds: tuple[int, ...]
    level: str = "L2"
    dials: Dials | None = None  # overrides the level's dials (dial sweep)
    level_label: str | None = None  # e.g. "crossings@L3" in a sweep
    cells: tuple[str, ...] = trapmod.ORDER
    probe_cells: tuple[str, ...] = (trapmod.BASE_CELL, trapmod.ALL_ON_CELL)
    determinism_share: float = 0.125  # 1.0 re-renders every variant (final run)
    ocr: bool = True
    set_name: str = "run"


@dataclass
class Rendered:
    cell: str
    traps: TrapFlags
    image_key: str
    layout_key: str
    png_hash: str
    pixel_hash: str
    layout_hash: str
    layout: LayoutRecord
    image: Image.Image
    meta: dict[str, Any]
    dhash: int
    checks: dict[str, CheckResult] = field(default_factory=dict)


def render_variant(
    renderer: Renderer, scene: SceneSpec, traps: TrapFlags, plan: TopologyPlan, cfgs: Configs, out_dir: Path
) -> Rendered:
    model = build_render_model(scene, traps, cfgs.render, plan)
    result = renderer.render(render_html(model))
    key = f"{scene.scene_id}-{traps.cell}"
    image_key, layout_key = f"images/{key}.png", f"layouts/{key}.json"
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    (out_dir / image_key).write_bytes(result.png)
    layout = result.layout(image_key)
    layout_hash = write_canonical(out_dir / layout_key, layout)
    return Rendered(
        cell=traps.cell,
        traps=traps,
        image_key=image_key,
        layout_key=layout_key,
        png_hash=sha256_bytes(result.png),
        pixel_hash=pixel_hash(result.image),
        layout_hash=layout_hash,
        layout=layout,
        image=result.image,
        meta=model.meta,
        dhash=vtf_adapter.dhash(result.image.crop(DEDUP_REGION)),
    )


def _image_checks(scene: SceneSpec, r: Rendered, cfgs: Configs) -> dict[str, CheckResult]:
    sizes, fair = cfgs.render["sizes"], cfgs.render["fairness"]
    crossings, info = image_checks.crossings(r.layout, fair, int(r.meta["crossings_drawn"]))
    r.meta["crossings_measured"] = info
    clean = image_checks.legibility(r.layout, [], [], "", sizes, clean_text=True)
    return {
        "render_matches_data": render_matches_data(scene, r.traps, r.layout, r.image, cfgs.render),
        "change_visibility": change_visibility(scene, r.traps, r.layout, r.image),
        "crossings": crossings,
        "clean_text": clean,
    }


def _answer_labels(scene: SceneSpec, q: QuestionSpec) -> list[str]:
    labels = {s.id: s.label for rack in scene.racks for s in rack.servers}
    value = q.answer.value
    ids: list[str] = []
    if isinstance(value, dict):
        for v in value.values():
            if isinstance(v, list):
                ids += [str(x) for x in v]
    elif isinstance(value, list):
        ids = [str(x) for x in value]
    return [labels[i] for i in ids if i in labels]


def _task(
    scene: SceneSpec, scene_hash: str, q: QuestionSpec, r: Rendered, sol: HeroSolution, level_label: str, cfgs: Configs
) -> Task:
    suffix = {"hero_pdu_failure": "hero", "hero_contrast": "contrast"}.get(q.template) or str(q.params.get("probe", q.template)).lower()
    return Task(
        id=f"{scene.scene_id}-{r.cell}-{suffix}",
        template=q.template,
        generator_version=scene.generator_version,
        base_seed=scene.base_seed,
        scene_id=scene.scene_id,
        scene_hash=scene_hash,
        level=level_label,
        dials=scene.dials,
        variant=r.traps,
        cell=r.cell,
        presentation="composite",
        images=[r.image_key],
        image_hashes=[r.png_hash],
        pixel_hashes=[r.pixel_hash],
        layouts=[r.layout_key],
        question=q.text,
        answer_format_example=q.example,
        answer=q.answer,
        depends_on=q.depends_on,
        trace=q.trace,
        params=q.params,
        facets=facets(scene, sol, r.cell, r.meta, level_label),
    )


def _task_checks(
    task: Task,
    q: QuestionSpec,
    scene: SceneSpec,
    scene_path: Path,
    sol: HeroSolution,
    r: Rendered,
    ocr: CheckResult,
    cfgs: Configs,
    out_dir: Path,
) -> dict[str, CheckResult]:
    sizes, fair = cfgs.render["sizes"], cfgs.render["fairness"]
    canvas = (int(cfgs.render["canvas"]["width"]), int(cfgs.render["canvas"]["height"]))
    if task.template.startswith("hero"):
        agreement, _ = task_checks.hero_agreement(scene, sol, r.layout, r.image)
    else:
        agreement = task_checks.probe_agreement(task, scene, r.layout, r.image)
    legible = r.checks["clean_text"]
    if legible.status != "fail":
        legible = image_checks.legibility(r.layout, task.depends_on, _answer_labels(scene, q), task.question, sizes, clean_text=False)
    return {
        "schema": task_checks.schema(task, out_dir, canvas),
        "data_first": task_checks.data_first(scene, scene_path, task.scene_hash),
        "solver_agreement": agreement,
        "render_matches_data": r.checks["render_matches_data"],
        "legibility": legible,
        "legibility_after_resize": image_checks.legibility_after_resize(r.layout, task.depends_on, cfgs.models, cfgs.render),
        "contrast": image_checks.contrast(r.layout, r.image, task.depends_on, fair),
        "crossings": r.checks["crossings"],
        "change_visibility": r.checks["change_visibility"],
        "answer_not_in_question": task_checks.answer_not_in_question(task),
        "ocr_readback": ocr,
    }


def _determinism(
    scene: SceneSpec, scene_hash: str, rendered: list[Rendered], share: float, renderer: Renderer, cfgs: Configs, level: str, dials: Dials
) -> dict[str, CheckResult]:
    """Rebuild the scene from its seed and re-render a share of its variants; compare hashes."""
    again, _ = sample_scene(scene.base_seed, level, dials, cfgs.datahall, cfgs.generator_version)
    out: dict[str, CheckResult] = {}
    if json_hash(again) != scene_hash:
        bad = CheckResult(status="fail", code="scene_changed", reason="rebuilding the scene from its seed gave a different scene")
        return {r.cell: bad for r in rendered}
    plan = plan_topology(again, cfgs.render["fairness"])
    every = len(rendered) if share >= 1 else (1 if share > 0 else 0)
    for i, r in enumerate(rendered):
        if i < every:
            res = renderer.render(render_html(build_render_model(again, r.traps, cfgs.render, plan)))
            same = pixel_hash(res.image) == r.pixel_hash and sha256_bytes(res.png) == r.png_hash
            out[r.cell] = (
                CheckResult(status="pass", reason="scene and pixels rebuilt identically")
                if same
                else CheckResult(status="fail", code="nondeterministic", reason="re-rendering gave different pixels")
            )
        else:
            out[r.cell] = CheckResult(status="skip", code="not_sampled", reason="scene rebuilt identically; pixels not re-rendered (D-021)")
    return out


@dataclass
class SceneResult:
    """Everything built for one scene: its rendered variants and tasks awaiting the group checks."""

    scene: SceneSpec
    scene_hash: str
    sol: HeroSolution
    plan: TopologyPlan
    rendered: list[Rendered]
    pending: list[tuple[Task, dict[str, CheckResult]]]

    def finish(self, det: dict[str, CheckResult]) -> list[Task]:
        """Attach determinism and invariance; return the tasks with their validation."""
        inv = group_checks.invariance([t for t, _ in self.pending])
        out = []
        for task, checks in self.pending:
            checks = {**checks, "determinism": det[task.cell or ""], "invariance": inv[task.id]}
            ordered = {k: checks[k] for k in CHECK_ORDER if k in checks}
            out.append(task.model_copy(update={"validation": ordered}))
        return out

    def fingerprint(self, task: Task) -> dict[str, Any]:
        return task_fingerprint(task, [r.layout_hash for r in self.rendered if r.image_key in task.images])

    def dhashes(self) -> dict[str, tuple[str, str, int]]:
        return {r.image_key: (self.scene.scene_id, r.cell, r.dhash) for r in self.rendered}


def process_scene(
    scene: SceneSpec,
    renderer: Renderer,
    cfgs: Configs,
    out_dir: Path,
    cells: tuple[str, ...],
    probe_cells: tuple[str, ...],
    level_label: str,
    ocr: bool,
    template: str = "hero_pdu_failure",
) -> SceneResult:
    """Write the scene (data first), render its variants, build and check its tasks."""
    scene_path = out_dir / "scenes" / f"{scene.scene_id}.json"
    scene_hash = write_canonical(scene_path, scene)  # data first: before any pixel
    sol = solve_s1(scene)
    plan = plan_topology(scene, cfgs.render["fairness"])
    rendered: list[Rendered] = []
    for variant in trapmod.expand(scene.scene_id, scene_hash, cells):
        r = render_variant(renderer, scene, variant.traps, plan, cfgs, out_dir)
        r.checks = _image_checks(scene, r, cfgs)
        rendered.append(r)
    pending: list[tuple[Task, dict[str, CheckResult]]] = []
    for r in rendered:
        hero = hero_question(scene, sol, r.traps)
        if template != hero.template:
            hero = QuestionSpec(template, hero.text, hero.example, hero.answer, hero.depends_on, hero.trace, hero.params)
        questions = [hero]
        if r.cell in probe_cells:
            questions += probe_questions(scene, sol)
        texts = sorted({d for q in questions for d in q.depends_on})
        ocr_by_q = _ocr(r, questions, texts, ocr)
        for q in questions:
            task = _task(scene, scene_hash, q, r, sol, level_label, cfgs)
            checks = _task_checks(task, q, scene, scene_path, sol, r, ocr_by_q[q.template], cfgs, out_dir)
            pending.append((task, checks))
    return SceneResult(scene, scene_hash, sol, plan, rendered, pending)


def generate(req: GenerateRequest, cfgs: Configs, out_dir: Path, progress: Progress | None = None) -> dict[str, Any]:
    """Generate, render and validate a set of base scenes; write the run folder; return the summary."""
    started = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)
    dials = req.dials or level_dials(req.level, cfgs.datahall)
    level_label = req.level_label or req.level
    run_config = {
        "set": req.set_name,
        "seeds": list(req.seeds),
        "level": req.level,
        "level_label": level_label,
        "dials": dials,
        "cells": list(req.cells),
        "probe_cells": list(req.probe_cells),
        "determinism_share": req.determinism_share,
        "generator_version": cfgs.generator_version,
        "mdrs_version": __version__,
    }
    write_json(out_dir / "run_config.json", run_config)
    w, h, dsf = cfgs.canvas
    accepted: list[Task] = []
    rejected: list[Task] = []
    fingerprints: dict[str, Any] = {}
    gen_log: list[dict[str, Any]] = []
    image_dhash: dict[str, tuple[str, str, int]] = {}
    timings: dict[str, float] = {}
    with Renderer(w, h, dsf, args=cfgs.render["browser"]["args"]) as renderer:
        chromium = renderer.browser_version
        for seed in req.seeds:
            t0 = time.perf_counter()
            scene, rejections = sample_scene(seed, req.level, dials, cfgs.datahall, cfgs.generator_version)
            result = process_scene(scene, renderer, cfgs, out_dir, req.cells, req.probe_cells, level_label, req.ocr)
            det = _determinism(scene, result.scene_hash, result.rendered, req.determinism_share, renderer, cfgs, req.level, dials)
            for task in result.finish(det):
                (accepted if task.accepted else rejected).append(task)
                fingerprints[task.id] = result.fingerprint(task)
            image_dhash.update(result.dhashes())
            gen_log.append(
                {
                    "base_seed": seed,
                    "scene_id": scene.scene_id,
                    "scene_hash": result.scene_hash,
                    "attempts": len(rejections) + 1,
                    "rejected_attempts": [{"attempt": x.attempt, "reason": x.reason} for x in rejections],
                    "crossings_planned": result.plan.crossings,
                    "crossings_target": dials.crossings,
                    "offline": len(result.sol.offline),
                    "at_risk": len(result.sol.at_risk),
                }
            )
            timings[scene.scene_id] = round(time.perf_counter() - t0, 2)
            if progress:
                progress(f"{scene.scene_id}: {len(result.rendered)} variants, {len(result.pending)} tasks")

    _set_level(accepted, rejected, image_dhash, cfgs)
    # A set-level check can reject a task that passed every per-task check: re-split everything,
    # so no task is ever dropped without a record (rules.md 1.6).
    everything = accepted + rejected
    accepted = sorted((t for t in everything if t.accepted), key=lambda t: t.id)
    rejected = sorted((t for t in everything if not t.accepted), key=lambda t: t.id)
    write_jsonl(out_dir / "tasks.jsonl", accepted)
    write_jsonl(out_dir / "rejected.jsonl", rejected)
    write_json(out_dir / "fingerprints.json", dict(sorted(fingerprints.items())))
    write_json(out_dir / "generation_log.json", gen_log)
    report = validation_report(accepted, rejected)
    write_json(out_dir / "validation_report.json", report)
    summary = {
        "set": req.set_name,
        "level": level_label,
        "base_scenes": len(req.seeds),
        "candidates": len(accepted) + len(rejected),
        "accepted": len(accepted),
        "rejected": len(rejected),
        "acceptance_rate": round(len(accepted) / max(1, len(accepted) + len(rejected)), 4),
        "by_template": dict(sorted(Counter(t.template for t in accepted).items())),
        "by_cell": dict(sorted(Counter(t.cell or "-" for t in accepted if t.template.startswith("hero")).items())),
        "rejection_reasons": report["rejection_reasons"],
        "versions": {
            "generator": cfgs.generator_version,
            "schema": "1.0",
            "mdrs": __version__,
            "chromium": chromium,
            "python": platform.python_version(),
        },
    }
    write_json(out_dir / "summary.json", summary)
    write_pretty(out_dir / "run_log.json", {"seconds_total": round(time.perf_counter() - started, 2), "seconds_per_scene": timings})
    return summary


def _ocr(r: Rendered, questions: list[QuestionSpec], texts: list[str], enabled: bool) -> dict[str, CheckResult]:
    if not enabled:
        skip = CheckResult(status="skip", code="disabled", reason="OCR disabled for this run (D-021)")
        return {q.template: skip for q in questions}
    if not vtf_adapter.tesseract_available():
        return {q.template: image_checks.ocr_readback(r.image, r.layout, []) for q in questions}
    return {q.template: image_checks.ocr_readback(r.image, r.layout, q.depends_on) for q in questions}


def _set_level(accepted: list[Task], rejected: list[Task], image_dhash: dict[str, tuple[str, str, int]], cfgs: Configs) -> None:
    """Attach the set-level checks (answer balance, dedup) to every task, in place."""
    everything = accepted + rejected
    heroes = [t for t in everything if t.template.startswith("hero")]
    balance = group_checks.answer_balance(heroes, cfgs.datahall["answer_balance"])
    dedup = group_checks.dedup(image_dhash)
    for i, task in enumerate(everything):
        checks = dict(task.validation)
        checks["answer_balance"] = balance if task.template.startswith("hero") else CheckResult(status="skip", code="not_hero")
        checks["dedup"] = dedup.get(task.images[0], CheckResult(status="pass"))
        ordered = {k: checks[k] for k in CHECK_ORDER if k in checks}
        updated = task.model_copy(update={"validation": ordered})
        if i < len(accepted):
            accepted[i] = updated
        else:
            rejected[i - len(accepted)] = updated


def validation_report(accepted: list[Task], rejected: list[Task]) -> dict[str, Any]:
    per_check: dict[str, Counter[str]] = {k: Counter() for k in CHECK_ORDER}
    reasons: Counter[str] = Counter()
    for task in accepted + rejected:
        for name, result in task.validation.items():
            per_check.setdefault(name, Counter())[result.status] += 1
        for name in CHECK_ORDER:
            result = task.validation.get(name)
            if result is not None and result.status == "fail":
                reasons[f"{name}: {result.code}"] += 1
                break
    return {
        "accepted": len(accepted),
        "rejected": len(rejected),
        "checks": {k: dict(sorted(v.items())) for k, v in per_check.items()},
        "rejection_reasons": dict(sorted(reasons.items())),
        "failures": [
            {"task": t.id, "check": k, "code": v.code, "reason": v.reason}
            for t in rejected
            for k, v in t.validation.items()
            if v.status == "fail"
        ],
    }
