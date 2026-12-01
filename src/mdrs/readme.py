"""`mdrs readme --fill`: regenerate README sections between AUTOGEN markers from result files
(rules.md 9.7: every number in the README traces to a file in results/).

    <!-- AUTOGEN:pilot -->  ... <!-- /AUTOGEN:pilot -->     from results/pilot/pilot_report.json
    <!-- AUTOGEN:final -->  ... <!-- /AUTOGEN:final -->     from results/final/analysis.json
    <!-- AUTOGEN:human -->  ... <!-- /AUTOGEN:human -->     from results/human/audit_summary.json
Results from simulated models are labeled SIMULATED and never presented as findings.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .core import traps
from .core.hashing import read_json


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def _replace(text: str, name: str, body: str) -> str:
    pattern = re.compile(rf"(<!-- AUTOGEN:{name} -->)(.*?)(<!-- /AUTOGEN:{name} -->)", re.S)
    if not pattern.search(text):
        return text
    return pattern.sub(lambda m: f"{m.group(1)}\n{body.strip()}\n{m.group(3)}", text)


def pilot_section(pilot_dir: Path) -> str:
    path = pilot_dir / "pilot_report.json"
    if not path.is_file():
        return "_Pilot not run yet: `make pilot` (needs keys). The calibration rule is pre-registered in docs/memory.md._"
    rep = read_json(path)
    rows = ["| Configuration | Model | Base cell | All-on cell | No image | Base ≥ 80% | All-on ≤ 60% |", "|---|---|---|---|---|---|---|"]
    for t in rep["tried"]:
        for m, a in t["accuracy"].items():
            rows.append(f"| {t['label']} | {m} | {_pct(a['A0B0C0'])} | {_pct(a['A1B1C1'])} | {_pct(a.get('no_image'))} | {t['base_ok']} | {t['difficulty_ok']} |")
    sel = rep["selected"]
    rows.append("")
    rows.append(f"Selected configuration: **{sel['label']}** ({sel['selected_by']}). Generator changes made because of the pilot: the dial configuration above; no other change. Source: `{path}`.")
    return "\n".join(rows)


def final_section(results: Path) -> str:
    path = results / "analysis.json"
    if not path.is_file():
        return "_Final run not done yet: `make final` then `make report` (needs keys)._"
    a = read_json(path)
    note = "**SIMULATED DATA, NOT REAL MODEL RESULTS.**\n\n" if a.get("simulated") else ""
    header = "| Model | " + " | ".join(traps.ORDER) + " | CR(ABC) [95% CI] |"
    rows = [header, "|---|" + "---|" * (len(traps.ORDER) + 1)]
    for m, d in sorted(a["models"].items()):
        f: dict[str, Any] = d.get("factorial") or {}
        cells = f.get("cells", {})
        cr = f.get("compounding", {}).get("ABC", {}).get("cr", {})
        crs = f"{cr.get('value')} [{cr.get('lo')}, {cr.get('hi')}]" if cr else "–"
        rows.append(f"| {m} | " + " | ".join(_pct(cells.get(c, {}).get("acc")) for c in traps.ORDER) + f" | {crs} |")
    return note + "\n".join(rows) + f"\n\nSource: `{path}` (report: `{results / 'report.html'}`)."


def human_section(human: Path) -> str:
    path = human / "audit_summary.json"
    if not path.is_file():
        return "_Blind audit not done yet: `make audit` (human step, see HUMAN_TODO.md)._"
    s = read_json(path)
    r = s["random"]
    return (f"Random sample: {r['valid']} of {r['audited']} references judged valid (95% CI {r['valid_rate_95ci']}); "
            f"the auditor answered {r['human_correct']} of {r['audited']} correctly before seeing the reference "
            f"(95% CI {r['human_accuracy_95ci']}). Per task notes: `{human / 'hand_check.md'}`. Source: `{path}`.")


def fill_readme(readme: Path, results: Path, pilot_dir: Path) -> dict[str, Any]:
    text = readme.read_text(encoding="utf-8")
    text = _replace(text, "pilot", pilot_section(pilot_dir))
    text = _replace(text, "final", final_section(results))
    text = _replace(text, "human", human_section(results.parent / "human"))
    readme.write_text(text, encoding="utf-8")
    return {"readme": str(readme), "pilot": (pilot_dir / "pilot_report.json").is_file(), "final": (results / "analysis.json").is_file()}
