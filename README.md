# MDRS DataHall: which visual trap breaks an AI operations agent?

A visual task factory for **Innodata AI Hackathon 2026, Track 2** (Hack2skill, India edition). It
generates synthetic data center shift-handover consoles, asks a multi-step operations question whose
answer is computed from the scene data and confirmed by three independent solvers, and measures
which visual traps make frontier multimodal models fail, and whether the traps compound, with the
answer held fixed across every version of a task.

> **Status.** Everything that runs without API keys is built, tested and reproducible in Docker.
> Real-model results are produced by the runbook (`RUNBOOK.md`) once keys are added; until then the
> result sections below say so, and every number from the simulated pipeline is labeled SIMULATED.

## Problem statement

Multimodal models increasingly work as operations copilots: they read dashboards, compare
screenshots and decide what to do next. Existing evaluations test one visual skill at a time (read a
gauge, trace a cable, read a chart) on one image. Real operations screens stack several difficulties
at once, and the decision depends on a chain of steps. A wrong read in a data center takes customer
services offline.

The hero task: during a shift one PDU fails. From the console (status panels at 08:00 and 16:00, the
power topology, the rear view of every rack, an alarm log), **which servers are now offline (no live
power feed) and which are at risk (exactly one live feed, including servers that already had a
cable unplugged before the shift)?** Answering takes a chain: find the device that changed, read its
state, trace which racks it feeds, check each server's other cable, and scan every rack for
pre-existing single-feed servers.

We measure four things with answers known by construction:
1. which visual traps cause the wrong decision;
2. whether traps compound when they appear together;
3. at which step of the chain a model fails;
4. whether a failure is perception or reasoning.

## How the pipeline works

```
seed -> scene JSON (hashed, data first) -> 8 trap variants -> HTML + inline SVG -> pinned Chromium
     -> PNG + browser layout record -> questions -> answer (solver S1) -> 15 checks (S2, S3, pixels...)
     -> tasks.jsonl -> models (cached, retried, cost-capped) -> typed scoring + error taxonomy
     -> analysis (Wilson, cluster bootstrap, compounding, GEE, funnel, perception split) -> report.html
```

1. **Scene** (`src/mdrs/families/datahall/sampler.py`, `timeline.py`): two UPS systems, PDU service
   groups per feed, racks of 2U servers with two PSUs each wired to outlets, one PDU that fails between
   08:00 and 16:00, hidden faults (cables unplugged before the shift), distractor changes (inlet
   temperatures, switch throughput, a switch warning) that never touch a power device. All randomness
   comes from SHA-256-derived seeds. The scene is written as canonical JSON and hashed **before**
   anything is rendered.
2. **Answer** (`solvers/`): S1 runs a graph search UPS -> PDU -> PSU -> server; S2 evaluates a
   per-server boolean feed matrix; **S3 reads the answer back from the rendered drawing only** (label
   text for names, pixel colors for states, edge end points for topology, socket pixels for plug
   states). All three must agree. No model sets, checks or adjudicates any answer.
3. **Traps** (`core/traps.py`, `render_spec.py`): three switches that change presentation only.
   **A** state cue: text badge, icon and colored border vs a color-only LED. **B** change evidence: an
   alarm log naming the failure vs no log (compare the two snapshots). **C** topology and orientation:
   a clean ordered tree and a logical rack view vs a mirrored topology with planned crossings (every
   crossing at 30 degrees or more) and the true rear view of the racks (feed A on the right). The 8
   combinations share one scene hash and one answer.
4. **Rendering** (`src/mdrs/render/`): Jinja2 templates emit HTML with inline SVG; Playwright 1.65.2's
   Chromium renders it with bundled fonts, a fixed 1560 x 1100 viewport, scale factor 1, all network
   requests aborted, animations off, after `document.fonts.ready`. `extract_layout.js` reports every
   element with a `data-id` (box, font size, colors, SVG points via `getScreenCTM()`).
5. **Checks** (`src/mdrs/validators/`, 15 per task, table below). A failed task is rejected with its
   reason, never counted as a model failure.
6. **Evaluation** (`src/mdrs/evaluation/`): conditions `image`, `no_image`, `text_only` (the scene as
   structured text), probes P1-P4, `contrast` twins; strict JSON parsing; typed scoring; an error
   taxonomy (wrong device, missed change, redundancy error, missed hidden fault, missing/extra
   topology, format error). Truncated replies, API failures, refusals and fallback-served replies are
   excluded and reported, never scored as wrong.
7. **Analysis** (`src/mdrs/analysis/`): per-cell accuracy with Wilson intervals; main effects and
   compounding ratios CR(S) = predicted / observed accuracy with a cluster bootstrap by base scene;
   a GEE logistic model `correct ~ A*B*C`; a step funnel; perception versus reasoning; breaking points
   per dial; error taxonomy. An effect-recovery test proves the analysis recovers known effects.

Supporting templates (`supporting.py`): **S1** deceptive trend chart (truncated axis), **S2**
counterfactual hardware (servers with 1, 3 or 4 PSUs), **S3** click grounding (the Acknowledge button
of the failed PDU's alarm), **S4** action verification (rack before and after a technician visit).
Each has two independent solvers, render probes and a mutation test.

### Validation checks (every task)

| Check | Passes when |
|---|---|
| schema | the record validates; every image and layout file exists; canvas size is right |
| data_first | the scene file exists, its hash is the task's, and it holds exactly the rendered scene |
| solver_agreement | S1 == S2 == S3 (probes: the scene fact equals the fact read back from the drawing) |
| render_matches_data | pixel probes at layout boxes: every status cue in its state color, every socket filled or empty as the scene says, every cable starting in its own outlet, every unplugged plug hanging >= 12 px away |
| legibility | vtf's grounding gate: every needed text >= 9 px, inside the image, not overlapped; no text collisions anywhere; LEDs >= 6 px, ports >= 8 px, strokes >= 1.5 px |
| legibility_after_resize | the same floors after each enabled provider's downscaling |
| contrast | needed text >= 4.5:1 against its surroundings; LEDs >= 3:1 against their well |
| crossings | every topology crossing >= 30 degrees, non-crossing edges >= 6 px apart, no edge under another node's label, drawn count == planned count |
| change_visibility | the failed device's cue visibly differs between the two panels; no other power device changes; distractors never touch a power device |
| invariance | all variants of a scene share the scene hash and the answer |
| answer_not_in_question | no answer id appears in the question |
| answer_balance | offline-set sizes and ids balanced across the set (rules.md 6.4) |
| dedup | no near-copy (vtf dhash) of another scene's image |
| ocr_readback | Tesseract reads back every needed label (vtf OCR) |
| determinism | the scene rebuilt from its seed and the image re-rendered give identical hashes |

The mutation suite (`tests/mutation/`) breaks rendering or data on purpose and asserts the intended
check catches it: LED drawn in the wrong color, cable drawn to the wrong outlet, unplugged cable drawn
as plugged, label removed / clipped / overlapped, rack mirrored without updating the layout record,
distractor touching a status, contrast edit that does not flip the answer, and one per supporting
template.

## Judging criteria and evidence

| Criterion (weight) | Evidence |
|---|---|
| Implementation and repeatability (25%) | One CLI (`mdrs generate / validate / eval / analyze / report / rebuild / fresh / export`); Docker image pinned by tag **and digest** with Playwright 1.65.2, Python 3.13.18, uv 0.13.7; renders byte-identical across 3 runs and between host and Docker (our own PNG encoder, decision D-022); `mdrs rebuild` compares scene, PNG, pixel, layout, question and answer hashes; CI regenerates the committed samples inside Docker; reply cache with resume; cost cap |
| Validity and validation evidence (25%) | Answers computed from data; three solvers including one that reads the drawing; 15 checks per task; pixel probes at browser-reported positions; crossing fairness; legibility after resizing; OCR read-back; mutation tests; effect-recovery test of the statistics; blind human audit tooling |
| Meaningful variation (20%) | 3 traps x 8 answer-invariant variants; 6 dials with 5 levels and a sweep mode with breaking points; 4 supporting templates; contrast twins; step probes; text-only and no-image conditions |
| Original approach and engineering judgement (15%) | Answer-invariant factorial design; compounding ratios with cluster bootstrap and GEE; browser as answer key (S3); pre-registered calibration rule applied by code; decisions log (docs/memory.md) |
| Practical impact and communication (15%) | Data center operations-agent story; truth overlays; report.html; static showcase with "Beat the AI"; live `mdrs fresh --seed N` in about 6 seconds |

## Reported folders

- Tasks: `tasks/final/` (`tasks.jsonl` in the organizers' flat format, `tasks_full.jsonl` with our
  full records, `images/`, `scenes/`, `layouts/`, `validation_report.json`, `fingerprints.json`)
- Results: `results/final/` (`responses.csv`, `replies.jsonl` with every raw reply, `scores.jsonl`,
  `run_config.json`, `analysis.json`, `report.html`)

Both are produced by `make final` and `make report` (RUNBOOK.md) once keys are added. The flat
`tasks.jsonl` maps our answer types to the organizers' (hero answers are a `sequence`
`[offline, at_risk]`, see docs/memory.md D-028).

## Pilot results

Pre-registered (docs/memory.md, D-019): seeds 0-9, base and all-on cells, the first two models from
different labs, image and no-image, starting at dial level L2. The calibration rule chooses the
lowest configuration where the best model is at least 80% on the base cell and some model is at most
60% with all traps on, escalating crossings, then LED size, then distractors, then racks.

<!-- AUTOGEN:pilot -->
_Pilot not run yet: `make pilot` (needs keys). The calibration rule is pre-registered in docs/memory.md._
<!-- /AUTOGEN:pilot -->

Generator changes made because of the pilot: only the dial configuration the rule selects (written
to `configs/final_run.yaml` and the decisions log); the generator code is frozen before the pilot.
Pipeline demonstration with the simulated models (SIMULATED, not a pilot result): see
`results/simulated/pilot_report.json`.

## What makes the tasks hard

Difficulty comes from perception traps and chained reasoning, not from ambiguity or tiny text:
every answer is legible after provider resizing and confirmed by reading the drawing back. The hard
parts are by design: a state shown only by an LED color (trap A), a change that must be found by
comparing two panels with distractor changes (trap B), crossing power paths in an order that differs
from the status panel and racks seen from the rear (trap C), and pre-existing unplugged cables that
change a server's fate (hidden faults). Dials (racks, servers per rack, crossings, LED size,
distractors, hidden faults) set the density.

## Final results

<!-- AUTOGEN:final -->
_Final run not done yet: `make final` then `make report` (needs keys)._
<!-- /AUTOGEN:final -->

## Key findings

To be written from `results/final/analysis.json` after the real run, with confidence intervals, and
only from numbers in `results/` (rules.md 9.7). The simulated run in `results/simulated/` shows what
each analysis reports, not what any real model does.

## Hand check

<!-- AUTOGEN:human -->
_Blind audit not done yet: `make audit` (human step, see HUMAN_TODO.md)._
<!-- /AUTOGEN:human -->

The audit page samples hero tasks stratified across all 8 cells plus tasks a model got wrong; the
auditor answers each from the image before the reference is shown, then marks the reference valid,
wrong or ambiguous. Notes per task go to `results/human/hand_check.md`.

## Run in Docker

```bash
docker build -t mdrs-factory .

# 1. Rebuild the reported tasks from their seeds and compare every hash, then evaluate a model on them
docker run --rm -v "$PWD/tasks:/app/tasks" mdrs-factory rebuild --tasks tasks/final
docker run --rm --env-file .env -e ANTHROPIC_API_KEY -e OPENROUTER_API_KEY -v "$PWD/tasks:/app/tasks" -v "$PWD/results:/app/results" \
  mdrs-factory eval --tasks tasks/final --models claude-opus-5-5 --out results/rerun --yes

# 2. Build, check and evaluate one fresh task: choose the seed with --seed and the model with --model
#    (model ids from configs/models.yaml; --model mock needs no key)
docker run --rm --env-file .env -e ANTHROPIC_API_KEY -e OPENROUTER_API_KEY -v "$PWD/out:/app/out" mdrs-factory fresh --seed 4242 --model claude-opus-5-5 --yes --out out/fresh

# Everything offline, no keys: the committed samples and a simulated pipeline
docker run --rm -v "$PWD/samples:/app/samples" mdrs-factory rebuild --tasks samples/ci
docker run --rm -v "$PWD/out:/app/out" mdrs-factory fresh --seed 4242 --model mock --out out/fresh
```

Compare image hashes only inside this image (rules.md 4.7). Without Docker: `uv sync`,
`uv run playwright install chromium --only-shell`, then the same commands as `uv run mdrs ...`.

## Reused components

- **Plot Twist's Visual Task Factory** (https://github.com/DavisAndn/visual-task-factory, commit
  `eda34629`), used with the owner's permission and kept unchanged in `src/vtf/`: the grounding gate
  (`legibility`), dhash dedup, Tesseract OCR read-back, Wilson intervals, photo mode (finale flag), and
  the patterns of its model clients, cache, audit flow, CI and Dockerfile. Its four original image
  families stay in `src/vtf/families/` and none of their results are reported. Every change to reused
  files is logged in `docs/REUSE.md` (only three test path fixes).
- **Our team's earlier project MDRS** (https://github.com/prateekhbtu/isafe-hackathon): FastAPI
  structure (`api/`), Next.js frontend (`web/`), Gemini client structure.
- Fonts: Inter 4.1 and JetBrains Mono 2.304 (SIL Open Font License), subset and bundled.
- Libraries: Playwright, Pydantic, Jinja2, numpy, scipy, statsmodels, Pillow, OpenCV, pytesseract,
  typer, FastAPI, psycopg, boto3, Next.js (see `pyproject.toml`, `uv.lock`, `web/package.json`).

## Related work

- **Plot Twist** (our base): clean charts saturate (all Claude models answered every clean chart);
  cable tracing breaks around 24 to 32 cables; dense counting around 300 to 515 points; photographed
  fine scales degrade sharply. We used these to set the dial ranges (crossings L3-L4 bracket the
  tracing break).
- **Alex-Epstein, innodata-hack (NYC edition)**: models follow discrete wires well but fail tracing
  paths through dense, similar curves; circuits, Gantt charts and calendars were too easy; 10 seeds per
  decision, 64k max_tokens, few-shot examples did not help. We adopted the 10-seed pilot, the 64k
  budget, no few-shot examples, and their README and results format (checked with their format
  checker as a sanity check).
- **VLMBias** (ICLR 2026): models answer counterfactual images from priors (our S2 template).
- **BlindTest** (ACCV 2024): low-level perception failures on overlapping primitives (our LED and
  crossing traps).

What is new here: one realistic multi-step agent task with three answer-invariant traps, so the cost
of each trap, their compounding, the failing step and the perception/reasoning split are measured on
the same answers.

## Manual interventions

None in the generated data: no task image, question or answer is edited by hand (rules.md 1.5).
Decisions made while building (dial ranges, fairness geometry, balance patterns, parser leniency) are
recorded in docs/memory.md (D-013 to D-033) before any real model result exists. The human steps
are listed in HUMAN_TODO.md: adding keys, confirming model ids, running the runbook, the blind audit,
deployment, the organizer email, the video and the submission.

## Limitations

- Synthetic consoles: realistic in structure, not screenshots of a real DCIM product; fictional names.
- One domain (data center power) and one hero question; the supporting templates add charts,
  counting, clicking and before/after checks.
- Exact-match scoring of large at-risk sets is strict; per-set Jaccard and missing/extra ids are
  stored for analysis.
- At L4 the planner draws 32 crossings for a target of 30 (two-rack groups give multiples of 4); the
  drawn count is what is reported.
- Provider image limits and prices are TO VERIFY until `mdrs doctor` runs with keys; the
  resize check assumes a 1568 px long edge until then.
- Byte-identical hashes are guaranteed inside the pinned Docker image; other machines reproduce
  scenes, questions and answers but may differ in pixels.
- Simulated results (`results/simulated/`, out/ runs) exercise the pipeline only.

## Slides

`docs/slides.md` (7 slides; the organizer template replaces it if provided). Video script:
`docs/video_script.md`.

## Team contributions

- Team lead: planning documents, design decisions, autonomous build supervision, submission.
- Roles A-D (scene and validation, rendering and traps, evaluation and analysis, templates and
  showcase) as in docs/PID.md; names to be filled in by the team before submission.
