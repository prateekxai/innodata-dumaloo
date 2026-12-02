"""Stores behind the API: Neon Postgres (DATABASE_URL) or a file-backed fallback that reads run
folders (tasks.jsonl, results/) and keeps human answers in SQLite. The API never writes tasks or
results, only human answers (rules.md 13.1)."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any, LiteralString, Protocol

from mdrs.core.runio import read_jsonl


class Store(Protocol):
    def runs(self) -> list[dict[str, Any]]: ...
    def summary(self, run_id: str) -> dict[str, Any] | None: ...
    def tasks(self, run_id: str | None, template: str | None, cell: str | None, level: str | None, limit: int, offset: int) -> list[dict[str, Any]]: ...
    def task(self, task_id: str) -> dict[str, Any] | None: ...
    def add_human_answer(self, task_id: str, session_id: str, answer: dict[str, Any], correct: bool | None, time_ms: int | None) -> int: ...
    def human_stats(self) -> dict[str, Any]: ...


class FileStore:
    """Reads one or more run folders: each with tasks.jsonl and optionally results/ (or a sibling)."""

    def __init__(self, runs: dict[str, tuple[Path, Path | None]], answers_db: Path) -> None:
        self._runs = runs
        self._tasks: dict[str, dict[str, Any]] = {}
        self._replies: dict[str, list[dict[str, Any]]] = {}
        self._analysis: dict[str, dict[str, Any]] = {}
        for run_id, (tasks_dir, results_dir) in runs.items():
            for row in read_jsonl(tasks_dir / "tasks.jsonl"):
                row["run_id"] = run_id
                self._tasks[row["id"]] = row
            if results_dir and (results_dir / "scores.jsonl").is_file():
                for r, s in zip(read_jsonl(results_dir / "replies.jsonl"), read_jsonl(results_dir / "scores.jsonl"), strict=False):
                    self._replies.setdefault(r["task_id"], []).append({"model": r["model"], "condition": r["condition"], "raw": r["raw"][:2000], "correct": s["correct"], "error_label": s.get("primary_error"), "excluded": s.get("excluded")})
            if results_dir and (results_dir / "analysis.json").is_file():
                self._analysis[run_id] = json.loads((results_dir / "analysis.json").read_text())
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(answers_db), check_same_thread=False)
        self._db.execute("create table if not exists human_answers (id integer primary key autoincrement, task_id text, session_id text, answer text, correct integer, time_ms integer, created_at text default current_timestamp)")
        self._db.commit()

    def runs(self) -> list[dict[str, Any]]:
        out = []
        for run_id in sorted(self._runs):
            a = self._analysis.get(run_id, {})
            out.append({"id": run_id, "tasks": sum(1 for t in self._tasks.values() if t["run_id"] == run_id), "models": sorted(a.get("models", {})), "simulated": a.get("simulated", True)})
        return out

    def summary(self, run_id: str) -> dict[str, Any] | None:
        return self._analysis.get(run_id)

    def tasks(self, run_id: str | None, template: str | None, cell: str | None, level: str | None, limit: int, offset: int) -> list[dict[str, Any]]:
        rows = [t for t in self._tasks.values() if (run_id is None or t["run_id"] == run_id) and (template is None or t["template"] == template) and (cell is None or t.get("cell") == cell) and (level is None or t.get("level") == level)]
        rows.sort(key=lambda t: t["id"])
        return [{"id": t["id"], "run_id": t["run_id"], "template": t["template"], "cell": t.get("cell"), "level": t.get("level"), "image": t["images"][0]} for t in rows[offset : offset + limit]]

    def task(self, task_id: str) -> dict[str, Any] | None:
        t = self._tasks.get(task_id)
        if t is None:
            return None
        return {
            "id": t["id"], "run_id": t["run_id"], "template": t["template"], "cell": t.get("cell"), "level": t.get("level"),
            "question": t["question"], "answer": t["answer"], "trace": t["trace"], "image": t["images"][0],
            "answer_format_example": t["answer_format_example"],
            "validation": {k: v["status"] for k, v in t["validation"].items()}, "replies": self._replies.get(task_id, []),
        }

    def add_human_answer(self, task_id: str, session_id: str, answer: dict[str, Any], correct: bool | None, time_ms: int | None) -> int:
        with self._lock:
            cur = self._db.execute("insert into human_answers (task_id, session_id, answer, correct, time_ms) values (?,?,?,?,?)", (task_id, session_id, json.dumps(answer), None if correct is None else int(correct), time_ms))
            self._db.commit()
            return int(cur.lastrowid or 0)

    def human_stats(self) -> dict[str, Any]:
        with self._lock:
            rows = self._db.execute("select task_id, correct from human_answers where correct is not null").fetchall()
        return {"answers": len(rows), "correct": sum(r[1] for r in rows)}


class PgStore:
    """Neon Postgres, filled by `mdrs sync-db` (schema in migrations/)."""

    def __init__(self, url: str) -> None:
        from psycopg_pool import ConnectionPool

        self.pool = ConnectionPool(url, min_size=0, max_size=4, open=True)

    def _all(self, sql: LiteralString, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        from psycopg.rows import dict_row

        with self.pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, args)
            return list(cur.fetchall())

    def runs(self) -> list[dict[str, Any]]:
        return self._all("select r.id, r.simulated, count(t.id) as tasks from runs r left join tasks t on t.run_id = r.id group by r.id order by r.id")

    def summary(self, run_id: str) -> dict[str, Any] | None:
        rows = self._all("select analysis from run_analysis where run_id = %s", (run_id,))
        return rows[0]["analysis"] if rows else None

    def tasks(self, run_id: str | None, template: str | None, cell: str | None, level: str | None, limit: int, offset: int) -> list[dict[str, Any]]:
        return self._all(
            "select id, run_id, template, cell, level, image_keys[1] as image from tasks where (%s::text is null or run_id = %s) "
            "and (%s::text is null or template = %s) and (%s::text is null or cell = %s) and (%s::text is null or level = %s) order by id limit %s offset %s",
            (run_id, run_id, template, template, cell, cell, level, level, limit, offset),
        )

    def task(self, task_id: str) -> dict[str, Any] | None:
        rows = self._all("select id, run_id, template, cell, level, question, answer, image_keys[1] as image, validation from tasks where id = %s", (task_id,))
        if not rows:
            return None
        t = rows[0]
        t["replies"] = self._all("select r.model_id as model, r.condition, left(r.raw, 2000) as raw, s.correct, s.error_label from responses r left join scores s on s.response_id = r.id where r.task_id = %s order by r.model_id", (task_id,))
        return t

    def add_human_answer(self, task_id: str, session_id: str, answer: dict[str, Any], correct: bool | None, time_ms: int | None) -> int:
        from psycopg.types.json import Jsonb

        with self.pool.connection() as conn, conn.cursor() as cur:
            cur.execute("insert into human_answers (task_id, session_id, answer, correct, time_ms) values (%s,%s,%s,%s,%s) returning id", (task_id, session_id, Jsonb(answer), correct, time_ms))
            row = cur.fetchone()
            conn.commit()
            return int(row[0]) if row else 0

    def human_stats(self) -> dict[str, Any]:
        rows = self._all("select count(*) as answers, coalesce(sum(case when correct then 1 else 0 end), 0) as correct from human_answers where correct is not null")
        return rows[0] if rows else {"answers": 0, "correct": 0}


def store_from_env() -> Store:
    url = os.environ.get("DATABASE_URL")
    if url:
        return PgStore(url)
    runs: dict[str, tuple[Path, Path | None]] = {}
    for spec in os.environ.get("MDRS_API_RUNS", "final=tasks/final:results/final").split(","):
        run_id, _, paths = spec.partition("=")
        tasks_dir, _, results_dir = paths.partition(":")
        if Path(tasks_dir, "tasks.jsonl").is_file():
            runs[run_id] = (Path(tasks_dir), Path(results_dir) if results_dir else None)
    return FileStore(runs, Path(os.environ.get("MDRS_ANSWERS_DB", "human_answers.sqlite3")))
