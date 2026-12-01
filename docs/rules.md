# Rules: MDRS DataHall

Version 1.0, 1 December 2026. These rules apply to every team member and every AI coding agent (Claude Code, Cursor or others) working in this repository. If a rule conflicts with speed, the rule wins. If a rule seems wrong, raise it at stand-up and record the decision in `memory.md`; do not silently break it.

---

## 1. Golden rules (non-negotiable)

1. **No model in the answer path.** No language or vision model may set, check, correct or adjudicate a reference answer. Models are only evaluated. An optional advisory reviewer may flag ambiguity, but it can never change an answer or drop a task.
2. **Data first.** The scene JSON is written and hashed before rendering. Images and answers derive only from that file.
3. **Determinism.** The same seed and config must produce byte-identical outputs inside Docker. Any nondeterminism is a bug.
4. **Files are the source of truth.** Committed files define results. Neon and R2 are mirrors.
5. **No hand edits.** No task image, question or answer is ever edited by hand. Fix the generator and rebuild.
6. **Reject, never miscount.** A task that fails any check is rejected with a reason. An invalid task is never counted as a model failure.
7. **Traps never change the scene.** All 8 variants of a base scene share one scene hash and one answer.
8. **Pre-register decisions.** The rule for which tasks are reported, and which templates are kept, is written in the decisions log before the final run. No reselection after seeing results.
9. **Honest reporting.** Report every model and every cell, including results that do not support our hypothesis. The Limitations section is mandatory.
10. **Attribution.** Reused code stays under `src/vtf/`. Every change to it is logged in `docs/REUSE.md`. The README credits Plot Twist in "Reused components" and "Related work".

---

## 2. Hackathon compliance

1. Submit by 14:00 IST on 6 December 2026. Code freeze at 10:00 IST the same day.
2. Confirm team size and deliverables on the Hack2skill Team Dashboard before Phase 1.
3. Obtain written permission from the Plot Twist owner (preferably an MIT license added to their repository) before Phase 1.
4. Email support@hack2skill.com to confirm that reuse with disclosure is acceptable, especially if the Plot Twist team also submits to this edition. Record the answer in `memory.md`.
5. Use only allowed tools: any language, Claude Code, and the provided model APIs (plus our own accounts where permitted).
6. Use the organizer's README headings, format checker and slide template if provided. Do not modify the format checker.

---

## 3. Repository and code structure

1. Python 3.13 managed by `uv`. Add dependencies only with `uv add`, and commit `uv.lock`.
2. New code goes in `src/mdrs/`, `api/` or `web/`. Never put new domain logic in `src/vtf/`.
3. Interaction with vtf happens only through `src/mdrs/core/vtf_adapter.py`.
4. One responsibility per module. Files above about 400 lines should be split.
5. Type hints on every public function. `pyright` in basic mode must pass.
6. `ruff` formatting and linting must pass. Line length 100.
7. Docstrings on public functions: purpose, inputs, outputs, and which rule they enforce if any.
8. Pydantic models use `model_config = ConfigDict(extra="forbid", frozen=True)` where practical.
9. No global mutable state. Configuration is passed explicitly.
10. No network access in the factory except evaluation clients.
11. Do not read or write files outside the run directory and the repository.

---

## 4. Randomness and determinism

1. Never use the module-level `random` functions or `numpy.random` globals. Use `random.Random(seed)` or `numpy.random.Generator(numpy.random.PCG64(seed))` passed in explicitly.
2. Derive child seeds with a stable hash (for example SHA-256 of `f"{run_seed}:{base_index}:{purpose}"`). Never use Python's built-in `hash()`, which is salted per process.
3. Serialise JSON canonically: sorted keys, UTF-8, no trailing spaces, floats rounded to a fixed precision defined in `core/hashing.py`.
4. Iterate over sets and dicts only after sorting.
5. No timestamps, hostnames, usernames or absolute paths inside generated artifacts. Timestamps belong only in run logs.
6. Rendering determinism rules (all mandatory):
   - Pinned Playwright version in `uv.lock`; pinned Docker base image tag.
   - Fonts bundled in the repository; no web fonts, no CDNs.
   - Fixed viewport and `device_scale_factor` from `render.yaml`.
   - Animations disabled; caret hidden; scrollbars hidden.
   - All network requests aborted during rendering.
   - Wait for `document.fonts.ready` before screenshots.
7. Compare hashes only inside Docker. Local macOS or Windows renders may differ and are not evidence.

---

## 5. Rendering and HTML/SVG rules

1. Every element a question can depend on carries a unique, stable `data-id` (format in `design.md`).
2. Use inline SVG for diagrams. No canvas: canvas content is invisible to layout extraction.
3. No external resources of any kind in task HTML.
4. Colors come only from the palette in `render.yaml`. Status colors are fixed: OK, WARNING, FAILED, OFF.
5. Minimum sizes: text that a question depends on is at least 9 px; LEDs are at least 6 px; ports are at least 8 px; cable strokes are at least 1.5 px.
6. Minimum fairness geometry: cable crossings at 30 degrees or more; parallel cables at least 6 px apart; no cable passes under a label; end markers never sit on top of other elements.
7. Fictional names only for sites, vendors and devices. No logos.
8. Canvas long edge must not exceed the smallest provider limit in `models.yaml`.
9. Each template must ship with a `check_render` probe set and at least one mutation test.

---

## 6. Scene and question design rules

1. Every hero task must require the image. Information needed to answer must not appear in the question text.
2. Every answer must be unique and visible to a careful human at the rendered resolution.
3. Questions use plain English, name the exact answer format, and include one example answer that uses IDs that cannot occur in the scene (for example `R99-S01`).
4. Answer balance: no server id appears in more than 10% of hero answers; no answer-set size accounts for more than 40% of tasks; "empty offline set" is allowed but capped at 30%.
5. Tolerances for numeric answers are explicit and smaller than half the smallest visual step.
6. Degenerate scenes (no affected servers, or every server affected) are rejected at sampling time with a reason.
7. Distractor changes between t0 and t1 never touch status-bearing elements.
8. Contrast twins change exactly one scene fact and must change the answer. A twin edit that does not flip the answer is refused.

---

## 7. Validation rules

1. Every check listed in `architecture.md` section 9 runs on every candidate task. Skipping a check requires a decisions-log entry.
2. Three solvers must agree. Disagreement is a bug to investigate, not a task to drop silently. Log it, fix the cause, rebuild.
3. A new template is not done until it has: two independent solvers (three for hero), `check_render` probes, legibility rules, at least one mutation test, and an entry in `design.md`.
4. Mutation tests must cover at least: LED drawn in the wrong color; cable drawn to the wrong outlet; unplugged cable drawn as plugged; label removed, clipped or overlapped; rack mirrored without updating the layout record; distractor change touching a status element; contrast edit that does not flip the answer.
5. The blind human audit samples at least 30 reported tasks across all cells, mixed with tasks models got wrong, without reference answers visible to the auditor.

---

## 8. Evaluation rules

1. Same system prompt and question wording for every model. Image first, then text.
2. Temperature 0 where supported. Reasoning effort fixed per model and recorded.
3. Start with `max_tokens` of 64,000 where the provider allows it. Any `length` finish reason is flagged `truncated` and excluded from accuracy, then investigated.
4. Retries: exponential backoff on 429, 5xx and timeouts, at most 5 attempts. Final failures are `api_failure`, excluded from accuracy and reported separately.
5. Cache every reply keyed by `(model, condition, prompt_hash, image_hash, settings_hash)`. Never re-ask to obtain a better answer.
6. Record `run_config.json`: models, settings, prompts hash, git SHA, Docker image digest, dates, costs.
7. Never put provider keys in code, configs, images, logs or notebooks.
8. Parser changes after results exist require re-scoring every reply and a decisions-log entry.

---

## 9. Analysis and reporting rules

1. No decision is made on fewer than 10 seeds per cell. The final run uses at least 25 base scenes.
2. Every accuracy is reported with a 95% Wilson interval. Effects and compounding ratios use a cluster bootstrap by base scene (at least 2,000 resamples).
3. Report all cells for all models in one table, even if some look uninteresting.
4. State what "correct" means for each template in the report.
5. Report excluded replies (`api_failure`, `truncated`) counts per model.
6. Figures are generated from result files by code, never edited by hand.
7. Every number in the README, slides and video must be traceable to a file in `results/`.

---

## 10. Testing rules

1. CI must be green before merging to `main`.
2. Required suites:
   - **unit:** samplers, solvers, parsers, scoring, hashing;
   - **property:** solver agreement over random seeds, invariance across variants, canonical JSON round-trips;
   - **mutation:** see section 7;
   - **reproducibility:** regenerate `samples/` in Docker and compare fingerprints;
   - **e2e:** `mdrs fresh` with a mock model.
3. Every bug fix adds a test that fails before the fix.
4. Tests must not call real model APIs. Use the mock client and recorded fixtures.

---

## 11. Git workflow

1. `main` is always releasable. Work on branches named `<name>/<topic>`, for example `b/rack-rear-view`.
2. Small pull requests, one reviewer, squash merge.
3. Commit messages follow Conventional Commits: `feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`.
4. Commit generated `samples/`, `tasks/final/` and `results/final/` only through the documented commands.
5. Tag the submission commit `submission-2026-12-06`. Tag finale updates separately.
6. Never force-push to `main`.

---

## 12. Secrets and security

1. `.env` is git-ignored; `.env.example` lists variable names only.
2. Pass keys to Docker with `-e` or `--env-file` at run time.
3. API secrets live in the hosting platform's secret store.
4. The public API never returns provider keys, internal paths or stack traces.
5. Rate limit `/fresh` and `/human-answers`.

---

## 13. Web and database rules

1. Neon and R2 are populated only by `mdrs sync-db`. The API never writes tasks or results, only human answers.
2. Schema changes go through SQL files in `migrations/`, applied in order.
3. The static site must work with exported JSON if the API is down.
4. Human answers are anonymous and are reported separately from the blind audit.

---

## 14. Documentation rules

1. Update `memory.md` at the end of every work session: what changed, current state, next steps, open questions.
2. Record every non-trivial decision in the decisions log with timestamp, owner, options considered and reason.
3. Keep `design.md` in sync with templates, traps and dials.
4. README sections required: Problem statement, How the pipeline works, Judging criteria and evidence, Reported folders, Pilot results, Final results, Key findings, Hand check, Run in Docker, Reused components, Related work, Manual interventions, Limitations, Team contributions. Use organizer-mandated headings if provided.

---

## 15. Rules for AI coding agents

1. Read `docs/memory.md`, `docs/rules.md` and the current phase in `docs/phases.md` before making changes.
2. Work only on the task assigned for the current phase. Do not start later-phase work without being asked.
3. Never invent vtf APIs. Read the vtf source first and cite the file and function you rely on.
4. Do not modify `src/vtf/` unless explicitly asked. If you must, log it in `docs/REUSE.md`.
5. Keep diffs small and focused. Explain what changed and why.
6. Run `uv run ruff check`, `uv run pyright` and the relevant `pytest` suites before declaring a task done.
7. Never delete files, data or results without explicit confirmation.
8. Never call real model APIs in tests.
9. If a requirement is ambiguous, stop and ask, or record the assumption in `memory.md`.
10. At the end of a session, append a short entry to `memory.md`.

---

## 16. Definition of Done

A task or pull request is done when:

1. Code follows sections 3 to 5.
2. Unit, property and, where relevant, mutation tests exist and pass.
3. CI is green, including the Docker reproducibility job.
4. Documentation is updated (`design.md`, `memory.md`, README if user-facing).
5. For templates: solvers agree, `check_render` exists, mutation tests exist, sample tasks committed.
6. For evaluation changes: cache keys unchanged or migration documented; re-scoring done if needed.
7. A teammate has reviewed it.

---

## 17. Communication rules

1. Stand-ups at 10:00 and 21:00 IST.
2. Escalate any blocker after 30 minutes.
3. Announce before touching another person's module.
4. Decisions affecting reported results are made by the team lead and recorded before the run.
