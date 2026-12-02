"""`mdrs` command line (architecture.md 4, AGENT_PROMPT 6 and 8.4).

  generate   build, render and validate tasks from seeds (factorial, probes, sweeps, supporting)
  validate   re-run every per-task check on a run folder from its files
  eval       ask models (real, mock or simulated) under each condition; cache, score
  analyze    factorial statistics, compounding, funnel, perception split, breaking points
  report     report.html from result files
  rebuild    regenerate a run from its config and compare every fingerprint
  fresh      build, validate and evaluate one new scene end to end (live demo)
  export     RL environments, the submission task view, static JSON for the web app
  sync-db    mirror files into Neon Postgres and Cloudflare R2
  doctor     which keys are present; one tiny image call per provider
  pilot      the pre-registered pilot and the automatic calibration rule
  final-run  the pre-registered final run (generation + evaluation), cost-capped
  audit      blind human audit pages, and importing their answers
  readme     fill the README result tables from result files
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(add_completion=False, no_args_is_help=True, help="MDRS DataHall: a visual task factory.")


def _load_dotenv(path: Path = Path(".env")) -> None:
    """KEY=value lines from .env into the environment, never overriding what is set (rules.md 12)."""
    if not path.is_file():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.removeprefix("export ").strip(), value.strip().strip("'\"")
        if key and value:
            os.environ.setdefault(key, value)


def parse_seeds(text: str) -> tuple[int, ...]:
    """'0-24', '1,5,9' or '100-104,200' -> seeds."""
    out: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out += list(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return tuple(out)


def _cells(text: str) -> tuple[str, ...]:
    from .core import traps

    if text in ("all", "factorial"):
        return traps.ORDER
    alias = {"base": traps.BASE_CELL, "allon": traps.ALL_ON_CELL, "all-on": traps.ALL_ON_CELL}
    return tuple(alias.get(c.strip(), c.strip()) for c in text.split(",") if c.strip())


def _echo(data: object) -> None:
    typer.echo(json.dumps(data, indent=2, sort_keys=True, default=str))


@app.command()
def generate(
    seeds: Annotated[str, typer.Option(help="Base seeds, e.g. 0-24 or 100-124.")] = "0-1",
    level: Annotated[str, typer.Option(help="Dial level L0..L4.")] = "L2",
    cells: Annotated[str, typer.Option(help="'all' (8-variant factorial), 'base', 'allon' or a list.")] = "all",
    probes: Annotated[str, typer.Option(help="Cells that also get step probes P1-P4 ('none' for none).")] = "base,allon",
    out: Annotated[Path, typer.Option(help="Run folder.")] = Path("out/run"),
    sweep: Annotated[str | None, typer.Option(help="Dial-sweep mode: crossings, led_px or racks (L0..L4).")] = None,
    contrast: Annotated[str, typer.Option(help="Cells that get contrast twins ('none' for none).")] = "none",
    supporting: Annotated[int, typer.Option(help="Tasks per supporting template S1-S4 (0 for none).")] = 0,
    determinism_share: Annotated[float, typer.Option(help="Share of variants re-rendered to prove determinism.")] = 0.125,
    ocr: Annotated[bool, typer.Option(help="Tesseract read-back (skipped automatically without Tesseract).")] = True,
    family: Annotated[str, typer.Option(help="Image family (only datahall).")] = "datahall",
    photo: Annotated[bool, typer.Option(help="Finale flag: also write photographed twins (photos.jsonl).")] = False,
    presentation: Annotated[str, typer.Option(help="Finale dial: 'composite' (default) or also 'separate' panel images.")] = "composite",
) -> None:
    """Generate and validate tasks; write tasks.jsonl, rejected.jsonl and the reports."""
    from .core.config import Configs
    from .core.pipeline import GenerateRequest
    from .core.pipeline import generate as run_generate

    if family != "datahall":
        raise typer.BadParameter("only the datahall family exists")
    cfgs = Configs.load()
    probe_cells = () if probes == "none" else _cells(probes)
    seed_list = parse_seeds(seeds)
    if sweep:
        from .core.dials import sweep as dial_sweep

        for label, dials in dial_sweep(level, sweep, cfgs.datahall):
            req = GenerateRequest(seed_list, level, dials, label, _cells(cells), (), determinism_share, ocr, f"sweep-{label}")
            summary = run_generate(req, cfgs, out / label.replace("@", "-"), progress=typer.echo)
            typer.echo(f"{label}: accepted {summary['accepted']} of {summary['candidates']}")
        return
    req = GenerateRequest(seed_list, level, None, None, _cells(cells), probe_cells, determinism_share, ocr, out.name)
    summary = run_generate(req, cfgs, out, progress=typer.echo)
    if contrast != "none":
        from .families.datahall.perturb import generate_contrast

        summary["contrast"] = generate_contrast(out, _cells(contrast), cfgs, progress=typer.echo)
    if supporting:
        from .families.datahall.supporting import generate_supporting

        summary["supporting"] = generate_supporting(out, seed_list, supporting, cfgs, progress=typer.echo)
    if photo:
        from .families.datahall.finale import photo_twins

        summary["photo"] = photo_twins(out)
    if presentation == "separate":
        from .families.datahall.finale import separate_images

        summary["separate"] = separate_images(out)
    _echo(summary)


@app.command()
def validate(tasks: Annotated[Path, typer.Option(help="Run folder.")] = Path("out/run")) -> None:
    """Re-run every per-task check from the files of a run; exit 1 if any accepted task fails."""
    from .core.config import Configs
    from .validators.revalidate import revalidate_run

    report = revalidate_run(tasks, Configs.load())
    _echo(report)
    raise typer.Exit(0 if report["failed"] == 0 else 1)


@app.command(name="eval")
def eval_cmd(
    tasks: Annotated[Path, typer.Option(help="Run folder with tasks.jsonl.")] = Path("out/run"),
    models: Annotated[str, typer.Option(help="Model ids from configs/models.yaml, comma separated (mock, sim-strong, ...).")] = "mock",
    conditions: Annotated[str | None, typer.Option(help="Only these conditions (image,no_image,text_only,contrast).")] = None,
    out: Annotated[Path | None, typer.Option(help="Results folder (default <tasks>/results).")] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm the cost estimate for real models.")] = False,
    max_cost: Annotated[float | None, typer.Option(help="Stop before spending more (USD). Default MDRS_MAX_COST_USD.")] = None,
    workers: Annotated[int, typer.Option(help="Requests in flight per model.")] = 4,
) -> None:
    """Evaluate models on a run; replies are cached so re-running only pays for new questions."""
    from .core.config import Configs
    from .evaluation.runner import EvalPlan, run_eval

    _load_dotenv()
    cap = max_cost if max_cost is not None else (float(os.environ["MDRS_MAX_COST_USD"]) if os.environ.get("MDRS_MAX_COST_USD") else None)
    plan = EvalPlan(
        tasks, out or tasks / "results", tuple(m.strip() for m in models.split(",") if m.strip()),
        tuple(c.strip() for c in conditions.split(",")) if conditions else None, cap, workers, yes,
    )
    try:
        summary = run_eval(plan, Configs.load(), progress=typer.echo)
    except PermissionError as err:
        typer.secho(str(err), fg="yellow")
        raise typer.Exit(2) from None
    _echo(summary)


@app.command()
def analyze(
    results: Annotated[Path, typer.Option(help="Results folder (scores.jsonl).")] = Path("out/run/results"),
    tasks: Annotated[Path | None, typer.Option(help="Run folder (default: the results folder's parent).")] = None,
    resamples: Annotated[int, typer.Option(help="Cluster bootstrap resamples (>= 2000 for reporting).")] = 2000,
) -> None:
    """Per-cell accuracy, main effects, compounding, GEE, funnel, perception split, breaking points."""
    from .analysis.run import analyze_results

    _echo(analyze_results(results, tasks or results.parent, resamples))


@app.command()
def report(
    results: Annotated[Path, typer.Option(help="Results folder with analysis.json.")] = Path("out/run/results"),
    tasks: Annotated[Path | None, typer.Option(help="Run folder (default: the results folder's parent).")] = None,
) -> None:
    """Build report.html from result files (watermarked SIMULATED unless every model is real)."""
    from .report.html import write_report

    typer.echo(f"Report: {write_report(results, tasks or results.parent)}")


@app.command()
def rebuild(
    tasks: Annotated[Path, typer.Option(help="Run folder to rebuild from its run_config.json.")] = Path("samples/ci"),
    work: Annotated[Path | None, typer.Option(help="Where to rebuild (default: a temporary folder).")] = None,
) -> None:
    """Regenerate a run from its seeds and compare every fingerprint (scene, PNG, pixels, layout,
    question, answer). Exit 1 on any difference. Compare only inside Docker (rules.md 4.7)."""
    from .core.rebuild import rebuild_run

    report = rebuild_run(tasks, work)
    _echo(report)
    raise typer.Exit(0 if report["identical"] else 1)


@app.command()
def fresh(
    seed: Annotated[int, typer.Option(help="A new base seed.")] = 4242,
    model: Annotated[list[str] | None, typer.Option("--model", "-m", help="Model ids (repeat). Default: mock.")] = None,
    level: Annotated[str, typer.Option(help="Dial level.")] = "L2",
    out: Annotated[Path | None, typer.Option(help="Output folder (default out/fresh-<seed>).")] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Allow real model calls.")] = False,
) -> None:
    """Build, validate and evaluate one fresh scene (base and all-on cells) end to end."""
    from .core.fresh import run_fresh

    _load_dotenv()
    result = run_fresh(seed, tuple(model or ["mock"]), level, out or Path(f"out/fresh-{seed}"), yes)
    _echo(result)
    raise typer.Exit(0 if result["accepted"] > 0 else 1)


@app.command()
def export(
    format: Annotated[str, typer.Option(help="rl, submission or web.")] = "submission",
    tasks: Annotated[Path, typer.Option(help="Run folder.")] = Path("out/run"),
    results: Annotated[Path | None, typer.Option(help="Results folder (web and submission).")] = None,
    out: Annotated[Path | None, typer.Option(help="Output folder.")] = None,
) -> None:
    """Export: RL environments, the flat submission task view, or static JSON for the web app."""
    from .export import export_run

    _echo(export_run(format, tasks, results, out))


@app.command(name="sync-db")
def sync_db(
    tasks: Annotated[Path, typer.Option(help="Run folder.")] = Path("tasks/final"),
    results: Annotated[Path | None, typer.Option(help="Results folder.")] = Path("results/final"),
    r2: Annotated[bool, typer.Option("--r2", help="Also upload images to Cloudflare R2.")] = False,
    dry_run: Annotated[bool, typer.Option(help="Print what would be written.")] = False,
) -> None:
    """Mirror run files into Neon (DATABASE_URL) and optionally R2. Files stay the source of truth."""
    from .export.db_sync import sync

    _load_dotenv()
    _echo(sync(tasks, results, r2, dry_run))


@app.command()
def doctor(
    call: Annotated[bool, typer.Option(help="Make one tiny image call per configured provider with a key.")] = True,
    update: Annotated[bool, typer.Option(help="Write verified fields back to configs/models.yaml.")] = True,
) -> None:
    """Which keys are present; one tiny image call per provider; model ids, image limits."""
    from .runbook.doctor import run_doctor

    _load_dotenv()
    report = run_doctor(call, update)
    _echo(report)
    raise typer.Exit(0 if report["ok"] else 1)


@app.command()
def pilot(
    yes: Annotated[bool, typer.Option("--yes", help="Confirm the cost estimate and run.")] = False,
    simulate: Annotated[bool, typer.Option(help="Run the whole pilot with the simulated models (no keys, no cost).")] = False,
    out: Annotated[Path, typer.Option(help="Pilot folder.")] = Path("out/pilot"),
) -> None:
    """The pre-registered pilot (docs/memory.md) and the automatic calibration rule; writes
    configs/final_run.yaml and a decisions-log entry."""
    from .runbook.pilot import run_pilot

    _load_dotenv()
    _echo(run_pilot(out, yes, simulate))


@app.command(name="final-run")
def final_run(
    yes: Annotated[bool, typer.Option("--yes", help="Confirm the cost estimate and run.")] = False,
    simulate: Annotated[bool, typer.Option(help="Use the simulated models (no keys, no cost).")] = False,
    tasks_out: Annotated[Path, typer.Option(help="Task folder.")] = Path("tasks/final"),
    results_out: Annotated[Path, typer.Option(help="Results folder.")] = Path("results/final"),
    skip_generate: Annotated[bool, typer.Option(help="Reuse an existing task folder.")] = False,
) -> None:
    """The pre-registered final run: generate the final sets, evaluate every model under every
    condition, stop at MDRS_MAX_COST_USD, resume from cache if interrupted."""
    from .runbook.final import run_final

    _load_dotenv()
    _echo(run_final(tasks_out, results_out, yes, simulate, skip_generate))


@app.command()
def audit(
    tasks: Annotated[Path, typer.Option(help="Run folder.")] = Path("tasks/final"),
    results: Annotated[Path | None, typer.Option(help="Results folder (adds model-failed tasks).")] = None,
    n: Annotated[int, typer.Option(help="Random tasks, spread across cells.")] = 32,
    targeted: Annotated[int, typer.Option(help="Extra tasks a model got wrong.")] = 8,
    import_file: Annotated[Path | None, typer.Option("--import", help="Answers file downloaded from the audit page.")] = None,
    out: Annotated[Path, typer.Option(help="Where audit files go.")] = Path("results/human"),
) -> None:
    """Blind human audit: write the page (answers hidden until the auditor answers), or import it."""
    from .audit import build_audit_page, import_audit_answers

    if import_file is None:
        typer.echo(f"Audit page: {build_audit_page(tasks, results, n, targeted, out)}")
        typer.echo("Open it, answer every task, download the answers, then run: mdrs audit --import <file>")
        return
    _echo(import_audit_answers(tasks, import_file, out))


@app.command()
def readme(
    fill: Annotated[bool, typer.Option("--fill", help="Fill the README result tables from result files.")] = False,
    results: Annotated[Path, typer.Option(help="Results folder.")] = Path("results/final"),
    pilot_dir: Annotated[Path, typer.Option(help="Pilot folder.")] = Path("results/pilot"),
) -> None:
    """Regenerate the README sections between AUTOGEN markers from result files."""
    from .readme import fill_readme

    if not fill:
        typer.echo("Nothing to do: pass --fill.")
        return
    _echo(fill_readme(Path("README.md"), results, pilot_dir))


if __name__ == "__main__":
    app()
