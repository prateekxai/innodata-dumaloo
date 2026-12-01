"""Determinism spike (P0-B1): a small page with the hardest things to render identically.

Text from 9 to 14 px in both bundled fonts, LEDs from 6 to 16 px, and crossing polylines. Rendering
it several times must give identical SHA-256 hashes inside the pinned Docker image.

    uv run python -m mdrs.render.spike --runs 3 --out out/spike
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..core.hashing import file_hash, pixel_hash, write_canonical
from .browser import Renderer, font_face_css
from .overlay import draw_layout_overlay

WIDTH, HEIGHT = 640, 360


def spike_html() -> str:
    texts = []
    for i, px in enumerate(range(9, 15)):
        y = 30 + i * 24
        texts.append(
            f'<text data-id="text:inter:{px}" data-kind="text" x="16" y="{y}" '
            f'font-family="Inter" font-size="{px}">Inter {px}px R03-S12 PDU-B2 FAILED 26.3 °C</text>'
        )
        texts.append(
            f'<text data-id="text:mono:{px}" data-kind="text" x="330" y="{y}" '
            f'font-family="JetBrains Mono" font-size="{px}">Mono {px}px R03-S12 08:00</text>'
        )
    leds = []
    colors = ["#2E9E5B", "#D99A1E", "#D63B3B", "#8A8F98"]
    for i, d in enumerate(range(6, 17, 2)):
        cx = 30 + i * 40
        leds.append(f'<rect x="{cx - 12}" y="188" width="24" height="24" rx="4" fill="#2B2F36"/>')
        leds.append(
            f'<circle data-id="led:{d}" data-kind="led" cx="{cx}" cy="200" r="{d / 2}" '
            f'fill="{colors[i % 4]}"/>'
        )
    lines = []
    for i, (x1, x2) in enumerate([(40, 560), (120, 300), (300, 80), (520, 200), (600, 380)]):
        color = "#2F6FDB" if i % 2 == 0 else "#8A4FD6"
        lines.append(
            f'<polyline data-id="edge:{i}" data-kind="polyline" points="{x1},240 {(x1 + x2) / 2},280 '
            f'{x2},340" fill="none" stroke="{color}" stroke-width="2"/>'
        )
    body = "\n".join(texts + leds + lines)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
{font_face_css()}
html, body {{ margin: 0; padding: 0; background: #F4F5F7; }}
svg {{ display: block; }}
</style></head><body>
<svg width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" xmlns="http://www.w3.org/2000/svg">
<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#FFFFFF"/>
{body}
</svg></body></html>"""


def run_spike(runs: int, out: Path) -> dict[str, object]:
    out.mkdir(parents=True, exist_ok=True)
    html = spike_html()
    hashes = []
    with Renderer(WIDTH, HEIGHT) as renderer:
        version = renderer.browser_version
        for i in range(runs):
            result = renderer.render(html)
            path = out / f"spike-{i}.png"
            path.write_bytes(result.png)
            hashes.append({"png": file_hash(path), "pixels": pixel_hash(result.image)})
            if i == 0:
                layout = result.layout("spike-0.png")
                write_canonical(out / "spike-layout.json", layout)
                draw_layout_overlay(result.image, layout).save(out / "spike-overlay.png")
    identical = len({h["png"] for h in hashes}) == 1 and len({h["pixels"] for h in hashes}) == 1
    report: dict[str, object] = {"runs": runs, "chromium": version, "hashes": hashes, "identical": identical}
    (out / "spike-report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out", type=Path, default=Path("out/spike"))
    args = parser.parse_args()
    report = run_spike(args.runs, args.out)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["identical"] else 1)


if __name__ == "__main__":
    main()
