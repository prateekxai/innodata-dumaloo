# Project Initiation Document (PID)

## MDRS DataHall: Multimodal Deception Robustness Suite, Data Center Edition

| Field | Value |
|---|---|
| Project name | MDRS DataHall |
| Repository | `mdrs-datahall` (fork of `DavisAndn/visual-task-factory`, used with the owner's permission) |
| Event | Innodata AI Hackathon 2026, hosted on Hack2skill (India edition) |
| Track | Track 2: Visual Task Factory |
| Submission deadline | 6 December 2026. Internal target: submitted by 14:00 IST |
| Finale | In-person Grand Finale in New Delhi for shortlisted teams; event window ends 20 December 2026 |
| Document version | 1.0 |
| Document date | 1 December 2026 |
| Status | Approved for Phase 0 |
| Document owner | Team lead |
| Related documents | `architecture.md`, `rules.md`, `phases.md`, `design.md`, `memory.md` |

---

## 1. Executive summary

MDRS DataHall is a reusable, fully automated pipeline that:

1. Generates synthetic data center operations screens (a DCIM console with a device status panel, a power topology diagram, rack elevations seen from the front or rear, an alarm log and trend charts), authored as HTML and SVG and rendered to PNG by a pinned headless Chromium.
2. Writes multi-step visual questions about those screens.
3. Computes every reference answer from the scene data, never from a model, and verifies it with three independent solvers, one of which reads the topology back from the rendered drawing itself.
4. Evaluates frontier multimodal models and reports where they succeed, where they fail, and why.

The core contribution is an answer-invariant factorial design. Every hero task is rendered in 8 versions, from three on/off visual traps (state cue, change evidence, topology and orientation). All 8 versions share exactly the same underlying scene and the same correct answer, so any drop in accuracy is caused by perception, not by a different question. This lets us measure:

- the cost of each visual trap on its own,
- whether traps compound when combined (failures multiply rather than add),
- at which reasoning step a model breaks (step probes),
- whether a failure is perceptual or logical (text-only oracle versus image).

**One-line pitch:** We do not ask whether models can read a data center console. We prove which visual trap breaks an AI operations agent, and whether traps compound, with the answer held fixed across every version.

---

## 2. Background and context

### 2.1 The hackathon brief (Track 2)

Track 2 asks teams to build:

1. A pipeline that generates synthetic images and visual questions.
2. Verified answers to evaluate model responses.
3. A testing framework that reveals where multimodal AI succeeds or struggles.

Innodata frames the track around one guiding question: which visual capabilities matter most in real-world applications, and how can we reliably test whether frontier models have them?

The brief, as reflected in prior submissions, implies these requirements:

- An image family and visual problem with practical impact.
- An automated pipeline that produces images, questions and verifiable answers.
- Every task must require visual understanding.
- The image must contain enough evidence to answer.
- A reliable way to check answers.
- Reference answers validated independently of the evaluated model.
- An evaluation of frontier models that shows their strengths and weaknesses.

### 2.2 Judging criteria

| Criterion | Weight |
|---|---|
| Implementation and repeatability | 25% |
| Validity and validation evidence | 25% |
| Meaningful variation | 20% |
| Original approach and engineering judgement | 15% |
| Practical impact and communication | 15% |

60% of the score depends on engineering quality (repeatability, validity, variation). The project is designed around that fact.

### 2.3 What the judges care about

Innodata published its own visual-reasoning study in September 2026. Its key messages:

- **Generators beat static benchmarks.** Fixed problem sets get contaminated. A seed-driven generator produces unlimited, structurally equivalent problems.
- **Treat each failure mode as a dial.** Make it continuous to find thresholds.
- **Perception and reasoning fail independently.** Models often identify the abstract rule but misread the visual detail.
- **Models fail silently.** They describe images as text and reason over that description, which breaks when visual details cannot be captured in words.

MDRS DataHall implements these ideas directly: a seed-driven generator, traps and dials, a perception-versus-reasoning split, and answers fixed by construction.

### 2.4 Prior work and landscape

| Work | What it did | Lesson for us |
|---|---|---|
| Plot Twist, `DavisAndn/visual-task-factory` (our base, with permission) | Four families (charts, instruments, connection diagrams, dense scatter plots), photo-mode twins, contrast pairs, 12 model-free checks, 6 models | Clean charts are saturated (all Claude models answered every clean chart). Cable tracing breaks around 24 to 32 cables. Counting breaks around 300 to 515 points. Photographed fine scales degrade accuracy. |
| Alex-Epstein, `innodata-hack` (NYC edition) | Topographic maps from real USGS elevation data | Models follow discrete wires well but fail when tracing paths through dense, similar, curved lines. Circuits, Gantt charts, ECG strips and calendars were too easy. 3 tasks per type is noise; use 10 seeds per decision. A 16k token limit truncated replies, so they raised it to 64k. Few-shot examples did not help. |
| 0xPolybit, `innodata-hackathon` | Bar and line charts, pixel reader, counterfactual redraw | Standard charts scored 95% to 100%. Too easy as a main family. |
| rona346, `visual-task-factory` | 2D and 3D warehouse spatial reasoning | Keep API failures (rate limits, truncation) separate from wrong answers. |
| VLMBias (ICLR 2026) | Counterfactual familiar objects | Models answer from prior knowledge; about 17% average counting accuracy on counterfactuals. |
| BlindTest (ACCV 2024) | Overlapping primitives, path counting | Low-level perception failures persist even when the vision encoder has the information. |

**Gap we fill:** every public Track 2 submission we reviewed tests one visual skill at a time, on one image. None measures whether visual failure modes compound inside one realistic, multi-step, multi-image agent task.

### 2.5 Why a data center

- **Redundancy logic:** every server has two power feeds (A and B). A server goes offline only if both feeds are lost. This adds AND/OR reasoning on top of path tracing.
- **Hidden pre-existing faults:** a PSU cable already unplugged before the shift turns a single PDU failure into a full outage for that server. Seeing this requires combining two different views.
- **Natural mirror images:** a rack seen from the rear is a mirror of the front view. The orientation trap is realistic, not artificial.
- **Dense indicators:** dozens of tiny LEDs per rack test fine-grained perception.
- **Relevance to the judges:** Innodata evaluates AI agents and builds RL environments for agent training. "An AI operations agent misreads a console and causes an outage" is a story they will recognise immediately.

---

## 3. Problem statement

Multimodal models are increasingly deployed as operations copilots and agents that read dashboards, compare screenshots and decide what to do next. Existing evaluations test isolated skills (read a gauge, trace a cable, read a chart) on single images. Real operational screens combine several visual difficulties at once, and the decision depends on a chain of steps.

We do not know:

1. Which visual traps cause an operations agent to reach a wrong decision.
2. Whether those traps compound when they appear together.
3. At which step of the chain the agent fails.
4. Whether a failure comes from seeing or from reasoning.

A wrong read in a data center can take customer services offline. MDRS DataHall measures these four things with answers that are known by construction.

---

## 4. Objectives

| ID | Objective | Measure of success |
|---|---|---|
| O1 | Build a reusable factory that generates validated hero tasks from seeds | 200 accepted hero tasks (25 base scenes x 8 variants) generated and validated in under 10 minutes on a laptop inside Docker |
| O2 | Guarantee answer correctness without any model | 100% of accepted tasks pass every check; all three solvers agree on 100% of 1,000 random seeds in property tests |
| O3 | Guarantee repeatability | 100% of committed sample tasks rebuild byte-identically (SHA-256 of PNG, scene JSON, question and answer) inside Docker |
| O4 | Evaluate frontier models broadly | At least 3 frontier models from at least 3 labs, plus 1 open-weight model, on the full hero set and all supporting templates |
| O5 | Produce the core findings | Per-trap main effects, compounding ratios with 95% confidence intervals, a step-failure funnel, breaking points per dial, perception-versus-reasoning split |
| O6 | Establish fairness with humans | Blind human audit of at least 30 tasks; human accuracy of at least 90% on the base cell and at least 85% on the all-traps-on cell |
| O7 | Submit a complete package on time | All deliverables submitted by 14:00 IST on 6 December 2026 |
| O8 | Live demo | `mdrs fresh --seed N` builds, validates and evaluates one new task live, end to end, in under 2 minutes including 2 model calls |

---

## 5. Scope

### 5.1 MoSCoW prioritisation for the 6 December submission

| Priority | Item |
|---|---|
| Must | DataHall scene generator (UPS, PDUs, racks, servers with dual PSUs, hidden faults, shift events, distractor changes) |
| Must | HTML/SVG templates and pinned Playwright renderer with a DOM-derived layout record |
| Must | Hero template: "Which servers are offline, and which are running without redundancy, after the PDU failure?" |
| Must | Trap engine: 3 traps, 8 variants per base scene, invariance check |
| Must | Three independent solvers |
| Must | Full validation suite (see `architecture.md` and `rules.md`) |
| Must | Evaluation harness: image, no-image and text-only conditions, cache, parser, error taxonomy |
| Must | Analysis: per-cell accuracy, main effects, compounding ratio, step funnel, breaking points |
| Must | `report.html`, Docker image, CI, README with criteria table, Reused components, Related work and Limitations |
| Must | Slides and a 3 to 4 minute demo video |
| Should | Step probes on base and all-on cells |
| Should | Contrast twins (one scene edit that changes the answer) |
| Should | S1 trend chart template (truncated axis) and S3 click grounding template |
| Should | Static web showcase on Cloudflare Pages reading exported JSON and images |
| Could | S2 counterfactual count template and S4 action verification template |
| Could | FastAPI backend with Neon for a live demo and "Beat the AI" human answers |
| Won't (before 6 Dec) | Photo-mode trap, separate multi-image presentation as a dial, additional domains, model fine-tuning |

### 5.2 Out of scope

- Real company names, logos, brands or real screenshots. All sites, vendors and devices are fictional.
- Using any model to set, validate or adjudicate a reference answer.
- Training or fine-tuning models.
- Video tasks.
- Non-English task text.

### 5.3 Stretch scope (finale, if shortlisted)

- Photo-mode trap (4 traps, 16 variants), reusing vtf photo mode with perspective-mapped layout records.
- True multi-image presentation as an additional dial (separate images versus composite).
- Additional domains on the same trap engine (railway control room, telecom NOC).
- Larger human baseline collected through the "Beat the AI" web page.
- RL environment export polished and documented.

---

## 6. Deliverables

| ID | Deliverable | Description | Owner |
|---|---|---|---|
| D1 | Public GitHub repository | `mdrs-datahall` with full history, clear `src/vtf` (reused) and `src/mdrs` (ours) boundary | Lead |
| D2 | Committed task sets and results | `tasks/final/`, `results/final/`, `samples/` with every raw model reply | C |
| D3 | `report.html` | Static report with all findings, per-task drill-down and figures | C |
| D4 | README | Problem, pipeline, judging criteria to evidence table, Reused components, Related work, Manual interventions, Limitations, Team contributions | D |
| D5 | Docker image | Pinned Playwright Python base image, Tesseract, locked dependencies; one command reproduces the reported results | A |
| D6 | CI | GitHub Actions: lint, type check, unit and property tests, mutation tests, reproducibility check inside Docker, web build | A |
| D7 | Slides | Organizer template if provided, otherwise a 5 to 7 slide deck | D |
| D8 | Demo video | 3 to 4 minutes: problem, pipeline, live fresh seed, key findings | D |
| D9 | Web showcase | Cloudflare Pages site (static), plus optional FastAPI and Neon live demo | B, D |
| D10 | Documentation | The six docs files in `docs/` | Lead |
| D11 | Decisions log | Timestamped, pre-registered decisions in `memory.md` | Lead |
| D12 | Human audit | `results/human/hand_check.md` and audit summary JSON | D |

---

## 7. Success criteria and KPIs

| KPI | Target | How measured |
|---|---|---|
| Pilot fairness gate | Base cell (all traps off) accuracy of at least 80% for the best model | Pilot run, 10 seeds per cell, 2 models |
| Pilot difficulty gate | All-on cell accuracy of at most 60% for at least one model | Same pilot |
| Validation integrity | 0 accepted tasks failing any check | `validation_report.json` |
| Generation efficiency | Rejection rate below 50% of candidates | `generation_log.json` |
| Determinism | 100% hash match on rebuild inside Docker | `mdrs rebuild` and CI |
| Solver agreement | 100% across 1,000 random seeds | Property tests |
| Invariance | 100% of 8-variant groups share an identical scene hash and answer | Invariance check |
| No-image baseline | Exact-match accuracy near 0% on hero tasks | No-image condition |
| Evaluation hygiene | 0 truncated or failed API replies counted as wrong answers | Error taxonomy in `summary.json` |
| Statistical adequacy | At least 10 seeds per cell for any decision; 25 base scenes in the final run | Run config |
| Human fairness | At least 90% on base cell, at least 85% on all-on cell, 0 invalid reference answers | Blind audit |
| Budget | Total model spend within provided credits | Cost tracker in run config |

---

## 8. Mapping to judging criteria

| Criterion | Weight | Evidence we will provide | Primary owner |
|---|---|---|---|
| Implementation and repeatability | 25% | One CLI (`generate`, `validate`, `eval`, `analyze`, `rebuild`, `fresh`, `export`), pinned Docker, CI that regenerates samples and compares hashes, response cache, run configs | A |
| Validity and validation evidence | 25% | Answers computed from data; three independent solvers including one reading the rendered drawing; pixel probes at DOM-reported positions; legibility after provider resizing; crossing-angle and spacing fairness; change visibility; invariance; OCR read-back; mutation tests; blind human audit | A, D |
| Meaningful variation | 20% | 3 traps x 8 variants, 6 continuous dials with breaking points, 4 supporting templates, contrast twins | B |
| Original approach and engineering judgement | 15% | Answer-invariant factorial design, compounding analysis, step probes, text-only oracle, browser as answer key, documented decisions (HTML over matplotlib, composite before multi-image) | Lead, C |
| Practical impact and communication | 15% | Data center operations agent story, cost of error per template, report, dashboard, live fresh-seed demo, "Beat the AI" | D |

---

## 9. Organization and roles

| Role | Person | Responsibilities |
|---|---|---|
| Team lead (also A) | TBD | Plan, decisions log, scene model, solvers, validation suite, Docker, CI, final integration |
| B: Rendering and traps | TBD | Jinja2 HTML/SVG templates, Playwright renderer, layout record extraction and adapter, trap engine, dials |
| C: Evaluation and analysis | TBD | Model clients (including Gemini), conditions, step probes, text-only oracle, parser, cache, statistics, `report.html` |
| D: Templates, product and story | TBD | Supporting templates S1 to S4, human audit, README, slides, video, web showcase |

If the team has 3 people, D's responsibilities merge into C, and the web showcase drops to a static site only.

### RACI for key deliverables

| Deliverable | Lead/A | B | C | D |
|---|---|---|---|---|
| Scene schema | A/R | C | C | I |
| Renderer | C | A/R | I | I |
| Solvers and checks | A/R | C | I | I |
| Eval harness | C | I | A/R | I |
| Analysis and report | C | I | A/R | C |
| README, slides, video | C | C | C | A/R |
| Submission | A/R | C | C | R |

A = accountable, R = responsible, C = consulted, I = informed.

---

## 10. Assumptions

1. Organizer-provided model APIs and credits are available. At least three labs are reachable directly or through an aggregator.
2. All target models accept either multiple images or one composite image. The composite presentation is the default.
3. The Plot Twist repository owner's permission will be confirmed in writing, ideally by adding an MIT license to the repository.
4. Reuse of third-party code with clear disclosure is allowed. To be confirmed with support@hack2skill.com, especially if the Plot Twist team also submits to this edition.
5. The vtf internals match their README: a Family protocol with `sample_scene`, `render`, templates with `instantiate` and `solve`, `facets`, optional `perturb` and `check_render`; validators; evidence (model evaluation, OCR, audit); report; CLI; CI. **Verify in Phase 0.**
6. Team size is 4 (solo or up to 4 is allowed per the organizers; one listing says 3 to 4; confirm on the dashboard).
7. Submission deliverables follow typical Hack2skill expectations (repository, deck, demo video). **Confirm on the Team Dashboard.**

---

## 11. Constraints

- **Time:** 5 build days, 1 December evening to 6 December 14:00 IST.
- **Budget:** provided model credits only. A cost check is part of the Phase 1 gate.
- **Factory independence:** the factory path (generate, validate, eval, analyze, rebuild) must run inside Docker with only model APIs as external dependencies. No Neon, Cloudflare or other cloud service in that path.
- **Determinism:** pinned Chromium (through the pinned Playwright version and Docker image tag), bundled fonts, fixed viewport and device scale factor, no animations, no external network during rendering.
- **Content:** fictional names only; English task text; no PII.
- **Image size:** canvas dimensions must respect each provider's maximum image size, so that tiny indicators are not destroyed by provider-side downscaling.

---

## 12. Dependencies

| Dependency | Used for | Risk if unavailable | Fallback |
|---|---|---|---|
| `DavisAndn/visual-task-factory` (vtf) | Pipeline, validators, OCR, audit, report, clients, CI patterns | Slower build | Write equivalents ourselves; the architecture already isolates vtf behind adapters |
| Playwright for Python + Chromium | Rendering and layout record | Core blocker | None. Pin early and test in Phase 0 |
| Tesseract | OCR read-back | One check missing | Disable OCR check and log it as a limitation |
| Model providers | Evaluation | Core blocker for findings | Multiple providers; cache; start full runs on Dec 4 morning |
| Neon Postgres | Dashboard and human answers | Showcase degraded | Static JSON site |
| Cloudflare Pages and R2 | Hosting showcase and images | Showcase degraded | GitHub Pages |
| Container host (Cloud Run, Render, Railway or Fly.io) | FastAPI live demo | No live demo online | Live demo from laptop during the video |

---

## 13. Risk register

| ID | Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | Models solve even the all-on cell, so traps look weak | Medium | High | Pilot on Dec 2; raise dials (racks, crossings, smaller LEDs, more distractor changes) until at least one model is at or below 60% | B |
| R2 | Base cell too hard, so the task looks unfair | Medium | High | Shrink scene until the base cell is at least 80% for the best model; human check | A |
| R3 | Rendering is not deterministic | Medium | High | Pinned Playwright image tag, bundled fonts, fixed viewport, disabled animations, compare hashes only inside Docker | B |
| R4 | vtf internals differ from README assumptions | Medium | Medium | Phase 0 code reading; adapter layer; do not edit vtf without logging | A |
| R5 | API rate limits or outages during full runs | Medium | High | Cache, retries with backoff, multiple providers, start full run early on Dec 4 | C |
| R6 | Budget overrun | Low | Medium | Measure cost per 100 tasks in the pilot; sample if needed | C |
| R7 | Scope creep from the web showcase | High | Medium | MoSCoW; static site first; FastAPI and Neon only if Phase 4 is on track | Lead |
| R8 | Originality or reuse concerns | Low | High | Written permission, license, disclosure in README, ask organizers | Lead |
| R9 | Compounding effect not statistically clear | Medium | Medium | Report honestly with confidence intervals; main effects and step funnel are findings on their own; increase scenes if budget allows | C |
| R10 | A model rejects multiple images or large images | Medium | Medium | Composite presentation by default; per-provider size limits in `models.yaml` | C |
| R11 | Parser failures on model answers | Medium | Medium | Strict JSON answer format with one example; robust parser; format errors labelled separately | C |
| R12 | Perceived overlap with Plot Twist cable tracing | Medium | Medium | README states the difference: redundancy logic, change detection, factorial design; tracing is one step, not the task | D |
| R13 | Team member unavailable | Low | Medium | Daily updates to `memory.md`; pairing on critical modules | Lead |
| R14 | Submission portal congestion | Medium | High | Submit by 14:00 IST on Dec 6; freeze code at 10:00 IST | Lead |

---

## 14. Reuse and attribution policy

- All reused code lives under `src/vtf/` and keeps its original structure as far as possible.
- All new code lives under `src/mdrs/`, `api/` and `web/`.
- Every modification to `src/vtf/` is logged in `docs/REUSE.md` with file, reason and commit hash.
- The README has a "Reused components" section listing vtf modules used, plus libraries and data. It also has a "Related work" section crediting Plot Twist's findings that we used to calibrate dial ranges.
- vtf's original four families are moved to `src/vtf/legacy_families/` (or removed). No results from them appear in our reported findings.

---

## 15. Cost estimate

| Item | Calls per model |
|---|---|
| Pilot (Phase 1): 10 seeds x 2 cells (base, all-on) | 20, for 2 models only |
| Hero tasks: 25 base scenes x 8 variants | 200 |
| Step probes: 25 scenes x 2 cells x 4 probes | 200 |
| Text-only oracle and no-image baseline | 50 |
| Contrast twins: 25 scenes x 2 cells | 50 |
| Supporting templates: 4 x 40 | 160 |
| **Total per model** | **about 660** |

Cost per model is roughly calls x (image tokens + prompt tokens + output tokens) x the provider price. Measure the actual cost per 100 calls during the pilot and adjust sampling before the full run.

---

## 16. Milestones

| Milestone | Date and time (IST) | Exit criterion |
|---|---|---|
| M0: Setup complete | 1 Dec, 23:59 | vtf runs end to end locally and in Docker; Playwright renders a test page deterministically; scene schema frozen |
| M1: Pilot gate passed | 2 Dec, 22:00 | Base cell at least 80%, all-on cell at most 60% for at least one model; cost measured |
| M2: Factorial and validation complete | 3 Dec, 22:00 | 8 variants with invariance check; all checks and mutation tests green |
| M3: Full run complete | 4 Dec, 22:00 | All models evaluated; analysis and report generated |
| M4: Hardened | 5 Dec, 22:00 | Human audit done; clean-clone Docker reproduction passes; README complete |
| M5: Submitted | 6 Dec, 14:00 | Submission confirmed on the dashboard |
| M6: Finale | By 20 Dec | Photo-mode trap, more models, live demo polished |

---

## 17. Communication plan

- **Stand-ups:** 10:00 and 21:00 IST, 15 minutes each: done, next, blockers.
- **Blockers:** escalate after 30 minutes stuck.
- **Single source of truth for state:** `docs/memory.md`, updated at the end of every work session.
- **Decisions:** recorded in the decisions log in `memory.md` with a timestamp, before seeing the results they affect.
- **Code changes:** pull requests reviewed by one teammate; CI must be green.

---

## 18. Approval

| Role | Name | Decision | Date |
|---|---|---|---|
| Team lead | | Approved | 1 Dec 2026 |
| B | | | |
| C | | | |
| D | | | |

---

## 19. Glossary

| Term | Meaning |
|---|---|
| DCIM | Data Center Infrastructure Management: the monitoring console operators use |
| UPS | Uninterruptible Power Supply. Two independent UPS systems feed power paths A and B |
| PDU | Power Distribution Unit: distributes power from a UPS path to rack outlets |
| PSU | Power Supply Unit inside a server. Each server has two, one per feed |
| Feed A / Feed B | The two independent power paths to every server |
| Offline server | A server with no live feed at time t1 |
| At-risk server | A server running on exactly one live feed at t1, with no redundancy |
| Hidden fault | A PSU cable already unplugged at t0, visible only in the rack view |
| Rack, U | Server cabinet and its height unit (1U = 44.45 mm) |
| Base scene | One sampled data center state with a shift (t0 to t1) |
| Hero task | The main multi-step question about a base scene |
| Trap | A presentation switch that makes evidence harder to perceive without changing the answer |
| Variant, cell | One of the 8 trap combinations, coded as `A0B0C0` to `A1B1C1` |
| Dial | A continuous difficulty parameter (racks, crossings, LED size and others) |
| Invariance twin | Another variant of the same base scene with the same answer |
| Contrast twin | A copy of the scene with one edit that changes the answer |
| Step probe | A sub-question isolating one step of the hero reasoning chain |
| Text-only oracle | The same question with the scene given as structured text instead of an image |
| No-image baseline | The question with no image and no scene text |
| Compounding ratio | Predicted accuracy under independent traps divided by observed accuracy. Above 1 means traps compound |
| Breaking point | The first dial level where a model's accuracy drops below 80% |
| Layout record | Per-element pixel boxes, sizes and colors reported by the browser after rendering |
| Solver | Code that computes the reference answer. We use three independent solvers |
| vtf | Plot Twist's Visual Task Factory codebase, our reused base |
