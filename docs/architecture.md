# Architecture: MDRS DataHall

Version 1.0, 1 December 2026. Owner: Team lead. Status: Approved for Phase 0.

This document describes how MDRS DataHall is built: components, data flow, schemas, interfaces, deployment and extension points. Rules that constrain implementation are in `rules.md`. Visual and task design details are in `design.md`. The schedule is in `phases.md`.

---

## 1. Architectural principles

1. **Factory first, showcase second.** The factory (generate, validate, evaluate, analyze, rebuild) is the product the judges run. It must work offline inside Docker, with model APIs as the only external dependency. The web showcase is a read-mostly mirror.
2. **Files are the source of truth.** Scene JSON, `tasks.jsonl`, images and results files are committed to the repository. Databases and object storage are mirrors, populated by a sync command.
3. **Data first, then pixels.** The scene JSON is written and hashed before any rendering. Images are drawn only from that file. Answers are computed only from that file.
4. **No model in the answer path.** No model sets, validates or adjudicates a reference answer. Models are only ever evaluated.
5. **The browser is the answer key for geometry.** After rendering, Chromium reports every element's position, size and computed style. All pixel-level checks use this layout record.
6. **Determinism by construction.** Same seed and config produce byte-identical outputs inside Docker.
7. **Traps change presentation, never the scene.** All 8 variants of a base scene share one scene hash and one answer.
8. **Clear reuse boundary.** Reused code lives in `src/vtf/`. Our code lives in `src/mdrs/`. The two meet only through adapters.
9. **Plugin families.** A domain is a family plugin. The trap engine, validators, evaluation and analysis are domain-agnostic.

---

## 2. System context

```
                         +---------------------------+
                         |  Model providers (APIs)   |
                         |  Anthropic, OpenAI,       |
                         |  Google, open-weight host |
                         +-------------^-------------+
                                       | HTTPS (eval only)
+--------------------------------------+------------------------------------+
|                        FACTORY (Docker, offline-first)                    |
|                                                                           |
|  seed -> scene -> traps -> HTML/SVG -> Chromium -> PNG + layout record    |
|        -> questions -> answers (solver 1) -> validators (solvers 2, 3)    |
|        -> tasks.jsonl -> eval -> responses -> scoring -> analysis         |
|        -> report.html, summary.json, export (RL, DB sync)                 |
+--------------------------------------+------------------------------------+
                                       | mdrs export / sync-db (optional)
                 +---------------------+----------------------+
                 v                                            v
      +----------------------+                    +------------------------+
      | Neon Postgres        |                    | Cloudflare R2          |
      | runs, tasks,         |                    | images per run         |
      | responses, scores,   |                    +-----------+------------+
      | human_answers        |                                |
      +----------+-----------+                                |
                 |                                            |
      +----------v-----------+   JSON over HTTPS   +----------v-------------+
      | FastAPI (container)  | <------------------ | Cloudflare Pages       |
      | Cloud Run / Render / |                     | Next.js static export  |
      | Railway / Fly.io     |                     | or Vite + React        |
      +----------------------+                     +------------------------+
```

---

## 3. Technology stack

| Layer | Choice | Reason |
|---|---|---|
| Language (factory) | Python 3.13, managed with `uv` | vtf is Python; OCR, OpenCV and statistics live in Python |
| Schemas | Pydantic v2 with `extra="forbid"` | Strict scene and task contracts |
| HTML templating | Jinja2 (HTML with inline SVG) | Scene to markup with full control of every element |
| Rendering | Playwright for Python, Chromium pinned via the Playwright version and Docker image tag | Deterministic screenshots plus DOM geometry |
| Image checks | Pillow, OpenCV (headless), Tesseract via `pytesseract` | Pixel probes, diff, OCR read-back |
| Statistics | numpy, scipy, statsmodels | Wilson intervals, cluster bootstrap, GEE logistic regression |
| Tests | pytest, hypothesis | Unit, property, mutation and reproducibility tests |
| Lint and types | ruff, pyright | Consistency and early error detection |
| Container | `mcr.microsoft.com/playwright/python:<pinned tag>` plus `tesseract-ocr` | Browser and fonts identical everywhere |
| CI | GitHub Actions | Tests, reproducibility, builds |
| API | FastAPI with uvicorn | Imports the factory directly for live generation |
| API hosting | Container platform (Cloud Run, Render, Railway or Fly.io) | Chromium needs a full container |
| Database | Neon Postgres with JSONB | Dashboard queries and human answers |
| Object storage | Cloudflare R2 | Images for the showcase |
| Frontend | Next.js static export (reuse of the MDRS frontend) or Vite + React, on Cloudflare Pages | Fast static hosting |

Cloudflare Workers are not used in the factory path. They cannot run Chromium with a pinned version, Tesseract, OpenCV or statsmodels, and they would split the codebase across two languages.

---

## 4. Repository layout

```
mdrs-datahall/
├── pyproject.toml                 # package metadata, dependencies, tool config
├── uv.lock                        # locked dependencies (includes Playwright version)
├── .python-version                # 3.13
├── Dockerfile                     # factory image (pinned Playwright base + Tesseract)
├── Dockerfile.api                 # API image (FROM factory image + uvicorn)
├── .dockerignore
├── .env.example                   # variable names only, never values
├── README.md                      # submission README (criteria table, reuse, limitations)
├── configs/
│   ├── datahall.yaml              # scene sampler ranges and dial levels
│   ├── traps.yaml                 # trap definitions and default factorial
│   ├── eval.yaml                  # conditions, prompts, settings
│   ├── models.yaml                # model ids, providers, image size limits
│   └── render.yaml                # viewport, fonts, scale factor, color palette
├── src/
│   ├── vtf/                       # REUSED: Plot Twist Visual Task Factory (with permission)
│   │   ├── core/                  # pipeline, family contract, contrast pairs, photo mode
│   │   ├── validators/            # grounding, ambiguity, dedup, scoring
│   │   ├── evidence/              # model evaluation, OCR, human audit
│   │   ├── report.py
│   │   ├── clients.py
│   │   └── legacy_families/       # original 4 families, not used in results
│   └── mdrs/                      # OURS
│       ├── cli.py                 # `mdrs` command line
│       ├── core/
│       │   ├── schema.py          # Pydantic models: SceneSpec, Task, Variant, LayoutRecord...
│       │   ├── seeds.py           # seed derivation and RNG helpers
│       │   ├── hashing.py         # canonical JSON and SHA-256 helpers
│       │   ├── traps.py           # trap definitions and factorial expansion
│       │   ├── dials.py           # continuous difficulty parameters
│       │   ├── pipeline.py        # orchestration: scene -> variants -> tasks
│       │   └── vtf_adapter.py     # converts our layout and tasks to vtf formats
│       ├── families/
│       │   └── datahall/
│       │       ├── sampler.py     # scene sampling (devices, topology, hidden faults)
│       │       ├── timeline.py    # t0 -> t1 events and distractor changes
│       │       ├── render_spec.py # scene + traps -> RenderSpec
│       │       ├── templates/     # Jinja2: console, status, topology, rack, chart, log
│       │       ├── questions/     # hero, probes, s1_chart, s2_counterfactual, s3_click, s4_verify
│       │       ├── solvers/       # s1_graph.py, s2_feeds.py, s3_from_layout.py
│       │       ├── perturb.py     # contrast twins
│       │       ├── check_render.py# family-specific pixel probes
│       │       ├── text_oracle.py # scene -> structured text for the text-only condition
│       │       └── facets.py      # breakdown keys (cell, dial levels, template)
│       ├── render/
│       │   ├── browser.py         # Playwright lifecycle, deterministic settings
│       │   ├── extract_layout.js  # in-page script: collect data-id elements, boxes, styles
│       │   ├── compose.py         # composite layout of t0 and t1 snapshots
│       │   └── assets/fonts/      # bundled fonts (no network)
│       ├── validators/            # new checks (see section 9)
│       ├── evaluation/
│       │   ├── conditions.py      # image, no_image, text_only, probes, contrast
│       │   ├── prompts.py         # prompt builders with one example answer format
│       │   ├── parser.py          # strict JSON answer parsing
│       │   ├── gemini_client.py   # added client (adapted from MDRS)
│       │   └── runner.py          # orchestration, cache, retries, cost tracking
│       ├── analysis/
│       │   ├── stats.py           # Wilson, cluster bootstrap
│       │   ├── factorial.py       # per-cell accuracy, main effects, GEE
│       │   ├── compounding.py     # compounding ratios
│       │   ├── funnel.py          # step probe funnel
│       │   ├── breaking.py        # breaking points per dial
│       │   └── errors.py          # error taxonomy
│       ├── report/                # extensions to vtf report (heatmap, funnel, curves)
│       └── export/
│           ├── rl.py              # RL environment export
│           └── db_sync.py         # files -> Neon + R2
├── api/
│   ├── main.py                    # FastAPI app
│   ├── routers/                   # runs, tasks, models, fresh, human
│   ├── db.py                      # Neon connection (psycopg, pooled)
│   └── storage.py                 # R2 client (S3-compatible)
├── web/                           # Next.js (static export) or Vite + React
├── migrations/                    # SQL migrations for Neon
├── samples/                       # small committed runs used by CI
├── tasks/final/                   # reported task set
├── results/final/                 # reported results, raw replies
├── results/human/                 # audit files
├── tests/
│   ├── unit/
│   ├── property/
│   ├── mutation/
│   ├── reproducibility/
│   └── e2e/
├── docs/                          # PID, architecture, rules, phases, design, memory, REUSE
└── .github/workflows/ci.yml
```

---

## 5. End-to-end data flow

1. **Seed derivation.** `run_seed` plus `base_index` produce a `scene_seed` through a stable hash. Every random choice uses `random.Random(scene_seed)` or `numpy.random.Generator(PCG64(scene_seed))`. Global random state is never used.
2. **Scene sampling.** `sampler.py` builds a `SceneSpec` from the scene seed and the dial levels in `configs/datahall.yaml`: UPS A and B, PDUs per feed, racks, servers, PSU to PDU connections, hidden faults, and fictional site names.
3. **Timeline.** `timeline.py` creates the t0 and t1 states. Exactly one PDU transitions to `FAILED`, plus a configurable number of distractor changes that never touch status-bearing elements.
4. **Feasibility check.** The scene is rejected with a reason if the answer would be degenerate: no affected servers, every server affected, or an answer set that breaks balance quotas.
5. **Persist scene.** The scene JSON is written in canonical form (sorted keys, fixed float precision) and its SHA-256 recorded. Rendering cannot start before this hash exists.
6. **Factorial expansion.** `traps.py` expands each base scene into 8 `Variant` objects (`A0B0C0` to `A1B1C1`). Each variant carries the same scene hash.
7. **Render spec.** `render_spec.py` combines scene, variant and render config into a `RenderSpec`: which panels appear, how status is cued, whether an event log appears, topology layout mode, rack view orientation, and composite arrangement.
8. **HTML generation.** Jinja2 templates turn the `RenderSpec` into a self-contained HTML document with inline SVG and local fonts. Every meaningful element carries a `data-id`.
9. **Rendering.** `browser.py` loads the HTML in a single long-lived Chromium context with deterministic settings, takes a PNG screenshot, and runs `extract_layout.js` to collect the layout record.
10. **Question instantiation.** The template builds the question text, the expected answer schema, `depends_on` (the elements the question needs) and an example answer format that cannot leak the real answer.
11. **Answer computation.** Solver 1 computes the reference answer from the scene JSON. The reasoning trace (steps) is stored.
12. **Validation.** All checks in section 9 run. Solvers 2 and 3 must agree with solver 1. Failed candidates go to `rejected.jsonl` with reasons.
13. **Packaging.** Accepted tasks go to `tasks.jsonl` with images, scene files, layout records, `summary.json`, `generation_log.json` and `validation_report.json`.
14. **Evaluation.** The runner sends each task under each configured condition to each model, caches every reply keyed by `(model, condition, prompt_hash, image_hash, settings_hash)`, parses answers and scores them with typed scoring.
15. **Analysis.** Factorial statistics, compounding, funnel, breaking points and error taxonomy are computed from scored responses.
16. **Reporting and export.** `report.html` is produced from result files. `mdrs export --format rl` and `mdrs sync-db` are optional downstream steps.

---

## 6. Core data models

All models are Pydantic v2 with `extra="forbid"` and are serialised as canonical JSON.

### 6.1 SceneSpec (abridged example)

```json
{
  "schema_version": "1.0",
  "generator_version": "datahall-0.1.0",
  "scene_id": "dh-s0042",
  "scene_seed": 9137264512,
  "dials": {"racks": 6, "servers_per_rack": 12, "crossings": 14, "led_px": 8, "distractors": 6, "hidden_faults": 2},
  "site": {"name": "Northgate DC 2", "hall": "Hall B"},
  "power": {
    "ups": [{"id": "UPS-A", "feed": "A"}, {"id": "UPS-B", "feed": "B"}],
    "pdus": [
      {"id": "PDU-A1", "feed": "A", "ups": "UPS-A", "outlets": 24},
      {"id": "PDU-B2", "feed": "B", "ups": "UPS-B", "outlets": 24}
    ]
  },
  "racks": [
    {
      "id": "R03",
      "height_u": 42,
      "servers": [
        {
          "id": "R03-S12",
          "u": 12,
          "psus": [
            {"id": "PSU1", "feed": "A", "pdu": "PDU-A1", "outlet": 7, "plugged": false},
            {"id": "PSU2", "feed": "B", "pdu": "PDU-B2", "outlet": 7, "plugged": true}
          ]
        }
      ]
    }
  ],
  "timeline": {
    "t0": {"label": "08:00", "device_state": {"PDU-B2": "OK"}, "readings": {"R03.inlet_c": 24.1}},
    "t1": {"label": "16:00", "device_state": {"PDU-B2": "FAILED"}, "readings": {"R03.inlet_c": 26.3}},
    "events": [{"time": "14:02", "device": "PDU-B2", "from": "OK", "to": "FAILED"}],
    "distractor_changes": [{"element": "R03.inlet_c", "from": 24.1, "to": 26.3}]
  }
}
```

### 6.2 Variant and trap flags

```json
{"variant_id": "dh-s0042-A1B0C1", "scene_id": "dh-s0042", "scene_hash": "sha256:...", "traps": {"A": 1, "B": 0, "C": 1}, "presentation": "composite"}
```

### 6.3 Task record (extends the vtf task format)

```json
{
  "id": "dh-s0042-A1B0C1-hero",
  "family": "datahall",
  "template": "hero_pdu_failure",
  "scene_id": "dh-s0042",
  "scene_hash": "sha256:...",
  "variant": {"A": 1, "B": 0, "C": 1},
  "images": ["images/dh-s0042-A1B0C1.png"],
  "image_hashes": ["sha256:..."],
  "presentation": "composite",
  "question": "During this shift one PDU failed. Which servers are now completely without power, and which servers are still running but on only one power feed? Answer in JSON exactly like the example.",
  "answer_format_example": {"offline": ["R99-S01"], "at_risk": ["R98-S02", "R97-S03"]},
  "answer": {"type": "set_pair", "value": {"offline": ["R03-S12"], "at_risk": ["R01-S04", "R05-S09"]}},
  "depends_on": ["status:PDU-B2@t0", "status:PDU-B2@t1", "topo:PDU-B2", "rack:R03:rear", "rack:R01:rear", "rack:R05:rear"],
  "trace": [
    "PDU-B2 changed from OK at 08:00 to FAILED at 16:00",
    "PDU-B2 feeds R01-S04, R03-S12, R05-S09",
    "R03-S12 PSU1 (feed A) is unplugged, so it has no live feed: offline",
    "R01-S04 and R05-S09 have live feed A: at risk"
  ],
  "dials": {"racks": 6, "crossings": 14, "led_px": 8, "distractors": 6, "hidden_faults": 2},
  "validation": {"schema": "pass", "data_first": "pass", "solver_agreement": "pass", "render_matches_data": "pass", "legibility": "pass", "legibility_after_resize": "pass", "crossings": "pass", "change_visibility": "pass", "invariance": "pass", "answer_not_in_question": "pass", "ocr_readback": "pass", "determinism": "pass"}
}
```

### 6.4 LayoutRecord (from the browser)

```json
{
  "image": "images/dh-s0042-A1B0C1.png",
  "viewport": {"width": 1560, "height": 1100, "device_scale_factor": 1},
  "elements": [
    {"data_id": "status:PDU-B2@t1", "kind": "led", "bbox": [412, 188, 8, 8], "fill": "#E24B4A", "visible": true},
    {"data_id": "label:R03-S12", "kind": "text", "bbox": [902, 640, 46, 11], "font_px": 10, "text": "R03-S12"},
    {"data_id": "cable:R03-S12:PSU2", "kind": "polyline", "points": [[960, 652], [1010, 652], [1010, 410]], "stroke_px": 2},
    {"data_id": "port:PDU-B2:7", "kind": "port", "bbox": [1004, 404, 12, 12]}
  ]
}
```

`vtf_adapter.py` converts this into vtf's layout record format so that vtf grounding and OCR checks run unchanged. **Verify the vtf layout format in Phase 0.**

---

## 7. Rendering subsystem

### 7.1 Templates

| Template | Content | Trap hooks |
|---|---|---|
| `console.html.j2` | Page shell, grid layout, local fonts, CSS variables for the palette | Composite arrangement |
| `status_panel.svg.j2` | UPS, PDU and switch tiles with state cues | Trap A: text badge versus color-only LED |
| `alarm_log.html.j2` | Timestamped event list | Trap B: present (off) or absent (on) |
| `topology.svg.j2` | UPS to PDU to rack and server power paths | Trap C: clean tree versus crossing layout; panel order versus mirrored order |
| `rack_view.svg.j2` | Rack elevation with servers, PSUs, cables to PDU strips | Trap C: logical orientation versus true rear view |
| `trend_chart.svg.j2` | Line chart of inlet temperature or PDU load | S1: truncated axis option |
| `snapshot.html.j2` | One time snapshot (t0 or t1) of the status panel and readings | Used twice in the composite |

### 7.2 Composite presentation

By default one PNG contains:

- Top row: snapshot at t0 (left) and snapshot at t1 (right), each with a clear time label.
- Bottom row: topology diagram (left) and rack rear views (right).
- Alarm log panel if trap B is off.

The canvas size is chosen so that the long edge does not exceed the smallest configured provider limit in `models.yaml`. This prevents provider-side downscaling from destroying small indicators. A separate check simulates each provider's resize and re-measures LED and text sizes.

### 7.3 Deterministic browser settings

- Playwright version locked in `uv.lock`. Docker base image tag pinned in the `Dockerfile`.
- One browser and one context per run. A new page per render.
- Viewport fixed per `render.yaml`. `device_scale_factor` fixed at 1.
- Launch flags include `--force-color-profile=srgb`, `--font-render-hinting=none` and `--hide-scrollbars`.
- Screenshot with animations disabled and the caret hidden.
- No network: the page is loaded with `set_content` and every request is routed to abort except `data:` URLs.
- Fonts embedded from `render/assets/fonts/` through `@font-face` with base64 or local file URLs.
- Wait for `document.fonts.ready` before the screenshot.

### 7.4 Layout extraction

`extract_layout.js` runs in the page after fonts are ready. For every element with `data-id` it returns the bounding box from `getBoundingClientRect()`, computed font size, fill and stroke colors, visibility, and, for SVG polylines and paths, the point list in page coordinates (via `getScreenCTM()`). The output is sorted by `data_id` for determinism.

---

## 8. Trap engine and dials

### 8.1 Traps

| Trap | Off (0) | On (1) | Answer effect |
|---|---|---|---|
| A: State cue | Text badge "FAILED" with icon and color | Color-only LED, size from dial `led_px` | None |
| B: Change evidence | Alarm log shows the failure event with time and device | No log; the model must compare t0 and t1 snapshots; distractor changes are visible | None |
| C: Topology and orientation | Topology drawn as a clean tree with no crossings, devices in the same order as the status panel; rack shown in logical orientation with PSU labels | Topology with crossings (from dial `crossings`) and mirrored device order; rack shown in true rear orientation (mirror of the front) | None |

### 8.2 Factorial expansion

`traps.expand(scene) -> list[Variant]` returns all 2^3 = 8 combinations in a fixed order. The trap engine only edits the `RenderSpec`, never the `SceneSpec`. The invariance validator confirms that scene hash and answer are identical across a group.

### 8.3 Dials

| Dial | Range | Effect |
|---|---|---|
| `racks` | 4 to 20 | Scene size |
| `servers_per_rack` | 10 to 40 | Density per rack |
| `crossings` | 0 to 30 | Cable and path crossings when trap C is on |
| `led_px` | 16 down to 6 | Indicator size when trap A is on |
| `distractors` | 0 to 20 | Non-status changes between t0 and t1 |
| `hidden_faults` | 0 to 3 | Pre-unplugged PSU cables (changes the answer) |

Dial levels L0 to L4 are defined in `configs/datahall.yaml`. Breaking points are computed per dial.

---

## 9. Validation subsystem

| Check | Source | Passes when |
|---|---|---|
| `schema` | ours + vtf | All required fields present with correct types; images exist |
| `data_first` | ours | Scene JSON exists, hash unchanged, written before the PNG |
| `solver_agreement` | ours | Solvers 1, 2 and 3 return identical answers |
| `render_matches_data` | ours | Pixel probes at layout boxes match expected colors and states (LEDs, failed tiles, unplugged cable gaps, port connections) |
| `legibility` | vtf grounding + ours | Every `depends_on` text is at least 9 px, not overlapped, not clipped; LEDs at least 6 px |
| `legibility_after_resize` | ours | Same thresholds hold after simulating each provider's resize |
| `contrast` | ours | Text contrast at least 4.5:1; LED versus background at least 3:1 |
| `crossings` | ours | Every crossing angle at least 30 degrees; parallel cable spacing at least 6 px; no cable passes under a label |
| `change_visibility` | ours | Pixel diff between t0 and t1 snapshot regions covers the failed device's indicator; distractor changes never touch status elements |
| `invariance` | ours | All 8 variants in a group share scene hash and answer |
| `answer_not_in_question` | ours | No answer token appears in the question text |
| `answer_balance` | ours + vtf | No server id in more than 10% of answers; no answer-set size above 40% of tasks |
| `dedup` | vtf | No near-duplicate images |
| `ocr_readback` | vtf | Tesseract reads every label in `depends_on` |
| `determinism` | ours + vtf | Rebuild from seed gives identical hashes for PNG, scene, question and answer |

Mutation tests deliberately break rendering or data and assert that the right check fails. See `rules.md`.

---

## 10. Solvers

| Solver | Input | Method |
|---|---|---|
| S1: Graph | Scene JSON | Build a directed graph UPS to PDU to PSU to server. Remove failed devices and unplugged edges at t1. A server's live feeds are its PSUs reachable from a live UPS. Offline means 0 live feeds; at risk means exactly 1 |
| S2: Feed matrix | Scene JSON | Independent implementation: for each server, evaluate each PSU directly from device states and plug flags with boolean logic, without a graph library |
| S3: From drawing | Layout record only | Reconstruct PSU to PDU outlet connections from cable polyline endpoints and port boxes, read device states from pixel colors at status boxes, then apply S2 logic |

All three must agree before a task is accepted. S3 is the strongest evidence that the drawing encodes the intended topology.

---

## 11. Evaluation subsystem

### 11.1 Conditions

| Condition | Inputs | Purpose |
|---|---|---|
| `image` | Composite PNG + question | Main measurement |
| `no_image` | Question only | Guess floor |
| `text_only` | Structured scene text (from `text_oracle.py`) + question | Reasoning ceiling; perception versus reasoning split |
| `probe_1` to `probe_4` | Composite PNG + sub-question | Step-failure funnel |
| `contrast` | Contrast twin PNG + question | Reading versus guessing |
| `photo` (finale) | Photo-mode PNG + question | Robustness to capture conditions |

### 11.2 Settings (`configs/eval.yaml`)

- Same system prompt and question for all models; image first, then text.
- Temperature 0 where supported; fixed reasoning effort per model, recorded in `run_config.json`.
- Generous `max_tokens` (start at 64,000 where allowed). Truncated replies are flagged, not scored as wrong.
- Retries with exponential backoff for 429, 5xx and timeouts. API failures go to a separate bucket.
- One stored reply per `(model, condition, prompt_hash, image_hash, settings_hash)`. Replies are never re-asked to improve scores.

### 11.3 Parsing and scoring

- Answers are requested as JSON matching `answer_format_example`. The parser extracts the last valid JSON object; failures are labelled `format_error`.
- Hero scoring: exact set match on both `offline` and `at_risk` counts as correct. Per-set Jaccard and per-step diagnostics are stored for analysis.
- Supporting templates use typed scoring: numbers with tolerance, coordinates inside a bounding box, sets, yes/no.

### 11.4 Error taxonomy (hero)

`wrong_device`, `missed_change`, `state_misread`, `topology_extra`, `topology_missing`, `redundancy_error`, `hidden_fault_miss`, `format_error`. Excluded from accuracy: `api_failure`, `truncated`.

---

## 12. Analysis subsystem

- **Per-cell accuracy** with Wilson 95% intervals.
- **Main effect** of trap X: mean accuracy with X on minus mean with X off, over the other traps, with a cluster bootstrap by base scene (8 variants of a scene are correlated).
- **Compounding ratio** for a set of traps S: predicted accuracy under independence, `a_pred(S) = a_base * product over x in S of (a_x / a_base)`, divided by observed accuracy `a_obs(S)`. `CR(S) = a_pred(S) / a_obs(S)`. CR above 1 means traps compound. Confidence intervals by cluster bootstrap.
- **Interaction model:** GEE logistic regression `correct ~ A * B * C`, clustered by base scene with exchangeable correlation. Negative interaction coefficients indicate super-additive harm on the log-odds scale.
- **Step funnel:** accuracy on probe k conditional on probes 1 to k-1 correct; first failing step per reply.
- **Perception versus reasoning:** text-only correct and image wrong means perception failure; both wrong means a reasoning failure or both.
- **Breaking points:** the first dial level where accuracy falls below 80%.

---

## 13. Web showcase

### 13.1 FastAPI endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/runs` | List runs with summary |
| GET | `/runs/{run_id}/summary` | Factorial table, compounding, funnel |
| GET | `/tasks` | Filter by run, template, cell, dial level |
| GET | `/tasks/{task_id}` | Task record, image URL, truth overlay URL, model replies |
| GET | `/models/{model_id}/profile` | Per-model deception susceptibility profile |
| POST | `/fresh` | Build and validate one new task from a seed; optional live model call with server-side keys; rate limited |
| POST | `/human-answers` | Store an anonymous human answer for "Beat the AI" |
| GET | `/leaderboard` | Human versus model accuracy on public tasks |

### 13.2 Neon schema (summary)

```sql
create table runs (id text primary key, created_at timestamptz default now(), git_sha text, generator_version text, config jsonb);
create table scenes (id text primary key, run_id text references runs(id), seed bigint, scene_hash text, scene jsonb);
create table tasks (id text primary key, run_id text references runs(id), scene_id text references scenes(id), template text, variant jsonb, question text, answer jsonb, image_keys text[], validation jsonb);
create table models (id text primary key, provider text, model_string text, settings jsonb);
create table responses (id bigserial primary key, task_id text references tasks(id), model_id text references models(id), condition text, raw text, parsed jsonb, finish_reason text, error text, latency_ms int, cost_usd numeric, created_at timestamptz default now());
create table scores (response_id bigint primary key references responses(id), correct boolean, error_label text, details jsonb);
create table human_answers (id bigserial primary key, task_id text references tasks(id), session_id text, answer jsonb, correct boolean, time_ms int, created_at timestamptz default now());
```

### 13.3 R2 layout

`runs/{run_id}/images/{task_id}.png`, `runs/{run_id}/overlays/{task_id}.png`, `runs/{run_id}/report/index.html`.

### 13.4 Frontend pages

`/` overview with headline findings; `/explorer` task browser with filters; `/task/[id]` image, question, truth overlay, every model's reply; `/models` and `/models/[id]` profiles; `/beat-the-ai` human challenge; `/about` method, reuse and limitations.

---

## 14. Deployment

| Component | Build | Run |
|---|---|---|
| Factory | `docker build -t mdrs-factory .` | `docker run --rm -e PROVIDER_KEYS -v "$PWD/out:/out" mdrs-factory <command>` |
| API | `docker build -f Dockerfile.api -t mdrs-api .` | Container platform; 2 GiB memory for Chromium; min instances 0; secrets from the platform's secret store |
| Web | `npm run build` (static export) | Cloudflare Pages; `NEXT_PUBLIC_API_BASE` or `VITE_API_BASE` set to the API URL |
| Database | SQL files in `migrations/` | Neon; connection string in API secrets only |
| Images | `mdrs sync-db --r2` | R2 bucket with public read for showcase images only |

---

## 15. CI/CD

| Job | Trigger | Steps |
|---|---|---|
| `lint-type` | push, PR | ruff, pyright |
| `unit-property` | push, PR | pytest unit and property suites |
| `mutation` | push, PR | pytest mutation suite |
| `repro-docker` | push to main, PR | Build factory image; regenerate `samples/` inside Docker; compare hashes with committed fingerprints |
| `e2e-smoke` | push, PR | `mdrs fresh --seed 4242 --model mock` inside Docker |
| `web-build` | push, PR touching `web/` | Install and build the static site |

---

## 16. Configuration and environment variables

| Variable | Used by | Notes |
|---|---|---|
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` or organizer-provided equivalents | Evaluation | Never baked into images |
| `MDRS_CACHE_DIR` | Evaluation | Defaults to the run folder |
| `DATABASE_URL` | API, `sync-db` | Neon pooled connection string |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` | API, `sync-db` | Showcase only |
| `MDRS_FRESH_RATE_LIMIT` | API | Requests per IP per hour |

---

## 17. Security and privacy

- Keys are passed at run time and never committed or baked into images. `.env` is git-ignored.
- All names are fictional. No real vendors, logos or sites.
- The `/fresh` endpoint is rate limited and never exposes provider keys.
- Human answers are anonymous: random session ids, no personal data.

---

## 18. Extensibility

- **New domain** (railway control room, telecom NOC): add `src/mdrs/families/<domain>/` with sampler, timeline, templates, questions, three solvers, check_render and text oracle. The trap engine, validators, evaluation and analysis work unchanged if the family exposes the same hooks.
- **New trap** (photo mode for the finale): add a trap definition in `traps.py` that transforms the PNG and maps layout boxes through the same transform. The factorial grows to 2^4.
- **RL export:** `mdrs export --format rl` writes one environment per task: prompt, images and an exact verifier function.

---

## 19. Performance budgets

| Operation | Budget |
|---|---|
| Render one variant (HTML to PNG and layout) | 0.5 s or less on a laptop |
| Generate and validate 25 base scenes x 8 variants | 10 minutes or less inside Docker |
| `mdrs fresh` end to end with 2 model calls | 2 minutes or less |
| Analysis and report for a full run | 2 minutes or less |
