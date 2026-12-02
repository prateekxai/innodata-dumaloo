"""FastAPI app (architecture.md 13.1), structured after our MDRS backend (backend/main.py).

Read endpoints serve the factory's files (or their Neon mirror). Two write paths only, both rate
limited: POST /fresh builds and validates one new scene (and asks a model only when the server has
keys and the model is allowed), POST /human-answers stores an anonymous "Beat the AI" answer. The
public API never returns provider keys, internal paths or stack traces (rules.md 12.4).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .db import Store, store_from_env
from .ratelimit import RateLimiter

ALLOWED_ORIGINS = [o for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if o]
FRESH_LIMIT = int(os.environ.get("MDRS_FRESH_RATE_LIMIT", "5"))
ANSWER_LIMIT = int(os.environ.get("MDRS_ANSWER_RATE_LIMIT", "120"))
FRESH_MODELS = tuple(m for m in os.environ.get("MDRS_FRESH_MODELS", "mock").split(",") if m)

app = FastAPI(title="MDRS DataHall API", version="0.1.0", description="Read-mostly mirror of the MDRS DataHall factory results.")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"], allow_headers=["*"])
fresh_limiter = RateLimiter(FRESH_LIMIT)
answer_limiter = RateLimiter(ANSWER_LIMIT)
_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = store_from_env()
    return _store


def set_store(s: Store) -> None:
    """For tests and alternative deployments."""
    global _store
    _store = s


@app.exception_handler(Exception)
async def _no_traces(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"error": "internal error"})


def _client(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/runs")
def runs() -> list[dict[str, Any]]:
    return store().runs()


@app.get("/runs/{run_id}/summary")
def run_summary(run_id: str) -> dict[str, Any]:
    s = store().summary(run_id)
    if s is None:
        raise HTTPException(404, "no analysis for this run")
    return s


@app.get("/tasks")
def tasks(
    run: str | None = None, template: str | None = None, cell: str | None = None, level: str | None = None,
    limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
) -> list[dict[str, Any]]:
    return store().tasks(run, template, cell, level, limit, offset)


@app.get("/tasks/{task_id}")
def task(task_id: str) -> dict[str, Any]:
    t = store().task(task_id)
    if t is None:
        raise HTTPException(404, "unknown task")
    base = os.environ.get("R2_PUBLIC_BASE_URL")
    if base:
        t["image_url"] = f"{base.rstrip('/')}/runs/{t['run_id']}/images/{Path(t['image']).name}"
        t["overlay_url"] = f"{base.rstrip('/')}/runs/{t['run_id']}/overlays/{Path(t['image']).name}"
    return t


@app.get("/models/{model_id}/profile")
def model_profile(model_id: str, run: str = "final") -> dict[str, Any]:
    """Deception Susceptibility Profile: main effects, compounding, funnel, breaking points, errors."""
    s = store().summary(run)
    if s is None or model_id not in s.get("models", {}):
        raise HTTPException(404, "unknown model or run")
    m = s["models"][model_id]
    f = m.get("factorial", {})
    return {
        "model": model_id, "run": run, "simulated": s.get("simulated", True),
        "cells": f.get("cells"), "main_effects": f.get("main_effects"), "compounding": f.get("compounding"),
        "funnel": m.get("funnel"), "perception": m.get("perception"), "breaking_points": m.get("breaking_points"), "errors": m.get("errors"),
    }


class FreshRequest(BaseModel):
    seed: int = Field(ge=0, le=10**7)
    model: str | None = None


@app.post("/fresh")
def fresh(body: FreshRequest, request: Request) -> dict[str, Any]:
    if not fresh_limiter.allow(_client(request)):
        raise HTTPException(429, "rate limit: try again later")
    model = body.model or FRESH_MODELS[0]
    if model not in FRESH_MODELS:
        raise HTTPException(400, f"model must be one of {', '.join(FRESH_MODELS)}")
    from mdrs.core.fresh import run_fresh

    with tempfile.TemporaryDirectory(prefix="mdrs-fresh-") as tmp:
        result = run_fresh(body.seed, (model,), "L2", Path(tmp) / "run", yes=model not in ("mock", "sim-strong", "sim-weak"))
        result.pop("folder", None)  # never leak internal paths
    return result


class HumanAnswer(BaseModel):
    task_id: str = Field(max_length=120)
    session_id: str | None = Field(default=None, max_length=64)
    answer: dict[str, Any]
    time_ms: int | None = Field(default=None, ge=0, le=3_600_000)


@app.post("/human-answers")
def human_answers(body: HumanAnswer, request: Request) -> dict[str, Any]:
    if not answer_limiter.allow(_client(request)):
        raise HTTPException(429, "rate limit: try again later")
    t = store().task(body.task_id)
    if t is None:
        raise HTTPException(404, "unknown task")
    session = body.session_id if body.session_id and re.fullmatch(r"[A-Za-z0-9-]{8,64}", body.session_id) else str(uuid.uuid4())
    correct = _score_human(t, body.answer)
    row = store().add_human_answer(body.task_id, session, body.answer, correct, body.time_ms)
    return {"id": row, "session_id": session, "correct": correct, "reference": t["answer"].get("value") if isinstance(t["answer"], dict) else t["answer"]}


def _score_human(t: dict[str, Any], answer: dict[str, Any]) -> bool | None:
    from mdrs.core.schema import Answer, ModelReply, Task
    from mdrs.evaluation.scoring import score_reply

    try:
        task = Task.model_construct(id=t["id"], template=t["template"], scene_id="-", cell=t.get("cell"), level=t.get("level") or "-",
                                    answer=Answer.model_validate(t["answer"]), answer_format_example=t.get("answer_format_example") or {"offline": [], "at_risk": []})
        reply = ModelReply(model="human", provider="human", condition="image", task_id=t["id"], raw=json.dumps(answer), status="ok", cache_key="-")
        return score_reply(task, reply, None).correct
    except Exception:  # noqa: BLE001 - malformed human input is stored unscored
        return None


@app.get("/leaderboard")
def leaderboard(run: str = "final") -> dict[str, Any]:
    s = store().summary(run) or {"models": {}}
    models = {}
    for m, d in s.get("models", {}).items():
        cells = (d.get("factorial") or {}).get("cells") or {}
        models[m] = {"base": cells.get("A0B0C0", {}).get("acc"), "all_on": cells.get("A1B1C1", {}).get("acc")}
    return {"run": run, "simulated": s.get("simulated", True), "models": models, "humans": store().human_stats()}
