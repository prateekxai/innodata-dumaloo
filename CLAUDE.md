# CLAUDE.md: MDRS DataHall

## Project summary
MDRS DataHall is a Visual Task Factory (Innodata AI Hackathon 2026, Track 2). It generates
synthetic data center shift-handover consoles (status panels at 08:00 and 16:00, power topology,
rack rear views, alarm log) as HTML with inline SVG, rendered by pinned Chromium. The hero question:
after one PDU fails, which servers are offline and which are at risk (one live feed)? Answers come
only from the scene JSON (solver S1) and are confirmed by S2 (feed matrix) and S3 (read back from the
rendered drawing). Three answer-invariant traps (A color-only state cue, B no alarm log, C crossing
mirrored topology + true rear view) give 8 variants per scene with one answer, so accuracy drops
are perception, not a different question. Analysis: Wilson intervals, cluster bootstrap, compounding
ratios, GEE, step funnel, perception vs reasoning, breaking points, error taxonomy.
Base code: Plot Twist's vtf, vendored in src/vtf (read-only; changes logged in docs/REUSE.md).

## Mode
Built in autonomous mode; provider keys and cloud secrets are added by the human at the end
(HUMAN_TODO.md, RUNBOOK.md). Until then everything runs with the `mock` and `sim-*` models.

## Golden rules (docs/rules.md 1)
1. No model sets, checks, corrects or adjudicates a reference answer; models are only evaluated.
2. Data first: write and hash the scene JSON before rendering; images and answers derive from it.
3. Determinism: same seed and config give byte-identical outputs inside Docker.
4. Files are the source of truth; Neon and R2 are mirrors (`mdrs sync-db`).
5. Never hand-edit a task image, question or answer; fix the generator and rebuild.
6. Reject invalid tasks with a reason; never count an invalid task as a model failure.
7. Traps change presentation only, never the scene.
8. Pre-register before any real run (docs/memory.md, D-019); no reselection after results.
9. Report every model and every cell honestly, with Limitations.
10. Reused code stays in src/vtf; ours in src/mdrs, api, web.
11. Randomness only through `mdrs.core.seeds` (SHA-256 derived seeds); never global random or hash().
12. Canonical JSON; no timestamps, hostnames or absolute paths in generated artifacts.
13. Rendering: bundled fonts, all requests aborted, fixed viewport and scale 1, animations off,
    `document.fonts.ready`, a stable `data-id` on everything a question depends on.
14. Tests never call real model APIs. 15. Never commit secrets. 16. Fictional names only.

## Docs
- docs/memory.md: status, decisions log, pre-registration, vtf interface notes (read first)
- docs/rules.md, docs/architecture.md, docs/design.md, docs/phases.md, docs/PID.md
- docs/REUSE.md (reuse and changes), RUNBOOK.md (keys to submission), HUMAN_TODO.md

## Working protocol
- Read docs/memory.md and the phase section of docs/phases.md before changing anything.
- Small Conventional Commits (feat:, fix:, test:, docs:, refactor:, chore:); push to origin
  (prateekxai/innodata-dumaloo) only; never force-push. Commits carry only the author's identity.
- Before declaring work done: `uv run ruff check .`, `uv run pyright`, relevant pytest suites.
- Every bug fix adds a test that fails before the fix. Record non-trivial decisions in
  docs/memory.md; log any change to src/vtf in docs/REUSE.md; tick PROGRESS.md.
- The build laptop has little memory: one Chromium at a time; heavy jobs sequentially.

## Commands
```bash
uv sync && uv run playwright install chromium --only-shell
uv run mdrs generate --seeds 0-1 --out out/demo          # factorial + probes, all checks
uv run mdrs eval --tasks out/demo --models mock,sim-strong
uv run mdrs analyze --results out/demo/results && uv run mdrs report --results out/demo/results
uv run mdrs fresh --seed 4242 --model mock               # live demo path
uv run mdrs rebuild --tasks samples/ci                   # determinism (compare in Docker)
uv run pytest tests/unit tests/property tests/mutation tests/e2e -q
make sim | make web | make doctor pilot final report audit sync deploy check
```
