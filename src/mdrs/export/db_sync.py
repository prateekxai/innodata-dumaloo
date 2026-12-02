"""`mdrs sync-db`: mirror a task folder and its results into Neon Postgres and Cloudflare R2.

Files stay the source of truth (rules.md 1.4, 13.1): this only copies them. Needs DATABASE_URL
(and R2_* for --r2). Migrations in migrations/ are applied in order, idempotently.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, LiteralString, cast

from ..core.hashing import read_json
from ..core.runio import read_jsonl, read_tasks

ROOT = Path(__file__).resolve().parents[3]


def r2_client() -> Any:
    import boto3

    account = os.environ["R2_ACCOUNT_ID"]
    return boto3.client(
        "s3",
        endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )


def run_id_for(tasks_dir: Path) -> str:
    cfg = read_json(tasks_dir / "run_config.json") if (tasks_dir / "run_config.json").is_file() else {}
    return str(cfg.get("set") or tasks_dir.name)


def plan_rows(tasks_dir: Path, results_dir: Path | None) -> dict[str, list[dict[str, Any]]]:
    run_id = run_id_for(tasks_dir)
    tasks = read_tasks(tasks_dir)
    analysis = read_json(results_dir / "analysis.json") if results_dir and (results_dir / "analysis.json").is_file() else None
    rc = read_json(results_dir / "run_config.json") if results_dir and (results_dir / "run_config.json").is_file() else {}
    scenes = {}
    for t in tasks:
        if t.scene_id not in scenes:
            scenes[t.scene_id] = {"id": t.scene_id, "run_id": run_id, "seed": t.base_seed, "scene_hash": t.scene_hash, "scene": read_json(tasks_dir / "scenes" / f"{t.scene_id}.json")}
    rows: dict[str, list[dict[str, Any]]] = {
        "runs": [{"id": run_id, "git_sha": rc.get("git_sha"), "generator_version": tasks[0].generator_version if tasks else None, "simulated": bool(rc.get("simulated", True)), "config": read_json(tasks_dir / "run_config.json") if (tasks_dir / "run_config.json").is_file() else {}}],
        "scenes": list(scenes.values()),
        "tasks": [
            {"id": t.id, "run_id": run_id, "scene_id": t.scene_id, "template": t.template, "cell": t.cell, "level": t.level,
             "variant": t.variant.model_dump() if t.variant else None, "question": t.question, "answer": t.answer.model_dump(),
             "image_keys": [f"runs/{run_id}/images/{Path(p).name}" for p in t.images], "validation": {k: v.status for k, v in t.validation.items()}}
            for t in tasks
        ],
        "responses": [],
        "run_analysis": [{"run_id": run_id, "analysis": analysis}] if analysis else [],
    }
    if results_dir:
        scores = read_jsonl(results_dir / "scores.jsonl")
        for r, s in zip(read_jsonl(results_dir / "replies.jsonl"), scores, strict=False):
            rows["responses"].append({**r, "score": s})
    return rows


def sync(tasks_dir: Path, results_dir: Path | None, r2: bool, dry_run: bool) -> dict[str, Any]:
    rows = plan_rows(tasks_dir, results_dir)
    counts = {k: len(v) for k, v in rows.items()}
    if dry_run:
        return {"dry_run": True, "would_write": counts}
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set (see .env.example)")
    import psycopg
    from psycopg.types.json import Jsonb

    with psycopg.connect(url) as conn, conn.cursor() as cur:
        for sql in sorted((ROOT / "migrations").glob("*.sql")):
            cur.execute(cast(LiteralString, sql.read_text()))  # trusted files from migrations/
        run = rows["runs"][0]
        cur.execute(
            "insert into runs (id, git_sha, generator_version, simulated, config) values (%s,%s,%s,%s,%s) "
            "on conflict (id) do update set git_sha=excluded.git_sha, simulated=excluded.simulated, config=excluded.config",
            (run["id"], run["git_sha"], run["generator_version"], run["simulated"], Jsonb(run["config"])),
        )
        for s in rows["scenes"]:
            cur.execute("insert into scenes (id, run_id, seed, scene_hash, scene) values (%s,%s,%s,%s,%s) on conflict (id) do update set scene=excluded.scene, scene_hash=excluded.scene_hash",
                        (s["id"], s["run_id"], s["seed"], s["scene_hash"], Jsonb(s["scene"])))
        for t in rows["tasks"]:
            cur.execute(
                "insert into tasks (id, run_id, scene_id, template, cell, level, variant, question, answer, image_keys, validation) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (id) do update set answer=excluded.answer, validation=excluded.validation",
                (t["id"], t["run_id"], t["scene_id"], t["template"], t["cell"], t["level"], Jsonb(t["variant"]), t["question"], Jsonb(t["answer"]), t["image_keys"], Jsonb(t["validation"])),
            )
        for r in rows["responses"]:
            cur.execute("insert into models (id, provider, model_string) values (%s,%s,%s) on conflict (id) do nothing", (r["model"], r["provider"], r.get("served_model")))
            cur.execute(
                "insert into responses (task_id, model_id, condition, raw, parsed, finish_reason, error, latency_ms, cost_usd) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (task_id, model_id, condition) do update set raw=excluded.raw returning id",
                (r["task_id"], r["model"], r["condition"], r["raw"], Jsonb(r["score"].get("parsed")), r.get("finish_reason"), r.get("error"), r.get("latency_ms"), r.get("cost_usd")),
            )
            rid = cur.fetchone()[0]  # type: ignore[index]
            cur.execute("insert into scores (response_id, correct, error_label, details) values (%s,%s,%s,%s) on conflict (response_id) do update set correct=excluded.correct",
                        (rid, r["score"].get("correct"), r["score"].get("primary_error"), Jsonb(r["score"].get("details", {}))))
        for a in rows["run_analysis"]:
            cur.execute("insert into run_analysis (run_id, analysis) values (%s,%s) on conflict (run_id) do update set analysis=excluded.analysis", (a["run_id"], Jsonb(a["analysis"])))
        conn.commit()
    uploaded = 0
    if r2:
        client, bucket = r2_client(), os.environ["R2_BUCKET"]
        run_id = rows["runs"][0]["id"]
        for path in sorted((tasks_dir / "images").glob("*.png")):
            client.upload_file(str(path), bucket, f"runs/{run_id}/images/{path.name}", ExtraArgs={"ContentType": "image/png"})
            uploaded += 1
        if results_dir and (results_dir / "report.html").is_file():
            client.upload_file(str(results_dir / "report.html"), bucket, f"runs/{run_id}/report/index.html", ExtraArgs={"ContentType": "text/html"})
    return {"written": counts, "r2_images": uploaded, "database": json.dumps(url.split("@")[-1].split("/")[0])}
