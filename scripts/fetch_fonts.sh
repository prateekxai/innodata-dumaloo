#!/usr/bin/env bash
# Download the two OFL font families and write the committed subsets into src/mdrs/render/assets/fonts.
# Only needed to regenerate the fonts; the subsets are already in the repository.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
curl -sSL -o "$WORK/inter.zip" https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip
curl -sSL -o "$WORK/jbm.zip" https://github.com/JetBrains/JetBrainsMono/releases/download/v2.304/JetBrainsMono-2.304.zip
mkdir -p "$WORK/src"
unzip -q -j "$WORK/inter.zip" extras/ttf/Inter-Regular.ttf extras/ttf/Inter-SemiBold.ttf extras/ttf/Inter-Bold.ttf -d "$WORK/src"
unzip -q -j "$WORK/jbm.zip" fonts/ttf/JetBrainsMono-Regular.ttf fonts/ttf/JetBrainsMono-Bold.ttf -d "$WORK/src"
unzip -q -p "$WORK/inter.zip" LICENSE.txt > "$ROOT/src/mdrs/render/assets/fonts/Inter-OFL.txt"
unzip -q -p "$WORK/jbm.zip" OFL.txt > "$ROOT/src/mdrs/render/assets/fonts/JetBrainsMono-OFL.txt"
cd "$ROOT" && uv run python scripts/subset_fonts.py "$WORK/src" src/mdrs/render/assets/fonts
