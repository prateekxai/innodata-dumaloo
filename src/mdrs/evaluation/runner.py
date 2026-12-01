"""Evaluation orchestration: jobs, cost guard, retries, cache, scoring, result files (architecture.md
11, rules.md 8). Replies are cached by (model, condition, prompt_hash, image_hash, settings_hash);
a cached reply is never re-asked. The run stops before spending past the cost cap."""

from __future__ import annotations

import csv
import io
import json
import os
import random
import subprocess
import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..core.config import Configs
from ..core.hashing import canonical_json, file_hash, read_json
from ..core.runio import read_tasks, write_jsonl, write_pretty
from ..core.schema import ModelReply, SceneSpec, Score, Task
from ..families.datahall.text_oracle import scene_text
from .cache import ReplyCache, cache_key, settings_hash
from .clients import (
    CallContext,
    FatalClientError,
    ModelClient,
    Request,
    RetryableError,
    make_client,
)
from .prompts import build_prompt
from .scoring import score_reply

Job = tuple[Task, str]  # (task, condition)
OFFLINE = ("mock", "sim")


@dataclass(frozen=True)
class EvalPlan:
    tasks_dir: Path
    results_dir: Path
    model_ids: tuple[str, ...]
    conditions: tuple[str, ...] | None = None  # None: every applicable condition
    max_cost_usd: float | None = None
    workers: int = 4
    yes: bool = False  # real models need explicit confirmation of the cost estimate


def model_entries(cfgs: Configs, ids: tuple[str, ...]) -> list[dict[str, Any]]:
    known = {m["id"]: m for m in cfgs.models["models"] + cfgs.models.get("offline_models", [])}
    missing = [i for i in ids if i not in known]
    if missing:
        raise ValueError(f"unknown model ids: {', '.join(missing)} (see configs/models.yaml)")
    return [known[i] for i in ids]


def conditions_for(task: Task) -> list[str]:
    """Which conditions a task is asked under (AGENT_PROMPT 8.3: text-only and no-image on the
    base scenes; probes and supporting templates with the image; contrast twins as `contrast`)."""
    if task.template == "hero_pdu_failure":
        return ["image", "no_image", "text_only"] if task.cell == "A0B0C0" else ["image"]
    if task.template == "hero_contrast":
        return ["contrast"]
    return ["image"]


def plan_jobs(tasks: list[Task], conditions: tuple[str, ...] | None) -> list[Job]:
    jobs = [(t, c) for t in tasks for c in conditions_for(t)]
    if conditions:
        jobs = [(t, c) for t, c in jobs if c in conditions]
    return sorted(jobs, key=lambda j: (j[0].id, j[1]))


def estimate_cost(n_jobs: int, entry: dict[str, Any], cfgs: Configs) -> float:
    est = cfgs.models.get("estimate_tokens", {"image_in": 2600, "text_in": 900, "out": 2500})
    tokens_in = est["image_in"] + est["text_in"]
    per_call = (tokens_in * float(entry.get("price_in") or 0) + est["out"] * float(entry.get("price_out") or 0)) / 1e6
    return round(n_jobs * per_call, 4)


def reply_cost(entry: dict[str, Any], input_tokens: int, output_tokens: int) -> float:
    return round((input_tokens * float(entry.get("price_in") or 0) + output_tokens * float(entry.get("price_out") or 0)) / 1e6, 6)


def _git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


class CostGuard:
    def __init__(self, cap: float | None) -> None:
        self.cap, self.spent = cap, 0.0
        self._lock = threading.Lock()
        self.stopped = False

    def allow(self, next_estimate: float) -> bool:
        with self._lock:
            if self.cap is not None and self.spent + next_estimate > self.cap:
                self.stopped = True
                return False
            return True

    def add(self, cost: float) -> None:
        with self._lock:
            self.spent += cost


def _ask(
    client: ModelClient, entry: dict[str, Any], req: Request, ctx: CallContext, retries: dict[str, Any], key: str
) -> ModelReply:
    attempts = int(retries["attempts"])
    base, cap = float(retries["base_delay_s"]), float(retries["max_delay_s"])
    last = ""
    for attempt in range(attempts):
        started = time.perf_counter()
        try:
            raw = client.complete(req, ctx)
        except RetryableError as err:
            last = str(err)
            if attempt + 1 < attempts and entry["provider"] not in OFFLINE:
                time.sleep(min(cap, base * 2**attempt) + random.Random(attempt).uniform(0, 1))
            continue
        latency = int((time.perf_counter() - started) * 1000)
        if raw.status == "api_error" and attempt + 1 < attempts and entry["provider"] not in OFFLINE:
            last = raw.error or "api error"
            continue
        return ModelReply(
            model=entry["id"],
            provider=entry["provider"],
            condition=ctx.condition,
            task_id=ctx.task.id,
            raw=raw.text,
            status=raw.status,
            finish_reason=raw.finish_reason,
            error=raw.error,
            input_tokens=raw.input_tokens,
            output_tokens=raw.output_tokens,
            latency_ms=latency if entry["provider"] not in OFFLINE else 0,
            cost_usd=reply_cost(entry, raw.input_tokens, raw.output_tokens) if entry["provider"] not in OFFLINE else 0.0,
            served_model=raw.served_model,
            cache_key=key,
        )
    return ModelReply(
        model=entry["id"], provider=entry["provider"], condition=ctx.condition, task_id=ctx.task.id, raw="",
        status="api_error", error=last[:300] or "failed", cache_key=key,
    )


def run_eval(plan: EvalPlan, cfgs: Configs, progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    tasks = read_tasks(plan.tasks_dir)
    if not tasks:
        raise ValueError(f"no accepted tasks in {plan.tasks_dir / 'tasks.jsonl'}")
    entries = model_entries(cfgs, plan.model_ids)
    jobs = plan_jobs(tasks, plan.conditions)
    eval_cfg = cfgs.eval
    max_tokens = int(eval_cfg["settings"]["max_tokens"])
    real = [e for e in entries if e["provider"] not in OFFLINE]
    estimate = {e["id"]: estimate_cost(len(jobs), e, cfgs) for e in real}
    if real and not plan.yes:
        raise PermissionError(f"estimated cost {estimate} USD for {len(jobs)} jobs per model; re-run with --yes")
    guard = CostGuard(plan.max_cost_usd)
    scenes: dict[str, SceneSpec] = {}
    for t in tasks:
        if t.scene_id not in scenes and (plan.tasks_dir / "scenes" / f"{t.scene_id}.json").is_file():
            scenes[t.scene_id] = SceneSpec.model_validate(read_json(plan.tasks_dir / "scenes" / f"{t.scene_id}.json"))
    by_id = {t.id: t for t in tasks}
    plan.results_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = plan.results_dir / "cache"
    replies: list[ModelReply] = []
    lock = threading.Lock()
    image_hashes: dict[str, str] = {}

    def image_hash(task: Task) -> str:
        if task.id not in image_hashes:
            image_hashes[task.id] = "+".join(file_hash(plan.tasks_dir / p) for p in task.images)
        return image_hashes[task.id]

    for entry in entries:
        client = make_client(entry, cfgs.sim)
        cache = ReplyCache(cache_dir, entry["id"])
        system = " ".join(str(eval_cfg["system_prompt"]).split())
        s_hash = settings_hash(entry, system, max_tokens)
        per_call = estimate_cost(1, entry, cfgs) if entry["provider"] not in OFFLINE else 0.0

        def one(job: Job, entry: dict[str, Any] = entry, client: ModelClient = client, cache: ReplyCache = cache, s_hash: str = s_hash, per_call: float = per_call) -> ModelReply | None:
            task, condition = job
            scene = scenes.get(task.scene_id)
            text = scene_text(scene) if condition == "text_only" and scene is not None else None
            images = [plan.tasks_dir / p for p in task.images] if condition in ("image", "contrast") else []
            prompt = build_prompt(task.question, condition, images, eval_cfg, text)
            key = cache_key(entry["id"], condition, prompt.prompt_hash, image_hash(task) if images else "-", s_hash)
            hit = cache.get(key)
            if hit is not None:
                return hit
            if not guard.allow(per_call):
                return None
            req = Request(prompt.system, prompt.text, prompt.images, max_tokens, entry.get("temperature"), entry.get("effort"))
            reply = _ask(client, entry, req, CallContext(task, condition, scene), eval_cfg["retries"], key)
            guard.add(reply.cost_usd)
            cache.put(reply)
            return reply

        workers = 1 if entry["provider"] in OFFLINE else plan.workers
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(one, job) for job in jobs]
            try:
                for i, fut in enumerate(as_completed(futures), 1):
                    reply = fut.result()
                    if reply is not None:
                        with lock:
                            replies.append(reply)
                    if progress and i % 50 == 0:
                        progress(f"{entry['id']}: {i}/{len(jobs)}")
            except FatalClientError:
                pool.shutdown(cancel_futures=True)
                raise

    replies.sort(key=lambda r: (r.model, r.task_id, r.condition))
    requested = {e["id"]: e["model"] for e in entries}
    scores = [score_reply(by_id[r.task_id], r, scenes.get(by_id[r.task_id].scene_id), requested.get(r.model) if r.provider == "anthropic" else None) for r in replies]
    write_jsonl(plan.results_dir / "replies.jsonl", replies)
    write_jsonl(plan.results_dir / "scores.jsonl", scores)
    (plan.results_dir / "responses.csv").write_text(responses_csv(replies, scores, by_id), encoding="utf-8")
    simulated = all(e["provider"] in OFFLINE for e in entries)
    run_config = {
        "simulated": simulated,
        "models": [{k: e.get(k) for k in ("id", "provider", "model", "lab", "temperature", "effort", "max_long_edge")} for e in entries],
        "settings": {"max_tokens": max_tokens, "retries": eval_cfg["retries"], "concurrency": plan.workers},
        "system_prompt": " ".join(str(eval_cfg["system_prompt"]).split()),
        "prompts_hash": file_hash(cfgs.directory / "eval.yaml"),
        "tasks_dir": str(plan.tasks_dir),
        "git_sha": _git_sha(),
        "docker_image": os.environ.get("MDRS_DOCKER_IMAGE", "not in docker"),
        "date_utc": datetime.now(UTC).strftime("%Y-%m-%d"),
        "jobs_per_model": len(jobs),
        "estimated_cost_usd": estimate,
        "spent_usd": round(guard.spent, 4),
        "stopped_by_cost_cap": guard.stopped,
    }
    write_pretty(plan.results_dir / "run_config.json", run_config)
    summary = summarize_scores(scores)
    summary["simulated"] = simulated
    write_pretty(plan.results_dir / "eval_summary.json", summary)
    return summary


def summarize_scores(scores: list[Score]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for model in sorted({s.model for s in scores}):
        mine = [s for s in scores if s.model == model]
        counted = [s for s in mine if s.correct is not None]
        out[model] = {
            "replies": len(mine),
            "scored": len(counted),
            "correct": sum(bool(s.correct) for s in counted),
            "excluded": dict(Counter(s.excluded for s in mine if s.excluded)),
            "format_errors": sum(s.parse_status == "format_error" for s in mine),
            "by_condition": {
                c: {"correct": sum(bool(s.correct) for s in counted if s.condition == c), "of": sum(1 for s in counted if s.condition == c)}
                for c in sorted({s.condition for s in mine})
            },
        }
    return {"models": out}


RESULT_COLUMNS = ("model", "task_id", "status", "parsed", "question_type", "response", "ref_answer", "correct", "finish_reason", "error")


def responses_csv(replies: list[ModelReply], scores: list[Score], tasks: dict[str, Task]) -> str:
    """The organizers' 10-column results table (NYC Track 2 format; sanity check only)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(RESULT_COLUMNS)
    for reply, score in zip(replies, scores, strict=True):
        task = tasks[reply.task_id]
        status = "ok" if reply.status in ("ok", "truncated", "refusal") else "api_error"
        writer.writerow(
            [
                reply.model,
                f"{reply.task_id}::{reply.condition}" if reply.condition != "image" else reply.task_id,
                status,
                canonical_json(score.parsed) if score.parsed is not None else "",
                task.template,
                reply.raw[:30000],
                canonical_json(task.answer.value),
                "" if score.correct is None else int(score.correct),
                reply.finish_reason or "",
                "length" if reply.status == "truncated" else ("api_error" if reply.status == "api_error" else ""),
            ]
        )
    return buffer.getvalue()


def load_scores(results_dir: Path) -> list[Score]:
    path = results_dir / "scores.jsonl"
    if not path.is_file():
        return []
    return [Score.model_validate(json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
