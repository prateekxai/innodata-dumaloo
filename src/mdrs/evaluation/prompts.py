"""Prompt builders (design.md 11, rules.md 8.1). Same system prompt and wording for every model;
image first, then text; no few-shot examples."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CONDITIONS = ("image", "no_image", "text_only", "contrast")


@dataclass(frozen=True)
class Prompt:
    system: str
    text: str
    images: list[Path] = field(default_factory=list)

    @property
    def prompt_hash(self) -> str:
        return hashlib.sha256((self.system + "\0" + self.text).encode()).hexdigest()


def build_prompt(task_question: str, condition: str, images: list[Path], eval_cfg: dict[str, Any], scene_text: str | None = None) -> Prompt:
    system = " ".join(str(eval_cfg["system_prompt"]).split())
    if condition in ("image", "contrast"):
        return Prompt(system, task_question, images)
    if condition == "no_image":
        return Prompt(system, " ".join(str(eval_cfg["no_image_preamble"]).split()) + "\n\n" + task_question)
    if condition == "text_only":
        if scene_text is None:
            raise ValueError("text_only needs the scene text")
        preamble = " ".join(str(eval_cfg["text_only_preamble"]).split())
        question = task_question.replace("This image shows", "The console shows")
        return Prompt(system, f"{preamble}\n\n{scene_text}\n\n{question}")
    raise ValueError(f"unknown condition {condition!r}")
