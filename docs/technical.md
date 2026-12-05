# Technical explanation

Kernle AI (the `vtf` package, repository `visual-task-factory`), a submission for Track 2 (Visual
Problem & Model Evaluation) of the Innodata AI Hackathon. This document covers the
design decisions, core assumptions, reused components, model choices and task variation strategy
that the submission guidelines ask for, and declares every tool and model used. The
[README](../README.md) has the results and the commands; [evidence/](evidence/README.md) has the
validation evidence.

## 1. The visual problem

People photograph work images and act on what they read: a pressure gauge, a dose in a syringe, a
chart in a report, which port a cable goes to, how many items are in a dense plot. A misread has a
direct cost (a dose off by one tick, the wrong cable unplugged, a wrong figure in a report). Vision
models are increasingly asked to read these images, so the question is **where exactly they stop
reading them reliably**.

Fixed benchmarks answer that badly: they get used up once models ace them, and their labels are only
as good as their annotators. Kernle AI is a factory instead: it draws the images from data, so every
answer is exact, and it can keep making the images harder (more in the picture, or re-shot as a
phone photo) until each model breaks.

## 2. Architecture

```
seed ─▶ scene (data) ─▶ render: image + layout record + pixel probes
                        └▶ question template ─▶ solver: answer computed from the scene, with a trace
                                              ─▶ gates (no model): determinism · drawing matches data ·
                                                 grounding · ambiguity/resolution · dedup · balance
                                              ─▶ tasks.jsonl (+ rejected.jsonl with reasons)
        twins:     vtf pairs  (one small edit flips the answer)   vtf photos (phone photo, same answer)
        evidence:  vtf ocr (Tesseract read-back)  vtf models (6 models)  vtf audit (blind human review)
        output:    report.html per run · vtf rebuild / vtf compare for reproducibility
        web app:   vtf serve: the same commands, run as subprocesses, with live progress (src/vtf/web)
```

| Module | Role |
|---|---|
| `src/vtf/core/` | Data models (pydantic), the `Family` contract, config merging, the generation pipeline and its gate funnel, contrast pairs, photo mode |
| `src/vtf/families/` | `charts`, `instruments`, `connections`, `counting`, and `drawing.py`, which records the pixel box of every label and mark matplotlib draws |
| `src/vtf/validators/` | Grounding, ambiguity and resolution, dedup, and the answer scorer shared by model evaluation and the human audit |
| `src/vtf/evidence/` | Model evaluation, OCR read-back, human audit pages |
| `src/vtf/clients.py` | Anthropic, OpenAI and Cerebras clients behind one interface, with a reply cache |
| `src/vtf/report.py` | One self-contained HTML report per run |
| `src/vtf/web/` | The web app: a standard-library HTTP server, a single-page front end, accounts |
| `deploy/aws/` | One-command hosting on one EC2 server: Docker Compose, Caddy for HTTPS |

## 3. Design decisions

| Decision | Why |
|---|---|
| **Answers are computed from the scene, never labelled** | The scene (a chart's values, a needle's reading, a cable permutation) is the ground truth; the image is drawn from it and the solver computes the answer from it. No person or model sets an answer, so there is no label noise to argue about |
| **The renderer writes a layout record** | Every label and mark is recorded with its pixel box and font size. That is what makes the grounding check possible (is everything the question needs drawn, legible and unobstructed?), tells OCR which crops to read, and can be mapped through the photo's perspective so the same checks run on the photo |
| **Pixel probes check the drawing against the data** | A renderer bug would silently produce wrong answers. Probes assert dark pixels where a needle, hand, stopper or closed valve should be and light ones where an open valve is, solid where two gears mesh and background where they don't. This caught a real bug (a gear drawn smaller than its recorded size) |
| **Gates reject, and rejected candidates are kept** | A task ships only if every gate passes. Rejections are saved with the gate's message in `rejected.jsonl`, so the funnel is inspectable rather than silent |
| **Typed answers with explicit tolerances** | Numbers carry a tolerance, names and sets are compared exactly, clock times as times. Instrument readings sit exactly on a tick and avoid labelled ticks; the tolerance is just under half a tick, so only the right tick is accepted. Chart values use ChartQA's 5% tolerance, never below a tenth of a gridline step. The same scoring function grades models and the human audit |
| **Difficulty dials change the image itself** | More cables, more points, finer ticks, a second scale, Roman or no numerals. This finds a *breaking point* per model (the first level under 80%), not just an average |
| **Photo mode keeps the exact answer** | A perspective view, lighting, glare, blur, noise and JPEG don't change which tick a needle is on or what is connected to what. The layout goes through the same perspective, so the legibility gates run again on the photo, and OCR reads the photo itself |
| **Contrast pairs** | One small edit (a bar, a needle moved a tick, a cable re-plugged, a valve flipped, a point moved across the line) flips the answer. A model that answers both correctly is reading, not guessing |
| **Shortcut guards** | Answer balancing (no answer above 35% of its template, 55% for yes/no), a blind baseline (each question asked without the image), and near-copy removal by image hash |
| **Determinism end to end** | Everything derives from a seed. Only fonts bundled with matplotlib are used, `uv.lock` pins every dependency, 10% of images are rebuilt during generation and must match, and `vtf compare` / `vtf rebuild` prove a run or a single task is reproducible. CI regenerates all five committed samples on every push |
| **Model evaluation is cached and identical across models** | Same system prompt, same question, image first, same 16,000-token budget. Replies are cached by model, effort, prompt and image bytes, so rerunning or rebuilding reports costs nothing |
| **The web app is a thin layer over the CLI** | Each step the web app runs is the same `vtf` command, run as a subprocess, so the web app and the CLI give identical results and there is one implementation to validate. Jobs run one at a time, so they never compete for the CPU and memory of a 1 GB server |
| **No extra dependencies for the web app** | The server is Python's standard library (`http.server`, `sqlite3`, `hashlib.scrypt`) and the front end is one HTML file with plain JavaScript, so the pipeline's locked dependencies are unchanged |
| **Plain progress output for the web app** | With `VTF_PROGRESS=1` the CLI prints lines like `Generating 12/300` instead of terminal progress bars, so the web app can show live progress, a time estimate and what each step is doing in plain words |

## 4. Core assumptions

- **Simulated photos stand in for real ones.** The photo model covers perspective, uneven light,
  glare, blur, noise and JPEG. Real photos add reflections, curved surfaces, focus falloff and
  motion blur, which would probably make them harder, so the photographed results are likely
  optimistic.
- **Tesseract is a fair, independent legibility check.** A label Tesseract reads back from the
  image is legible; its misses are saved with their crops and reviewed, because a single engine
  also misreads some things a person reads easily (Roman numerals, small blurred digits).
- **An exact answer plus the gates makes a valid task.** When the answer is computed from the
  scene and every gate passes, a model's wrong answer is the model's error. The blind human audit
  (`vtf audit`) checks this assumption on samples, including tasks models got wrong.
- **Drawn scenes are representative enough.** The families follow the conventions of the real
  thing (gauges with a red zone and an optional second scale, syringes from 60 mL down to 0.5 mL
  and insulin syringes in units, numbered patch-panel ports), but they are drawings, not photographs
  of real equipment.
- **80% is the breaking threshold.** A model "breaks" at the first difficulty level where its
  accuracy drops below 80%. With 7 to 46 tasks per level, the breaking points are estimates.

## 5. Task variation strategy

Variation comes from four independent sources, so tasks differ in what skill they test, not just in
wording:

1. **Four families, different skills.** Charts (6 chart types, 17 templates: read, compare, rank,
   count, difference, totals, trends, what-if), instruments (gauges with one or two scales,
   syringes from 60 mL down to 0.5 mL, analog clocks), connections (patch panels, valve networks,
   gear trains), counting (dense scatter plots).
2. **Difficulty levels inside each family.** Ticks per label, a second scale, Roman or no
   numerals, a second hand; cables 8 to 32; networks 4×3 to 8×7; gears 5 to 17; about 30 to 800
   points; more categories and series, printed or unprinted values for charts (`configs/`).
3. **Capture.** Every task can be re-shot as a phone photo with the same answer.
4. **Minimal edits.** Contrast pairs change one detail so the answer changes.

Within a family, the seed varies the scene (its values, positions and styling),
answer balancing stops one answer dominating a template, and the dedup gate removes near-copies.
Every task records its facets (skill, template, level, image type), and the report breaks accuracy
down by each.

## 6. Model choices

| Model | Lab | Why | Coverage |
|---|---|---|---|
| Claude Haiku 5.5, Sonnet 5.5, Opus 5.5 | Anthropic | Three sizes of one family show whether larger models hold out longer (they do, for counting and cable tracing) | All 990 tasks, plus the 150 hard charts |
| GPT-6 Luna, GPT-6.2 Sol | OpenAI | A second frontier lab, a smaller and a larger model | Fixed 255-task sample |
| Qwen 3.8 27B (served by Cerebras) | Alibaba (open weights) | An open-weight model through an OpenAI-compatible API | Fixed 255-task sample |

Claude and GPT models ran at high effort; Qwen as Cerebras serves it. All six used the same prompt
and a 16,000-token budget. The 255-task sample (`--sample 75 --seed 0`, 30 for counting) is nested
inside Claude's tasks, so all six models are compared on the same tasks. The sample size was a cost
choice; costs per model are in the [deck](deck.md) and the README.

No model is used anywhere in task generation or validation: models only answer tasks.

## 7. Reused components

Everything below is third-party and used as a library or tool; the factory's own logic (families,
gates, probes, pairs, photo mode, scoring, report, web app) is written for this project.

| Component | Used for | License |
|---|---|---|
| Python 3.13, [uv](https://github.com/astral-sh/uv) | Runtime; locked dependencies (`uv.lock`) | PSF; MIT/Apache-2.0 |
| [matplotlib](https://matplotlib.org) (Agg) and its bundled DejaVu fonts | Drawing every image deterministically | matplotlib (PSF-style); Bitstream Vera |
| [NumPy](https://numpy.org), [Pillow](https://python-pillow.org) | Photo simulation, pixel probes, hashes, crops | BSD; HPND |
| [pydantic](https://docs.pydantic.dev) v2 | Scenes, layouts, tasks, typed answers | MIT |
| [Typer](https://typer.tiangolo.com), [PyYAML](https://pyyaml.org) | CLI; config files | MIT |
| [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) 5 | Independent OCR read-back | Apache-2.0 |
| [anthropic](https://github.com/anthropics/anthropic-sdk-python), [openai](https://github.com/openai/openai-python) Python SDKs | Model evaluation (Cerebras through its OpenAI-compatible API) | MIT; Apache-2.0 |
| [pytest](https://pytest.org), GitHub Actions | Tests, CI | MIT |
| Docker (`python:3.13-slim`), Docker Compose, [Caddy](https://caddyserver.com) | Container image; hosting with automatic HTTPS | Apache-2.0 |
| AWS EC2 (free tier), [sslip.io](https://sslip.io) | The hosted demo and its hostname | (services) |
| ChartQA's 5% relaxed-accuracy convention | Tolerance for chart values | (convention, cited) |

## 8. Tools and models used to build it (declaration)

The guidelines ask every team to declare its tools and models.

| What | Tool or model | Used for |
|---|---|---|
| Models evaluated | Claude Haiku 5.5, Sonnet 5.5, Opus 5.5; GPT-6 Luna, GPT-6.2 Sol; Qwen 3.8 27B on Cerebras | Answering tasks in `vtf models` (section 6); never for generating or validating tasks |
| Demo video | ElevenLabs voice "Jeevan" (Eleven v4) and the ElevenLabs Music API | Narration and background music (`docs/video/`) |
| Coding agent | Claude Code (Claude Opus 5.5) | The web app (`src/vtf/web/`: server, accounts, live progress UI), AWS hosting (`deploy/aws/`), Windows compatibility fixes (explicit UTF-8 and LF when writing files), plain progress output for the CLI, the evidence scripts (`scripts/`) and this document |

## 9. Validation

Summarised in the README's [Validation](../README.md#validation) section; the logs, metrics, failure
cases and manual fixes are in [docs/evidence/](evidence/README.md), collected inside the Docker image
by [`scripts/collect_evidence.sh`](../scripts/collect_evidence.sh).

## 10. Limitations

See the README's [Limitations](../README.md#limitations): simulated photos, small per-level samples,
three models on a 255-task sample, gauges under-represented by the near-copy check, and a single OCR
engine.
