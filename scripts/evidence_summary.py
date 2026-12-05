"""Turn a scripts/collect_evidence.sh run into docs/evidence/metrics.md and failure-cases.md.

    python scripts/evidence_summary.py out/evidence docs/evidence

Reads the regenerated runs (summary, pairs, photos and OCR files), the step timings and pytest logs
in the evidence folder, the mutation tests' docstrings in tests/, and the model results committed in
samples/. Standard library only, so it runs in the Docker image or anywhere else.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

RUNS = ["charts-seed42", "instruments-seed42", "connections-seed42", "counting-seed42", "charts-hard-seed7"]
SAMPLES = Path("samples")
TESTS = Path("tests")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def pct(part: float, whole: float) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "–"


def num(n) -> str:
    return f"{n:,}" if isinstance(n, int) else str(n)


def table(head: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def answer_text(answer: dict) -> str:
    value = answer.get("value")
    text = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
    return f"{text} {answer['unit']}" if answer.get("unit") else text


def reply_text(reply: str | None) -> str:
    text = re.sub(r"[*`]", "", reply or "(no answer)").strip().replace("\n", " ").replace("|", "/")
    return text if len(text) <= 70 else text[:67] + "…"


def timings(ev: Path) -> list[tuple[str, float, int]]:
    rows = []
    path = ev / "timings.tsv"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines()[1:]:
            label, seconds, code = line.split("\t")
            rows.append((label, float(seconds), int(code)))
    return rows


def pytest_summary(log: Path) -> str:
    if not log.exists():
        return "not run"
    lines = [l for l in log.read_text(encoding="utf-8", errors="replace").splitlines()
             if l.startswith("=") and re.search(r"\d+ (passed|failed|error)", l)]
    return lines[-1].strip("= ").strip() if lines else "no summary line (the run did not finish)"


def test_results(log: Path) -> list[tuple[str, str, str]]:
    """(file, test, status) for every test line of a verbose pytest log."""
    out = []
    if log.exists():
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"(tests/\S+\.py)::(\S+) (PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)", line)
            if m:
                out.append(m.groups())
    return out


def docstrings() -> dict[str, str]:
    """First line of each test's docstring, by test name."""
    found = {}
    for path in sorted(TESTS.glob("test_*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                doc = ast.get_docstring(node)
                if doc:
                    found[node.name] = doc.strip().splitlines()[0]
    return found


def failing_gate(task: dict) -> tuple[str, str]:
    for gate, result in (task.get("validation") or {}).items():
        if result and result.get("status") == "fail":
            return f"{gate}: {result.get('code')}", result.get("reason") or ""
    return "unknown", ""


# ---------------------------------------------------------------------------------------- metrics
def metrics(work: Path, ev: Path) -> str:
    steps = timings(ev)
    by_label = {label: (seconds, code) for label, seconds, code in steps}
    out = ["# Execution metrics", "",
           "Collected by [`scripts/collect_evidence.sh`](../../scripts/collect_evidence.sh) inside the project's",
           "Docker image (see [environment.log](environment.log)). Every number below comes from the runs it made;",
           "nothing is typed in by hand.", ""]

    out += ["## Tests", "", table(["Suite", "Result", "Wall clock", "Log"], [
        ["All tests", pytest_summary(ev / "tests.log"), f"{by_label.get('pytest (all tests)', (0, 0))[0]:.0f} s", "[tests.log](tests.log)"],
        ["Mutation tests", pytest_summary(ev / "mutation-tests.log"), f"{by_label.get('pytest (mutation tests)', (0, 0))[0]:.0f} s", "[mutation-tests.log](mutation-tests.log)"],
    ]), ""]

    docs = docstrings()
    mutants = test_results(ev / "mutation-tests.log")
    if mutants:
        def says(name: str) -> str:
            base = re.sub(r"\[.*\]$", "", name)
            return docs.get(base) or base.removeprefix("test_").replace("_", " ").capitalize()
        out += ["### Mutation and reproducibility tests", "",
                "Each test plants a fault (a needle drawn in the wrong place, a gear out of mesh, labels",
                "missing, overlapped, clipped or hidden, values that can't be read precisely, an edit that",
                "doesn't flip the answer, a run that changed) and passes only if the factory catches it.", "",
                table(["Test", "What it checks", "File", "Result"],
                      [[f"`{name}`", says(name).replace("|", "/"), f"`{file}`", status] for file, name, status in mutants]), ""]

    rows = []
    for name in RUNS:
        run = work / name
        s = load(run / "summary.json") or {}
        p = load(run / "pairs_summary.json") or {}
        ph = load(run / "photos_summary.json") or {}
        o = load(run / "ocr_summary.json")
        po = load(run / "photo_ocr_summary.json")
        match = by_label.get(f"{name}: compare with samples/{name}")
        rows.append([
            f"`{name}`", num(s.get("accepted", "–")), num(s.get("candidates", "–")), pct(s.get("accepted", 0), s.get("candidates", 0)),
            f"{s.get('elapsed_seconds', '–')} s", num(p.get("pairs", "–")), num(ph.get("photos", "–")) if ph else "–",
            f"{num(o['read_back'])} / {num(o['labels'])} ({pct(o['read_back'], o['labels'])})" if o and o.get("labels") else "–",
            f"{num(po['read_back'])} / {num(po['labels'])} ({pct(po['read_back'], po['labels'])})" if po and po.get("labels") else "–",
            "**identical**" if match and match[1] == 0 else ("different" if match else "not compared"),
        ])
    out += ["## The pipeline, run on every committed sample", "",
            "Each committed sample was regenerated from its seed with the CI commands, its OCR read-back run",
            "again, and compared with the committed run by `vtf compare` ([samples-match.log](samples-match.log)).", "",
            table(["Run", "Tasks", "Candidates", "Accepted", "Generation time", "Contrast pairs", "Photo twins",
                   "OCR read-back, clean", "OCR read-back, photos", "Same as committed sample"], rows), "",
            "Generation time is the generator's own clock (drawing, checking and writing every candidate).",
            "OCR uses Tesseract in the image; the committed samples were read with the version in their",
            "`ocr_summary.json`, so a different Tesseract build can read a few labels differently.", ""]

    groups = defaultdict(dict)
    for label, seconds, code in steps:
        if ": " in label and not label.split(": ", 1)[1].startswith("compare"):
            run, step = label.split(": ", 1)
            groups[run][step] = f"{seconds:.1f}" + ("" if code == 0 else " (failed)")
    cols = ["generate", "pairs", "photos", "ocr", "ocr --photos", "report"]
    out += ["## Wall-clock time per step", "",
            "Seconds per command, including starting the container (about a second each). From",
            "[timings.tsv](timings.tsv).", "",
            table(["Run"] + cols, [[f"`{run}`"] + [groups[run].get(c, "–") for c in cols] for run in RUNS if run in groups]), ""]
    other = [(label, seconds, code) for label, seconds, code in steps if ": " not in label]
    if other:
        out += [table(["Step", "Seconds", "Exit code"], [[label, f"{seconds:.0f}", code] for label, seconds, code in other]), ""]
    failed = [label for label, _, code in steps if code != 0]
    out += ["**Every step exited 0.**" if not failed else "**Steps that failed:** " + ", ".join(failed), ""]
    return "\n".join(out)


# ---------------------------------------------------------------------------------- failure cases
def failure_cases(work: Path) -> str:
    out = ["# Failure cases", "",
           "What the factory refused to ship and why, what OCR could not read back, and where the models went",
           "wrong. Rejections, pairs, photos and OCR come from the runs regenerated by",
           "[`scripts/collect_evidence.sh`](../../scripts/collect_evidence.sh); model mistakes come from the",
           "model results committed in [samples/](../../samples) (no model was called to make this page).", ""]

    out += ["## 1. Candidates the checks rejected", "",
            "Every candidate task goes through the gates in order; a failed gate rejects it with a reason. The",
            "rejected candidates are kept in each run's `rejected.jsonl` with the failing gate's message.", ""]
    for name in RUNS:
        run = work / name
        s = load(run / "summary.json") or {}
        reasons = s.get("rejection_reasons") or {}
        if not reasons:
            out += [f"**`{name}`**: no candidate rejected ({num(s.get('candidates', 0))} candidates, all accepted).", ""]
            continue
        examples = {}
        for task in jsonl(run / "rejected.jsonl"):
            key, why = failing_gate(task)
            examples.setdefault(key, (task, why))
        rows = []
        for key, count in sorted(reasons.items(), key=lambda kv: -kv[1]):
            task, why = examples.get(key, ({}, ""))
            rows.append([f"`{key}`", count, reply_text(task.get("question", "–")), reply_text(why) if why else "–"])
        out += [f"**`{name}`**: {num(sum(reasons.values()))} of {num(s.get('candidates', 0))} candidates rejected.", "",
                table(["Gate: reason", "Rejected", "Example question", "Why (the gate's message)"], rows), ""]

    out += ["## 2. Contrast pairs and photo twins that could not be made", "",
            "A contrast pair is only kept when the edit flips the answer and the edited image passes every gate;",
            "a photo twin only when the photographed image passes them again.", ""]
    rows = []
    for name in RUNS:
        p = load(work / name / "pairs_summary.json") or {}
        missing = [f"{t} ({v['tasks'] - v['pairs']} of {v['tasks']})" for t, v in (p.get("by_template") or {}).items() if v["tasks"] > v["pairs"]]
        ph = load(work / name / "photos_summary.json") or {}
        skipped = ", ".join(f"{k}: {v}" for k, v in (ph.get("skipped") or {}).items()) or ("none" if ph else "photos not made")
        rows.append([f"`{name}`", f"{num(p.get('pairs', 0))} of {num(p.get('tasks', 0))}", "; ".join(missing) or "none", skipped])
    out += [table(["Run", "Pairs made", "Templates without a pair (missing of tasks)", "Photo twins skipped"], rows), "",
            "Gear trains get no contrast pairs by design: no small edit to a gear train keeps every other mesh",
            "as it was (see `perturb` in `src/vtf/families/connections`).", ""]

    out += ["## 3. Labels OCR could not read back", "",
            "Tesseract reads each label a question depends on from the image itself. A miss doesn't reject the",
            "task (the grounding gate already checked size and overlap); it is recorded with its crop.", ""]
    rows, examples = [], []
    for name in RUNS:
        for kind, file in (("clean", "ocr_summary.json"), ("photo", "photo_ocr_summary.json")):
            o = load(work / name / file)
            if not o or not o.get("labels"):
                continue
            worst = sorted(((k, v["labels"] - v["read_back"], v["labels"]) for k, v in o.get("by_kind", {}).items()), key=lambda x: -x[1])
            worst = ", ".join(f"{k} {miss} of {total}" for k, miss, total in worst if miss)[:120]
            rows.append([f"`{name}`", kind, f"{num(o['labels'] - o['read_back'])} of {num(o['labels'])}", worst or "–"])
        committed = load(SAMPLES / name / "photo_ocr_summary.json") or {}
        for miss in (committed.get("misses") or [])[:2]:
            crop = f"[crop](../../samples/{name}/{miss['crop']})" if miss.get("crop") else ""
            examples.append([f"`{name}` (photo)", f"`{miss.get('element')}`", f"`{miss.get('expected')}`", f"`{miss.get('got') or '(nothing)'}`", crop])
    out += [table(["Run", "Image", "Labels missed", "Missed by kind"], rows), ""]
    if examples:
        out += ["Examples from the committed samples, with the crop Tesseract saw:", "",
                table(["Run", "Label", "Expected", "Tesseract read", "Crop"], examples), ""]

    out += ["## 4. Where the models went wrong", "",
            "From each committed sample's `model_checks.jsonl`. *Clean* is the task's own image; *photo* is",
            "its photo twin (same question, same answer); *blind* asks without any image.", ""]
    stats = defaultdict(Counter)
    photo_only = defaultdict(list)
    clean_wrong = defaultdict(list)
    blind_types: Counter[str] = Counter()
    for name in RUNS:
        for row in jsonl(SAMPLES / name / "model_checks.jsonl"):
            model = row["model"].replace(" (high effort)", "")
            st = stats[model]
            img, photo, blind = row.get("image") or {}, row.get("photo") or {}, row.get("blind") or {}
            st["tasks"] += 1
            st["clean wrong"] += not img.get("correct", False)
            if photo:
                st["photo tasks"] += 1
                st["photo wrong"] += not photo.get("correct", False)
                if img.get("correct") and not photo.get("correct"):
                    st["photo only"] += 1
                    photo_only[(model, name)].append(row)
            st["blind right"] += bool(blind.get("correct"))
            if blind.get("correct"):
                blind_types[row["answer"]["type"]] += 1
            if not img.get("correct"):
                clean_wrong[(model, name)].append(row)
    rows = [[f"`{m}`", num(s["tasks"]), f"{num(s['clean wrong'])} ({pct(s['clean wrong'], s['tasks'])})",
             f"{num(s['photo wrong'])} of {num(s['photo tasks'])} ({pct(s['photo wrong'], s['photo tasks'])})",
             num(s["photo only"]), f"{num(s['blind right'])} ({pct(s['blind right'], s['tasks'])})"] for m, s in stats.items()]
    out += [table(["Model", "Tasks asked", "Wrong, clean", "Wrong, photographed", "Right clean but wrong photographed",
                   "Right blind (no image)"], rows), "",
            "*Tasks asked* includes the 150 hard charts, which were asked clean only (no photo twins), so the",
            "photographed column covers 990 tasks for the Claude models.", "",
            f"Of the {num(sum(blind_types.values()))} blind answers that were right, by answer type: "
            + ", ".join(f"{t} {num(c)}" for t, c in blind_types.most_common()) + ". Yes/no and label answers can be",
            "guessed; the README's findings give the rate on open-ended questions alone.", ""]

    def examples_for(store, title, intro):
        lines = [f"### {title}", "", intro, ""]
        rows = []
        for name in RUNS:
            for model in ("claude-opus-5-5", "gpt-6.2-sol", "claude-haiku-5-5"):
                for row in store.get((model, name), [])[:2]:
                    key = "photo" if store is photo_only else "image"
                    rows.append([f"`{name}`", f"`{model}`", reply_text(row.get("template")), f"`{answer_text(row['answer'])}`",
                                 f"`{reply_text((row.get(key) or {}).get('reply'))}`", f"`{row['task']}`"])
        return lines + [table(["Run", "Model", "Template", "Right answer", "Model's answer", "Task"], rows[:24]), ""]

    out += examples_for(photo_only, "Right on the clean image, wrong on its photo",
                        "The same question with the same answer; only the capture changed. Up to two per model and run.")
    out += examples_for(clean_wrong, "Wrong even on the clean image",
                        "Up to two per model and run, for the strongest and weakest Claude models and GPT-6.2 Sol.")
    return "\n".join(out)


def main() -> None:
    work, ev = Path(sys.argv[1]), Path(sys.argv[2])
    ev.mkdir(parents=True, exist_ok=True)
    (ev / "metrics.md").write_text(metrics(work, ev), encoding="utf-8", newline="\n")
    (ev / "failure-cases.md").write_text(failure_cases(work), encoding="utf-8", newline="\n")
    print(f"Wrote {ev / 'metrics.md'} and {ev / 'failure-cases.md'}")


if __name__ == "__main__":
    main()
