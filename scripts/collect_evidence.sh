#!/usr/bin/env bash
# Validation evidence, collected the way the judges run the project: build the Docker image, then
# run the test suite, the mutation tests and the whole pipeline inside it. Needs only Docker.
#
#   ./scripts/collect_evidence.sh                # about 40 minutes on a laptop
#   ./scripts/collect_evidence.sh --skip-tests   # keep the last test logs; redo the rest
#
# It writes into docs/evidence/:
#   environment.log      image, Python, Tesseract and library versions, and the commit
#   docker-build.log     the image build
#   tests.log            the whole pytest suite, verbose
#   mutation-tests.log   the tests that break things on purpose and check the factory notices
#   pipeline.log         every pipeline command and its output, for all five committed samples
#   samples-match.log    `vtf compare` of each regenerated run against the committed sample
#   timings.tsv          wall-clock seconds and exit code of every step
#   metrics.md           execution metrics, from the runs above (scripts/evidence_summary.py)
#   failure-cases.md     what the checks rejected and why, OCR misses, and the models' mistakes
#
# The pipeline part repeats CI: each committed sample is regenerated from its seed with the same
# commands, its OCR read-back is run again, and `vtf compare` checks the run is identical to the
# committed one. Nothing calls a paid model API; model findings are read from the samples.
set -euo pipefail
export MSYS_NO_PATHCONV=1                      # Git Bash on Windows: leave /app paths alone
cd "$(dirname "${BASH_SOURCE[0]}")/.."
ROOT="$(pwd -W 2>/dev/null || pwd)"           # Docker Desktop on Windows wants C:/... paths
IMAGE="${IMAGE:-vtf}"
EV=docs/evidence
WORK=out/evidence

SKIP_TESTS=0
[ "${1:-}" = "--skip-tests" ] && SKIP_TESTS=1

mkdir -p "$EV" out
rm -rf "$WORK"
mkdir -p "$WORK"
if [ "$SKIP_TESTS" = 1 ] && [ -f "$EV/tests.log" ] && [ -f "$EV/mutation-tests.log" ]; then
  # Keep the last run's test rows; every other step is done again.
  grep -E '^(step|pytest)' "$EV/timings.tsv" > "$EV/timings.tmp" || printf 'step\tseconds\texit\n' > "$EV/timings.tmp"
  mv "$EV/timings.tmp" "$EV/timings.tsv"
else
  SKIP_TESTS=0
  printf 'step\tseconds\texit\n' > "$EV/timings.tsv"
fi
: > "$EV/pipeline.log"
: > "$EV/samples-match.log"

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
now() { echo "${EPOCHREALTIME:-$(date +%s)}"; }  # bash 5 has sub-second time; older bash, whole seconds

# timed <label> <log file> <append|new> <command...>: run a step, keep its output, record its time.
timed() {
  local label=$1 log=$2 mode=$3; shift 3
  local start end code=0
  start=$(now)
  if [ "$mode" = append ]; then
    printf '\n$ %s\n' "$label" >> "$log"
    "$@" >> "$log" 2>&1 || code=$?
  else
    "$@" > "$log" 2>&1 || code=$?
  fi
  end=$(now)
  printf '%s\t%s\t%d\n' "$label" "$(awk -v a="$start" -v b="$end" 'BEGIN { printf "%.1f", b - a }')" "$code" >> "$EV/timings.tsv"
  return 0
}
vtf() { docker run --rm -v "$ROOT/out:/app/out" "$IMAGE" "$@"; }

say "Building the image"
timed "docker build" "$EV/docker-build.log" new docker build --progress=plain -t "$IMAGE" .
tail -n 3 "$EV/docker-build.log"

say "Recording the environment"
{
  echo "collected:  $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "commit:     $(git rev-parse HEAD 2>/dev/null || echo unknown)$(git diff --quiet 2>/dev/null || echo ' (with uncommitted changes)')"
  echo "docker:     $(docker version --format '{{.Server.Version}} ({{.Server.Os}}/{{.Server.Arch}})')"
  echo "image:      $(docker image inspect "$IMAGE" --format '{{.Id}} {{.Size}} bytes')"
  docker run --rm --entrypoint sh "$IMAGE" -c 'echo "python:     $(python --version 2>&1)"; echo "tesseract:  $(tesseract --version 2>&1 | head -1)"; echo; echo "locked packages:"; uv pip list 2>/dev/null | sed "s/^/  /"'
} > "$EV/environment.log" 2>&1
head -n 6 "$EV/environment.log"

if [ "$SKIP_TESTS" = 1 ]; then
  say "Keeping the test logs from the last run (--skip-tests)"
else
  say "Running the test suite in the container"
  timed "pytest (all tests)" "$EV/tests.log" new \
    docker run --rm --entrypoint pytest "$IMAGE" -v -p no:cacheprovider
  say "Running the mutation tests"
  timed "pytest (mutation tests)" "$EV/mutation-tests.log" new \
    docker run --rm --entrypoint pytest "$IMAGE" -v -p no:cacheprovider -k "catches or rejects or flip or reproducib"
fi
tail -n 1 "$EV/tests.log" "$EV/mutation-tests.log"

say "Running the pipeline on every committed sample"
# name | generate arguments | extra steps
SAMPLES=(
  "charts-seed42|--family charts --n 300 --seed 42|pairs photos ocr ocr-photos report"
  "instruments-seed42|--family instruments --n 300 --seed 42|pairs photos ocr ocr-photos report"
  "connections-seed42|--family connections --n 300 --seed 42|pairs photos ocr ocr-photos report"
  "counting-seed42|--family counting --n 150 --seed 42|pairs photos report"
  "charts-hard-seed7|--config configs/charts-hard.yaml --n 150 --seed 7|pairs report"
)
for spec in "${SAMPLES[@]}"; do
  IFS='|' read -r name args steps <<< "$spec"
  run="$WORK/$name"
  echo "  $name"
  # shellcheck disable=SC2086  # the generate arguments are meant to split
  timed "$name: generate" "$EV/pipeline.log" append vtf generate $args --out "$run"
  for step in $steps; do
    case $step in
      pairs)      timed "$name: pairs" "$EV/pipeline.log" append vtf pairs "$run" ;;
      photos)     timed "$name: photos" "$EV/pipeline.log" append vtf photos "$run" ;;
      ocr)        timed "$name: ocr" "$EV/pipeline.log" append vtf ocr "$run" ;;
      ocr-photos) timed "$name: ocr --photos" "$EV/pipeline.log" append vtf ocr "$run" --photos ;;
      report)     timed "$name: report" "$EV/pipeline.log" append vtf report "$run" ;;
    esac
  done
  timed "$name: compare with samples/$name" "$EV/samples-match.log" append vtf compare "$run" "samples/$name"
done
cat "$EV/samples-match.log"

say "Writing metrics.md and failure-cases.md"
docker run --rm -v "$ROOT/out:/app/out" -v "$ROOT/scripts:/app/scripts:ro" -v "$ROOT/$EV:/app/evidence" \
  --entrypoint python "$IMAGE" scripts/evidence_summary.py "$WORK" evidence

say "Done: the evidence is in $EV/"
awk -F'\t' 'NR > 1 && $3 != 0 { bad++; print "  FAILED: " $1 } END { if (bad) exit 1; print "  every step exited 0" }' "$EV/timings.tsv"
