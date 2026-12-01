"""Trap definitions and factorial expansion (architecture.md 8.1-8.2, design.md 7).

`expand` turns one base scene into its 8 variants in the fixed order. A variant carries only trap
flags and the scene hash: traps edit the render model, never the scene (rules.md 1.7), so every
variant of a group has the same scene hash and, by construction, the same answer.
"""

from __future__ import annotations

from .schema import TrapFlags, Variant

ORDER = ("A0B0C0", "A1B0C0", "A0B1C0", "A0B0C1", "A1B1C0", "A1B0C1", "A0B1C1", "A1B1C1")
BASE_CELL = "A0B0C0"
ALL_ON_CELL = "A1B1C1"
TRAPS = ("A", "B", "C")


def expand(scene_id: str, scene_hash: str, cells: tuple[str, ...] | list[str] = ORDER) -> list[Variant]:
    """The variants of a base scene, in the fixed design order (or the requested subset, in that order)."""
    wanted = set(cells)
    unknown = wanted - set(ORDER)
    if unknown:
        raise ValueError(f"unknown cells: {', '.join(sorted(unknown))}")
    return [
        Variant(variant_id=f"{scene_id}-{cell}", scene_id=scene_id, scene_hash=scene_hash, traps=TrapFlags.from_cell(cell))
        for cell in ORDER
        if cell in wanted
    ]


def cells_with(trap: str, on: bool) -> list[str]:
    """Cells where `trap` is on (or off)."""
    i = TRAPS.index(trap)
    return [c for c in ORDER if (c[1 + 2 * i] == "1") == on]


def traps_on(cell: str) -> frozenset[str]:
    flags = TrapFlags.from_cell(cell)
    return frozenset(t for t in TRAPS if getattr(flags, t))


def cell_for(traps: frozenset[str] | set[str]) -> str:
    return "".join(f"{t}{int(t in traps)}" for t in TRAPS)
