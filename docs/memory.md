# Memory: MDRS DataHall

Living project memory for the team and AI coding agents. Read this first in every session. Update it at the end of every session. Newest entries at the top of each log.

---

## 0. Context for AI agents (read first)

- **Project:** MDRS DataHall, a Visual Task Factory for Innodata AI Hackathon 2026, Track 2 (Hack2skill, India edition).
- **What we build:** synthetic data center shift-handover consoles (HTML and SVG rendered by pinned Chromium), multi-step questions, answers computed from scene data and verified by three solvers, an evaluation of frontier models, and an answer-invariant factorial analysis of three visual traps.
- **Base code:** Plot Twist's `DavisAndn/visual-task-factory` (vtf), used with the owner's permission, under `src/vtf/`. Our code is under `src/mdrs/`, `api/`, `web/`.
- **Rules:** `docs/rules.md`. Golden rules: no model in the answer path; data first; determinism; files are the source of truth; no hand edits; reject, never miscount; traps never change the scene.
- **Current phase:** see section 2. Do only the current phase's tasks from `docs/phases.md`.
- **Never** invent vtf APIs. Read the source and cite file and function.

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
| Base repository | https://github.com/DavisAndn/visual-task-factory |
| Our repository | `mdrs-datahall` (URL to be added) |
| Showcase | (URL to be added) |

---

## 2. Current status

**As of:** 1 Dec 2026, 16:10 IST. **Phase:** 0 (Setup and verification) starting.

| Phase | Status | Gate |
|---|---|---|
| 0 Setup | In progress | G0 pending |
| 1 MVP and pilot | Not started | G1 pending |
| 2 Traps and validation | Not started | G2 pending |
| 3 Full evaluation | Not started | G3 pending |
| 4 Hardening | Not started | G4 pending |
| 5 Submission | Not started | G5 pending |
| 6 Finale | Not started | G6 pending |

### Phase 0 checklist

- [ ] P0-L1 written permission or MIT license from Plot Twist owner
- [ ] P0-L2 Hack2skill reuse question sent; dashboard deliverables and team size confirmed
- [ ] P0-L3 fork and restructure (`src/vtf`, `src/mdrs`, `docs`)
- [ ] P0-A1 vtf runs end to end; tests pass
- [ ] P0-A2 vtf interface notes written (section 6)
- [ ] P0-A3 schemas and hashing helpers
- [ ] P0-A4 schema v1.0 frozen
- [ ] P0-B1 determinism spike passed
- [ ] P0-B2 layout extraction prototype
- [ ] P0-B3 Docker base tag pinned; fonts bundled
- [ ] P0-C1 provider access, model strings, image limits, pricing
- [ ] P0-C2 keys configured; clients working
- [ ] P0-D1 README skeleton; slide outline
- [ ] P0-D2 static frontend placeholder on Cloudflare Pages

---

## 3. Decisions log

Format: ID, timestamp (IST), decision, options considered, reason, owner.

| ID | Time | Decision | Options considered | Reason | Owner |
|---|---|---|---|---|---|
| D-012 | 1 Dec 16:05 | All docs and task text in English | Hindi, English | Judges and AI agents read the repository; task text must be English | Lead |
| D-011 | 1 Dec 16:00 | vtf's four original families are excluded from reported results and moved to `src/vtf/legacy_families/` | Keep, remove, move | Avoid confusion about whose results are reported | Lead |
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

### Pre-registration of the final run

To be written by 3 Dec 22:00 (P2-L1): models and settings, seeds, dial levels, conditions, task counts, inclusion rule, analysis plan. No changes after the final run starts.

---

## 4. Assumptions to verify

| ID | Assumption | Owner | Status | Verify by |
|---|---|---|---|---|
| AS-1 | vtf has a Family protocol with `sample_scene`, `render`, templates (`instantiate`, `solve`), `facets`, optional `perturb` and `check_render` (from its README) | A | Open | 1 Dec, P0-A2 |
| AS-2 | vtf layout record format can be produced from our DOM layout through an adapter | A, B | Open | 1 Dec |
| AS-3 | vtf `audit`, OCR and report modules work on our task records with small adapters | A | Open | 2 Dec |
| AS-4 | Each provider's maximum image size and multi-image support (values in `models.yaml`) | C | Open | 1 Dec |
| AS-5 | Reuse with disclosure is acceptable to organizers | Lead | Open | Reply from support |
| AS-6 | Submission deliverables (repository, deck, video, others) per dashboard | Lead | Open | 1 Dec |
| AS-7 | Team size allowed (solo to 4 per announcement; one listing says 3 to 4) | Lead | Open | 1 Dec |
| AS-8 | Credits cover about 660 calls per model for 4 models plus pilot and dial sweep | C | Open | 2 Dec pilot |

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

To be filled during P0-A2. For each item: file path, function or class, inputs, outputs, notes.

- Family protocol: ...
- Task record fields: ...
- Layout record format: ...
- Validators and their inputs: ...
- Evidence: model clients, cache key, OCR, audit: ...
- Report generation: ...
- CLI commands: ...
- CI workflow: ...

---

## 7. Commands quick reference

```bash
# setup
uv sync
cp .env.example .env   # then fill keys locally

# factory
uv run mdrs generate --family datahall --seeds 0-24 --factorial --out out/run1
uv run mdrs validate --tasks out/run1
uv run mdrs eval --tasks out/run1 --models configs/models.yaml --conditions image,no_image,text_only
uv run mdrs analyze --results out/run1/results
uv run mdrs rebuild --tasks out/run1
uv run mdrs fresh --seed 4242
uv run mdrs export --format rl --tasks out/run1
uv run mdrs sync-db --run out/run1 --r2

# quality
uv run ruff check .
uv run pyright
uv run pytest tests/unit tests/property tests/mutation
uv run pytest tests/reproducibility

# docker
docker build -t mdrs-factory .
docker run --rm --env-file .env -v "$PWD/out:/out" mdrs-factory generate --family datahall --seeds 0-24 --factorial --out /out/run1
```

Command names are the target interface; update this section if implementation differs.

---

## 8. Configuration defaults

| Setting | Default | File |
|---|---|---|
| Canvas | 1560 x 1100, scale factor 1 | `render.yaml` |
| Pilot dial level | L2 | `datahall.yaml` |
| Final dial level | Set at G1 | `datahall.yaml` |
| Temperature | 0 where supported | `eval.yaml` |
| `max_tokens` | 64,000 where allowed | `eval.yaml` |
| Retries | 5 with exponential backoff | `eval.yaml` |
| Bootstrap resamples | 2,000, clustered by base scene | analysis config |
| Breaking point threshold | 80% accuracy | analysis config |

---

## 9. Open questions

| ID | Question | Owner | Status |
|---|---|---|---|
| Q-1 | Which models do the provided APIs include, and at what limits? | C | Open |
| Q-2 | Does the organizer provide a README format checker or slide template for the India edition? | Lead | Open |
| Q-3 | Is the Plot Twist team submitting to this edition? | Lead | Open |
| Q-4 | Which container host for FastAPI (Cloud Run, Render, Railway, Fly.io)? | B | Open |
| Q-5 | Finale dates and format? | Lead | Open |

---

## 10. Risk watchlist (top 5)

1. Traps too weak (all-on cell too easy). Mitigation: dial escalation in the Phase 1 decision tree.
2. Rendering nondeterminism. Mitigation: pinned image, fonts, flags; Docker-only hash comparison.
3. vtf internals differ from README. Mitigation: Phase 0 reading; adapters.
4. API failures during the full run. Mitigation: cache, retries, early start, fallbacks.
5. Scope creep from the showcase. Mitigation: static first; FastAPI and Neon only if on track.

---

## 11. Handoff notes by role

- **A:** start with schemas and hashing; then sampler, timeline, S1, S2. Keep S3 independent of generator internals: it must read only the layout record.
- **B:** prove determinism before building templates. Every element a question depends on needs a `data-id`. Do not let traps touch the scene object.
- **C:** build the mock client first; parser tests early; cache key per `rules.md`. Record cost per 100 calls in the pilot.
- **D:** README skeleton with required headings on day 0; collect example images for slides as soon as they exist; schedule the human audit for 5 Dec morning.

---

## 12. Session log

Template:

```
### YYYY-MM-DD HH:MM IST, <name or agent>
- Phase / task IDs:
- Changes:
- Tests run and results:
- Decisions (add to section 3 if non-trivial):
- Problems / blockers:
- Next steps:
```

### 2026-12-01 16:10 IST, Lead
- Phase / task IDs: planning, before Phase 0.
- Changes: created PID, architecture, rules, phases, design and memory docs.
- Tests run and results: none yet.
- Decisions: D-001 to D-012 recorded.
- Problems / blockers: written permission and organizer confirmation pending.
- Next steps: start Phase 0 tasks; target G0 by 23:59 IST.
