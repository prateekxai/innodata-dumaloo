"""Finale features (phases.md P6), behind flags and off by default. Their tasks are never mixed into
the reported 8-cell results: they carry their own presentation and are analysed separately.

- Photo trap (P6-B1): each variant re-shot as a phone photo with vtf photo mode; the layout is mapped
  through the same perspective transform and vtf's grounding gate re-runs on the photo, so text that
  becomes too small is caught. With the 8 trap cells this gives the 16-cell factorial.
- Separate images (P6-B2): the composite cut into its five panels as separate images (a dial of the
  presentation: composite versus multi-image). Pixels are copied, so the answer cannot change.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image

from vtf.core.family import Candidate, Question, Solution
from vtf.core.schema import Answer as VtfAnswer
from vtf.validators.grounding import GroundingGate

from ...core import vtf_adapter
from ...core.hashing import pixel_hash, read_json, sha256_bytes
from ...core.runio import read_tasks, write_jsonl
from ...core.schema import CheckResult, LayoutRecord, Task
from ...core.seeds import derive_seed
from ...render.browser import encode_png

PANELS = {  # name -> (x, y, w, h) on the 1560 x 1100 composite (design.md 4.2)
    "status-0800": (0, 56, 780, 300),
    "status-1600": (780, 56, 780, 300),
    "topology": (0, 356, 780, 620),
    "racks": (780, 356, 780, 620),
    "log-or-readings": (0, 976, 1560, 124),
}


def photo_twins(run_dir: Path, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Write photos.jsonl: one photographed twin per hero task (presentation "photo")."""
    out, kept = [], 0
    for task in read_tasks(run_dir):
        if task.template != "hero_pdu_failure":
            continue
        image = Image.open(run_dir / task.images[0]).convert("RGB")
        layout = LayoutRecord.model_validate(read_json(run_dir / task.layouts[0]))
        photo, mapped, capture = vtf_adapter.photo_twin(image, layout, derive_seed("photo", task.id), cfg)
        key = task.images[0].replace("images/", "photos/").replace(".png", "-photo.png")
        (run_dir / "photos").mkdir(exist_ok=True)
        data = encode_png(photo)
        (run_dir / key).write_bytes(data)
        ids = [d for d in task.depends_on if not d.startswith(("cable:", "topo:edge:"))]
        q = Question(template="photo", skill="photo", text=task.question, params={}, depends_on=ids)
        cand = Candidate(scene=None, layout=mapped, question=q, solution=Solution(answer=VtfAnswer(value="none", type="set"), trace=[]), image_key=key, image_hash=0)
        gate = GroundingGate(9.0 * 0.85, 3.0, 1.0, False).check(cand)  # vtf photo mode allows the mapped size
        check = CheckResult(status="pass" if gate.status == "pass" else "fail", code=gate.code, reason=gate.reason)
        twin = task.model_copy(update={
            "id": f"{task.id}-photo", "presentation": "photo", "images": [key], "image_hashes": [sha256_bytes(data)],
            "pixel_hashes": [pixel_hash(photo)], "facets": {**task.facets, "P": "1"},
            "params": {**task.params, "capture": capture},
            "validation": {**task.validation, "legibility": check},
        })
        kept += int(twin.accepted)
        out.append(twin)
    write_jsonl(run_dir / "photos.jsonl", out)
    return {"photo_twins": len(out), "accepted": kept}


def separate_images(run_dir: Path) -> dict[str, Any]:
    """Write separate.jsonl: each hero task with its composite cut into five panel images."""
    out: list[Task] = []
    for task in read_tasks(run_dir):
        if task.template != "hero_pdu_failure":
            continue
        image = Image.open(run_dir / task.images[0]).convert("RGB")
        keys, hashes, pixels = [], [], []
        for name, (x, y, w, h) in PANELS.items():
            crop = image.crop((x, y, x + w, y + h))
            key = task.images[0].replace("images/", "panels/").replace(".png", f"-{name}.png")
            (run_dir / "panels").mkdir(exist_ok=True)
            data = encode_png(crop)
            (run_dir / key).write_bytes(data)
            keys.append(key)
            hashes.append(sha256_bytes(data))
            pixels.append(pixel_hash(crop))
        question = task.question.replace(
            "This image shows a data center shift handover:",
            "These five images show one data center shift handover, in this order:",
        )
        out.append(task.model_copy(update={
            "id": f"{task.id}-sep", "presentation": "separate", "images": keys, "image_hashes": hashes,
            "pixel_hashes": pixels, "question": question, "facets": {**task.facets, "presentation": "separate"},
        }))
    write_jsonl(run_dir / "separate.jsonl", out)
    return {"separate_tasks": len(out)}
