"""Question templates: hero, step probes and supporting templates S1-S4 (design.md 9)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ....core.schema import Answer


@dataclass(frozen=True)
class QuestionSpec:
    template: str
    text: str
    example: dict[str, Any]
    answer: Answer
    depends_on: list[str]
    trace: list[str]
    params: dict[str, Any] = field(default_factory=dict)
