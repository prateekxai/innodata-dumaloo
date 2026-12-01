# Phases: MDRS DataHall

Version 1.0, 1 December 2026. Owner: Team lead.

This document defines every implementation phase: objective, timebox, entry criteria, tasks by owner, outputs, tests, exit gate, contingencies and cut lines. Owners: **A** (lead: scene, solvers, validation, Docker, CI), **B** (rendering, traps, dials), **C** (evaluation, analysis, report), **D** (supporting templates, audit, README, slides, video, showcase). With 3 people, D's tasks move to C and the showcase becomes static only.

All times are IST.

---

## 0. Master timeline

| Phase | Name | Window | Gate |
|---|---|---|---|
| 0 | Setup and verification | 1 Dec 17:00 to 23:59 | G0: base verified, determinism proven, schema frozen |
| 1 | DataHall MVP and pilot | 2 Dec 09:00 to 22:00 | G1: fairness and difficulty gates passed, cost measured |
| 2 | Traps, validation, probes | 3 Dec 09:00 to 22:00 | G2: 8 variants, all checks and mutation tests green, final run pre-registered |
| 3 | Full evaluation and analysis | 4 Dec 08:00 to 22:00 | G3: all replies stored, analysis and report generated |
| 4 | Hardening, audit, showcase | 5 Dec 09:00 to 22:00 | G4: clean-clone reproduction, audit done, docs complete |
| 5 | Submission | 6 Dec 00:00 to 14:00 | G5: submission confirmed |
| 6 | Finale extension | After shortlist, until about 20 Dec | G6: finale demo ready |
| 7 | Post-hackathon (optional) | After the event | Open release |

### Dependency graph

```
P0 schema + vtf notes + determinism spike
   |
   +--> P1 sampler + solvers S1,S2 (A) --+
   +--> P1 templates + renderer (B) -----+--> P1 pilot (C) --> G1
   +--> P1 eval runner + clients (C) ----+
                                          |
                                          v
P2 trap C final + dials (B) ---+
P2 S3 solver + validators (A) -+--> P2 mutation suite + invariance --> G2 (pre-register final run)
P2 probes + text oracle (C) ---+
P2 S1 chart + S3 click (D) ----+
                                          |
                                          v
P3 final generation in Docker (A) --> P3 full eval (C) --> P3 analysis + report (C, D) --> G3
                                          |
                                          v
P4 audit (D) + clean-clone repro (A) + showcase (B) + video (D) --> G4 --> P5 submit --> G5
```

### Daily rhythm

- 10:00 stand-up (15 min): done, next, blockers.
- 21:00 stand-up (15 min): gate status, decisions to record.
- End of every session: update `memory.md`.
- Gate review at the time listed; the team lead records the outcome in the decisions log.

---

## Phase 0: Setup and verification

**Window:** 1 Dec 17:00 to 23:59 (about 7 hours)

**Objective:** a working, verified base: vtf runs, Playwright renders deterministically in Docker, model APIs are reachable, the scene schema is frozen, and rules and permissions are confirmed.

**Entry criteria:** team formed; the six docs saved in `docs/`.

### Tasks

| ID | Owner | Task | Output |
|---|---|---|---|
| P0-L1 | Lead | Get written permission from the Plot Twist owner; ask them to add an MIT license | Message or license commit link recorded in `memory.md` |
| P0-L2 | Lead | Email support@hack2skill.com about reuse with disclosure; confirm team size and deliverables on the Team Dashboard | Answers recorded in `memory.md` |
| P0-L3 | Lead | Fork the repo as `mdrs-datahall`; move vtf code under `src/vtf/`; move its four families to `src/vtf/legacy_families/`; create the `src/mdrs/` skeleton and `docs/` | Repository structure per `architecture.md` section 4 |
| P0-A1 | A | Run vtf end to end: `uv sync`, generate a small sample, run its pytest suite, build its Docker image | Pass or fail notes in `memory.md` |
| P0-A2 | A | Read vtf `core/family.py`, `validators/`, `evidence/`, `report.py`, `clients.py`, `cli.py`; write interface notes (function names, inputs, outputs, layout record format, task record format) | "vtf interface notes" section in `memory.md` |
| P0-A3 | A | Write Pydantic schemas: `SceneSpec`, `Variant`, `Task`, `LayoutRecord`, `ValidationResult`; canonical JSON and hashing helpers | `src/mdrs/core/schema.py`, `hashing.py`, round-trip tests |
| P0-A4 | A | Freeze schema v1.0 with team review | Decision D-0xx in `memory.md` |
| P0-B1 | B | Determinism spike: a static HTML page with inline SVG, bundled fonts, LEDs and text; render 3 times inside the pinned Playwright Docker image; compare SHA-256 | Spike script and result in `memory.md` |
| P0-B2 | B | Prototype `extract_layout.js` returning boxes, font sizes, colors and SVG polyline points | Working prototype on the spike page |
| P0-B3 | B | Choose and pin the Docker base tag; bundle fonts (Inter, JetBrains Mono; both under the SIL Open Font License) | `Dockerfile`, `render/assets/fonts/` |
| P0-C1 | C | List organizer-provided model APIs; make one image call per provider; record model strings, multi-image support, maximum image size, pricing | Draft `configs/models.yaml` |
| P0-C2 | C | Set up `.env.example` and local `.env`; verify the vtf clients run with our keys | Working clients |
| P0-D1 | D | Create README skeleton with all required headings (`rules.md` section 14); outline slides | `README.md` skeleton, slide outline |
| P0-D2 | D | Build the MDRS Next.js frontend as a static export to confirm it deploys on Cloudflare Pages (placeholder page) | Placeholder URL |

### Tests

- vtf's own test suite passes locally and in their Docker image.
- Determinism spike: 3 renders, identical hashes inside Docker.
- Schema round-trip: `SceneSpec` to canonical JSON to `SceneSpec` is identical; hash is stable across two processes.
- One successful image call per provider.

### Exit gate G0

- [ ] vtf runs end to end and its tests pass.
- [ ] Playwright renders are byte-identical across 3 runs in Docker.
- [ ] Layout extraction returns correct boxes on the spike page (checked by eye on an overlay).
- [ ] Schema v1.0 committed and frozen.
- [ ] At least 2 providers reachable with image input; image size limits recorded.
- [ ] Written permission recorded; Hack2skill question sent.
- [ ] `memory.md` updated with vtf interface notes.

### Contingencies

- **Determinism fails:** check fonts, scale factor, color profile flag, and network blocking. If still failing, render inside one long-lived browser and accept hash comparison only for PNGs re-encoded from raw pixels with fixed Pillow settings. Record the decision.
- **vtf does not run:** keep vtf only as a reference; implement needed utilities ourselves; record the decision.

---

## Phase 1: DataHall MVP and pilot

**Window:** 2 Dec 09:00 to 22:00

**Objective:** generate real hero tasks for the base cell and the all-on cell, compute answers with two solvers, evaluate on two models, and decide whether the design is fair and hard enough.

**Entry criteria:** G0 passed.

### Tasks

| ID | Owner | Task | Due |
|---|---|---|---|
| P1-A1 | A | `sampler.py`: UPS A and B, PDUs per feed, racks, servers with two PSUs, outlet assignment, hidden faults; dial levels L0 to L2 from `datahall.yaml` | 12:00 |
| P1-A2 | A | `timeline.py`: t0 and t1 states, exactly one failed PDU, distractor changes on non-status elements, event list | 13:00 |
| P1-A3 | A | Solver S1 (graph) and solver S2 (feed matrix); degenerate scene rejection; answer balance counters | 14:00 |
| P1-A4 | A | Property test: S1 equals S2 on 1,000 random seeds | 15:00 |
| P1-A5 | A | Checks: `schema`, `data_first`, `answer_not_in_question` | 16:00 |
| P1-B1 | B | Templates: `console`, `status_panel` (trap A off and on), `alarm_log` (trap B off and on), `snapshot`, composite layout | 13:00 |
| P1-B2 | B | Templates: `topology` (trap C off: clean tree; on: rough crossings plus mirrored order), `rack_view` (off: logical orientation; on: true rear) | 16:00 |
| P1-B3 | B | `browser.py` renderer and layout extraction integrated with the pipeline; `vtf_adapter` for layout records; vtf legibility check running | 17:00 |
| P1-C1 | C | Evaluation runner: `image` and `no_image` conditions, prompt builder, strict JSON parser, cache, retries, mock client, Gemini client | 15:00 |
| P1-C2 | C | Pilot run (see below) and pilot report | 20:00 |
| P1-D1 | D | Hero question text and answer format example per `design.md`; review wording with the team | 11:00 |
| P1-D2 | D | Human pilot: each teammate solves 5 base-cell and 5 all-on tasks blind, timed | 19:00 |
| P1-D3 | D | S1 chart template skeleton (data and truncated-axis rendering) | 21:00 |

### Pilot design

- 10 base scenes (seeds 0 to 9) at dial level L2.
- 2 cells: `A0B0C0` (base) and `A1B1C1` (all-on).
- 2 models from different labs, settings per `eval.yaml`.
- Conditions: `image` and `no_image`.
- Total: 40 calls per model plus 20 no-image calls.

### Tests

- Unit tests for sampler constraints (one failed PDU, no doubly unplugged servers, ID formats).
- Property test S1 equals S2 (1,000 seeds).
- Renderer smoke test: every template renders without missing `data-id` for `depends_on` elements.
- Parser tests on malformed replies (prose around JSON, trailing commas, wrong keys).

### Exit gate G1 (review at 22:00)

| Check | Pass condition |
|---|---|
| Fairness | Best model at least 80% on the base cell |
| Difficulty | At least one model at most 60% on the all-on cell |
| Humans | Teammates at least 90% on the base cell, at least 85% on the all-on cell |
| No-image floor | Near 0% exact match |
| Solvers | S1 equals S2 on 100% of 1,000 seeds |
| Cost | Cost per 100 calls measured for each model; full-run budget estimated and within credits |

### Contingency decision tree

1. **All-on cell too easy (above 60% for every model):** raise dials in this order and re-pilot on 10 seeds: `crossings` to L3, `led_px` to L3, `distractors` to L3, `racks` to L3. Each re-pilot takes about 1 hour.
2. **Base cell too hard (below 80%):** lower `racks` and `servers_per_rack` one level; check question wording; check legibility after resize.
3. **Humans below threshold:** the task is unfair. Fix legibility or geometry before anything else.
4. **Deadline for passing G1:** 3 Dec 12:00. If still failing, keep the factorial design but report probe-level tasks (P1 to P4) as the main tasks, and record the decision.

### Cut lines

S1 chart skeleton (P1-D3) may slip to Phase 2.

---

## Phase 2: Traps, validation, probes

**Window:** 3 Dec 09:00 to 22:00

**Objective:** complete the factorial design, the full validation suite including the drawing-based solver and mutation tests, the step probes, the text-only oracle and contrast twins, and two supporting templates. Pre-register the final run.

**Entry criteria:** G1 passed (or the fallback decision recorded).

### Tasks

| ID | Owner | Task | Due |
|---|---|---|---|
| P2-A1 | A | Solver S3 from the layout record (cable endpoints to outlet boxes, status colors from pixels) | 12:00 |
| P2-A2 | A | Validators: `render_matches_data`, `crossings`, `change_visibility`, `invariance`, `contrast`, `legibility_after_resize`, `answer_balance`, `determinism` | 16:00 |
| P2-A3 | A | Mutation test suite per `rules.md` section 7 | 18:00 |
| P2-A4 | A | `mdrs rebuild` and fingerprint comparison; CI `repro-docker` job | 20:00 |
| P2-B1 | B | Trap engine final: 8 variants in fixed order; trap C final with a crossing planner enforcing at least 30 degrees and 6 px spacing; mirrored order; true rear view | 13:00 |
| P2-B2 | B | Dials L0 to L4 in `datahall.yaml`; dial sweep generation mode | 15:00 |
| P2-B3 | B | Contrast twins (`perturb.py`): re-plug one cable or change which PDU fails; refuse edits that do not flip the answer | 17:00 |
| P2-B4 | B | Truth overlays (affected paths highlighted, unplugged cables circled) for audit and showcase | 20:00 |
| P2-C1 | C | `text_oracle.py` and the `text_only` condition | 12:00 |
| P2-C2 | C | Step probes P1 to P4 and the `contrast` condition | 15:00 |
| P2-C3 | C | Error taxonomy labelling; analysis skeleton: per-cell accuracy with Wilson intervals; dry run on mock replies | 20:00 |
| P2-D1 | D | S1 chart template complete: truncated-axis and honest twins, solvers, checks, mutation test | 15:00 |
| P2-D2 | D | S3 click template: acknowledge-button target from layout box, scoring by containment | 19:00 |
| P2-D3 | D | README sections: pipeline, validation table, reuse; slides v1 | 21:00 |
| P2-L1 | Lead | **Pre-register the final run** in the decisions log: models, settings, seeds, dial levels, conditions, task counts, inclusion rule, analysis plan | 22:00 |

### Tests

- Mutation suite: every listed mutation is caught by the intended check.
- Property tests: S1 equals S2 equals S3 on 1,000 seeds (S3 on a 200-seed subset if rendering time is too long; record which).
- Invariance test: for 50 scenes, all 8 variants share scene hash and answer.
- Reproducibility test in Docker: samples rebuild with identical fingerprints.
- e2e smoke test: `mdrs fresh --seed 4242 --model mock`.

### Exit gate G2 (review at 22:00)

- [ ] 25 base scenes x 8 variants generate with 0 accepted tasks failing any check.
- [ ] Rejection reasons logged; rejection rate below 50%.
- [ ] All mutation tests pass (every mutation caught).
- [ ] Three solvers agree on all tested seeds.
- [ ] Reproducibility job green in CI.
- [ ] Probes, text-only and contrast conditions work end to end on mock replies.
- [ ] S1 and S3 templates produce validated tasks.
- [ ] Final run pre-registered in `memory.md`.

### Cut lines (in order)

1. Truth overlays (P2-B4) move to Phase 4.
2. S3 click template (P2-D2) moves to Phase 3.
3. Contrast twins limited to the base and all-on cells.

Never cut: the S3 solver, mutation tests, invariance, or reproducibility.

---

## Phase 3: Full evaluation and analysis

**Window:** 4 Dec 08:00 to 22:00

**Objective:** generate the final task set inside Docker, evaluate all models under all conditions, and produce every analysis, figure and the report.

**Entry criteria:** G2 passed; final run pre-registered.

### Tasks

| ID | Owner | Task | Due |
|---|---|---|---|
| P3-A1 | A | Freeze generator version (`datahall-1.0.0`); generate the final hero set (pre-registered seeds) and supporting-template sets inside Docker; commit `tasks/final/` | 09:30 |
| P3-C1 | C | Full evaluation: all models x hero variants (image), probes on base and all-on, text-only, no-image, contrast, supporting templates | Start 09:30, finish by 17:00 |
| P3-C2 | C | Monitor failures: retries, provider fallbacks, truncation investigation; never re-ask completed replies | Continuous |
| P3-B1 | B | Dial sweep (budget permitting): 3 dials (`crossings`, `led_px`, `racks`) x 5 levels x 8 scenes on the all-on cell, for at least 2 models | 15:00 |
| P3-B2 | B | S2 counterfactual template and S4 action verification template (Could priority) | 16:00 |
| P3-C3 | C | Analysis: per-cell accuracy, main effects, compounding ratios with cluster bootstrap, GEE interaction model, step funnel, perception versus reasoning split, breaking points, error taxonomy | 20:00 |
| P3-D1 | D | Extend `report.html`: 8-cell heatmap per model, main-effect bars, compounding forest plot, funnel, breaking-point curves, example gallery | 21:00 |
| P3-D2 | D | README results tables auto-filled from result files; slides v2; video script | 22:00 |

### Tests

- Every reply stored with `finish_reason`, latency and cost.
- Excluded counts (`api_failure`, `truncated`) reported per model.
- Re-scoring from cache reproduces identical scores.
- Analysis unit tests on synthetic replies with known effects (for example, a simulated model with a known compounding pattern).

### Exit gate G3 (review at 22:00)

- [ ] 100% of planned calls have a stored reply or a recorded exclusion.
- [ ] Analysis outputs (`summary.json`, figures) generated by code from result files.
- [ ] `report.html` builds without errors and links every number to its source file.
- [ ] Headline findings drafted, with confidence intervals.

### Cut lines (in order)

1. S4 template, then S2 template.
2. Dial sweep reduced to 1 dial and 1 model.
3. Contrast condition limited to 1 model.

Never cut: the full hero factorial for all models, or text-only and no-image conditions.

---

## Phase 4: Hardening, audit, showcase

**Window:** 5 Dec 09:00 to 22:00

**Objective:** prove the work is valid and reproducible from scratch, complete the human audit, finish documentation, publish the showcase, and record the video.

**Entry criteria:** G3 passed.

### Tasks

| ID | Owner | Task | Due |
|---|---|---|---|
| P4-D1 | D | Blind human audit with `vtf audit` adapted to our tasks: at least 30 reported tasks across all cells, mixed with model-failed tasks; auditors answer first, then mark each reference valid, wrong or ambiguous | 13:00 |
| P4-D2 | D | `results/human/hand_check.md` and audit summary; human baseline numbers in report and README | 15:00 |
| P4-A1 | A | Clean-clone reproduction on a different machine or VM: clone, `docker build`, `mdrs rebuild`, compare hashes, run analysis from cached replies | 14:00 |
| P4-A2 | A | Time `mdrs fresh --seed N` end to end with 2 real models; fix bottlenecks | 16:00 |
| P4-A3 | A | Finalise `docs/REUSE.md`; README "Run in Docker", "Reused components", "Manual interventions" | 18:00 |
| P4-B1 | B | Static showcase on Cloudflare Pages: overview, explorer, task page, model profiles; images on R2 or bundled | 16:00 |
| P4-B2 | B | Optional: FastAPI on a container host and Neon for `/fresh` and "Beat the AI" (only if P4-B1 is done by 16:00) | 21:00 |
| P4-C1 | C | Final analysis polish; Limitations section; sanity check that every README and slide number traces to `results/` | 18:00 |
| P4-D3 | D | Final slides; record demo video draft (3 to 4 minutes) | 21:00 |
| P4-L1 | Lead | Full README review against the submission checklist (Phase 5) | 22:00 |

### Tests

- Clean-clone reproduction passes with identical hashes.
- CI fully green on `main`.
- Showcase links work from a phone and a laptop.
- Audit: 0 invalid reference answers. If any are found, fix the generator, rebuild affected tasks, re-run only affected evaluations, and document it.

### Exit gate G4 (review at 22:00)

- [ ] Clean-clone reproduction passes.
- [ ] Audit complete; 0 invalid references (or fixed and documented).
- [ ] README complete with all required sections.
- [ ] Slides final; video draft recorded.
- [ ] Showcase live (static at minimum).

### Cut lines (in order)

1. FastAPI and Neon live demo (keep static showcase).
2. "Beat the AI" page.
3. Mobile polish of the showcase.

---

## Phase 5: Submission

**Window:** 6 Dec 00:00 to 14:00

**Objective:** submit a complete, consistent package early.

### Schedule

| Time | Action | Owner |
|---|---|---|
| 08:00 | Final video edit and upload (unlisted link or as required) | D |
| 09:00 | Final README and slides proofread; check every link | D, Lead |
| 10:00 | **Code freeze**; tag `submission-2026-12-06`; CI green on the tag | Lead |
| 10:30 | Verify repository visibility, Docker instructions, showcase URL, video URL | A |
| 11:00 | Fill the submission form on the Hack2skill dashboard | Lead |
| 12:00 | Submit | Lead |
| 12:15 | Save a screenshot of the confirmation; record in `memory.md` | Lead |
| 14:00 | Hard internal deadline if anything slipped | All |

### Submission checklist

- [ ] Public repository; tag `submission-2026-12-06`.
- [ ] README: problem, pipeline, judging criteria with evidence table, reported folders, pilot results, final results, key findings, hand check, run in Docker, reused components, related work, manual interventions, limitations, team contributions.
- [ ] `tasks/final/` and `results/final/` committed with raw replies, `summary.json`, `run_config.json`.
- [ ] `report.html` in the repository and on the showcase.
- [ ] Docker instructions tested from a clean clone.
- [ ] Slides (organizer template if provided).
- [ ] Demo video link.
- [ ] Showcase URL.
- [ ] All six docs in `docs/` plus `REUSE.md`.

After submission, do not push to the tagged commit. Further work goes to a `finale` branch.

---

## Phase 6: Finale extension (if shortlisted)

**Window:** from the shortlist announcement until the Grand Finale in New Delhi (event window ends about 20 Dec; confirm exact dates).

**Objective:** strengthen findings and the live demo without breaking reproducibility of the submitted results.

### Tasks

| ID | Owner | Task |
|---|---|---|
| P6-B1 | B | Photo-mode trap using vtf photo mode with perspective-mapped layout records; factorial grows to 16 cells |
| P6-B2 | B | True multi-image presentation as an additional dial (composite versus separate images) |
| P6-C1 | C | More models (including newer releases); larger dial sweeps |
| P6-D1 | D | "Beat the AI" public page with Neon-backed human answers; larger human baseline |
| P6-A1 | A | Hardening of `/fresh` for a live on-stage demo; offline fallback with cached replies |
| P6-L1 | Lead | Pitch rehearsal (3 runs), Q&A preparation (validity, reuse, statistics), one-page handout |
| P6-B3 | B | Optional extensibility proof: a minimal second domain (railway control room or telecom NOC) on the same trap engine |

### Exit gate G6

- [ ] New results reproducible and clearly separated from submitted results.
- [ ] Live demo works online and offline.
- [ ] Pitch under the time limit with a tested backup video.

---

## Phase 7: Post-hackathon (optional)

- Open-source release with documentation for adding domains and traps.
- Technical blog post or short paper on compounding visual traps.
- RL environment export documented for agent training use.
- Thank-you and credit to Plot Twist in all public materials.

---

## Gate summary

| Gate | When | Decided by | Records |
|---|---|---|---|
| G0 | 1 Dec 23:59 | Lead | `memory.md` status and decisions |
| G1 | 2 Dec 22:00 | Lead with C | Pilot report, decision entry |
| G2 | 3 Dec 22:00 | Lead with A | Validation report, pre-registration entry |
| G3 | 4 Dec 22:00 | Lead with C | Summary, report |
| G4 | 5 Dec 22:00 | Lead | Audit, reproduction log |
| G5 | 6 Dec 12:15 | Lead | Confirmation screenshot |
| G6 | Before finale | Lead | Finale checklist |
