# Human to-do (in order)

Everything else is built and tested. These steps need a person, keys, money or an account.

## 1. Keys and model ids
1. `cp .env.example .env` and fill `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, and
   `OPENAI_COMPATIBLE_BASE_URL` + `OPENAI_COMPATIBLE_API_KEY` for the open-weight model (or the
   organizer gateway). Set `MDRS_MAX_COST_USD` to your budget.
2. In `configs/models.yaml`, confirm every field marked **TO VERIFY**: the OpenAI, Gemini and
   open-weight model ids are placeholders (`gpt-6.2-sol`, `gemini-pro-latest`, `qwen-3.8-27b`);
   prices; each provider's long-edge image limit. Disable a model with `enabled: false`.
3. `make doctor` and read `results/doctor.json`.

## 2. Run the runbook
4. `make pilot` -> commit `configs/final_run.yaml` and the new D-PILOT row in `docs/memory.md`.
5. `make final` (inside Docker for byte-identical PNG hashes, RUNBOOK.md step 3).
6. `make report`; read `results/final/report.html`; commit `tasks/final/`, `results/final/`.

## 3. Blind audit
7. `make audit`, answer all tasks in `results/human/audit.html` (at least 30; answer before you
   reveal), download, `make audit-import FILE=...`. Target: >= 90% human accuracy on the base cell,
   >= 85% on the all-on cell, 0 invalid references. Commit `results/human/`.

## 4. Showcase resources (optional, can be skipped)
8. Create a Neon project (copy the pooled `DATABASE_URL`), a Cloudflare R2 bucket with public read
   for images (`R2_*`), and a Cloudflare Pages project connected to this repository (build command
   `cd web && npm ci && npm run build`, output `web/out`, env `NEXT_PUBLIC_API_BASE`).
9. Choose an API host: Google Cloud Run (`deploy/cloudrun.yaml`) or Render (`deploy/render.yaml`);
   put provider keys and `DATABASE_URL` in its secret store.

## 5. Deploy
10. `make sync` then `make deploy` (prints each command before running it). Record the showcase URL
    in `README.md` and `docs/memory.md`.

## 6. Organizer email (reuse with disclosure)
11. Send to support@hack2skill.com:

> Subject: Track 2 (Innodata AI Hackathon 2026): reuse of an open repository with disclosure
>
> Hello, our team builds on the open Visual Task Factory repository by the Plot Twist team
> (github.com/DavisAndn/visual-task-factory), with the owner's permission. All reused code is kept
> in a separate folder (src/vtf), every change is logged in docs/REUSE.md, and the README credits it
> under "Reused components" and "Related work". Our own contribution (a new data-center domain,
> an HTML/SVG renderer, three-solver validation, the factorial trap design and its analysis) is in
> src/mdrs. Could you confirm that reuse with this disclosure is acceptable for the India edition?
> Thank you, <team name>

Record the answer in `docs/memory.md` (AS-5).

## 7. Organizer requirements
12. On the Hack2skill Team Dashboard confirm: team size, required deliverables (repository, deck,
    video, form fields), any official format checker or slide template. If the India edition ships
    its own checker, it replaces the NYC checker in `scripts/submission_check.sh`.

## 8. Video and slides
13. Record a 3-4 minute video with `docs/video_script.md` (live `mdrs fresh --seed <judge's number>`
    works offline with `--model mock` as a fallback). Build slides from `docs/slides.md` (or the
    organizer template). Use only numbers from `results/` (rules.md 9.7).

## 9. Submit (6 Dec)
14. 10:00 IST code freeze: `make check` must pass; CI green on `main`. (`make check` reads CI status with `gh`; run `gh auth switch --user prateekxai` first if another account is active.)
15. Make the repository public (it is private now) and tag: `git tag submission-2026-12-06 && git push origin submission-2026-12-06`.
16. Fill the form and submit by 12:00 IST (hard stop 14:00 IST). Save a confirmation screenshot and
    note it in `docs/memory.md`. Further work goes to a `finale` branch.
