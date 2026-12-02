# Memory: MDRS DataHall

Living project memory for the team and AI coding agents. Read this first in every session. Update it at the end of every session. Newest entries at the top of each log.

---

## 0. Context for AI agents (read first)

- **Project:** MDRS DataHall, a Visual Task Factory for Innodata AI Hackathon 2026, Track 2 (Hack2skill, India edition).
- **What we build:** synthetic data center shift-handover consoles (HTML and SVG rendered by pinned Chromium), multi-step questions, answers computed from scene data and verified by three solvers, an evaluation of frontier models, and an answer-invariant factorial analysis of three visual traps.
- **Base code:** Plot Twist's `DavisAndn/visual-task-factory` (vtf), used with the owner's permission, vendored under `src/vtf/` at upstream commit `eda34629`. Our code is under `src/mdrs/`, `api/`, `web/`.
- **Rules:** `docs/rules.md`. Golden rules: no model in the answer path; data first; determinism; files are the source of truth; no hand edits; reject, never miscount; traps never change the scene.
- **Mode:** built in autonomous mode (`temp/AGENT_PROMPT.md`); keys and secrets are added by the human at the end (`HUMAN_TODO.md`, `RUNBOOK.md`).
- **Never** invent vtf APIs. Read the source and cite file and function (section 6).

---

## 1. Key facts

| Fact | Value |
|---|---|
| Submission deadline | 6 Dec 2026; internal target 12:00 IST, hard stop 14:00 IST |
| Code freeze | 6 Dec 10:00 IST |
| Finale | Grand Finale in New Delhi for shortlisted teams; event window ends 20 Dec 2026 |
| Prize pool | INR 10,00,000 (5,00,000 / 3,00,000 / 2,00,000) |
| Judging | Implementation and repeatability 25%; validity and validation evidence 25%; meaningful variation 20%; original approach and engineering judgement 15%; practical impact and communication 15% |
| Allowed tools | Any language, Claude Code, provided model APIs |
| Organizer contact | support@hack2skill.com |
| Event page | https://hack2skill.com/event/innodata |
| Base repository | https://github.com/DavisAndn/visual-task-factory (vendored at `eda34629`) |
| Our repository | https://github.com/prateekxai/innodata-dumaloo (private until submission; see D-013) |
| Showcase | (URL to be added after deployment, HUMAN_TODO.md step 5) |
| Pinned stack | Playwright 1.65.2 / Chromium 159.0.8154.6; image `mcr.microsoft.com/playwright/python:v1.65.2-noble@sha256:38dd67fc...`; uv 0.13.7; Python 3.13.18; Tesseract 5.3.4 |

---

## 2. Current status

**As of:** 2 Dec 2026. **Phase:** Phases 0-4 built offline in autonomous mode; everything that needs keys is DEFERRED TO RUNBOOK.

Evidence snapshot: simulated final run 650 tasks, 0 rejected (400 hero/probe candidates, 25 per cell; 50 contrast twins; 200 supporting); `mdrs rebuild --tasks samples/ci` identical in Docker, on the host and from a clean clone (`scripts/repro_clean_clone.sh`), and in GitHub's `repro-docker` job; local tests 68 passed (37 unit, 9 property, 5 API, 16 mutation, 1 e2e) plus vtf's 65. Estimated real-run cost (prices TO VERIFY): pilot $2.88 per configuration (1-9), final $98.13 (4 models x 700 jobs), sweep $11.52; about $113 typical, $136 worst case.

| Phase | Status | Gate |
|---|---|---|
| 0 Setup | Done (offline parts) | G0 self-evaluated below |
| 1 MVP and pilot | Built; pilot DEFERRED TO RUNBOOK (`mdrs pilot --yes`) | G1 offline criteria pass |
| 2 Traps and validation | Done | G2 self-evaluated below |
| 3 Full evaluation | Built and run with simulated models; real run DEFERRED TO RUNBOOK | G3 offline criteria pass |
| 4 Hardening | Built (audit tooling, repro script, API, web); human audit and deployment DEFERRED | G4 offline criteria |
| 5 Submission | `scripts/submission_check.sh` and HUMAN_TODO.md ready | G5 human |
| 6 Finale | Flags off by default (photo trap, multi-image dial, offline demo) | G6 later |

### Phase 0 checklist

- [x] P0-L1 written permission: **not required** (the base repository's owner allowed its use; AGENT_PROMPT 0.5). Attribution kept (src/vtf, docs/REUSE.md, README).
- [ ] P0-L2 Hack2skill reuse question sent; dashboard deliverables and team size confirmed (human: HUMAN_TODO.md step 6-7; draft email included)
- [x] P0-L3 repository and restructure (`src/vtf`, `src/mdrs`, `docs`) (D-013, D-014, D-015)
- [x] P0-A1 vtf runs end to end; its 65 tests pass (1 OCR test skipped locally without Tesseract; runs in Docker/CI)
- [x] P0-A2 vtf interface notes written (section 6)
- [x] P0-A3 schemas and hashing helpers (`src/mdrs/core/schema.py`, `hashing.py`, `seeds.py`, tests)
- [x] P0-A4 schema v1.0 frozen (D-027)
- [x] P0-B1 determinism spike passed in Docker (3 identical renders) and host == Docker pixels and PNG bytes (D-022)
- [x] P0-B2 layout extraction (`extract_layout.js`, overlay checked by eye)
- [x] P0-B3 Docker base tag pinned by tag and digest; fonts bundled (Inter 4.1, JetBrains Mono 2.304, OFL)
- [ ] P0-C1 provider access, model strings, image limits, pricing: DEFERRED TO RUNBOOK (`mdrs doctor`), all marked TO VERIFY in `configs/models.yaml`
- [ ] P0-C2 keys configured; clients working: DEFERRED TO RUNBOOK (clients built and tested offline with mock and sim models)
- [x] P0-D1 README skeleton with required headings; slide outline (`docs/slides.md`)
- [x] P0-D2 static frontend builds as a static export (`web/`); deployment DEFERRED (human)

### Phase 1 checklist

- [x] P1-A1 sampler, P1-A2 timeline, P1-A3 S1 and S2 solvers, degenerate rejection, P1-A4 S1 == S2 on 1,000 seeds, P1-A5 schema/data_first/answer_not_in_question
- [x] P1-B1 console, status panel (trap A), alarm log (trap B), snapshots, composite; P1-B2 topology and rack views (trap C); P1-B3 renderer + layout + vtf adapter, vtf grounding running
- [x] P1-C1 evaluation runner, parser, cache, retries, mock, sim, Anthropic/OpenAI/OpenAI-compatible/Gemini clients
- [ ] P1-C2 pilot run: DEFERRED TO RUNBOOK (`mdrs pilot --yes`); run with simulated models (selects L2 by the rule)
- [x] P1-D1 hero question text; [ ] P1-D2 human pilot (human, HUMAN_TODO.md); [x] P1-D3 S1 chart

### Phase 2 checklist

- [x] P2-A1 S3 solver; P2-A2 all validators; P2-A3 mutation suite; P2-A4 `mdrs rebuild` and the CI `repro-docker` job
- [x] P2-B1 trap engine with crossing planner; P2-B2 dials L0-L4 and sweep mode; P2-B3 contrast twins; P2-B4 truth overlays
- [x] P2-C1 text oracle; P2-C2 probes P1-P4 and contrast condition; P2-C3 error taxonomy and analysis
- [x] P2-D1 S1 chart; P2-D2 S3 click; P2-D3 README sections
- [x] P2-L1 pre-registration (section 3)

### Phase 3-4 checklists

- [x] P3-B2 S2 counterfactual and S4 action verification templates
- [x] P3-C3 analysis (Wilson, cluster bootstrap, compounding, GEE, funnel, perception split, breaking points, errors) and the effect-recovery test
- [x] P3-D1 report.html (watermarked SIMULATED until real results); P3-D2 `mdrs readme --fill`
- [ ] P3-A1/P3-C1 final generation and evaluation with real models: DEFERRED TO RUNBOOK (`mdrs final-run --yes`)
- [x] P4-D1 audit tooling (page + import + hand_check.md); [ ] the audit itself (human)
- [x] P4-A1 clean-clone reproduction script (`scripts/repro_clean_clone.sh`); P4-A3 REUSE.md and README sections
- [x] P4-B1 web showcase (static export, works on exported JSON); P4-B2 FastAPI app, migrations, R2 client, tests; deployment DEFERRED (human)


### Gate self-evaluation (autonomous mode, AGENT_PROMPT 0.2)

**G0 (setup)**
- PASS vtf runs and its tests pass: 65 passed, 1 skipped locally (OCR needs Tesseract); CI job `vtf-tests` runs them with Tesseract.
- PASS Playwright renders byte-identical across 3 runs in Docker (`mdrs.render.spike`, PNG sha256:1238a71b... identical; host == Docker).
- PASS layout extraction checked by eye on the overlay (`out/spike/spike-overlay.png`), boxes and polyline points correct.
- PASS schema v1.0 committed and frozen (D-027).
- DEFERRED TO RUNBOOK at least 2 providers reachable with image input: `mdrs doctor`.
- PASS (adjusted) written permission: not required (owner allowed use); DEFERRED (human) Hack2skill email: HUMAN_TODO.md step 11.
- PASS vtf interface notes (section 6).

**G1 (MVP and pilot)**
- DEFERRED TO RUNBOOK fairness (best model >= 80% base) and difficulty (some model <= 60% all-on): enforced automatically by `mdrs pilot --yes` (calibration rule, D-019). Simulated pilot selects L2 by the rule.
- DEFERRED (human) humans >= 90% base, >= 85% all-on: `make audit` then `make audit-import`.
- DEFERRED TO RUNBOOK no-image floor near 0%: measured by `mdrs pilot` (no_image condition); sim no-image accuracy 0%.
- PASS S1 == S2 on 1,000 seeds (`tests/property/test_solver_agreement.py`, Hypothesis, plus 200 what-if failures).
- DEFERRED TO RUNBOOK cost per 100 calls: `mdrs pilot` prints estimates; `run_config.json` records spend.
- PASS renderer smoke tests (no missing data-id for depends_on: legibility check `missing`), parser tests on malformed replies.

**G2 (traps, validation, probes)**
- PASS 25 base scenes x 8 variants generate with 0 accepted tasks failing any check (simulated final run, after D-037).
- PASS rejection reasons logged (`rejected.jsonl`, `validation_report.json`); rejection rate below 50%.
- PASS every mutation caught (`tests/mutation`, 16 tests).
- PASS three solvers agree on all tested seeds (S3 on rendered seeds at L0/L2/L4 and every accepted task).
- PASS reproducibility: `mdrs rebuild --tasks samples/ci` identical in Docker and on the host; CI job `repro-docker`.
- PASS probes, text-only and contrast conditions end to end on mock and sim replies.
- PASS S1 and S3 templates (and S2, S4) produce validated tasks.
- PASS final run pre-registered (D-019).

**G3 (full evaluation and analysis)**
- DEFERRED TO RUNBOOK 100% of planned calls stored or excluded: `mdrs final-run --yes` (resumes from cache); PASS on the simulated run.
- PASS analysis outputs generated by code from result files (`mdrs analyze`, effect-recovery test).
- PASS report.html builds and names its source files; watermarked SIMULATED.
- DEFERRED TO RUNBOOK headline findings with CIs from real data (`mdrs report`, `mdrs readme --fill`).

**G4 (hardening)**
- PASS clean-clone reproduction script (`scripts/repro_clean_clone.sh`) run on a fresh clone.
- DEFERRED (human) audit complete with 0 invalid references.
- PASS README complete with all required sections (real-result numbers filled by `mdrs readme --fill`).
- DEFERRED (human) slides final, video recorded (`docs/slides.md`, `docs/video_script.md`).
- PASS (offline) showcase builds as a static export; DEFERRED (human) deployment.

---

## 3. Decisions log

Format: ID, timestamp (IST), decision, options considered, reason, owner. Entries D-013 onward were made autonomously (AGENT_PROMPT 0.1) and are listed newest first.

| ID | Time | Decision | Options considered | Reason | Owner |
|---|---|---|---|---|---|
| D-040 | 2 Dec 08:20 | `ocr_readback` fails a task only when fewer than 90% of its labels read back; every miss is listed in the task's reason | Fail on any single miss | vtf treats OCR as evidence, keeping misses for human review; with about 40 labels per hero task, a rare engine slip (Tesseract reads "R09" as "ROO") would reject most tasks for the OCR engine's weakness, not illegibility | agent |
| D-039 | 2 Dec 08:15 | ID labels in the topology and rack views use Inter semibold instead of JetBrains Mono (same sizes) | Keep JetBrains Mono; larger text | In the pinned image Tesseract read 8 of 12 JetBrains Mono IDs at 9-10 px and 11 of 12 in Inter; sizes are bounded by the 2U server pitch | agent |
| D-038 | 2 Dec 08:00 | OCR read-back folds "$" and "§" to "S" before vtf's `matches` (in our adapter; vtf unchanged) | Change the label font; edit vtf | Tesseract 5.3.4 reads 9 px JetBrains Mono "S25" as "$25"; a known OCR confusable, not a legibility fault. Found in Docker before any real run | agent |
| D-037 | 2 Dec 07:40 | The dedup check hashes the topology and rack panels (y 356-976) with vtf's dhash, not the whole image | Whole image (vtf default); scene-JSON dedup | Every console shares one panel skeleton: whole-image hashes put different scenes at distance 7 and rejected 24 valid tasks in the simulated final run; the content region separates all 300 pairs (minimum 14 > 8). Found before any real run | agent |
| D-036 | 2 Dec 07:10 | Root folders `validate/` and `eval/` hold thin entry points into `src/mdrs` | Move code there | The organizers' format checker (NYC edition) expects them at the root; the code stays in one package | agent |
| D-035 | 2 Dec 07:15 | `mdrs rebuild` reports identical when every artifact fingerprint matches (scene, PNG bytes, pixels, layout, question, answer); byte equality of tasks.jsonl is reported separately | Require identical tasks.jsonl | tasks.jsonl also stores validation statuses that depend on the environment (OCR is skipped without Tesseract) | agent |
| D-034 | 2 Dec 07:10 | OpenRouter added as a provider (`provider: openrouter`, OPENROUTER_API_KEY); the Docker commands pass `-e OPENROUTER_API_KEY` | Only direct providers | The NYC organizers supplied model access through OpenRouter; the India edition may do the same | agent |
| D-033 | 2 Dec 05:00 | Text-only oracle omits outlet numbers | Include them | design.md 10: exactly the information visible in the image; outlets carry no printed numbers | agent |
| D-032 | 2 Dec 04:55 | Supporting templates use the console's 1560 x 1100 canvas and renderer; S1 endpoint values sit on 5% gridlines; S3 names the failed device | Separate canvas sizes | One pinned renderer configuration; S1 tolerance (0.05) is then smaller than half a grid step | agent |
| D-031 | 2 Dec 03:40 | LED well darkened to #15181C | Keep #2B2F36 | FAILED red on #2B2F36 is 2.95:1, under the 3:1 LED floor; every state is >= 3.8:1 now | agent |
| D-030 | 2 Dec 03:30 | Chromium memory-saving flags (one renderer process, no extensions or background networking) and one retry on a fresh browser after a render timeout | None | The build laptop runs out of memory; the flags do not change pixels (host and Docker hashes still match) | agent |
| D-029 | 2 Dec 03:20 | Probe P2 example is {"state": "OFF"} with the allowed values listed; P3 asks for "servers in the racks served by <device>" | {"state": "OK"}; "servers that draw power from" | rules.md 6.3: example values must not occur (no device is OFF); "draw power" is ambiguous for unplugged cables, the rack wording isolates the topology step | agent |
| D-028 | 2 Dec 05:20 | Flat submission view: hero answers exported as answer_type `sequence` [offline, at_risk] (native object kept in `answer_object`); native records in `tasks_full.jsonl` | `label` with a JSON string | The NYC checker accepts only number/integer/label/multiple_choice/sequence; a pair of sets is closest to a sequence; sanity check only | agent |
| D-027 | 2 Dec 04:40 | Schema v1.0 frozen (Score.excluded gained `refusal` and `fallback` before the freeze) | Freeze earlier | Refusals and fallback-served replies must never count as wrong answers | agent |
| D-026 | 2 Dec 03:10 | Parser: last valid JSON object; code fences and prose allowed; trailing commas and smart quotes repaired and recorded as `lenient`; anything else `format_error` | Strict only; free-text fallback | Format slips are not visual failures, but repairs stay visible; frozen before any real reply exists (rules.md 8.8) | agent |
| D-025 | 2 Dec 03:30 | Anthropic client: no `temperature` (current Claude models return 400), `output_config.effort` = high set explicitly (Opus 5.5 defaults to medium), streaming for max_tokens 64,000, server-side refusal fallbacks on with fallback-served replies excluded and reported | Send temperature 0; no fallbacks | Claude API reference for these model ids; a fallback model's answer must never be scored as the requested model's | agent |
| D-024 | 2 Dec 02:00 | Topology rows 164 px apart; crossing planner plans both feeds jointly; the drawn crossing count is recorded (L4 draws 32 for a target of 30: 2-rack groups give crossings in multiples of 4) | Plan feeds separately; 111-131 px gaps | At smaller gaps the longest opposite edges cross under 30 degrees; joint planning reaches the targets at L1-L3 exactly | agent |
| D-023 | 2 Dec 02:40 | change_visibility tolerates up to 4 strongly differing pixels on an unchanged tile (anti-aliasing of identical shapes at different x) and requires >= 12 on the changed tile | Exact equality | Skia edge coverage differs slightly by position; a real change differs in dozens of pixels | agent |
| D-022 | 2 Dec 04:30 | PNG files encoded by our own encoder with Python's zlib (Up filter, no metadata) | Pillow's PNG writer | Pillow linked zlib-ng on the host and classic zlib in Docker: same pixels, different bytes. Now host and Docker PNG bytes are identical | agent |
| D-021 | 2 Dec 02:30 | Determinism check re-renders the base cell of every scene by default (`--determinism-share 0.125`); the final run re-renders every variant (1.0). OCR read-back is `skip` where Tesseract is absent (it runs in Docker and CI) | Always 1.0 | Halves development render time on an 8 GB laptop; the reported set gets the full check; CI regenerates samples and compares fingerprints | agent |
| D-020 | 2 Dec 01:30 | Rack strips carry only the feed letter (A/B), not the PDU id; rack views show cabling only (no PSU LEDs); status panels show inlet and switch readings but no PDU load | Label strips with PDU ids; PSU LEDs; PDU loads | Each alternative would let a model skip the topology step or read the failure without the state cue | agent |
| D-019 | 2 Dec 06:00 | **Pre-registration of the pilot, calibration rule and final run** (text below) | Decide after the pilot | rules.md 1.8 | agent |
| D-018 | 2 Dec 05:40 | Answer balance: the 10% per-id cap applies to offline sets; at-risk sets are reported, not capped; offline counts follow fixed seed patterns (1,2,0,1,2 for up to 2 offline; 1,2,3,0 for up to 3) | Cap at-risk ids; sample freely | Every server of the failed PDU's racks is at risk, so at-risk ids recur by construction; the patterns give 20/40/40% on seeds 0-9 and 100-124 (rules.md 6.4) | agent |
| D-017 | 2 Dec 01:20 | hidden_faults >= 2 at every level (design: L0 0, L1 1) | Keep design values | With 0-1 hidden faults offline sizes can only be 0-1, and rules.md 6.4 cannot hold | agent |
| D-016 | 2 Dec 01:30 | Dial levels: racks 4, 6, 8, 10, 12 and servers_per_rack 4, 6, 8, 10, 12 (design: up to 20 racks and 40 servers); at-risk sets are 4-27 servers (design: 2-12) | Design table | 16+ racks leave about 9 px per server body in the 780 px rack panel; each PDU has 24 outlets; a PDU serving >= 2 racks puts every server there at risk | agent |
| D-015 | 1 Dec 16:45 | vtf tests moved to tests/vtf and configs to configs/vtf (three path fixes, logged in docs/REUSE.md) | Leave them at the root | Clear reuse boundary; vtf tests stay green | agent |
| D-014 | 1 Dec 16:45 | vtf's four original families stay registered in src/vtf/families and are never used by mdrs (not moved to legacy_families) | Move to src/vtf/legacy_families | Least change keeps vtf's 65 tests green (AGENT_PROMPT 2.1 allows either); no vtf family result is reported | agent |
| D-013 | 1 Dec 16:40 | Repository: the user's private `prateekxai/innodata-dumaloo` instead of a fork named `mdrs-datahall`; vtf vendored at `eda34629` without its git history | gh fork | The user created the repository; vtf's history carries 166 MB of samples and video we do not need; provenance is in docs/REUSE.md | agent |
| D-012 | 1 Dec 16:05 | All docs and task text in English | Hindi, English | Judges and AI agents read the repository; task text must be English | Lead |
| D-011 | 1 Dec 16:00 | vtf's four original families are excluded from reported results (location: D-014) | Keep, remove, move | Avoid confusion about whose results are reported | Lead |
| D-010 | 1 Dec 16:00 | Files are the source of truth; Neon and R2 are mirrors populated by `mdrs sync-db` | DB-first, files-first | Judges rerun offline in Docker | Lead |
| D-009 | 1 Dec 16:00 | Pilot gates: base cell at least 80% (best model); all-on at most 60% (at least one model); humans at least 90% base, at least 85% all-on | Other thresholds | Ensures fairness and that traps cause failures | Lead |
| D-008 | 1 Dec 16:00 | "At risk" includes every server on exactly one live feed at 16:00, including pre-existing unplugged cables | Only failure-caused | Realistic handover semantics; forces scanning all racks | A |
| D-007 | 1 Dec 15:20 | Core design: 3 answer-invariant traps (state cue, change evidence, topology and orientation), 8 variants per base scene | Separate modules per idea | Isolates perception; measures compounding; one coherent system | Lead |
| D-006 | 1 Dec 15:56 | Stack: Python 3.13 factory with Playwright in Docker; FastAPI backend; Neon; Cloudflare Pages; R2. No Cloudflare Workers in the factory path | Node with Workers | Workers cannot run pinned Chromium, Tesseract, OpenCV or statsmodels; vtf is Python | Lead |
| D-005 | 1 Dec 15:56 | Default presentation: one composite image with t0 and t1 snapshots | Separate images | Works with vtf's single-image pipeline and every provider; separate images become a finale dial | B |
| D-004 | 1 Dec 15:56 | Render with HTML and SVG through Playwright, not matplotlib | matplotlib (vtf default) | Realistic consoles; browser-reported geometry as answer key; layout adapter keeps vtf checks usable | B |
| D-003 | 1 Dec 15:47 | Build on vtf with the owner's permission, with full disclosure | Write from scratch | Saves time on pipeline, validators, OCR, audit, report, CI | Lead |
| D-002 | 1 Dec 15:27 | Domain: data center (DCIM console, power redundancy, rack rear views) | Power plant, railway, telecom | More complex (redundancy, hidden faults, natural mirror views); close to Innodata's agentic evaluation work | Lead |
| D-001 | 1 Dec 15:00 | Track 2: Visual Task Factory | Track 1 | Team interest and stronger differentiation opportunity | Lead |

### Pre-registration of the pilot and the final run (D-019, written before any real model call)

**Pilot** (`mdrs pilot --yes`): base seeds 0-9; cells A0B0C0 and A1B1C1; the first two enabled models in `configs/models.yaml` from different labs; conditions `image` and `no_image`; starting at dial level L2.

**Calibration rule** (applied automatically by `mdrs pilot`, code in `src/mdrs/runbook/pilot.py`):
1. From L2, walk the escalation path one dial at a time in this order: crossings, led_px, distractors, racks (racks moves servers_per_rack with it) to L3, then the same to L4. Choose the first configuration where (a) the best model scores >= 80% on the base cell and (b) at least one model scores <= 60% on the all-on cell.
2. If the base cell is below 80% at L2, step down to L1, then L0, with the same two conditions.
3. If no configuration satisfies both, select the one that maximises (best base accuracy - lowest all-on accuracy) subject to base >= 80%, recorded as a documented deviation.
4. The selection is written to `configs/final_run.yaml` and a `D-PILOT` row is appended to this log automatically.

**Final run** (`mdrs final-run --yes`), at the selected configuration, for every enabled model:
- hero: base seeds 100-124 (25 scenes) x 8 variants, every variant re-rendered for the determinism check;
- probes P1-P4 on A0B0C0 and A1B1C1;
- text-only and no-image conditions on the 25 base scenes (A0B0C0 hero tasks);
- contrast twins on A0B0C0 and A1B1C1;
- supporting templates S1-S4 with 40 tasks each (S1: 20 charts x honest/truncated);
- dial sweep: crossings, led_px, racks x L0-L4 x 8 scenes (seeds 200-207) on A1B1C1 for the first two models, only if its cost estimate keeps the run within `MDRS_MAX_COST_USD`.

**Settings:** system prompt and question wording as in `configs/eval.yaml`; image before text; max_tokens 64,000; temperature 0 only where a model accepts it (null for current Claude models); effort `high` where supported; retries 5 with exponential backoff; one cached reply per (model, condition, prompt hash, image hash, settings hash).

**Inclusion rule:** every accepted task in these sets is reported; no reselection after results. Truncated replies, API failures, refusals and fallback-served replies are excluded from accuracy and reported per model.

**Analysis plan:** per-cell accuracy with 95% Wilson intervals; main effects and compounding ratios CR(S) = a_pred(S) / a_obs(S) with a cluster bootstrap by base scene (2,000 resamples); GEE logistic regression correct ~ A*B*C with exchangeable correlation within scene; step funnel; perception versus reasoning (text-only vs image); breaking points at 80%; error taxonomy (design.md 12). The analysis code is validated by the effect-recovery test before any real data exists.

---

## 4. Assumptions to verify

| ID | Assumption | Owner | Status | Verify by |
|---|---|---|---|---|
| AS-1 | vtf has a Family protocol with `sample_scene`, `render`, templates (`instantiate`, `solve`), `facets`, optional `perturb` and `check_render` | A | **Confirmed** (`src/vtf/core/family.py`: `Family`, `Template`; `check_render` and `perturb` are optional attributes looked up with getattr in `core/pipeline.py::run` and `core/contrast.py`) | done |
| AS-2 | vtf layout record format can be produced from our DOM layout through an adapter | A, B | **Confirmed** (`src/mdrs/core/vtf_adapter.py::manifest_from_layout` -> `vtf.core.schema.LayoutManifest`; vtf `GroundingGate` runs on every task) | done |
| AS-3 | vtf audit, OCR and report modules work on our task records with small adapters | A | **Partly**: OCR (`read_label`), grounding, dedup (`dhash`), `wilson` and photo mode (`photograph`) are reused unchanged through the adapter; vtf's audit page and report assume single-value answer types, so our audit page and report are our own (adapted from vtf's design) | done |
| AS-4 | Each provider's maximum image size and multi-image support | C | Open: `mdrs doctor` verifies multi-image and acceptance of the 1560 x 1100 image; long-edge limits come from provider docs (TO VERIFY in models.yaml) | runbook |
| AS-5 | Reuse with disclosure is acceptable to organizers | Lead | Open (email draft in HUMAN_TODO.md) | human |
| AS-6 | Submission deliverables (repository, deck, video, others) per dashboard | Lead | Open | human |
| AS-7 | Team size allowed | Lead | Open | human |
| AS-8 | Credits cover the final run | C | Open: `mdrs final-run` prints the estimate; MDRS_MAX_COST_USD caps spending | runbook |

---

## 5. Research notes used for calibration

- **Plot Twist (vtf):** clean charts saturated (all Claude models answered every clean chart). Cable tracing breaks around 24 to 32 cables. Dense counting breaks around 300 to 515 points. Photographed fine scales (syringes) drop sharply. Blind (no-image) accuracy 0% to 14% on open-ended questions.
- **Alex-Epstein (NYC):** models follow discrete wires well but fail tracing paths through dense, similar curves. Circuits, Gantt charts, ECG strips and calendars were too easy. Use 10 seeds per decision; 3 is noise. Raise `max_tokens` (16k truncated replies; they used 64k). Few-shot examples did not help.
- **rona346:** separate rate limits, routing and token exhaustion from real visual failures.
- **Innodata blog (Sept 2026):** generator over benchmark; failure modes as dials; perception and reasoning fail independently; models select plausible distractors when they misperceive details.
- **VLMBias (ICLR 2026):** models answer from priors on counterfactual images (about 17% average counting accuracy); background removal nearly doubles accuracy.
- **BlindTest (ACCV 2024):** low-level perception failures on overlapping primitives and path counting.

---

## 6. vtf interface notes

Read from `src/vtf` (upstream `eda34629`). Everything mdrs uses goes through `src/mdrs/core/vtf_adapter.py`.

- **Family protocol** (`core/family.py`): `Family.name`, `defaults`, `templates`, `sample_scene(rng, cfg)`, `scene_from_dict`, `render(scene) -> (PIL.Image, LayoutManifest)`, `facets(scene_dict)`; `Template.id/skill/weight`, `applies(scene)`, `instantiate(scene, layout, rng) -> Question | None`, `solve(scene, params, layout) -> Solution`. Optional family attributes looked up with getattr: `check_render(scene, image, layout) -> GateResult` (`core/pipeline.py::run`), `perturb` (`core/contrast.py::_pair_for`), `validation` overrides and `questions_per_scene` (`core/config.py::load_config`). `Question(template, skill, text, params, depends_on)`; `Solution(answer, trace, margins)`; `Candidate(scene, layout, question, solution, image_key, image_hash)`.
- **Task record** (`core/schema.py::Task`): id, family, seed, image (one path), scene_hash, pixel_hash, template, skill, question, answer (`Answer(value, type in integer|number|label|yes_no|set|time, tolerance, unit, options)`), params, depends_on, trace, validation (`dict[str, GateResult(status, code, reason, boxes)]`), scene, optional capture. No set-pair answers: our hero tasks are mapped to vtf `set` answers in the adapter (`_vtf_answer`) only for the grounding gate.
- **Layout record** (`core/schema.py::LayoutManifest`): width, height, `items: list[LayoutItem(element_id, kind in text|mark|occluder, bbox=BBox(x0, y0, x1, y1), text, font_px, rotation, quad)]`, meta (`value_axis`, `value_labels`, `min_feature_px`, `probes`); `find(ref)` supports a trailing `*`. Our `LayoutElement` (x, y, w, h boxes, kinds) converts with `vtf_adapter.item_for`.
- **Validators**: `validators/grounding.py::GroundingGate(min_font_px, min_mark_px, overlap_tol_px, clean_text).check(Candidate)` (missing, clipped, too_small, text_overlap, label_on_mark, occluded, answer_not_visible, cluttered_image; SAT overlap `overlap_px`); `validators/ambiguity.py::AmbiguityGate` (margins, `min_feature_px`, tolerance share); `validators/dedup.py::dhash(image)` and `DedupGate(max_hamming)`; `validators/models.py` (blind baseline and solvability gates, `score_response`, `Reply`, `ModelClient` protocol).
- **Evidence**: `evidence/ocr.py::read_label(image, item) -> (text, attempt, crop)` (Tesseract `--psm 7`, threshold then grayscale retry, confusable folding), `run_ocr(run_dir)`; `evidence/models.py::run_model_checks` (image and blind per task, contrast pairs, photo twins, `CachedClient` cache key = sha256(signature, prompt, image bytes)); `evidence/audit.py::build_audit`, `import_audit`, `wilson(k, n)`.
- **Clients** (`clients.py`): `ClaudeClient` (Messages API, `output_config.effort`, server-side fallback beta), `ChatCompletionsClient` (OpenAI and OpenAI-compatible such as Cerebras), `CachedClient`, `cost_usd` with a PRICES table. mdrs adapts their patterns in `src/mdrs/evaluation/clients.py` (configurable system prompt, 64k max_tokens with streaming, finish-reason mapping, Gemini).
- **Photo mode** (`core/capture.py`): `sample_capture(rng, cfg)`, `photograph(image, layout, capture) -> (photo, mapped LayoutManifest)` (perspective homography applied to the layout, then glare, shade, blur, noise, JPEG). Used by the finale photo trap behind a flag.
- **Report** (`report.py::write_report/rebuild_report`): vtf's single-family HTML report; mdrs writes its own factorial report (`src/mdrs/report/`).
- **CLI** (`cli.py`, typer): `vtf generate|models|pairs|photos|ocr|audit|compare|report|rebuild`; still installed as `vtf` for the vendored tests.
- **CI** (`.github/workflows/ci.yml` upstream): pytest, regenerate samples and `vtf compare`, OCR, Docker build and run. mdrs CI follows the same pattern with its own jobs.

---

## 7. Commands quick reference

```bash
# setup
uv sync
uv run playwright install chromium --only-shell
cp .env.example .env   # keys are added by the human at the end

# factory (offline)
uv run mdrs generate --seeds 0-24 --level L2 --out out/run1          # 8-variant factorial + probes
uv run mdrs generate --seeds 0-24 --contrast base,allon --supporting 40 --out out/run1
uv run mdrs generate --seeds 0-7 --cells allon --probes none --sweep crossings --out out/sweep
uv run mdrs validate --tasks out/run1
uv run mdrs eval --tasks out/run1 --models mock,sim-strong,sim-weak
uv run mdrs analyze --results out/run1/results && uv run mdrs report --results out/run1/results
uv run mdrs rebuild --tasks samples/ci
uv run mdrs fresh --seed 4242 --model mock
uv run mdrs export --format web --tasks out/run1 --results out/run1/results
uv run mdrs pilot --simulate && uv run mdrs final-run --simulate --tasks-out out/sim-final --results-out out/sim-final/results

# runbook (keys needed): see RUNBOOK.md and the Makefile
make doctor && make pilot && make final && make report

# quality
uv run ruff check . && uv run pyright
uv run pytest tests/unit tests/property tests/mutation tests/e2e
uv run pytest tests/vtf

# docker
docker build -t mdrs-factory .
docker run --rm -v "$PWD/out:/app/out" mdrs-factory generate --seeds 0-1 --out out/docker
```

---

## 8. Configuration defaults

| Setting | Default | File |
|---|---|---|
| Canvas | 1560 x 1100, scale factor 1 | `render.yaml` |
| Pilot dial level | L2 | `datahall.yaml`, `runbook/pilot.py` |
| Final dial level | Written by `mdrs pilot` | `final_run.yaml` |
| Temperature | 0 where supported (null for current Claude models) | `models.yaml`, `eval.yaml` |
| `max_tokens` | 64,000 | `eval.yaml` |
| Retries | 5 with exponential backoff | `eval.yaml` |
| Bootstrap resamples | 2,000, clustered by base scene | `mdrs analyze --resamples` |
| Breaking point threshold | 80% accuracy | `analysis/breaking.py` |
| Determinism share | 0.125 (dev), 1.0 (final run) | `mdrs generate --determinism-share` |

---

## 9. Open questions

| ID | Question | Owner | Status |
|---|---|---|---|
| Q-1 | Which models do the provided APIs include, and at what limits? | C | Open (runbook: `mdrs doctor`) |
| Q-2 | Does the organizer provide a README format checker or slide template for the India edition? | Lead | Open (the NYC checker runs as a sanity check in `scripts/submission_check.sh`) |
| Q-3 | Is the Plot Twist team submitting to this edition? | Lead | Open |
| Q-4 | Which container host for FastAPI? | B | Configs ship for Cloud Run and Render (`deploy/`) |
| Q-5 | Finale dates and format? | Lead | Open |

---

## 10. Risk watchlist (top 5)

1. Traps too weak (all-on cell too easy). Mitigation: the automatic calibration rule escalates dials.
2. Rendering nondeterminism across machines. Mitigation: pinned image by digest, bundled fonts, `--disable-skia-runtime-opts`, our own PNG encoder; host and Docker hashes already match.
3. API failures during the full run. Mitigation: cache, retries, resume, cost cap.
4. Large at-risk sets make exact-match hard at high levels. Mitigation: the calibration rule steps down if the base cell is under 80%; per-set Jaccard is stored.
5. Memory on the build laptop. Mitigation: one Chromium page at a time, memory-saving flags, render retry.

---

## 11. Handoff notes by role

- **A:** schemas, sampler, solvers and validators are complete; extend checks in `src/mdrs/validators/`.
- **B:** renderer and templates are in `src/mdrs/render/` and `src/mdrs/families/datahall/`; every geometry decision is in the render spec, not in templates.
- **C:** run `RUNBOOK.md` once keys exist; the parser is frozen (D-026).
- **D:** the audit page is `mdrs audit`; README results fill in with `mdrs readme --fill`.

---

## 12. Session log

### 2026-12-02 12:30 IST, autonomous agent
- Phase / task IDs: Stage 4-7 follow-ups; simulated end-to-end run; CI.
- Changes: the first simulated final run exposed three faults, all fixed before any real run: whole-image dedup rejected 24 valid tasks (D-037), Tesseract misread JetBrains Mono IDs (D-038, D-039, D-040), and tasks rejected only by a set-level check were dropped from both task files (regression test). CI samples generated inside the pinned image: 32/32 tasks pass every check; `mdrs rebuild` identical in Docker and on the host. pyright clean.
- Tests run and results: unit + property + service 51 passed; mutation 16 passed; e2e passed; on GitHub: lint-type, unit-property, mutation, vtf-tests passed.
- Next steps: the human follows HUMAN_TODO.md.

### 2026-12-02 06:30 IST, autonomous agent
- Phase / task IDs: Phases 0-4 offline tasks; Stage 1-6 of AGENT_PROMPT.
- Changes: vendored vtf; schema, hashing, seeds; renderer and determinism spike; sampler, timeline, solvers S1-S3; templates and traps with the crossing planner; validators and mutation suite; pipeline; evaluation harness with mock and sim models; analysis and report; supporting templates S1-S4; contrast twins; runbook (doctor, pilot, final-run); audit; exports; Docker image.
- Tests run and results: unit, property (S1 == S2 on 1,000 seeds; S3 == S1 on rendered seeds; effect recovery), mutation (16, all caught), e2e (`mdrs fresh --seed 4242 --model mock`), vtf's own 65 tests.
- Decisions: D-013 to D-033.
- Problems / blockers: no Docker daemon (Podman used; same images); laptop memory pressure (other sessions' builds); no keys (by design).
- Next steps: the human follows HUMAN_TODO.md.

### 2026-12-01 16:10 IST, Lead
- Phase / task IDs: planning, before Phase 0.
- Changes: created PID, architecture, rules, phases, design and memory docs.
- Tests run and results: none yet.
- Decisions: D-001 to D-012 recorded.
- Problems / blockers: written permission and organizer confirmation pending.
- Next steps: start Phase 0 tasks; target G0 by 23:59 IST.
