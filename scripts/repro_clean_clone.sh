#!/usr/bin/env bash
# Clean-clone reproduction (phases.md P4-A1): clone the repository into a temporary folder, build the
# factory image, regenerate the committed samples inside it and compare every fingerprint.
#   bash scripts/repro_clean_clone.sh [git-url-or-path] [ref]
# Uses docker, or podman when docker is not installed.
set -euo pipefail
SRC="${1:-$(git rev-parse --show-toplevel)}"
REF="${2:-HEAD}"
ENGINE="$(command -v docker || command -v podman)"
WORK="$(mktemp -d -t mdrs-repro-XXXX)"
trap 'rm -rf "$WORK"' EXIT
echo "== cloning $SRC ($REF) into $WORK"
git clone -q "$SRC" "$WORK/repo"
git -C "$WORK/repo" checkout -q "$REF"
cd "$WORK/repo"
echo "== building the factory image with $ENGINE"
"$ENGINE" build -q -t mdrs-factory-repro . >/dev/null
for run in samples/*/; do
  [ -f "$run/fingerprints.json" ] || continue
  echo "== rebuilding $run inside the image"
  "$ENGINE" run --rm -v "$PWD/samples:/app/samples:Z" mdrs-factory-repro rebuild --tasks "$run" | tee "$WORK/rebuild.json"
  grep -q '"identical": true' "$WORK/rebuild.json"
done
echo "== clean-clone reproduction passed: every fingerprint identical"
