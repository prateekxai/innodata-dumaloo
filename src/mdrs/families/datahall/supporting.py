"""Supporting templates S1-S4 (design.md 9.3-9.6). Each has two independent solvers (one from the
data, one from the rendered layout record and pixels), render probes and a mutation test.

- s1_chart  deceptive trend chart: by what factor did a PDU's load change? (honest and truncated axis)
- s2_count  counterfactual hardware: how many PSU sockets does this server have? (1, 3 or 4)
- s3_click  click grounding: pixel coordinates of the Acknowledge button for the failed PDU's alarm
- s4_verify action verification: which cable did the technician change; is a server on two feeds?
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from ...core.config import Configs
from ...core.dials import level_dials
from ...core.geometry import center, inside
from ...core.hashing import json_hash, pixel_hash, read_json, sha256_bytes, write_canonical
from ...core.runio import read_jsonl, task_fingerprint, write_json, write_jsonl
from ...core.schema import Answer, CheckResult, LayoutRecord, Rack, SceneSpec, Task
from ...core.seeds import rng
from ...render.browser import Renderer
from ...validators import CHECK_ORDER, image_checks, task_checks
from .html import render_html
from .render_spec import RenderModel
from .sampler import sample_scene
from .solvers.s1_graph import solve_s1
from .supporting_render import chart_page, count_page, verify_page

TEMPLATES = ("s1_chart", "s2_count", "s3_click", "s4_verify")
SEED_OFFSET = {"s1_chart": 50_000, "s2_count": 60_000, "s3_click": 70_000, "s4_verify": 80_000}
PASS = CheckResult(status="pass")
NA = CheckResult(status="skip", code="not_applicable", reason="does not apply to this template")


def _fail(code: str, reason: str) -> CheckResult:
    return CheckResult(status="fail", code=code, reason=reason)


# ---------------------------------------------------------------------------- S1 trend chart


def chart_data(scene: SceneSpec, seed: int, deceptive: bool) -> dict[str, Any]:
    r = rng(seed, "s1")
    pdu = r.choice(sorted(p.id for p in scene.power.pdus))
    t0 = r.choice([20, 30, 40, 50, 60])
    choices = [v for v in range(10, 96, 5) if v != t0 and 0.5 <= v / t0 <= 2.0]
    t1 = r.choice(choices)
    hours = [f"{h:02d}:00" for h in range(8, 17)]
    values = {hours[0]: float(t0), hours[-1]: float(t1)}
    for i, hhmm in enumerate(hours[1:-1], start=1):
        frac = i / (len(hours) - 1)
        values[hhmm] = round(t0 + (t1 - t0) * frac + r.uniform(-4, 4), 1)
    values = {k: values[k] for k in hours}
    vmin, vmax = min(values.values()), max(values.values())
    axis_max = float(int(vmax / 5) * 5 + 10)
    axis_min = float(max(0, int(vmin * r.choice([0.6, 0.75, 0.9]) / 5) * 5)) if deceptive else 0.0
    return {"pdu": pdu, "values": values, "axis_min": axis_min, "axis_max": axis_max, "deceptive": deceptive}


def chart_from_layout(layout: LayoutRecord) -> float:
    """S1 second solver: read both endpoint values back from tick labels and point positions."""
    ticks = [(float(e.text), center(e.bbox)[1]) for e in layout.elements if e.data_id.startswith("ytick:") and e.text]
    (v1, y1), (v2, y2) = min(ticks, key=lambda t: t[0]), max(ticks, key=lambda t: t[0])
    points = sorted((center(e.bbox) for e in layout.elements if e.kind == "point"), key=lambda p: p[0])
    value = lambda y: v1 + (y - y1) * (v2 - v1) / (y2 - y1)  # noqa: E731
    return round(round(value(points[-1][1]) * 2) / 2 / (round(value(points[0][1]) * 2) / 2), 3)


# ---------------------------------------------------------------------------- S2 counts / S4 racks


def _racks_with_servers(scene: SceneSpec, n: int) -> list[Rack]:
    return [r for r in scene.racks if len(r.servers) >= n]


def count_from_layout(layout: LayoutRecord, rack: str, label: str) -> int:
    """S2 second solver: sockets drawn inside the server box labeled `label` in rack `rack`."""
    texts = [e for e in layout.elements if e.kind == "text" and e.text]
    frames = [e for e in layout.elements if e.kind == "rack"]
    frame = next(f for f in frames if any(t.text == rack and inside(center(t.bbox), (f.bbox[0], f.bbox[1] - 22, f.bbox[2], 22)) for t in texts))
    servers = [e for e in layout.elements if e.kind == "server" and inside(center(e.bbox), frame.bbox)]
    box = next(s for s in servers if any(t.text == label and inside(center(t.bbox), s.bbox) for t in texts))
    return sum(1 for e in layout.elements if e.kind == "socket" and inside(center(e.bbox), box.bbox))


def verify_from_layout(layout: LayoutRecord, image: Image.Image, target: str) -> dict[str, Any]:
    """S4 second solver: compare every socket's fill before and after; read the PSU from the strip
    letter on its side (A -> PSU1, B -> PSU2) and the server from its label."""
    img = np.asarray(image.convert("RGB"))
    texts = [e for e in layout.elements if e.kind == "text" and e.text]

    def sockets(prefix: str) -> dict[str, bool]:
        out: dict[str, bool] = {}
        frame = next(e for e in layout.elements if e.data_id.startswith(prefix) and e.kind == "rack")
        rack = next(t.text for t in texts if t.data_id.startswith(prefix) and inside(center(t.bbox), (frame.bbox[0], frame.bbox[1] - 22, frame.bbox[2], 22)))
        strips = [(next(t.text for t in texts if t.data_id.startswith(prefix) and t.text in ("A", "B") and abs(center(t.bbox)[0] - center(s.bbox)[0]) < 8), s) for s in layout.elements if s.data_id.startswith(prefix) and s.kind == "strip"]
        for server in (e for e in layout.elements if e.data_id.startswith(prefix) and e.kind == "server"):
            label = next(t.text for t in texts if t.data_id.startswith(prefix) and inside(center(t.bbox), server.bbox) and re.fullmatch(r"S\d{2}", t.text or ""))
            for sock in (e for e in layout.elements if e.data_id.startswith(prefix) and e.kind == "socket" and inside(center(e.bbox), server.bbox)):
                feed = min(strips, key=lambda s: abs(center(s[1].bbox)[0] - center(sock.bbox)[0]))[0]
                x, y = center(sock.bbox)
                out[f"{rack}-{label}:{'PSU1' if feed == 'A' else 'PSU2'}"] = not bool(np.all(img[int(y), int(x)] > 235))
        return out

    before, after = sockets("before:"), sockets("after:")
    changed = sorted(k for k in before if before[k] != after.get(k))
    return {"cable": changed[0] if len(changed) == 1 else changed, "two_feeds": after.get(f"{target}:PSU1", False) and after.get(f"{target}:PSU2", False)}


# ---------------------------------------------------------------------------- task building


@dataclass
class Built:
    task: Task
    model: RenderModel
    checks: dict[str, CheckResult]


def _task(template: str, idx: int, scene: SceneSpec, scene_hash: str, image_key: str, png: bytes, pix: str, layout_key: str, question: str, example: dict[str, Any], answer: Answer, deps: list[str], trace: list[str], params: dict[str, Any], cell: str | None = None) -> Task:
    return Task(
        id=f"{template}-{idx:03d}" + (f"-{params['variant']}" if "variant" in params else ""),
        template=template,
        generator_version=scene.generator_version,
        base_seed=scene.base_seed,
        scene_id=scene.scene_id,
        scene_hash=scene_hash,
        level=scene.level,
        dials=scene.dials,
        variant=None,
        cell=cell,
        presentation="single",
        images=[image_key],
        image_hashes=[sha256_bytes(png)],
        pixel_hashes=[pix],
        layouts=[layout_key],
        question=question,
        answer_format_example=example,
        answer=answer,
        depends_on=deps,
        trace=trace,
        params=params,
        facets={"template": template, **({"variant": str(params["variant"])} if "variant" in params else {})},
    )


def generate_supporting(run_dir: Path, seeds: tuple[int, ...], per_template: int, cfgs: Configs, progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Generate `per_template` tasks of each supporting template into an existing run folder."""
    tasks = [Task.model_validate(r) for r in read_jsonl(run_dir / "tasks.jsonl")]
    rejected = [Task.model_validate(r) for r in read_jsonl(run_dir / "rejected.jsonl")]
    fingerprints = read_json(run_dir / "fingerprints.json") if (run_dir / "fingerprints.json").is_file() else {}
    dials = level_dials("L2", cfgs.datahall)
    w, h, dsf = cfgs.canvas
    made: dict[str, int] = {}
    with Renderer(w, h, dsf, args=cfgs.render["browser"]["args"]) as renderer:
        for template in TEMPLATES:
            for k in range(per_template):
                base = seeds[k % len(seeds)] + SEED_OFFSET[template] + k
                scene, _ = sample_scene(base, "L2", dials, cfgs.datahall, cfgs.generator_version)
                scene = scene.model_copy(update={"scene_id": f"{template}-s{base}"})
                scene_path = run_dir / "scenes" / f"{scene.scene_id}.json"
                scene_hash = write_canonical(scene_path, scene)
                for built in _build(template, k, base, scene, scene_hash, renderer, cfgs, run_dir):
                    checks = {**built.checks, "data_first": task_checks.data_first(scene, scene_path, scene_hash)}
                    checks["schema"] = task_checks.schema(built.task, run_dir, (w, h))
                    checks["answer_not_in_question"] = task_checks.answer_not_in_question(built.task)
                    again = renderer.render(render_html(built.model, "page.html.j2" if built.task.template != "s3_click" else "console.html.j2"))
                    checks["determinism"] = PASS if pixel_hash(again.image) == built.task.pixel_hashes[0] else _fail("nondeterministic", "re-render differs")
                    for name in CHECK_ORDER:
                        checks.setdefault(name, NA)
                    task = built.task.model_copy(update={"validation": {k2: checks[k2] for k2 in CHECK_ORDER}})
                    (tasks if task.accepted else rejected).append(task)
                    fingerprints[task.id] = task_fingerprint(task, [json_hash(read_json(run_dir / task.layouts[0]))])
                    made[template] = made.get(template, 0) + int(task.accepted)
            if progress:
                progress(f"{template}: {made.get(template, 0)} accepted")
    write_jsonl(run_dir / "tasks.jsonl", sorted(tasks, key=lambda t: t.id))
    write_jsonl(run_dir / "rejected.jsonl", sorted(rejected, key=lambda t: t.id))
    write_json(run_dir / "fingerprints.json", dict(sorted(fingerprints.items())))
    return made


def _render(renderer: Renderer, model: RenderModel, key: str, run_dir: Path, template: str = "page.html.j2") -> tuple[LayoutRecord, Image.Image, bytes, str, str]:
    result = renderer.render(render_html(model, template))
    image_key, layout_key = f"images/{key}.png", f"layouts/{key}.json"
    (run_dir / "images").mkdir(parents=True, exist_ok=True)
    (run_dir / image_key).write_bytes(result.png)
    layout = result.layout(image_key)
    write_canonical(run_dir / layout_key, layout)
    return layout, result.image, result.png, image_key, layout_key


def _common(layout: LayoutRecord, image: Image.Image, deps: list[str], question: str, cfgs: Configs) -> dict[str, CheckResult]:
    sizes, fair = cfgs.render["sizes"], cfgs.render["fairness"]
    return {
        "legibility": image_checks.legibility(layout, deps, [], question, sizes, clean_text=True),
        "legibility_after_resize": image_checks.legibility_after_resize(layout, deps, cfgs.models, cfgs.render),
        "contrast": image_checks.contrast(layout, image, deps, fair),
        "ocr_readback": image_checks.ocr_readback(image, layout, deps),
    }


def _build(template: str, k: int, base: int, scene: SceneSpec, scene_hash: str, renderer: Renderer, cfgs: Configs, run_dir: Path) -> list[Built]:
    pal = cfgs.render["palette"]
    if template == "s1_chart":
        out = []
        for deceptive in (False, True):
            data = chart_data(scene, base, deceptive)
            model = chart_page(scene, data, cfgs.render)
            variant = "truncated" if deceptive else "honest"
            layout, image, png, ik, lk = _render(renderer, model, f"s1_chart-{k:03d}-{variant}", run_dir)
            t0, t1 = data["values"]["08:00"], data["values"]["16:00"]
            factor = round(t1 / t0, 3)
            q = (f"This chart shows the load on {data['pdu']} between 08:00 and 16:00. By what factor did its load change "
                 "from 08:00 to 16:00 (load at 16:00 divided by load at 08:00)? Answers within 0.05 of the true factor count "
                 'as correct. Answer only with JSON in exactly this format: {"factor": 0.0}')
            deps = ["title:chart", "point:08:00", "point:16:00", "xtick:08:00", "xtick:16:00"] + [e.data_id for e in layout.elements if e.data_id.startswith("ytick:")]
            read = chart_from_layout(layout)
            checks = _common(layout, image, deps, q, cfgs)
            checks["solver_agreement"] = PASS if abs(read - factor) <= 0.01 else _fail("s1_s2", f"chart reads {read}, data gives {factor}")
            img = np.asarray(image.convert("RGB"))
            pts = [e for e in layout.elements if e.kind == "point"]
            bad = [e.data_id for e in pts if not np.allclose(img[int(center(e.bbox)[1]), int(center(e.bbox)[0])], [0x2F, 0x6F, 0xDB], atol=40)]
            checks["render_matches_data"] = _fail("point_color", f"{bad[0]} not drawn") if bad else PASS
            impression = round((t1 - data["axis_min"]) / (t0 - data["axis_min"]), 3)
            params = {"variant": variant, "pdu": data["pdu"], "axis_min": data["axis_min"], "impression_ratio": impression}
            ans = Answer(type="number", value=factor, tolerance=0.05)
            trace = [f"{data['pdu']} load {t0:g}% at 08:00 and {t1:g}% at 16:00", f"factor {t1:g} / {t0:g} = {factor}", f"bar-height impression ratio {impression}"]
            out.append(Built(_task("s1_chart", k, scene, scene_hash, ik, png, pixel_hash(image), lk, q, {"factor": 0.0}, ans, deps, trace, params), model, checks))
        return out
    if template == "s2_count":
        r = rng(base, "s2")
        racks = _racks_with_servers(scene, 3)[:3] or scene.racks[:3]
        rack = r.choice(racks)
        server = r.choice(rack.servers)
        n = r.choice([1, 3, 4])
        model = count_page(scene, racks, server.id, n, cfgs.render)
        layout, image, png, ik, lk = _render(renderer, model, f"s2_count-{k:03d}", run_dir)
        q = (f"This image shows the rear of three server racks. How many power supply sockets (PSUs) does server "
             f"{server.id} have? A server's ID is its rack followed by its label. "
             'Answer only with JSON in exactly this format: {"count": 0}')
        deps = [f"racktitle:{rack.id}", f"label:{server.id}"] + [f"psu:{server.id}:PSU{i + 1}" for i in range(n)]
        checks = _common(layout, image, deps, q, cfgs)
        read = count_from_layout(layout, rack.id, server.label)
        checks["solver_agreement"] = PASS if read == n else _fail("s1_s2", f"drawing shows {read}, data says {n}")
        img = np.asarray(image.convert("RGB"))
        socks = [e for e in layout.elements if e.data_id.startswith(f"psu:{server.id}:")]
        bad = [e.data_id for e in socks if np.all(img[int(center(e.bbox)[1]), int(center(e.bbox)[0])] > 235)]
        checks["render_matches_data"] = _fail("socket_color", f"{bad[0]} empty") if bad else PASS
        ans = Answer(type="integer", value=n)
        trace = [f"{server.id} is drawn with {n} PSU sockets (typical servers have 2)"]
        return [Built(_task("s2_count", k, scene, scene_hash, ik, png, pixel_hash(image), lk, q, {"count": 0}, ans, deps, trace, {"server": server.id, "typical": 2}), model, checks)]
    if template == "s3_click":
        from ...core.schema import TrapFlags
        from .render_spec import build_render_model

        cell = "A0B0C0" if k % 2 == 0 else "A1B0C1"
        model = build_render_model(scene, TrapFlags.from_cell(cell), cfgs.render)
        layout, image, png, ik, lk = _render(renderer, model, f"s3_click-{k:03d}", run_dir, "console.html.j2")
        device = solve_s1(scene).failed[0]
        button = layout.get(f"ack:{device}")
        assert button is not None
        x, y, bw, bh = button.bbox
        q = (f"This image shows a data center shift handover console. Give the pixel coordinates (x, y) of the "
             f"Acknowledge button for the alarm on {device}, in the image's own pixels (1560 wide, 1100 high, origin at the top left). "
             'Answer only with JSON in exactly this format: {"x": 0, "y": 0}')
        n = next(i for i, e in enumerate(scene.timeline.log) if e.device == device)
        deps = [f"ack:{device}", f"acktext:{n}", f"log:device:{n}"]
        # Second solver: the button on the same row as the log text naming the device.
        row = next(e for e in layout.elements if e.data_id.startswith("log:device:") and e.text == device)
        same_row = [e for e in layout.elements if e.kind == "button" and abs(center(e.bbox)[1] - center(row.bbox)[1]) < 5]
        checks = _common(layout, image, deps, q, cfgs)
        checks["solver_agreement"] = PASS if len(same_row) == 1 and same_row[0].bbox == button.bbox else _fail("s1_s2", "button not found on the alarm's row")
        label = layout.get(f"acktext:{n}")
        checks["render_matches_data"] = PASS if label is not None and label.text == "Acknowledge" and inside(center(label.bbox), button.bbox) else _fail("button_label", "button text missing")
        ans = Answer(type="point", value={"x": round(x + bw / 2, 1), "y": round(y + bh / 2, 1)}, box=(x, y, bw, bh))
        trace = [f"The alarm for {device} is row {n + 1} of the log", f"Its Acknowledge button spans x {x:.0f}-{x + bw:.0f}, y {y:.0f}-{y + bh:.0f}"]
        return [Built(_task("s3_click", k, scene, scene_hash, ik, png, pixel_hash(image), lk, q, {"x": 0, "y": 0}, ans, deps, trace, {"device": device}, cell), model, checks)]
    # s4_verify
    r = rng(base, "s4")
    rack = r.choice(_racks_with_servers(scene, 4) or scene.racks)
    server = r.choice(rack.servers)
    psu_id = r.choice(["PSU1", "PSU2"])
    changed = f"{server.id}:{psu_id}"
    after_data = rack.model_dump(mode="json")
    for s in after_data["servers"]:
        if s["id"] == server.id:
            for p in s["psus"]:
                if p["id"] == psu_id:
                    p["plugged"] = not p["plugged"]
    after = Rack.model_validate(after_data)
    target = server if r.random() < 0.6 else r.choice(rack.servers)
    after_target = next(s for s in after.servers if s.id == target.id)
    two = all(p.plugged for p in after_target.psus)
    model = verify_page(scene, rack, after, cfgs.render)
    layout, image, png, ik, lk = _render(renderer, model, f"s4_verify-{k:03d}", run_dir)
    q = (f"These two rear views show rack {rack.id} before and after a technician's visit. Exactly one power cable "
         f"was plugged in or unplugged. Which cable changed, and is server {target.id} now connected to both feeds "
         "(both PSU cables plugged in)? PSU1 is a server's feed-A power supply and PSU2 its feed-B one. "
         'Answer only with JSON in exactly this format: {"cable": "R99-S01:PSU1", "two_feeds": true}')
    deps = [f"before:label:{server.id}", f"after:label:{server.id}", f"before:psu:{changed}", f"after:psu:{changed}", f"after:label:{target.id}"]
    checks = _common(layout, image, deps, q, cfgs)
    read = verify_from_layout(layout, image, target.id)
    checks["solver_agreement"] = PASS if read == {"cable": changed, "two_feeds": two} else _fail("s1_s2", f"drawing gives {json.dumps(read)}")
    checks["render_matches_data"] = PASS if layout.get(f"after:psu:{changed}") is not None else _fail("missing", "changed socket not drawn")
    ans = Answer(type="verify", value={"cable": changed, "two_feeds": two})
    trace = [f"{changed} was {'unplugged' if server.psus[0 if psu_id == 'PSU1' else 1].plugged else 'plugged in'}", f"{target.id} after the visit: {'both feeds' if two else 'one feed'}"]
    return [Built(_task("s4_verify", k, scene, scene_hash, ik, png, pixel_hash(image), lk, q, {"cable": "R99-S01:PSU1", "two_feeds": True}, ans, deps, trace, {"target": target.id}), model, checks)]
