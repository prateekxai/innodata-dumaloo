"""Loading the YAML configs in `configs/` (passed explicitly, never held in globals: rules.md 3.9)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def config_dir() -> Path:
    """`MDRS_CONFIG_DIR`, else `./configs` if present, else the repository's `configs/`."""
    env = os.environ.get("MDRS_CONFIG_DIR")
    if env:
        return Path(env)
    local = Path.cwd() / "configs"
    if (local / "datahall.yaml").is_file():
        return local
    return REPO_ROOT / "configs"


def load_yaml(name: str, directory: Path | None = None) -> dict[str, Any]:
    path = (directory or config_dir()) / name
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must hold a mapping")
    return data


@dataclass(frozen=True)
class Configs:
    """Every config file, loaded once per command and passed down explicitly."""

    datahall: dict[str, Any]
    render: dict[str, Any]
    traps: dict[str, Any]
    eval: dict[str, Any]
    models: dict[str, Any]
    sim: dict[str, Any]
    directory: Path

    @classmethod
    def load(cls, directory: Path | None = None) -> Configs:
        d = directory or config_dir()
        return cls(
            datahall=load_yaml("datahall.yaml", d),
            render=load_yaml("render.yaml", d),
            traps=load_yaml("traps.yaml", d),
            eval=load_yaml("eval.yaml", d),
            models=load_yaml("models.yaml", d),
            sim=load_yaml("sim.yaml", d),
            directory=d,
        )

    @property
    def generator_version(self) -> str:
        return str(self.datahall["generator_version"])

    @property
    def canvas(self) -> tuple[int, int, float]:
        c = self.render["canvas"]
        return int(c["width"]), int(c["height"]), float(c["device_scale_factor"])
