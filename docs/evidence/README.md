# Validation evidence

Everything here was produced by one command, inside the project's Docker image, the way the judges
run submissions:

```bash
./scripts/collect_evidence.sh      # needs only Docker; about 20-40 minutes
```

It builds the image, runs the whole test suite and the mutation tests in it, then regenerates every
committed sample from its seed with the same commands as CI (generate, contrast pairs, photo twins,
OCR on the clean images and the photos, report) and checks with `vtf compare` that each one comes
out identical to the committed run. No paid model API is called; model results are read from the
committed samples.

## Results

- **Tests:** all 66 pass inside the Docker image (Linux, Python 3.13, Tesseract 5.5.0), in 14.5
  minutes ([tests.log](tests.log)).
- **Mutation tests:** all 13 pass, so every planted fault is caught
  ([mutation-tests.log](mutation-tests.log)).
- **Reproducibility:** all five committed samples, regenerated from their seeds with every pipeline
  step, come out identical to the committed ones: the same 1,200 tasks, 1,043 contrast pairs and
  1,050 photo twins ([samples-match.log](samples-match.log)).
- **Pipeline:** every step exited 0 ([timings.tsv](timings.tsv), [pipeline.log](pipeline.log)).
- **Gates:** 389 of 1,589 candidates were rejected, each with the failing gate's reason
  ([failure-cases.md](failure-cases.md)).
- **OCR read-back:** 94.5–99.8% of the labels a question depends on are read back from the clean
  images, and 88.4–95.3% from the photos ([metrics.md](metrics.md)).

## Files

| File | What it shows |
|---|---|
| [metrics.md](metrics.md) | Test results, the mutation tests one by one, per-run task counts, acceptance rates, pairs, photos, OCR read-back rates, whether each regenerated run matches its committed sample, and the time each step took |
| [failure-cases.md](failure-cases.md) | What the gates rejected and why (with an example and the gate's message for each reason), pairs and photos that could not be made, labels OCR could not read back (with crops), and where each model went wrong, clean and photographed |
| [tests.log](tests.log) | `pytest -v` of the whole suite inside the image (Linux, Tesseract installed, so the OCR test runs too) |
| [mutation-tests.log](mutation-tests.log) | The mutation tests alone (`pytest -k "catches or rejects or flip or reproducib"`) |
| [pipeline.log](pipeline.log) | The output of every pipeline command, for all five samples |
| [samples-match.log](samples-match.log) | `vtf compare` of each regenerated run against `samples/` |
| [timings.tsv](timings.tsv) | Wall-clock seconds and exit code of every step |
| [environment.log](environment.log) | Commit, Docker version, image id, Python, Tesseract and every locked package version |
| [docker-build.log](docker-build.log) | The image build |

CI ([.github/workflows/ci.yml](../../.github/workflows/ci.yml)) repeats the tests, the sample
regeneration and a pipeline run inside the Docker image on every push, and uploads its logs as the
`validation-logs` artifact.

## Mutation testing

The guidelines recommend proving that the tests catch deliberately broken implementations. The
suite does this for every layer that decides whether a task is valid. Each test plants a fault and
passes only if the factory notices:

- **Drawing doesn't match the data:** a gear moved out of mesh, or a needle drawn at the wrong
  value, must fail the pixel probes.
- **Grounding:** labels removed, overlapped or clipped, marks hidden behind the legend, label
  answers missing from the image, and cluttered images must fail the grounding gate.
- **Ambiguity:** numbers that can't be read precisely enough for their answer must fail the
  ambiguity gate.
- **Contrast pairs:** each edit must change one value and flip the answer; one that doesn't is
  refused.
- **Reproducibility:** a fixed run must reproduce its recorded tasks exactly, and pairs and photo
  twins must rebuild identically, so any change to a renderer, solver or gate that alters a single
  task is caught.

[metrics.md](metrics.md) lists each mutation test with what it breaks and its result.

## Manual fixes

No committed task, answer, image or sample has been edited by hand: every sample is regenerated
from code and a seed, and `vtf compare` shows it is identical to the committed one. The fixes below
were made to the code, never to its outputs.

**Faults the checks found during development**, all fixed in the generator before the committed
runs (details in the README's [Validation](../../README.md#validation) section):

1. Line charts drew value labels with the line running through them (found by OCR). Line segments
   are now in the layout record and the grounding gate rejects these.
2. A gear drawn smaller than its recorded size touched nothing (found by Claude Opus answering
   "None" on all five densest gear trains). Pixel probes now check every recorded mesh is drawn
   touching, and a mutation test moves a gear out of mesh to prove it.
3. In six gear trains the direction arrow crossed the gap between two other gears (found by the new
   probes). The arrow is now drawn on the gear itself.
4. OCR read only 29% of the scale numbers on photographed 1 mL syringes. Numbers are larger and the
   image narrower; 76% now read back.
5. Syringes less than half full drew the plunger's thumb press inside the barrel (spotted by eye).
   It now sits outside the flange, and every syringe task was asked again.

**Fixes made while preparing the submission:**

6. On Windows, files were written in the platform's default encoding and line endings, so a run made
   on Windows differed from the same run on Linux, and non-ASCII text could fail to write. Every
   file the pipeline writes now uses UTF-8 and `\n` explicitly (`core/`, `evidence/`, `report.py`,
   `clients.py`), so runs are byte-identical across platforms.
7. Progress bars are hidden when output isn't a terminal, so the web app could not show progress.
   With `VTF_PROGRESS=1` the CLI now prints plain `Generating 12/300` lines; the output files are
   unchanged.
