# Submission kit

Everything the Hack2skill prototype form and the Innodata deck template ask for. The form closes
on 6 Dec 2026 at 11:55 PM IST.

## Form fields

| Field | Value |
|---|---|
| Challenge | Visual Task Factory |
| Prototype brief (max 1024 characters) | Below |
| Technology stack (max 1024 characters) | Below |
| GitHub public repository link | The repository URL. **Push the team's latest changes (web app, `deploy/`, `scripts/`, `docs/technical.md`, `docs/evidence/`) and make the repository public before submitting.** |
| Demo video link | https://davisandn.github.io/visual-task-factory/ (a GitHub Pages page that plays docs/demo.mp4 in the browser; GitHub's own file view can't play a file this size) |
| Solution deck | The deck, filled from [deck.md](deck.md), exported as a PDF under 5 MB |

### Prototype brief (1003 characters)

> A factory of image questions whose answers are proven, not labelled, built to find where vision models break. It draws four families from data: business charts; instruments (pressure gauges, syringes, clocks); connection diagrams (patch panels, valve networks, gear trains); dense scatter plots. Every answer is computed from the scene. Gates reject anything illegible, ambiguous or duplicated, pixel probes check each drawing matches its data, and OCR, contrast pairs, independent solvers and a blind human audit check the rest. Two dials find each model's edge: size (8 to 32 cables, 30 to 800 points) and photo mode, which re-shoots any task as a phone photo with the same answer. On 990 tasks, Claude Haiku, Sonnet and Opus 5.5 score 92%, 95% and 97% clean but 84%, 90% and 91% photographed; counting breaks Haiku and Sonnet at about 300 points, Opus at about 515. On a shared 255-task sample, GPT-6.2 Sol holds best photographed (95%); Qwen 3.8 27B scores 58%. A web app runs it all from a browser.

### Technology stack (986 characters)

> Python 3.13 with uv (locked dependencies). matplotlib (Agg, bundled fonts) draws every family deterministically; a drawing layer records each label's and mark's pixel box. NumPy and Pillow simulate phone photos (perspective, light, glare, blur, noise, JPEG) and run pixel probes, hashes and crops. pydantic v2 models scenes, tasks and typed answers. Typer CLI: generate, pairs, photos, ocr, models, audit, report, rebuild, compare, serve. Validation: layout overlap checks, ambiguity and resolution gates, dHash dedup, drawing-matches-data probes, Tesseract 5 OCR on images and photos, independent solvers and mutation tests in pytest. Evaluation: Anthropic SDK (Claude Haiku, Sonnet, Opus 5.5) and openai SDK (GPT-6 Luna, GPT-6.2 Sol; Qwen 3.8 27B on Cerebras), with a reply cache. Web app: standard-library HTTP server, plain-JS front end, SQLite accounts (scrypt), live job progress. Docker; Compose and Caddy (HTTPS) on AWS EC2 free tier; GitHub Actions CI regenerates every sample.

## Demo video

[demo.mp4](demo.mp4) is a four-minute pitch with a walkthrough. It opens on a syringe that six
models from three labs all read right as a clean drawing, and half of them misread as a phone
photo. It then covers why fixed benchmarks get used up, the factory and how it checks its own work,
the two dials (size and photo mode), the six models compared on the same tasks, and where each model
breaks. Then the pipeline runs end to end, with real terminal output recorded by
[video/capture_walkthrough.py](video/capture_walkthrough.py): generate, contrast twins, photos, OCR,
model checks (from the cache) and the report. It closes on the bug a model caught in a prototype
and why a factory beats a benchmark. It says on screen and aloud that Claude answered all 990 tasks
and GPT and Qwen a 255-task sample. It is narrated in Indian English by the ElevenLabs voice "Jeevan" (Eleven v4) over an
instrumental from the ElevenLabs Music API. The animation is drawn from the committed samples by
[video/make_video.py](video/make_video.py), with every number on screen read from the samples'
model results. `--stills` and `--silent` preview it without any API calls.

## The five deliverables in the guidelines

| Deliverable | Where |
|---|---|
| Runnable source code | The repository; the README's Quick start, Docker and Web app sections |
| Sample outputs | `samples/` (five runs with tasks, twins, OCR, every model reply and a report each); the README's findings |
| Validation evidence | [evidence/](evidence/README.md), made by `./scripts/collect_evidence.sh` inside Docker |
| Technical explanation | [technical.md](technical.md) |
| Walkthrough demo | The demo video above; the live web app at https://13-54-124-83.sslip.io |

## Web app clip (optional, about one minute)

The demo video shows the pipeline from the command line. To show the web app too, record the
screen at https://13-54-124-83.sslip.io:

1. Sign up with a new username and password; the welcome tour opens. Close it.
2. **New run**: type a name, pick Instruments, keep 12 questions and "Everything (recommended)";
   point at the "What happens when you press Start" list. Press **Start**.
3. On the progress page, show the "Now:" box and the live count, then each step's result appearing.
4. When it finishes, open **Browse the questions**, type an answer and press **Check**.
5. Open the run's **Overview** and **Report**, then press `?` to show the help page.
