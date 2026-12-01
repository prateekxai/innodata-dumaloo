"""Subset the bundled fonts to the characters the consoles draw (run once; outputs are committed).

    bash scripts/fetch_fonts.sh   # downloads the releases, then runs this script

Inter 4.1 (rsms/inter) and JetBrains Mono 2.304 (JetBrains/JetBrainsMono), both SIL Open Font
License 1.1. Subsetting keeps every page small (the fonts are embedded as data: URLs) and is
deterministic: timestamps are not recalculated, so the same input gives the same bytes.
"""

from __future__ import annotations

import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

CHARS = "".join(chr(c) for c in range(0x20, 0x7F)) + "°·→←–—×✓✕…≥≤±‰%µ•▲▼"


def subset_font(src: Path, dst: Path) -> None:
    options = subset.Options()
    options.recalc_timestamp = False
    options.notdef_outline = True
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.layout_features = ["kern", "tnum", "case"]
    font = TTFont(str(src), recalcTimestamp=False)
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=CHARS)
    subsetter.subset(font)
    font.save(str(dst))


def main(src_dir: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for path in sorted(Path(src_dir).rglob("*.ttf")):
        subset_font(path, out / path.name)
        print(f"{path.name}: {path.stat().st_size} -> {(out / path.name).stat().st_size} bytes")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
