"""Small helpers for building SVG elements as plain dicts (the Jinja templates only emit them)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

Element = dict[str, Any]


def fmt(value: float) -> str:
    """A number as short, deterministic SVG text (at most 3 decimals, no trailing zeros)."""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def el(tag: str, data_id: str | None = None, kind: str | None = None, text: str | None = None, **attrs: Any) -> Element:
    """An SVG element. Attribute names use underscores for hyphens (stroke_width -> stroke-width)."""
    out: dict[str, str] = {}
    for key, value in attrs.items():
        if value is None:
            continue
        name = key.rstrip("_").replace("_", "-")
        out[name] = fmt(value) if isinstance(value, float | int) and not isinstance(value, bool) else str(value)
    if data_id is not None:
        out["data-id"] = data_id
        out["data-kind"] = kind or tag
    return {"tag": tag, "attrs": out, "text": text}


def points_attr(points: list[tuple[float, float]]) -> str:
    return " ".join(f"{fmt(x)},{fmt(y)}" for x, y in points)


def text(
    data_id: str | None,
    x: float,
    y: float,
    content: str,
    size: float,
    family: str = "Inter",
    weight: int = 400,
    fill: str = "#1F2328",
    anchor: str = "start",
) -> Element:
    """A text element; `y` is the vertical center of the text line."""
    return el(
        "text",
        data_id,
        "text",
        content,
        x=x,
        y=round(y + size * 0.36, 3),
        font_family=family,
        font_size=size,
        font_weight=weight,
        fill=fill,
        text_anchor=anchor if anchor != "start" else None,
    )


@dataclass(frozen=True)
class Mutation:
    """A deliberate rendering fault, used only by the mutation tests (rules.md 7.4).

    kind:
      state_override   draw device `target` at 16:00 in state `value` (LED or tile drawn wrong)
      cable_to_outlet  draw cable `target` ("R03-S12:PSU2") to the outlet of server `value`
      force_plugged    draw unplugged cable `target` as plugged
      drop_label       do not draw the label of server `target`
      clip_label       move the label of server `target` off the canvas edge
      overlap_label    draw the label of server `target` on top of the label of server `value`
    """

    kind: str
    target: str
    value: str | None = None


def mutation_of(mutations: tuple[Mutation, ...], kind: str, target: str) -> Mutation | None:
    return next((m for m in mutations if m.kind == kind and m.target == target), None)
