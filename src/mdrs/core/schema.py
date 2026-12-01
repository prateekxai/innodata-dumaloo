"""Data contracts for MDRS DataHall, schema v1.0 (architecture.md 6, design.md 2).

All models are Pydantic v2 with ``extra="forbid"`` and are frozen, so a scene cannot be edited
after it is hashed (rules.md 1.2, 1.7). Lists are kept sorted by the code that builds them, so the
canonical JSON of a model is stable.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0"

DeviceState = Literal["OK", "WARNING", "FAILED", "OFF"]
Feed = Literal["A", "B"]
Bit = Literal[0, 1]
CheckStatus = Literal["pass", "fail", "skip"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------------------------
# Scene
# --------------------------------------------------------------------------------------------


class Dials(Model):
    """Continuous difficulty parameters (architecture.md 8.3, design.md 8)."""

    racks: int = Field(ge=2, le=24)
    servers_per_rack: int = Field(ge=1, le=40)
    crossings: int = Field(ge=0, le=60)
    led_px: int = Field(ge=4, le=24)
    distractors: int = Field(ge=0, le=30)
    hidden_faults: int = Field(ge=0, le=6)


class Site(Model):
    name: str
    hall: str


class UPS(Model):
    id: str
    feed: Feed


class PDU(Model):
    id: str
    feed: Feed
    ups: str
    outlets: int
    racks: list[str]


class PSU(Model):
    id: Literal["PSU1", "PSU2"]
    feed: Feed
    pdu: str
    outlet: int
    plugged: bool


class Server(Model):
    id: str
    label: str  # the short label printed on the server, e.g. "S12"
    u: int  # lowest rack unit the server occupies
    height_u: int
    psus: list[PSU]


class Rack(Model):
    id: str
    height_u: int
    pdu_a: str
    pdu_b: str
    servers: list[Server]


class Switch(Model):
    id: str


class Power(Model):
    ups: list[UPS]
    pdus: list[PDU]


class Snapshot(Model):
    label: str
    device_state: dict[str, DeviceState]
    readings: dict[str, float]


class Event(Model):
    time: str
    device: str
    from_state: DeviceState
    to_state: DeviceState


class LogEntry(Model):
    time: str
    device: str
    message: str
    severity: Literal["info", "warning", "critical"]


class DistractorChange(Model):
    element: str
    from_value: float | str
    to_value: float | str


class Timeline(Model):
    t0: Snapshot
    t1: Snapshot
    events: list[Event]
    log: list[LogEntry]
    distractor_changes: list[DistractorChange]


class FacilityReading(Model):
    label: str
    value: str


class SceneSpec(Model):
    """One sampled data center state with a shift from t0 to t1. Written and hashed before any
    rendering (rules.md 1.2); images and answers derive only from it."""

    schema_version: Literal["1.0"] = SCHEMA_VERSION
    generator_version: str
    scene_id: str
    base_seed: int
    scene_seed: int
    attempt: int
    level: str
    dials: Dials
    site: Site
    power: Power
    racks: list[Rack]
    switches: list[Switch]
    facility: list[FacilityReading]
    timeline: Timeline

    def server_ids(self) -> list[str]:
        return sorted(s.id for r in self.racks for s in r.servers)

    def pdu(self, pdu_id: str) -> PDU:
        return next(p for p in self.power.pdus if p.id == pdu_id)


# --------------------------------------------------------------------------------------------
# Traps and variants
# --------------------------------------------------------------------------------------------


class TrapFlags(Model):
    A: Bit
    B: Bit
    C: Bit

    @property
    def cell(self) -> str:
        return f"A{self.A}B{self.B}C{self.C}"

    @classmethod
    def from_cell(cls, cell: str) -> TrapFlags:
        if len(cell) != 6 or cell[0] != "A" or cell[2] != "B" or cell[4] != "C":
            raise ValueError(f"bad cell {cell!r}; expected like A1B0C1")
        bits = [int(cell[1]), int(cell[3]), int(cell[5])]
        if any(b not in (0, 1) for b in bits):
            raise ValueError(f"bad cell {cell!r}")
        return cls(A=bits[0], B=bits[1], C=bits[2])  # type: ignore[arg-type]


class Variant(Model):
    variant_id: str
    scene_id: str
    scene_hash: str
    traps: TrapFlags
    presentation: Literal["composite"] = "composite"


# --------------------------------------------------------------------------------------------
# Layout record (from the browser)
# --------------------------------------------------------------------------------------------


class Viewport(Model):
    width: int
    height: int
    device_scale_factor: float


class LayoutElement(Model):
    """One element with a ``data-id``, as Chromium reported it after rendering."""

    data_id: str
    kind: str
    bbox: tuple[float, float, float, float]  # x, y, width, height in page pixels
    visible: bool
    text: str | None = None
    font_px: float | None = None
    fill: str | None = None
    stroke: str | None = None
    stroke_px: float | None = None
    points: list[tuple[float, float]] | None = None


class LayoutRecord(Model):
    image: str
    viewport: Viewport
    elements: list[LayoutElement]

    def get(self, data_id: str) -> LayoutElement | None:
        return next((e for e in self.elements if e.data_id == data_id), None)

    def with_prefix(self, prefix: str) -> list[LayoutElement]:
        return [e for e in self.elements if e.data_id.startswith(prefix)]


# --------------------------------------------------------------------------------------------
# Tasks, validation, replies, scores
# --------------------------------------------------------------------------------------------

AnswerType = Literal["set_pair", "label", "set", "number", "integer", "point", "verify"]


class Answer(Model):
    """A typed reference answer. `value` is plain JSON; its shape depends on `type`:
    set_pair {"offline": [...], "at_risk": [...]}, label str, set [str], number float,
    integer int, point {"x", "y"} with `box`, verify {"cable": str, "two_feeds": bool}."""

    type: AnswerType
    value: Any
    tolerance: float | None = None
    box: tuple[float, float, float, float] | None = None  # x, y, w, h for point answers


class CheckResult(Model):
    status: CheckStatus
    code: str | None = None
    reason: str | None = None


class Task(Model):
    id: str
    family: str = "datahall"
    template: str
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    generator_version: str
    base_seed: int
    scene_id: str
    scene_hash: str
    level: str
    dials: Dials
    variant: TrapFlags | None
    cell: str | None
    presentation: str
    images: list[str]
    image_hashes: list[str]
    pixel_hashes: list[str]
    layouts: list[str]
    question: str
    answer_format_example: dict[str, Any]
    answer: Answer
    depends_on: list[str]
    trace: list[str]
    params: dict[str, Any] = Field(default_factory=dict)
    facets: dict[str, str] = Field(default_factory=dict)
    validation: dict[str, CheckResult] = Field(default_factory=dict)

    @property
    def accepted(self) -> bool:
        return all(r.status != "fail" for r in self.validation.values())


class ValidationResult(Model):
    task_id: str
    checks: dict[str, CheckResult]

    @property
    def accepted(self) -> bool:
        return all(r.status != "fail" for r in self.checks.values())

    @property
    def failures(self) -> dict[str, CheckResult]:
        return {k: v for k, v in self.checks.items() if v.status == "fail"}


ReplyStatus = Literal["ok", "api_error", "truncated", "refusal"]


class ModelReply(Model):
    model: str
    provider: str
    condition: str
    task_id: str
    raw: str
    status: ReplyStatus
    finish_reason: str | None = None
    error: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_usd: float = 0.0
    served_model: str | None = None
    cache_key: str
    cached: bool = False


class Score(Model):
    task_id: str
    model: str
    condition: str
    template: str
    scene_id: str
    cell: str | None
    level: str
    parse_status: Literal["ok", "lenient", "format_error", "excluded"]
    parsed: dict[str, Any] | None
    correct: bool | None  # None when the reply is excluded from accuracy
    excluded: Literal["api_failure", "truncated", "refusal", "fallback"] | None = None
    primary_error: str | None = None
    error_labels: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
