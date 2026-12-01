"""Dial levels L0 to L4 and the dial-sweep mode (architecture.md 8.3, design.md 8)."""

from __future__ import annotations

from typing import Any

from .schema import Dials

LEVELS = ("L0", "L1", "L2", "L3", "L4")
# Calibration escalation order (AGENT_PROMPT 8.3): crossings, led_px, distractors, racks.
ESCALATION = ("crossings", "led_px", "distractors", "racks")


def level_dials(level: str, datahall_cfg: dict[str, Any]) -> Dials:
    """The dials of a named level, e.g. ``level_dials("L2", cfg)``."""
    levels = datahall_cfg["levels"]
    if level not in levels:
        raise ValueError(f"unknown level {level!r}; known: {', '.join(sorted(levels))}")
    return Dials(**levels[level])


def with_dial(base: Dials, dial: str, level: str, datahall_cfg: dict[str, Any]) -> Dials:
    """`base` with one dial replaced by its value at `level` (dial-sweep mode).

    Sweeping `racks` also moves `servers_per_rack`, since the two together set the scene size.
    """
    target = level_dials(level, datahall_cfg)
    data = base.model_dump()
    data[dial] = getattr(target, dial)
    if dial == "racks":
        data["servers_per_rack"] = target.servers_per_rack
    return Dials(**data)


def sweep(base_level: str, dial: str, datahall_cfg: dict[str, Any]) -> list[tuple[str, Dials]]:
    """(label, dials) for one dial across L0..L4 with the others at `base_level`."""
    base = level_dials(base_level, datahall_cfg)
    return [(f"{dial}@{lvl}", with_dial(base, dial, lvl, datahall_cfg)) for lvl in LEVELS]


def mixed_level(levels_by_dial: dict[str, str], datahall_cfg: dict[str, Any]) -> Dials:
    """Dials where each dial takes its value from its own level (used by calibration)."""
    data: dict[str, int] = {}
    for dial in Dials.model_fields:
        lvl = levels_by_dial.get(dial, "L2")
        data[dial] = getattr(level_dials(lvl, datahall_cfg), dial)
    if "racks" in levels_by_dial:
        data["servers_per_rack"] = level_dials(levels_by_dial["racks"], datahall_cfg).servers_per_rack
    return Dials(**data)
