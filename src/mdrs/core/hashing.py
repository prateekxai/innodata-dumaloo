"""Canonical JSON and SHA-256 helpers (rules.md 4.3, 4.5).

Every artifact the factory writes goes through `canonical_json`, so the same data always gives the
same bytes and the same hash: keys sorted, UTF-8, no whitespace, floats rounded to FLOAT_DIGITS.
Hashes are written as ``sha256:<hex>`` so their algorithm is always explicit.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from pydantic import BaseModel

FLOAT_DIGITS = 6
PREFIX = "sha256:"


def normalize(value: Any) -> Any:
    """Plain JSON data with floats rounded to FLOAT_DIGITS and models dumped in JSON mode.

    Enforces rules.md 4.3 (fixed float precision). Tuples become lists; -0.0 becomes 0.0 so the
    sign of zero never changes a hash. NaN and infinity are refused: they have no JSON form.
    """
    if isinstance(value, BaseModel):
        return normalize(value.model_dump(mode="json"))
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"non-finite float {value!r} cannot be serialised canonically")
        rounded = round(value, FLOAT_DIGITS)
        return 0.0 if rounded == 0 else rounded
    if isinstance(value, np.generic):
        return normalize(value.item())
    if isinstance(value, dict):
        return {str(k): normalize(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [normalize(v) for v in value]
    raise TypeError(f"cannot serialise {type(value).__name__} canonically")


def canonical_json(value: Any) -> str:
    """The canonical text of a value: sorted keys, compact separators, UTF-8 characters kept."""
    return json.dumps(normalize(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_bytes(value: Any) -> bytes:
    return canonical_json(value).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return PREFIX + hashlib.sha256(data).hexdigest()


def json_hash(value: Any) -> str:
    """SHA-256 of a value's canonical JSON."""
    return sha256_bytes(canonical_bytes(value))


def file_hash(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def pixel_hash(image: Image.Image) -> str:
    """SHA-256 of the raw RGB pixels, independent of how the PNG happens to be compressed."""
    rgb = image.convert("RGB")
    header = f"{rgb.width}x{rgb.height}:".encode()
    return sha256_bytes(header + np.asarray(rgb).tobytes())


def short(digest: str, n: int = 12) -> str:
    """The first n hex digits of a ``sha256:`` digest, for ids and file names."""
    return digest.removeprefix(PREFIX)[:n]


def write_canonical(path: Path, value: Any) -> str:
    """Write a value as canonical JSON (plus a final newline) and return its hash."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = canonical_bytes(value)
    path.write_bytes(data + b"\n")
    return sha256_bytes(data)


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))
