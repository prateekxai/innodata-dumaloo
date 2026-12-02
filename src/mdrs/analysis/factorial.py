"""Per-cell accuracy, main effects, compounding ratios and the GEE interaction model
(architecture.md 12). Cells follow the fixed design order; scenes are the clusters."""

from __future__ import annotations

import warnings
from typing import Any

import numpy as np

from ..core import traps
from ..core.schema import Score
from .stats import clean, cluster_bootstrap, percentile_ci, rate

CELLS = traps.ORDER
SINGLE = {"A": "A1B0C0", "B": "A0B1C0", "C": "A0B0C1"}
COMBOS = {"AB": "A1B1C0", "AC": "A1B0C1", "BC": "A0B1C1", "ABC": "A1B1C1"}


def hero_matrix(scores: list[Score], model: str) -> tuple[list[str], np.ndarray]:
    """(scene ids, scenes x 8 matrix): 1 correct, 0 wrong, NaN missing or excluded."""
    rows = [s for s in scores if s.model == model and s.template == "hero_pdu_failure" and s.condition == "image"]
    scenes = sorted({s.scene_id for s in rows})
    m = np.full((len(scenes), len(CELLS)), np.nan)
    pos = {sc: i for i, sc in enumerate(scenes)}
    for s in rows:
        if s.correct is not None and s.cell in CELLS:
            m[pos[s.scene_id], CELLS.index(s.cell)] = float(s.correct)
    return scenes, m


def _cell_means(draws: np.ndarray) -> np.ndarray:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.nanmean(draws, axis=1)  # (B, cells)


def effects_from_means(means: np.ndarray) -> dict[str, np.ndarray]:
    """Main effects and compounding ratios from (..., 8) cell accuracies."""
    col = {c: means[..., i] for i, c in enumerate(CELLS)}
    out: dict[str, np.ndarray] = {}
    for t in traps.TRAPS:
        on = np.mean([col[c] for c in traps.cells_with(t, True)], axis=0)
        off = np.mean([col[c] for c in traps.cells_with(t, False)], axis=0)
        out[f"main_{t}"] = on - off
    base = col["A0B0C0"]
    with np.errstate(divide="ignore", invalid="ignore"):
        for name, cell in COMBOS.items():
            pred = base * np.prod([col[SINGLE[t]] / base for t in name], axis=0)
            out[f"pred_{name}"] = pred
            out[f"cr_{name}"] = pred / col[cell]
    return out


def factorial_model(scores: list[Score], model: str, resamples: int) -> dict[str, Any]:
    scenes, m = hero_matrix(scores, model)
    if not scenes:
        return {}
    cells = {}
    for i, c in enumerate(CELLS):
        vals = m[:, i][~np.isnan(m[:, i])]
        cells[c] = rate(int(vals.sum()), int(vals.size))
    point_means = np.array([np.nanmean(m[:, i]) if np.any(~np.isnan(m[:, i])) else np.nan for i in range(len(CELLS))])
    point = effects_from_means(point_means)
    draws_means = cluster_bootstrap(m, _cell_means, resamples)
    draws = effects_from_means(draws_means)
    effects: dict[str, Any] = {}
    for key, value in point.items():
        lo, hi = percentile_ci(np.asarray(draws[key]).reshape(-1, 1))
        effects[key] = {"value": clean(float(value)), "lo": clean(float(lo[0])), "hi": clean(float(hi[0]))}
    return {
        "scenes": len(scenes),
        "cells": cells,
        "main_effects": {t: effects[f"main_{t}"] for t in traps.TRAPS},
        "compounding": {
            name: {"observed": cells[cell]["acc"], "predicted": effects[f"pred_{name}"]["value"], "cr": effects[f"cr_{name}"]}
            for name, cell in COMBOS.items()
        },
        "gee": gee_interaction(m, scenes),
        "resamples": resamples,
    }


def gee_interaction(m: np.ndarray, scenes: list[str]) -> dict[str, Any]:
    """GEE logistic regression correct ~ A*B*C, exchangeable correlation within scene."""
    import pandas as pd
    import statsmodels.api as sm
    import statsmodels.formula.api as smf

    rows = []
    for i, scene in enumerate(scenes):
        for j, cell in enumerate(CELLS):
            if not np.isnan(m[i, j]):
                rows.append({"scene": scene, "A": int(cell[1]), "B": int(cell[3]), "C": int(cell[5]), "correct": int(m[i, j])})
    df = pd.DataFrame(rows)
    if df.empty or len(set(df["correct"].tolist())) < 2:
        return {"error": "all replies share one outcome; the model cannot be fitted"}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = smf.gee("correct ~ A * B * C", groups="scene", data=df, family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable())
            fit = model.fit()
        assert fit is not None
        ci = fit.conf_int()
        return {
            term: {"coef": clean(fit.params[term]), "lo": clean(ci.loc[term, 0]), "hi": clean(ci.loc[term, 1]), "p": clean(fit.pvalues[term])}
            for term in fit.params.index
        }
    except Exception as err:  # noqa: BLE001 - separation and singular fits are reported, not hidden
        return {"error": f"{type(err).__name__}: {err}"[:200]}
