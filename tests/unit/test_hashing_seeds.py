import json
import subprocess
import sys

import pytest

from mdrs.core.hashing import canonical_json, json_hash, normalize
from mdrs.core.seeds import derive_seed, rng, scene_seed


def test_canonical_json_sorts_keys_and_rounds_floats():
    assert canonical_json({"b": 1, "a": 0.1234567891}) == '{"a":0.123457,"b":1}'
    assert canonical_json({"x": -0.0}) == '{"x":0.0}'


def test_normalize_refuses_nan():
    with pytest.raises(ValueError):
        normalize(float("nan"))


def test_hash_is_stable_across_processes():
    data = {"z": [1, 2.5, "x"], "a": {"k": True}}
    code = "from mdrs.core.hashing import json_hash; print(json_hash({'z': [1, 2.5, 'x'], 'a': {'k': True}}))"
    other = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert other == json_hash(data)


def test_seed_derivation_is_stable_and_hash_free():
    # Fixed expectations: these never change (Python's salted hash() would).
    assert derive_seed("datahall", "scene", 0, 0) == scene_seed(0)
    code = "from mdrs.core.seeds import scene_seed; print(scene_seed(42))"
    other = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert int(other) == scene_seed(42)
    assert rng(5).random() == rng(5).random()
    assert scene_seed(1) != scene_seed(2)


def test_canonical_roundtrip():
    value = {"a": [1, {"b": 2.0}], "c": "é"}
    assert json.loads(canonical_json(value)) == value
