#!/usr/bin/env bash
# Submission checks (Phase 5). Exit 1 if a required item fails; warnings are printed.
#   bash scripts/submission_check.sh [--skip-docker]
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
FAIL=0; WARN=0
ok()   { echo "PASS  $*"; }
warn() { echo "WARN  $*"; WARN=$((WARN+1)); }
bad()  { echo "FAIL  $*"; FAIL=$((FAIL+1)); }

echo "== README headings"
for h in "Problem statement" "How the pipeline works" "Judging criteria and evidence" "Reported folders" \
         "Pilot results" "Final results" "Key findings" "Hand check" "Run in Docker" "Reused components" \
         "Related work" "Manual interventions" "Limitations" "Slides" "Team contributions"; do
  grep -q "^## $h" README.md && ok "heading: $h" || bad "missing README heading: $h"
done

echo "== NYC Track 2 format checker (sanity check only; unmodified)"
CHECKER=""
for c in references/innodata-hack/tools/track2-format-check/check_submission.py ../references/innodata-hack/tools/track2-format-check/check_submission.py; do
  [ -f "$c" ] && CHECKER="$c" && break
done
if [ -n "$CHECKER" ]; then
  python3 "$CHECKER" . --quiet --expected-tasks "$(wc -l < tasks/final/tasks.jsonl 2>/dev/null || echo 10)" || warn "the NYC checker reports problems (see above; the India edition may differ)"
else
  warn "NYC checker not found (clone https://github.com/Alex-Epstein/innodata-hack into references/)"
fi

echo "== reported folders and files"
[ -s tasks/final/tasks.jsonl ] && ok "tasks/final/tasks.jsonl" || bad "tasks/final/tasks.jsonl missing (run: make final)"
[ -s results/final/scores.jsonl ] && ok "results/final/scores.jsonl" || bad "results/final missing (run: make final)"
[ -s results/final/report.html ] && ok "results/final/report.html" || bad "report.html missing (run: make report)"
[ -s results/final/run_config.json ] && ok "results/final/run_config.json" || bad "run_config.json missing"
if [ -s results/final/analysis.json ] && grep -q '"simulated": true' results/final/analysis.json; then bad "results/final are SIMULATED"; fi
[ -s results/human/hand_check.md ] && ok "hand check" || bad "results/human/hand_check.md missing (run: make audit)"
for d in docs/PID.md docs/architecture.md docs/rules.md docs/phases.md docs/design.md docs/memory.md docs/REUSE.md; do
  [ -s "$d" ] && ok "$d" || bad "$d missing"
done
grep -q "TO VERIFY" configs/models.yaml && warn "configs/models.yaml still has TO VERIFY fields"
git ls-files | grep -E '(^|/)\.env$' && bad ".env is committed" || ok "no .env committed"

echo "== reproduction (Docker)"
if [ "${1:-}" != "--skip-docker" ]; then
  bash scripts/repro_clean_clone.sh . HEAD && ok "clean-clone reproduction" || bad "clean-clone reproduction failed"
else
  warn "Docker reproduction skipped"
fi

echo "== CI status and tag"
if command -v gh >/dev/null; then
  state="$(gh run list --branch main --limit 1 --json conclusion --jq '.[0].conclusion' 2>/dev/null || echo unknown)"
  [ "$state" = "success" ] && ok "latest CI run on main: success" || warn "latest CI run on main: $state"
fi
git diff --quiet && git diff --cached --quiet && ok "working tree clean (ready to tag)" || warn "uncommitted changes: commit before tagging"
git rev-parse -q --verify refs/tags/submission-2026-12-06 >/dev/null && ok "tag submission-2026-12-06 exists" || warn "tag submission-2026-12-06 not created yet (HUMAN_TODO.md step 15)"

echo "== README links"
grep -oE '\]\(([^)#]+)\)' README.md | sed -E 's/\]\((.*)\)/\1/' | grep -v '^http' | while read -r p; do
  [ -e "$p" ] || echo "WARN  README links to a missing path: $p"
done

echo "== summary: $FAIL failed, $WARN warnings"
[ "$FAIL" -eq 0 ]
