"""Three independent hero solvers (architecture.md 10). All three must agree before a task is accepted.

- S1 (`s1_graph`): graph search over the scene JSON.
- S2 (`s2_feeds`): per-server boolean feed matrix over the scene JSON, without a graph.
- S3 (`s3_from_layout`): reconstruction from the rendered drawing's layout record and pixels only.

They share only this result type; no solver imports another.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class HeroSolution:
    offline: tuple[str, ...]
    at_risk: tuple[str, ...]
    failed: tuple[str, ...] = ()  # power devices FAILED at t1
    affected: tuple[str, ...] = ()  # servers fed by a failed device (before considering faults)
    trace: tuple[str, ...] = field(default=(), compare=False)

    def answer(self) -> dict[str, list[str]]:
        return {"offline": list(self.offline), "at_risk": list(self.at_risk)}

    def same_answer(self, other: HeroSolution) -> bool:
        return self.offline == other.offline and self.at_risk == other.at_risk
