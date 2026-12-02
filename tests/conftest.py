"""Shared fixtures. Tests never call real model APIs (rules.md 8, 10.4)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from functools import cache

import pytest

from mdrs.core.config import Configs
from mdrs.render.browser import Renderer, chromium_available

# Real provider keys are removed for the whole test session, so nothing can reach an API.
for _var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "OPENAI_COMPATIBLE_API_KEY", "OPENROUTER_API_KEY"):
    os.environ.pop(_var, None)


@cache
def _browser_ok() -> bool:
    return chromium_available()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    skip = pytest.mark.skip(reason="Playwright Chromium is not available here")
    for item in items:
        if "browser" in item.keywords and not _browser_ok():
            item.add_marker(skip)


@pytest.fixture(scope="session")
def cfgs() -> Configs:
    return Configs.load()


@pytest.fixture(scope="session")
def renderer(cfgs: Configs) -> Iterator[Renderer]:
    w, h, dsf = cfgs.canvas
    with Renderer(w, h, dsf, args=cfgs.render["browser"]["args"]) as r:
        yield r
