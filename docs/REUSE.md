# Reused components and changes to reused code

MDRS DataHall builds on **Plot Twist's Visual Task Factory** (`vtf`), used with the owner's
permission (written permission was not required: the owner allowed use; decision record in
`docs/memory.md`, P0-L1). Reused code lives only under `src/vtf/`, `tests/vtf/` and `configs/vtf/`;
our code lives under `src/mdrs/`, `api/` and `web/`. The two meet only in
`src/mdrs/core/vtf_adapter.py`.

## Provenance

| Item | Value |
|---|---|
| Upstream | https://github.com/DavisAndn/visual-task-factory |
| Commit vendored | `eda34629f8d297aabb5670b51cddb6c344961e2a` (27 Nov 2026, "Revise the README and add a judging-criteria section") |
| How | Files copied (no git history: the upstream history carries 166 MB of samples and video we do not use) |
| Copied | `src/vtf/**` (unchanged), `tests/*.py` and `tests/reference.json` -> `tests/vtf/`, `configs/*.yaml` -> `configs/vtf/`, `README.md` and `docs/submission.md` -> `docs/vtf/` |
| Not copied | `samples/` (133 MB), `docs/video`, `docs/figures`, `docs/demo.mp4`, upstream CI and Dockerfile (ours follow their pattern) |

## vtf modules we use (through `src/mdrs/core/vtf_adapter.py`)

| vtf module | Function or class | Used for |
|---|---|---|
| `vtf/core/schema.py` | `LayoutManifest`, `LayoutItem`, `BBox`, `Answer` | adapter target format for our browser layout records |
| `vtf/core/family.py` | `Candidate`, `Question`, `Solution` | wrapping our tasks for vtf's gates |
| `vtf/validators/grounding.py` | `GroundingGate`, `overlap_px` | the `legibility` check (text size, clipping, overlap, clean text) |
| `vtf/validators/dedup.py` | `dhash` | the `dedup` check across base scenes |
| `vtf/evidence/ocr.py` | `read_label`, `tesseract_path`, `tesseract_version` | the `ocr_readback` check |
| `vtf/evidence/audit.py` | `wilson` | every Wilson interval in the analysis and audit |
| `vtf/core/capture.py` | `photograph`, `sample_capture` | the finale photo trap (flag, off by default) |

Patterns adapted (not imported): vtf `clients.py` (`ClaudeClient`, `ChatCompletionsClient`,
`CachedClient`) for our evaluation clients and cache; vtf `evidence/audit.py` (blind answer-then-
reveal flow) for our audit page; vtf CI and Dockerfile layout. vtf's four original families
(charts, instruments, connections, counting) remain registered in `src/vtf/families/` and are never
used by mdrs; none of their results are reported (decision D-014).

## Changes to reused code

| Date | File | Change | Reason | Commit |
|---|---|---|---|---|
| 1 Dec 2026 | `tests/vtf/test_pipeline.py`, `tests/vtf/test_charts.py`, `tests/vtf/test_new_families.py` | `Path(__file__).parents[1] / "configs"` -> `Path(__file__).parents[2] / "configs" / "vtf"` | tests moved to `tests/vtf/`, configs to `configs/vtf/` (D-015) | `57f004d` |

No file under `src/vtf/` has been modified.

## Other reused material

| Material | Source | License | Where |
|---|---|---|---|
| Inter 4.1 (subset) | https://github.com/rsms/inter | SIL Open Font License 1.1 | `src/mdrs/render/assets/fonts/Inter-*.ttf`, `Inter-OFL.txt` |
| JetBrains Mono 2.304 (subset) | https://github.com/JetBrains/JetBrainsMono | SIL Open Font License 1.1 | `src/mdrs/render/assets/fonts/JetBrainsMono-*.ttf`, `JetBrainsMono-OFL.txt` |
| MDRS (our team's earlier project) | https://github.com/prateekhbtu/isafe-hackathon | ours | FastAPI structure (`api/`), Next.js frontend (`web/`), Gemini client structure (`src/mdrs/evaluation/clients.py::GeminiClient`) |
| NYC Track 2 format checker | https://github.com/Alex-Epstein/innodata-hack `tools/track2-format-check` | used unmodified as an external sanity check | `scripts/submission_check.sh` (read from `references/`, not copied) |
| Validated chart palette | Claude data-viz reference palette | design guidance | `src/mdrs/report/style.css` |

Libraries are listed in `pyproject.toml` / `uv.lock` and `web/package.json`.
