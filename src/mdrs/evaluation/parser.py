"""Strict JSON answer parsing (architecture.md 11.3, rules.md 8.8).

The reply must contain a JSON object with exactly the keys of the requested format. The parser
takes the last valid JSON object in the reply (prose and code fences around it are allowed). Two
lenient repairs are applied and recorded: trailing commas, and smart quotes. Anything else is a
`format_error`. Changing this parser after real results exist requires re-scoring every cached
reply and a decisions-log entry.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)
_TRAILING_COMMA = re.compile(r",\s*([}\]])")
_SMART = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})


@dataclass(frozen=True)
class Parsed:
    status: str  # ok | lenient | format_error
    value: dict[str, Any] | None
    error: str | None = None


def _objects(text: str) -> list[str]:
    """Every balanced {...} substring, in order of their closing brace."""
    out: list[str] = []
    stack: list[int] = []
    in_str, esc = False, False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            stack.append(i)
        elif ch == "}" and stack:
            start = stack.pop()
            if not stack:
                out.append(text[start : i + 1])
    return out


def extract_json(reply: str) -> tuple[dict[str, Any] | None, bool]:
    """The last JSON object in a reply and whether a lenient repair was needed."""
    candidates: list[str] = []
    for block in _FENCE.findall(reply):
        candidates += _objects(block)
    candidates += _objects(reply)
    for raw in reversed(candidates):
        try:
            value = json.loads(raw)
            if isinstance(value, dict):
                return value, False
        except json.JSONDecodeError:
            pass
    for raw in reversed(candidates):
        repaired = _TRAILING_COMMA.sub(r"\1", raw.translate(_SMART))
        try:
            value = json.loads(repaired)
            if isinstance(value, dict):
                return value, True
        except json.JSONDecodeError:
            pass
    return None, False


_DASHES = str.maketrans({"‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-"})


def norm_id(value: Any) -> str:
    return str(value).translate(_DASHES).strip().upper().replace(" ", "")


def parse_reply(reply: str, example: dict[str, Any]) -> Parsed:
    """Parse a reply against the task's answer format example (same keys, same value kinds)."""
    value, lenient = extract_json(reply)
    if value is None:
        return Parsed("format_error", None, "no JSON object in the reply")
    if set(value) != set(example):
        return Parsed("format_error", None, f"keys {sorted(value)} != {sorted(example)}")
    out: dict[str, Any] = {}
    for key, ex in example.items():
        got = value[key]
        if isinstance(ex, list):
            if not isinstance(got, list) or not all(isinstance(x, str | int) for x in got):
                return Parsed("format_error", None, f"{key} is not a list of ids")
            out[key] = sorted({norm_id(x) for x in got})
        elif isinstance(ex, bool):
            if not isinstance(got, bool):
                return Parsed("format_error", None, f"{key} is not true/false")
            out[key] = got
        elif isinstance(ex, int | float):
            if isinstance(got, bool) or not isinstance(got, int | float):
                return Parsed("format_error", None, f"{key} is not a number")
            out[key] = float(got)
        else:
            if not isinstance(got, str):
                return Parsed("format_error", None, f"{key} is not a string")
            out[key] = norm_id(got)
    return Parsed("lenient" if lenient else "ok", out)
