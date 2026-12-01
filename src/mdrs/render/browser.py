"""Deterministic Chromium rendering through Playwright (architecture.md 7.3, rules.md 4.6).

One browser and one context per run, a new page per render. The page is loaded with
`set_content`; every request except `data:` URLs is aborted, so nothing outside the HTML can affect
the pixels. Fonts are bundled and embedded as data: URLs. The screenshot is re-encoded by Pillow
with fixed settings, so the PNG bytes depend only on the pixels.
"""

from __future__ import annotations

import base64
import contextlib
import io
import struct
import zlib
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import TracebackType
from typing import Any

import numpy as np
from PIL import Image

from ..core.schema import LayoutElement, LayoutRecord, Viewport

ASSETS = Path(__file__).parent / "assets"
FONTS = ASSETS / "fonts"
EXTRACT_JS = (Path(__file__).parent / "extract_layout.js").read_text(encoding="utf-8")

FONT_FACES = (
    ("Inter", 400, "Inter-Regular.ttf"),
    ("Inter", 600, "Inter-SemiBold.ttf"),
    ("Inter", 700, "Inter-Bold.ttf"),
    ("JetBrains Mono", 400, "JetBrainsMono-Regular.ttf"),
    ("JetBrains Mono", 700, "JetBrainsMono-Bold.ttf"),
)

DEFAULT_ARGS = (
    "--force-color-profile=srgb",
    "--font-render-hinting=none",
    "--hide-scrollbars",
    "--disable-skia-runtime-opts",
    "--disable-lcd-text",
    "--disable-gpu",
    # Memory savers (no effect on pixels): one renderer, no extensions or background work.
    "--disable-dev-shm-usage",
    "--disable-extensions",
    "--disable-background-networking",
    "--renderer-process-limit=1",
    "--disable-features=Translate,BackForwardCache,MediaRouter,OptimizationHints",
)

RENDER_TIMEOUT_MS = 120_000

# Disable every animation and transition and hide the caret before any screenshot.
FREEZE_CSS = (
    "*, *::before, *::after { animation: none !important; transition: none !important; "
    "caret-color: transparent !important; }"
)


@cache
def font_face_css() -> str:
    """@font-face rules for the bundled fonts as data: URLs (no network, rules.md 5.3)."""
    rules = []
    for family, weight, name in FONT_FACES:
        data = base64.b64encode((FONTS / name).read_bytes()).decode("ascii")
        rules.append(
            f"@font-face {{ font-family: '{family}'; font-weight: {weight}; font-style: normal; "
            f"font-display: block; src: url(data:font/ttf;base64,{data}) format('truetype'); }}"
        )
    return "\n".join(rules)


@dataclass(frozen=True)
class RenderResult:
    png: bytes  # re-encoded by Pillow with fixed settings
    image: Image.Image
    elements: list[LayoutElement]
    viewport: Viewport

    def layout(self, image_key: str) -> LayoutRecord:
        return LayoutRecord(image=image_key, viewport=self.viewport, elements=self.elements)


def encode_png(image: Image.Image) -> bytes:
    """PNG bytes that depend only on the RGB pixels and the pinned Python (decision D-022).

    Pillow's PNG writer uses whichever zlib its wheel or distribution links (zlib-ng on one machine,
    classic zlib on another), so the same pixels can compress to different bytes. This encoder uses
    Python's own zlib (classic, fixed by the pinned interpreter), the PNG "Up" filter on every row,
    and no metadata chunks, so identical pixels always give identical files.
    """
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    h, w, _ = rgb.shape
    rows = rgb.reshape(h, w * 3)
    up = np.empty_like(rows)
    up[0] = rows[0]
    up[1:] = rows[1:] - rows[:-1]  # uint8 arithmetic wraps modulo 256, as the filter requires
    filtered = np.hstack([np.full((h, 1), 2, dtype=np.uint8), up]).tobytes()

    def chunk(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(filtered, 6)) + chunk(b"IEND", b"")


class Renderer:
    """Context manager owning one Chromium browser and context.

    >>> with Renderer(1560, 1100) as r:
    ...     result = r.render(html)
    """

    def __init__(
        self,
        width: int,
        height: int,
        device_scale_factor: float = 1.0,
        args: tuple[str, ...] | list[str] = DEFAULT_ARGS,
        locale: str = "en-US",
        timezone: str = "UTC",
    ) -> None:
        self.width = width
        self.height = height
        self.dsf = device_scale_factor
        self.args = list(args)
        self.locale = locale
        self.timezone = timezone
        self._pw: Any = None
        self._browser: Any = None
        self._context: Any = None

    def __enter__(self) -> Renderer:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._launch()
        return self

    def _launch(self) -> None:
        self._browser = self._pw.chromium.launch(headless=True, args=self.args)
        self._context = self._browser.new_context(
            viewport={"width": self.width, "height": self.height},
            device_scale_factor=self.dsf,
            locale=self.locale,
            timezone_id=self.timezone,
            color_scheme="light",
            reduced_motion="reduce",
            java_script_enabled=True,
            offline=True,
        )
        self._context.route("**/*", _abort_unless_data)

    def _restart(self) -> None:
        for closer in (self._context, self._browser):
            with contextlib.suppress(Exception):  # the browser may already be gone
                closer.close()
        self._launch()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        for closer in (self._context, self._browser):
            if closer is not None:
                with contextlib.suppress(Exception):  # shutting down; nothing useful to raise
                    closer.close()
        if self._pw is not None:
            self._pw.stop()

    @property
    def browser_version(self) -> str:
        return str(self._browser.version) if self._browser is not None else "unknown"

    def render(self, html: str) -> RenderResult:
        """Render one HTML document to pixels and a layout record.

        A render that times out (the machine is short of memory) restarts the browser and is tried
        once more; the output does not depend on which attempt produced it.
        """
        if self._context is None:
            raise RuntimeError("Renderer must be used as a context manager")
        try:
            return self._render_once(html)
        except Exception as err:  # noqa: BLE001 - retried once on a fresh browser
            if "Timeout" not in type(err).__name__ and "closed" not in str(err).lower():
                raise
            self._restart()
            return self._render_once(html)

    def _render_once(self, html: str) -> RenderResult:
        page = self._context.new_page()
        page.set_default_timeout(RENDER_TIMEOUT_MS)
        try:
            page.set_content(html, wait_until="load")
            page.add_style_tag(content=FREEZE_CSS)
            page.evaluate("() => document.fonts.ready.then(() => document.fonts.size)")
            shot = page.screenshot(
                type="png",
                full_page=False,
                animations="disabled",
                caret="hide",
                scale="device",
            )
            raw = page.evaluate(EXTRACT_JS)
        finally:
            page.close()
        image = Image.open(io.BytesIO(shot)).convert("RGB")
        elements = [_element(item) for item in raw]
        viewport = Viewport(width=self.width, height=self.height, device_scale_factor=self.dsf)
        return RenderResult(png=encode_png(image), image=image, elements=elements, viewport=viewport)


def _abort_unless_data(route: Any) -> None:
    if route.request.url.startswith("data:"):
        route.continue_()
    else:
        route.abort()


def _element(item: dict[str, Any]) -> LayoutElement:
    points = item.get("points")
    return LayoutElement(
        data_id=item["data_id"],
        kind=item["kind"],
        bbox=tuple(item["bbox"]),  # type: ignore[arg-type]
        visible=bool(item["visible"]),
        text=item.get("text"),
        font_px=item.get("font_px"),
        fill=item.get("fill"),
        stroke=item.get("stroke"),
        stroke_px=item.get("stroke_px"),
        points=[tuple(p) for p in points] if points else None,  # type: ignore[misc]
    )


def chromium_available() -> bool:
    """Whether Playwright's Chromium can start here (tests marked `browser` skip otherwise)."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            browser.close()
        return True
    except Exception:  # noqa: BLE001 - any failure means "not available"
        return False
