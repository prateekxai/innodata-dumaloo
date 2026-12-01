"""Render model -> self-contained HTML with inline SVG and embedded fonts (architecture.md 7.1)."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from ...render.browser import font_face_css
from .render_spec import RenderModel

TEMPLATES = Path(__file__).parent / "templates"


@cache
def environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=False,
        lstrip_blocks=False,
        keep_trailing_newline=True,
    )


def render_html(model: RenderModel, template: str = "console.html.j2", title: str = "DataHall console") -> str:
    """The HTML document for one render model; no external resources of any kind (rules.md 5.3)."""
    return environment().get_template(template).render(
        title=title,
        width=model.width,
        height=model.height,
        palette=model.palette,
        groups=model.groups,
        font_css=font_face_css(),
    )
