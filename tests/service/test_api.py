"""API tests on the file-backed store (no Postgres, no network, no model calls)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main
from api.db import FileStore
from api.ratelimit import RateLimiter
from mdrs.core.runio import write_jsonl
from mdrs.core.schema import Answer, CheckResult, Dials, Task, TrapFlags

DIALS = Dials(racks=8, servers_per_rack=8, crossings=12, led_px=10, distractors=8, hidden_faults=2)


def _task(i: int, cell: str) -> Task:
    return Task(
        id=f"dh-s{i:04d}-{cell}-hero", template="hero_pdu_failure", generator_version="t", base_seed=i,
        scene_id=f"dh-s{i:04d}", scene_hash="h", level="L2", dials=DIALS, variant=TrapFlags.from_cell(cell), cell=cell,
        presentation="composite", images=[f"images/dh-s{i:04d}-{cell}.png"], image_hashes=["x"], pixel_hashes=["x"],
        layouts=["l"], question="q", answer_format_example={"offline": ["R99-S01"], "at_risk": ["R98-S02"]},
        answer=Answer(type="set_pair", value={"offline": ["R01-S01"], "at_risk": ["R01-S03"]}), depends_on=[], trace=["t"],
        validation={"schema": CheckResult(status="pass")},
    )


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    run = tmp_path / "run"
    write_jsonl(run / "tasks.jsonl", [_task(i, c) for i in range(3) for c in ("A0B0C0", "A1B1C1")])
    (run / "results").mkdir()
    (run / "results" / "analysis.json").write_text(json.dumps({"simulated": True, "models": {"sim-strong": {"factorial": {"cells": {"A0B0C0": {"acc": 0.9}, "A1B1C1": {"acc": 0.3}}}}}}))
    main.set_store(FileStore({"final": (run, run / "results")}, tmp_path / "answers.sqlite3"))
    main.answer_limiter = RateLimiter(3)
    return TestClient(main.app)


def test_health_runs_tasks(client: TestClient):
    assert client.get("/health").json() == {"status": "ok"}
    runs = client.get("/runs").json()
    assert runs[0]["id"] == "final" and runs[0]["tasks"] == 6 and runs[0]["simulated"] is True
    rows = client.get("/tasks", params={"cell": "A1B1C1"}).json()
    assert len(rows) == 3 and all(r["cell"] == "A1B1C1" for r in rows)
    one = client.get(f"/tasks/{rows[0]['id']}").json()
    assert one["question"] == "q" and one["validation"] == {"schema": "pass"}
    assert client.get("/tasks/nope").status_code == 404


def test_summary_profile_leaderboard(client: TestClient):
    assert client.get("/runs/final/summary").json()["simulated"] is True
    prof = client.get("/models/sim-strong/profile").json()
    assert prof["cells"]["A0B0C0"]["acc"] == 0.9
    assert client.get("/models/unknown/profile").status_code == 404
    board = client.get("/leaderboard").json()
    assert board["models"]["sim-strong"] == {"base": 0.9, "all_on": 0.3}


def test_human_answers_are_scored_and_rate_limited(client: TestClient):
    tid = "dh-s0000-A0B0C0-hero"
    ok = client.post("/human-answers", json={"task_id": tid, "answer": {"offline": ["R01-S01"], "at_risk": ["R01-S03"]}, "time_ms": 5000}).json()
    assert ok["correct"] is True and len(ok["session_id"]) >= 8
    wrong = client.post("/human-answers", json={"task_id": tid, "answer": {"offline": [], "at_risk": []}}).json()
    assert wrong["correct"] is False
    assert client.post("/human-answers", json={"task_id": "nope", "answer": {}}).status_code == 404
    assert client.post("/human-answers", json={"task_id": tid, "answer": {}}).status_code == 429
    assert client.get("/leaderboard").json()["humans"] == {"answers": 2, "correct": 1}


def test_fresh_rejects_unlisted_models(client: TestClient):
    r = client.post("/fresh", json={"seed": 1, "model": "claude-opus-5-5"})
    assert r.status_code == 400 and "/" not in r.json()["detail"].split(":")[-1]


def test_rate_limiter_window():
    rl = RateLimiter(2, window_s=10)
    assert rl.allow("a", 0) and rl.allow("a", 1) and not rl.allow("a", 2)
    assert rl.allow("a", 11.5)
