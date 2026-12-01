import pytest
from pydantic import ValidationError

from mdrs.core import traps
from mdrs.core.dials import level_dials, sweep
from mdrs.core.hashing import canonical_json
from mdrs.core.schema import SceneSpec, TrapFlags
from mdrs.families.datahall.sampler import sample_scene


def test_scene_roundtrip_is_identical(cfgs):
    scene, _ = sample_scene(3, "L2", level_dials("L2", cfgs.datahall), cfgs.datahall, cfgs.generator_version)
    again = SceneSpec.model_validate_json(canonical_json(scene))
    assert again == scene
    assert canonical_json(again) == canonical_json(scene)


def test_schema_forbids_extra_fields(cfgs):
    scene, _ = sample_scene(3, "L2", level_dials("L2", cfgs.datahall), cfgs.datahall, cfgs.generator_version)
    data = scene.model_dump()
    data["surprise"] = 1
    with pytest.raises(ValidationError):
        SceneSpec.model_validate(data)


def test_scene_is_frozen(cfgs):
    scene, _ = sample_scene(3, "L2", level_dials("L2", cfgs.datahall), cfgs.datahall, cfgs.generator_version)
    with pytest.raises(ValidationError):
        scene.scene_id = "x"  # type: ignore[misc]


def test_factorial_order_and_cells():
    vs = traps.expand("dh-s0001", "sha256:abc")
    assert [v.traps.cell for v in vs] == list(traps.ORDER)
    assert len({v.scene_hash for v in vs}) == 1
    assert TrapFlags.from_cell("A1B0C1").C == 1
    assert traps.cells_with("A", True) == ["A1B0C0", "A1B1C0", "A1B0C1", "A1B1C1"]
    with pytest.raises(ValueError):
        TrapFlags.from_cell("A2B0C0")


def test_sweep_moves_one_dial(cfgs):
    rows = sweep("L2", "crossings", cfgs.datahall)
    assert [r[0] for r in rows] == [f"crossings@L{i}" for i in range(5)]
    base = level_dials("L2", cfgs.datahall)
    assert all(d.led_px == base.led_px for _, d in rows)
    assert [d.crossings for _, d in rows] == [0, 6, 12, 20, 30]
