"""Seed derivation and explicit random generators (rules.md 4.1, 4.2).

Never use the module-level `random` functions, the `numpy.random` globals or Python's salted
`hash()`. Every random choice draws from a generator built here from a seed that is itself derived
with SHA-256 from named parts, so the same parts give the same stream in every process.
"""

from __future__ import annotations

import hashlib
import random

import numpy as np

SEED_BITS = 63


def derive_seed(*parts: object) -> int:
    """A stable 63-bit seed from named parts, e.g. ``derive_seed("datahall", 42, "scene")``."""
    text = ":".join(str(p) for p in parts)
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") >> (64 - SEED_BITS)


def rng(*parts: object) -> random.Random:
    """A `random.Random` seeded from parts (one int part is used as the seed directly)."""
    if len(parts) == 1 and isinstance(parts[0], int):
        return random.Random(parts[0])
    return random.Random(derive_seed(*parts))


def np_rng(*parts: object) -> np.random.Generator:
    """A numpy Generator on PCG64, seeded the same way as `rng`."""
    seed = parts[0] if len(parts) == 1 and isinstance(parts[0], int) else derive_seed(*parts)
    return np.random.Generator(np.random.PCG64(seed))


def scene_seed(base_seed: int, attempt: int = 0, family: str = "datahall") -> int:
    """Seed of a base scene. `attempt` > 0 is used only when a sampled scene is degenerate."""
    return derive_seed(family, "scene", base_seed, attempt)
