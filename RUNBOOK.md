# Runbook: from keys to submission

Everything that can run without keys is already built and tested. These commands spend real money
only after you confirm a printed estimate (`--yes`), and never beyond `MDRS_MAX_COST_USD`. Run them
in order from the repository root. `make all-real` chains steps 1-4.

Prerequisites: `uv sync`, `uv run playwright install chromium --only-shell` (or use Docker), a
filled `.env` (copy `.env.example`), and Tesseract for OCR read-back (`apt install tesseract-ocr`;
it is preinstalled in the Docker image).

## 1. Check the providers

```bash
uv run mdrs doctor            # or: make doctor
```

Reports which keys are present, makes one tiny image call, one 1560 x 1100 console-image call and one
two-image call per enabled model, prints model ids and any size errors, and writes `verified: true`
and `multi_image` into `configs/models.yaml`. Check each provider's documentation for the remaining
TO VERIFY fields (long-edge image limit, prices) and edit them by hand. If a provider downscales
below 1560 px, `legibility_after_resize` will flag it during generation.

## 2. Pilot and calibration

```bash
uv run mdrs pilot             # prints the cost estimate per configuration
uv run mdrs pilot --yes       # or: make pilot
```

Runs the pre-registered pilot (docs/memory.md, D-019): seeds 0-9, base and all-on cells, the first
two enabled models from different labs, image and no-image. The calibration rule picks the dial
configuration automatically, writes `configs/final_run.yaml` and appends a decisions-log row.
Commit both files before step 3 (pre-registration: nothing changes after the final run starts).

## 3. Final run

```bash
export MDRS_MAX_COST_USD=50   # your budget
uv run mdrs final-run --yes   # or: make final
```

Generates `tasks/final/` (25 scenes x 8 variants, probes, contrast twins, S1-S4 x 40, every variant
re-rendered for determinism; for byte-identical PNG hashes run it inside Docker, see below),
evaluates every enabled model under every condition into `results/final/`, then the dial sweep if
the budget allows. It stops before exceeding the cap; raise the cap and re-run to resume from the
cache (completed replies are never re-asked).

Docker variant (recommended for the reported set):

```bash
docker build -t mdrs-factory .
docker run --rm --env-file .env -v "$PWD/tasks:/app/tasks" -v "$PWD/results:/app/results" -v "$PWD/configs:/app/configs" mdrs-factory final-run --yes
```

## 4. Analysis, report, README

```bash
make report
# = mdrs analyze --results results/final --tasks tasks/final
#   mdrs report  --results results/final --tasks tasks/final
#   mdrs export --format submission --tasks tasks/final
#   mdrs readme --fill
```

`report.html` loses its SIMULATED watermark only because every model in `results/final` is real.

## 5. Blind human audit

```bash
make audit                                   # writes results/human/audit.html
# open it, answer every task before revealing the reference, click "Download results"
make audit-import FILE=~/Downloads/audit_answers.json
```

Writes `results/human/audit_summary.json` and `results/human/hand_check.md`. Any reference judged
wrong: fix the generator, rebuild the affected tasks, re-run only those evaluations, and record it.

## 6. Showcase (optional)

```bash
uv run mdrs sync-db --tasks tasks/final --results results/final --r2    # Neon + R2
bash scripts/deploy.sh                                                  # API + Pages (prints each command)
```

Needs `DATABASE_URL` and `R2_*`. Deployment targets: `deploy/cloudrun.yaml` or `deploy/render.yaml`
for the API (`Dockerfile.api`), Cloudflare Pages for `web/` (build `npm run build`, output `web/out`,
env `NEXT_PUBLIC_API_BASE`). The site also works without the API from exported JSON.

## 7. Submission checks

```bash
make check     # scripts/submission_check.sh
```

Checks README headings, runs the NYC Track 2 format checker as a sanity check, the reported folders,
`report.html`, Docker reproduction (`mdrs rebuild` on samples), CI status, tag readiness and README
links.
