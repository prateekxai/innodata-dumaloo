"""Exports: RL environments, the flat submission task view, static JSON for the web app."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def export_run(fmt: str, tasks_dir: Path, results_dir: Path | None, out: Path | None) -> dict[str, Any]:
    if fmt == "rl":
        from .rl import export_rl

        return export_rl(tasks_dir, out or tasks_dir / "rl")
    if fmt == "submission":
        from .submission import export_submission

        return export_submission(tasks_dir, out or tasks_dir)
    if fmt == "web":
        from .web import export_web

        return export_web(tasks_dir, results_dir or tasks_dir / "results", out or Path("web/public/data"))
    raise ValueError(f"unknown export format {fmt!r} (rl, submission, web)")
