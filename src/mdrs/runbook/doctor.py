"""`mdrs doctor`: which keys are present; one tiny image call per configured provider; whether a
1560 x 1100 console image and a two-image request are accepted. Verified fields are written back
to configs/models.yaml (the TO VERIFY markers), so the human sees what still needs checking."""

from __future__ import annotations

import io
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from ..core.config import Configs
from ..core.runio import write_pretty
from ..evaluation.clients import (
    CallContext,
    FatalClientError,
    Request,
    RetryableError,
    make_client,
    missing_keys,
)

TINY_PROMPT = 'The image shows one large digit. Reply only with JSON: {"digit": 0}'


def _digit_png(folder: Path, size: tuple[int, int] = (96, 96)) -> Path:
    img = Image.new("RGB", size, "white")
    ImageDraw.Draw(img).text((size[0] // 2 - 6, size[1] // 2 - 8), "7", fill="black")
    path = folder / f"digit-{size[0]}x{size[1]}.png"
    buffer = io.BytesIO()
    img.save(buffer, "PNG")
    path.write_bytes(buffer.getvalue())
    return path


def _call(client: Any, images: list[Path], entry: dict[str, Any]) -> dict[str, Any]:
    from ..core.schema import Answer, Task

    dummy = Task.model_construct(id="doctor", answer_format_example={"digit": 0}, answer=Answer(type="integer", value=7))
    req = Request("You read images. Reply with JSON only.", TINY_PROMPT, images, 2000, entry.get("temperature"), entry.get("effort"))
    started = time.perf_counter()
    try:
        raw = client.complete(req, CallContext(dummy, "image", None))
        return {"ok": raw.status == "ok", "status": raw.status, "served_model": raw.served_model, "reply": raw.text[:80], "seconds": round(time.perf_counter() - started, 1)}
    except (FatalClientError, RetryableError) as err:
        return {"ok": False, "error": str(err)[:300]}


def _update_yaml(path: Path, model_id: str, fields: dict[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    start = text.find(f"  - id: {model_id}\n")
    if start < 0:
        return
    end = text.find("\n  - id: ", start + 1)
    end = len(text) if end < 0 else end
    block = text[start:end]
    for key, value in fields.items():
        block = re.sub(rf"(\n    {key}: )[^\n#]*(#[^\n]*)?", rf"\g<1>{value}", block, count=1)
    path.write_text(text[:start] + block + text[end:], encoding="utf-8")


def run_doctor(call: bool, update: bool) -> dict[str, Any]:
    cfgs = Configs.load()
    report: dict[str, Any] = {"models": {}, "ok": True}
    sample = next(iter(sorted(Path("samples").rglob("images/*A1B1C1.png"))), None) if Path("samples").is_dir() else None
    with tempfile.TemporaryDirectory() as tmp:
        tiny = _digit_png(Path(tmp))
        for entry in cfgs.models["models"]:
            if not entry.get("enabled"):
                continue
            missing = missing_keys(entry["provider"])
            row: dict[str, Any] = {"provider": entry["provider"], "model": entry["model"], "keys_missing": missing}
            if missing or not call:
                row["checked"] = False
                report["ok"] = report["ok"] and not missing
                report["models"][entry["id"]] = row
                continue
            client = make_client(entry)
            row["tiny_image"] = _call(client, [tiny], entry)
            if sample is not None:
                row["console_image_1560x1100"] = _call(client, [sample], entry)
            row["two_images"] = _call(client, [tiny, tiny], entry)
            ok = bool(row["tiny_image"].get("ok"))
            row["checked"] = True
            report["ok"] = report["ok"] and ok
            if update and ok:
                fields = {"verified": "true", "multi_image": "true" if row["two_images"].get("ok") else "false"}
                _update_yaml(cfgs.directory / "models.yaml", entry["id"], fields)
                row["models_yaml_updated"] = fields
            report["models"][entry["id"]] = row
    report["still_to_verify"] = "max_long_edge and prices: check each provider's documentation; doctor cannot measure them"
    write_pretty(Path("results") / "doctor.json", report)
    return report
