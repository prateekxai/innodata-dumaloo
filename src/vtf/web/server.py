"""`vtf serve`: a local web app over the whole pipeline.

It uses only the standard library. Every pipeline step (generate, pairs, photos, ocr, models, audit,
report, compare, rebuild) runs as the same `vtf` command line would run it, in a background job
whose output streams to the page, so the web app and the CLI always behave the same. The page
browses runs in out/ (yours) and samples/ (committed, read-only here): tasks with their checks,
contrast twins, photo twins and model replies, scored with the same function as `vtf models`.

The server binds to 127.0.0.1 by default and is meant for one person on their own machine.
"""

from __future__ import annotations

import hashlib
import html
import hmac
import itertools
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .accounts import AccountError, Accounts

STATIC = Path(__file__).parent / "static"
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:-]{0,99}$")
KEY_NAMES = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "CEREBRAS_API_KEY")
TITLE_FILE = "kernle_run.json"  # the run's display name, as typed on the New run page
WRITABLE = "out"  # runs in samples/ are committed results: browse, audit and compare them, don't change them
TESSERACT_DIRS = (
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR",
)


class BadRequest(Exception):
    pass


def _int(value: Any, low: int, high: int, name: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise BadRequest(f"{name} must be a whole number") from None
    if not low <= number <= high:
        raise BadRequest(f"{name} must be between {low} and {high}")
    return number


def _float(value: Any, low: float, high: float, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise BadRequest(f"{name} must be a number") from None
    if not low <= number <= high:
        raise BadRequest(f"{name} must be between {low} and {high}")
    return number


# ---------------------------------------------------------------- jobs


class Job:
    _ids = itertools.count(1)

    def __init__(self, title: str, steps: list[list[str]], run: dict[str, str] | None, owner: int | None = None) -> None:
        self.id = next(self._ids)
        self.owner = owner  # the account that started it (None without accounts)
        self.title = title
        self.steps = steps
        self.run = run
        self.status = "queued"
        self.step = 0
        self.lines: list[str] = []
        self.partial = ""
        self.created = time.time()
        self.started: float | None = None
        self.ended: float | None = None
        self.returncode: int | None = None
        self.proc: subprocess.Popen[bytes] | None = None
        self.cancelled = False

    def view(self, since: int = 0) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "run": self.run,
            "step": self.step,
            "steps": [" ".join(["vtf", *s]) for s in self.steps],
            "created": self.created,
            "started": self.started,
            "ended": self.ended,
            "returncode": self.returncode,
            "line_count": len(self.lines),
            "lines": self.lines[since:],
            "partial": self.partial,
        }


class JobRunner:
    """Runs jobs one at a time, in order, so steps on the same run never overlap."""

    def __init__(self, base: Path, env: dict[str, str]) -> None:
        self.base = base
        self.env = env
        self.jobs: dict[int, Job] = {}
        self.queue: deque[Job] = deque()
        self.lock = threading.Condition()
        threading.Thread(target=self._worker, daemon=True).start()

    def submit(self, title: str, steps: list[list[str]], run: dict[str, str] | None, owner: int | None = None) -> Job:
        job = Job(title, steps, run, owner)
        with self.lock:
            self.jobs[job.id] = job
            self.queue.append(job)
            self.lock.notify()
        return job

    def cancel(self, job_id: int) -> bool:
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None or job.status not in ("queued", "running"):
                return False
            job.cancelled = True
            if job.status == "queued":
                self.queue.remove(job)
                job.status, job.ended = "cancelled", time.time()
            elif job.proc is not None:
                job.proc.terminate()
        return True

    def busy_runs(self, owner: int | None = None) -> set[tuple[str, str]]:
        with self.lock:
            return {
                (j.run["root"], j.run["name"])
                for j in self.jobs.values()
                if j.run and j.owner == owner and j.status in ("queued", "running")
            }

    def _worker(self) -> None:
        while True:
            with self.lock:
                while not self.queue:
                    self.lock.wait()
                job = self.queue.popleft()
                job.status, job.started = "running", time.time()
            ok = True
            for index, argv in enumerate(job.steps):
                job.step = index
                job.lines.append(f"$ vtf {' '.join(argv)}")
                code = self._execute(job, argv)
                if code != 0:
                    job.returncode = code
                    ok = False
                    break
            with self.lock:
                job.ended = time.time()
                if job.cancelled:
                    job.status = "cancelled"
                    job.lines.append("Cancelled.")
                else:
                    job.status = "done" if ok else "failed"
                    if ok:
                        job.returncode = 0

    def _execute(self, job: Job, argv: list[str]) -> int:
        try:
            proc = subprocess.Popen(
                [sys.executable, "-m", "vtf", *argv],
                cwd=self.base,
                env=self.env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
            )
        except OSError as err:
            job.lines.append(f"Could not start: {err}")
            return 1
        job.proc = proc
        assert proc.stdout is not None
        buffer = ""
        while True:
            chunk = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(4096)
            if not chunk:
                break
            buffer += chunk.decode("utf-8", errors="replace")
            # Progress bars redraw with \r: keep only the latest state of the current line.
            while True:
                cut = min((i for i in (buffer.find("\n"), buffer.find("\r")) if i >= 0), default=-1)
                if cut < 0:
                    break
                piece, sep, buffer = buffer[:cut], buffer[cut], buffer[cut + 1 :]
                if sep == "\n":
                    line = (job.partial if not piece else piece).rstrip()
                    if line:
                        job.lines.append(line)
                    job.partial = ""
                elif piece.strip():
                    job.partial = piece.rstrip()
            if buffer.strip():
                job.partial = buffer.rstrip()
        if buffer.strip():
            job.lines.append(buffer.rstrip())
        job.partial = ""
        code = proc.wait()
        job.proc = None
        return code


# ---------------------------------------------------------------- runs


class Runs:
    def __init__(self, base: Path, out_rel: str = "out") -> None:
        # out_rel is out/users/<id> for a signed-in account, so everyone has their own runs.
        self.rel = {"out": out_rel, "samples": "samples"}
        self.roots = {"out": base / out_rel, "samples": base / "samples"}
        self._cache: dict[Path, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def path(self, root: str, name: str, must_exist: bool = True) -> Path:
        if root not in self.roots or not NAME.match(name):
            raise BadRequest("unknown run")
        path = self.roots[root] / name
        if must_exist and not (path / "tasks.jsonl").is_file():
            raise FileNotFoundError(f"{root}/{name}")
        return path

    def _cached(self, path: Path, load: Any) -> Any:
        if not path.is_file():
            return None
        stamp = path.stat().st_mtime
        with self._lock:
            hit = self._cache.get(path)
            if hit and hit[0] == stamp:
                return hit[1]
        value = load(path)
        with self._lock:
            self._cache[path] = (stamp, value)
        return value

    def json(self, path: Path) -> Any:
        return self._cached(path, lambda p: json.loads(p.read_text(encoding="utf-8")))

    def jsonl(self, path: Path) -> list[dict[str, Any]]:
        def load(p: Path) -> list[dict[str, Any]]:
            return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]

        return self._cached(path, load) or []

    def listing(self, busy: set[tuple[str, str]]) -> list[dict[str, Any]]:
        rows = []
        for root, folder in self.roots.items():
            if not folder.is_dir():
                continue
            for run in sorted(folder.iterdir()):
                if not (run / "tasks.jsonl").is_file():
                    continue
                summary = self.json(run / "summary.json") or {}
                models = (self.json(run / "model_summary.json") or {}).get("models", {})
                rows.append({
                    "root": root,
                    "name": run.name,
                    "title": self.title(run),
                    "family": summary.get("family"),
                    "seed": summary.get("seed"),
                    "accepted": summary.get("accepted"),
                    "candidates": summary.get("candidates"),
                    "modified": (run / "tasks.jsonl").stat().st_mtime,
                    "steps": self.steps(run),
                    "models": list(models),
                    "writable": root == WRITABLE,
                    "busy": (root, run.name) in busy,
                })
        rows.sort(key=lambda r: (r["root"] != "out", -r["modified"] if r["root"] == "out" else 0, r["name"]))
        return rows

    def title(self, run: Path) -> str:
        return str((self.json(run / TITLE_FILE) or {}).get("title") or run.name)

    @staticmethod
    def steps(run: Path) -> dict[str, bool]:
        return {
            "generate": (run / "tasks.jsonl").is_file(),
            "pairs": (run / "pairs.jsonl").is_file(),
            "photos": (run / "photos.jsonl").is_file(),
            "ocr": (run / "ocr_summary.json").is_file(),
            "ocr_photos": (run / "photo_ocr_summary.json").is_file(),
            "models": (run / "model_summary.json").is_file(),
            "audit": (run / "audit.html").is_file() or (run / "audit-photos.html").is_file(),
            "audit_results": (run / "audit_summary.json").is_file() or (run / "photo_audit_summary.json").is_file(),
            "report": (run / "report.html").is_file(),
        }

    def overview(self, root: str, name: str) -> dict[str, Any]:
        run = self.path(root, name)
        read = lambda f: self.json(run / f)  # noqa: E731
        model_summary = read("model_summary.json") or {}
        models = {}
        for model, m in (model_summary.get("models") or {}).items():
            models[model] = {
                "with_image": m.get("with_image"),
                "blind": m.get("blind"),
                "blind_open_ended": m.get("blind_open_ended"),
                "pairs": m.get("pairs"),
                "photos": {k: v for k, v in (m.get("photos") or {}).items() if k in ("of", "photo_correct", "clean_correct")},
                "cost_usd": m.get("cost_usd"),
                "errors": m.get("errors"),
                "breaks_at": m.get("breaks_at"),
            }
        config = read("config.json")
        return {
            "root": root,
            "name": name,
            "title": self.title(run),
            "writable": root == WRITABLE,
            "steps": self.steps(run),
            "summary": read("summary.json"),
            "pairs": read("pairs_summary.json"),
            "photos": read("photos_summary.json"),
            "ocr": _trim_ocr(read("ocr_summary.json")),
            "ocr_photos": _trim_ocr(read("photo_ocr_summary.json")),
            "models": models,
            "audit": read("audit_summary.json"),
            "audit_photos": read("photo_audit_summary.json"),
            "config": config,
            "files": sorted(p.name for p in run.iterdir() if p.is_file() and p.suffix in (".html", ".json", ".jsonl") and p.name != TITLE_FILE),
        }

    def tasks(self, root: str, name: str, query: dict[str, str]) -> dict[str, Any]:
        run = self.path(root, name)
        view = query.get("view", "tasks")
        source = {"tasks": "tasks.jsonl", "rejected": "rejected.jsonl", "photos": "photos.jsonl"}.get(view)
        if source is None:
            raise BadRequest("view must be tasks, rejected or photos")
        tasks = self.jsonl(run / source)
        templates = sorted({t["template"] for t in tasks})
        verdicts = self._verdicts(run)
        pairs = {p["a"]: p for p in self.jsonl(run / "pairs.jsonl")}
        photos = {t["id"].removesuffix("-photo"): t for t in self.jsonl(run / "photos.jsonl")}

        rows = tasks
        if query.get("template"):
            rows = [t for t in rows if t["template"] == query["template"]]
        if query.get("q"):
            needle = query["q"].lower()
            rows = [t for t in rows if needle in t["question"].lower() or needle in t["id"].lower()]
        if query.get("filter") == "model_wrong":
            rows = [t for t in rows if any(not v.get("image", True) or v.get("photo") is False for v in verdicts.get(_base_id(t["id"]), {}).values())]
        offset = _int(query.get("offset", 0), 0, 10**7, "offset")
        limit = _int(query.get("limit", 24), 1, 200, "limit")
        page = []
        for t in rows[offset : offset + limit]:
            base_id = _base_id(t["id"])
            pair = pairs.get(base_id)
            photo = photos.get(base_id)
            page.append({
                **_light(t),
                "verdicts": verdicts.get(base_id, {}),
                "pair": _light_pair(pair) if pair and view == "tasks" else None,
                "photo": {"id": photo["id"], "image": photo["image"]} if photo and view == "tasks" else None,
            })
        return {"total": len(rows), "all": len(tasks), "templates": templates, "offset": offset, "tasks": page}

    def task(self, root: str, name: str, task_id: str, view: str = "tasks") -> dict[str, Any]:
        run = self.path(root, name)
        source = {"tasks": "tasks.jsonl", "rejected": "rejected.jsonl", "photos": "photos.jsonl"}.get(view, "tasks.jsonl")
        candidates = itertools.chain(
            self.jsonl(run / source),
            (p["b"] for p in self.jsonl(run / "pairs.jsonl")),  # contrast twins
            self.jsonl(run / "photos.jsonl"),  # photo twins
        )
        t = next((c for c in candidates if c["id"] == task_id), None)
        if t is None:
            raise FileNotFoundError(task_id)
        base_id = _base_id(t["id"])
        replies = []
        for record in self.jsonl(run / "model_checks.jsonl"):
            if record.get("task") == base_id:
                replies.append({
                    "model": record["model"],
                    **{kind: _reply(record.get(kind)) for kind in ("image", "blind", "pair", "photo")},
                })
        return {"task": t, "replies": replies}

    def _verdicts(self, run: Path) -> dict[str, dict[str, dict[str, bool | None]]]:
        path = run / "model_checks.jsonl"

        def load(p: Path) -> dict[str, dict[str, dict[str, bool | None]]]:
            out: dict[str, dict[str, dict[str, bool | None]]] = {}
            for line in p.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                out.setdefault(r["task"], {})[_short_model(r["model"])] = {
                    kind: (r[kind] or {}).get("correct") for kind in ("image", "blind", "pair", "photo") if r.get(kind)
                }
            return out

        return self._cached(path, load) or {}


def _base_id(task_id: str) -> str:
    return task_id.removesuffix("-photo")


def _short_model(name: str) -> str:
    return name.replace(" (high effort)", "").replace("claude-", "")


def _light(t: dict[str, Any]) -> dict[str, Any]:
    failed = {k: v for k, v in t.get("validation", {}).items() if v.get("status") == "fail"}
    return {
        "id": t["id"],
        "image": t["image"],
        "template": t["template"],
        "skill": t.get("skill"),
        "question": t["question"],
        "answer": t["answer"],
        "trace": t.get("trace", []),
        "checks": {k: v.get("status") for k, v in t.get("validation", {}).items()},
        "failed": {k: v.get("reason") or v.get("code") for k, v in failed.items()},
        "level": (t.get("scene") or {}).get("level"),
    }


def _light_pair(p: dict[str, Any]) -> dict[str, Any]:
    b = p["b"]
    return {"id": b["id"], "image": b["image"], "answer": b["answer"], "change": p.get("change"), "question": b["question"]}


def _reply(entry: dict[str, Any] | None) -> dict[str, Any] | None:
    if not entry:
        return None
    return {k: entry.get(k) for k in ("reply", "correct", "served_by", "stop_reason", "cost_usd")}


def _trim_ocr(summary: dict[str, Any] | None) -> dict[str, Any] | None:
    if not summary:
        return None
    return {**{k: v for k, v in summary.items() if k != "misses"}, "misses": summary.get("misses", [])[:20]}


# ---------------------------------------------------------------- commands


def run_slug(title: str) -> str:
    """A folder name made from a display name: "Hard charts #1" -> "Hard-charts-1"."""
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", title)
    return re.sub(r"^[^A-Za-z0-9]+", "", slug)[:80].rstrip("-._")


def run_title(spec: dict[str, Any]) -> str:
    """The display name a generate/pipeline request asked for ("" for the default)."""
    return str((spec.get("options") or {}).get("name") or "").strip()


def build_command(runs: Runs, base: Path, spec: dict[str, Any]) -> tuple[str, list[list[str]], dict[str, str] | None]:
    """Turn a request from the page into vtf command lines, checking every value."""
    from ..clients import EFFORTS
    from ..families import FAMILIES

    command = spec.get("command")
    opts = spec.get("options") or {}
    run_ref = spec.get("run") or {}

    def run_path(writable: bool) -> tuple[str, dict[str, str]]:
        root, name = run_ref.get("root", ""), run_ref.get("name", "")
        runs.path(root, name)
        if writable and root != WRITABLE:
            raise BadRequest("committed samples are read-only here: generate a run in out/ to change it")
        return f"{runs.rel[root]}/{name}", {"root": root, "name": name}

    if command in ("generate", "pipeline"):
        family = opts.get("family", "charts")
        if family not in FAMILIES:
            raise BadRequest(f"unknown family {family!r}")
        n = _int(opts.get("n", 100), 1, 5000, "Number of tasks")
        seed = _int(opts.get("seed", 42), 0, 2**31 - 1, "Seed")
        title = run_title(spec)
        if len(title) > 80 or any(ord(c) < 32 or c in "<>" for c in title):
            raise BadRequest("Run name: up to 80 characters, without < or >")
        name = run_slug(title) or f"{family}-seed{seed}"
        if not NAME.match(name):
            raise BadRequest("Run name needs at least one letter or digit")
        if (runs.roots["out"] / name).exists() and not opts.get("overwrite"):
            raise BadRequest(f"out/{name} already exists: pick another name or tick overwrite")
        argv = ["generate", "--family", family, "--n", str(n), "--seed", str(seed), "--out", f"{runs.rel['out']}/{name}"]
        config = opts.get("config")
        if config:
            path = base / "configs" / config
            if not NAME.match(config) or not path.is_file():
                raise BadRequest(f"unknown config {config!r}")
            if not config.startswith((f"{family}.", f"{family}-")):
                raise BadRequest(f"{config} is a config for another family; pick one written for {family}")
            argv[1:1] = ["--config", f"configs/{config}"]
        steps = [argv]
        if command == "pipeline":
            target = f"{runs.rel['out']}/{name}"
            steps += [["pairs", target], ["photos", target]]
            if opts.get("ocr", True):
                steps += [["ocr", target], ["ocr", target, "--photos"]]
        title = f"{'Pipeline' if command == 'pipeline' else 'Generate'} {title or f'out/{name}'}"
        return title, steps, {"root": "out", "name": name}

    if command in ("pairs", "photos"):
        target, ref = run_path(True)
        share = _float(opts.get("share", 1.0), 0.0, 1.0, "Share")
        seed = _int(opts.get("seed", 0), 0, 2**31 - 1, "Seed")
        return f"{command.capitalize()} {target}", [[command, target, "--share", str(share), "--seed", str(seed)]], ref

    if command == "ocr":
        target, ref = run_path(True)
        argv = ["ocr", target, "--workers", str(_int(opts.get("workers", 4), 1, 32, "Workers"))]
        if opts.get("photos"):
            argv.append("--photos")
        return f"OCR {target}{' (photos)' if opts.get('photos') else ''}", [argv], ref

    if command == "models":
        target, ref = run_path(True)
        models = opts.get("models") or []
        if isinstance(models, str):
            models = [m.strip() for m in models.split(",")]
        models = [m for m in models if m]
        if not models or not all(MODEL_ID.match(m) for m in models):
            raise BadRequest("give at least one model id")
        effort = opts.get("effort", "high")
        if effort not in EFFORTS:
            raise BadRequest(f"effort must be one of {', '.join(EFFORTS)}")
        argv = ["models", target]
        for m in models:
            argv += ["-m", m]
        argv += [
            "--effort", effort,
            "--sample", str(_int(opts.get("sample", 10), 0, 100000, "Sample")),
            "--seed", str(_int(opts.get("seed", 0), 0, 2**31 - 1, "Seed")),
            "--workers", str(_int(opts.get("workers", 8), 1, 32, "Workers")),
        ]
        return f"Models {', '.join(models)} on {target}", [argv], ref

    if command == "audit":
        target, ref = run_path(False)
        argv = [
            "audit", target,
            "--n", str(_int(opts.get("n", 50), 1, 5000, "Tasks")),
            "--seed", str(_int(opts.get("seed", 0), 0, 2**31 - 1, "Seed")),
            "--targeted", str(_int(opts.get("targeted", 10), 0, 1000, "Targeted")),
        ]
        if opts.get("photos"):
            argv.append("--photos")
        return f"Audit page {target}", [argv], ref

    if command == "report":
        target, ref = run_path(True)
        return f"Report {target}", [["report", target]], ref

    if command == "compare":
        target, ref = run_path(False)
        other = opts.get("other") or {}
        runs.path(other.get("root", ""), other.get("name", ""))
        return f"Compare {target}", [["compare", target, f"{runs.rel[other['root']]}/{other['name']}"]], ref

    if command == "rebuild":
        target, ref = run_path(False)
        task_id = opts.get("task", "")
        if not NAME.match(task_id):
            raise BadRequest("unknown task id")
        source = "rejected.jsonl" if opts.get("rejected") else "tasks.jsonl"
        return f"Rebuild {task_id}", [["rebuild", task_id, "--tasks", f"{target}/{source}"]], ref

    raise BadRequest(f"unknown command {command!r}")


# ---------------------------------------------------------------- .env keys


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.is_file():
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.removeprefix("export ").strip()] = value.strip().strip("'\"")
    return values


def write_env_key(path: Path, key: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    out, done = [], False
    for raw in lines:
        stripped = raw.strip().removeprefix("export ").strip()
        if stripped.startswith(f"{key}="):
            if value and not done:
                out.append(f"{key}={value}")
            done = True
            continue
        out.append(raw)
    if value and not done:
        out.append(f"{key}={value}")
    path.write_text("\n".join(out) + ("\n" if out else ""), encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- HTTP


class App:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.runs = Runs(base)
        env = dict(os.environ)
        env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", COLUMNS="120", VTF_PROGRESS="1")
        if shutil.which("tesseract") is None:
            for folder in TESSERACT_DIRS:
                if (folder / ("tesseract.exe" if os.name == "nt" else "tesseract")).is_file():
                    env["PATH"] = f"{folder}{os.pathsep}{env.get('PATH', '')}"
                    os.environ["PATH"] = env["PATH"]
                    break
        self.jobs = JobRunner(base, env)
        self.accounts = Accounts(base / "out" / ".accounts" / "users.sqlite3") if SECURITY.accounts else None
        self._user_runs: dict[int, Runs] = {}

    def runs_for(self, user: dict[str, Any] | None) -> Runs:
        if user is None:
            return self.runs
        if user["id"] not in self._user_runs:
            self._user_runs[user["id"]] = Runs(self.base, f"out/users/{user['id']}")
        return self._user_runs[user["id"]]

    def info(self, user: dict[str, Any] | None = None) -> dict[str, Any]:
        from ..clients import DEFAULT_MODEL, EFFORTS, PRICES
        from ..evidence.ocr import tesseract_version
        from ..families import FAMILIES

        env_file = read_env_file(self.base / ".env")
        keys = {k: bool(os.environ.get(k) or env_file.get(k)) for k in KEY_NAMES}
        if not keys["ANTHROPIC_API_KEY"] and (os.environ.get("ANTHROPIC_AUTH_TOKEN") or env_file.get("ANTHROPIC_AUTH_TOKEN")):
            keys["ANTHROPIC_API_KEY"] = True
        return {
            "families": sorted(FAMILIES),
            "configs": sorted(p.name for p in (self.base / "configs").glob("*.yaml")),
            "efforts": list(EFFORTS),
            "default_model": DEFAULT_MODEL,
            "models": list(PRICES),
            "prices": PRICES,
            "keys": keys,
            "key_in_env": {k: bool(os.environ.get(k)) for k in KEY_NAMES},
            "tesseract": tesseract_version(),
            "python": sys.version.split()[0],
            "base": str(self.base),
            "auth": bool(SECURITY.password) or SECURITY.accounts,
            "accounts": SECURITY.accounts,
            "user": user["username"] if user else None,
            "public": SECURITY.public,
        }


def make_handler(app: App) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "vtf"
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            if os.environ.get("VTF_SERVE_LOG"):
                super().log_message(format, *args)

        # ---- helpers
        def _send(self, status: int, body: bytes, content_type: str, extra: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, data: Any, status: int = 200) -> None:
            self._send(status, json.dumps(data).encode(), "application/json; charset=utf-8")

        def _error(self, status: int, message: str) -> None:
            self._json({"error": message}, status)

        def _body(self, limit: int = 20 * 1024 * 1024) -> Any:
            length = int(self.headers.get("Content-Length") or 0)
            if length > limit:
                raise BadRequest("request too large")
            raw = self.rfile.read(length) if length else b""
            try:
                return json.loads(raw or b"{}")
            except json.JSONDecodeError:
                raise BadRequest("body must be JSON") from None

        def _same_origin(self) -> bool:
            # Refuse cross-site form posts and DNS rebinding: only this page may change things.
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            origin = self.headers.get("Origin")
            origin_host = (urlparse(origin).hostname or "").lower() if origin else None
            if SECURITY.public:
                # Behind a proxy on a real domain: the page must come from the host it posts to.
                return origin_host is None or origin_host == host
            if host not in ("127.0.0.1", "localhost", "::1") and not app_allow_host(host):
                return False
            return origin_host is None or origin_host in ("127.0.0.1", "localhost", "::1") or app_allow_host(origin_host)

        # ---- sign-in (only when a password is set)
        def _signed_in(self) -> bool:
            if not SECURITY.password:
                return True
            cookie = SimpleCookie(self.headers.get("Cookie") or "")
            token = cookie.get(SESSION_COOKIE)
            return token is not None and hmac.compare_digest(token.value, SECURITY.token())

        def _login_page(self, error: str = "", status: int = 200) -> None:
            page = LOGIN_PAGE.replace("__ERROR__", f'<p class="err">{error}</p>' if error else "")
            self._send(status, page.encode(), "text/html; charset=utf-8")

        def _login(self) -> None:
            length = min(int(self.headers.get("Content-Length") or 0), 4096)
            form = parse_qs(self.rfile.read(length).decode("utf-8", errors="replace"))
            given = (form.get("password") or [""])[0]
            if not hmac.compare_digest(given.encode(), (SECURITY.password or "").encode()):
                time.sleep(1.0)  # slow down guessing
                self._login_page("That password isn't right.", 401)
                return
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            self._send(303, b"", "text/plain", {
                "Location": "/",
                "Set-Cookie": f"{SESSION_COOKIE}={SECURITY.token()}; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000{secure}",
            })

        # ---- accounts (with --accounts)
        def _session_token(self) -> str | None:
            token = SimpleCookie(self.headers.get("Cookie") or "").get(SESSION_COOKIE)
            return token.value if token else None

        def _cookie(self, value: str, max_age: int) -> str:
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            return f"{SESSION_COOKIE}={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}"

        def _auth_page(self, mode: str, error: str = "", username: str = "", status: int = 200) -> None:
            self._send(status, auth_page(mode, error, username).encode(), "text/html; charset=utf-8")

        def _account_post(self, mode: str) -> None:
            assert app.accounts is not None
            length = min(int(self.headers.get("Content-Length") or 0), 4096)
            form = parse_qs(self.rfile.read(length).decode("utf-8", errors="replace"))
            username = (form.get("username") or [""])[0].strip()
            password = (form.get("password") or [""])[0]
            user = None
            if mode == "signup" and not app.accounts.exists(username):
                try:
                    user = app.accounts.sign_up(username, password)
                except AccountError as err:
                    self._auth_page("signup", str(err), username, 400)
                    return
            else:
                # Sign in, or sign up with a username and password that already exist: open that dashboard.
                user = app.accounts.sign_in(username, password)
                if user is None:
                    time.sleep(1.0)  # slow down guessing
                    message = "That username is taken. If it's yours, sign in with its password." if mode == "signup" else "Wrong username or password."
                    self._auth_page(mode, message, username, 401)
                    return
            token = app.accounts.new_session(user["id"])
            self._send(303, b"", "text/plain", {"Location": "/", "Set-Cookie": self._cookie(token, 30 * 86400)})

        def _file(self, path: Path) -> None:
            if not path.is_file():
                self._error(404, "not found")
                return
            kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if kind.startswith("text/") or kind in ("application/json", "application/javascript"):
                kind += "; charset=utf-8"
            if path.suffix == ".jsonl":
                kind = "text/plain; charset=utf-8"
            self._send(200, path.read_bytes(), kind)

        # ---- routing
        def do_HEAD(self) -> None:  # noqa: N802
            self.do_GET()

        def do_GET(self) -> None:  # noqa: N802
            self._dispatch("GET")

        def do_POST(self) -> None:  # noqa: N802
            if not self._same_origin():
                self._error(403, "cross-origin request refused")
                return
            self._dispatch("POST")

        def _dispatch(self, method: str) -> None:
            url = urlparse(self.path)
            parts = [unquote(p) for p in url.path.split("/") if p]
            query = {k: v[-1] for k, v in parse_qs(url.query).items()}
            try:
                self._route(method, parts, query)
            except BadRequest as err:
                self._error(400, str(err))
            except FileNotFoundError as err:
                self._error(404, f"not found: {err}")
            except Exception as err:  # noqa: BLE001
                self._error(500, f"{type(err).__name__}: {err}")

        def _route(self, method: str, parts: list[str], query: dict[str, str]) -> None:
            if parts == ["healthz"]:
                self._send(200, b"ok", "text/plain; charset=utf-8")
                return
            user = None
            if app.accounts is not None:
                token = self._session_token()
                user = app.accounts.user_for(token)
                if parts in (["signup"], ["login"]):
                    if method == "POST":
                        self._account_post(parts[0])
                    elif user is not None:
                        self._send(303, b"", "text/plain", {"Location": "/"})
                    else:
                        self._auth_page(parts[0])
                    return
                if parts == ["logout"]:
                    app.accounts.end_session(token)
                    self._send(303, b"", "text/plain", {"Location": "/login", "Set-Cookie": self._cookie("", 0)})
                    return
                if user is None:
                    if method == "GET" and not parts:
                        self._send(303, b"", "text/plain", {"Location": "/signup"})
                    else:
                        self._error(401, "sign in first")
                    return
            elif parts in (["login"], ["logout"], ["signup"]) and not SECURITY.password:
                self._send(303, b"", "text/plain", {"Location": "/"})  # no sign-in: go straight to the app
                return
            elif parts == ["login"]:
                if method == "POST":
                    self._login()
                else:
                    self._login_page()
                return
            elif parts == ["logout"]:
                self._send(303, b"", "text/plain", {"Location": "/login", "Set-Cookie": f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"})
                return
            elif not self._signed_in():
                if method == "GET" and not parts:
                    self._send(303, b"", "text/plain", {"Location": "/login"})
                else:
                    self._error(401, "sign in first")
                return
            runs = app.runs_for(user)
            owner = user["id"] if user else None
            if method == "GET" and not parts:
                self._file(STATIC / "index.html")
                return
            if method == "GET" and parts[0] == "static" and len(parts) == 2 and NAME.match(parts[1]):
                self._file(STATIC / parts[1])
                return
            if parts[0] == "files" and len(parts) >= 4 and method == "GET":
                run = runs.path(parts[1], parts[2], must_exist=False).resolve()
                target = run.joinpath(*parts[3:]).resolve()
                if run not in target.parents:
                    raise BadRequest("bad path")
                self._file(target)
                return
            if parts[0] != "api":
                self._error(404, "not found")
                return
            api = parts[1:]

            if method == "GET" and api == ["info"]:
                self._json(app.info(user))
            elif method == "GET" and api == ["runs"]:
                self._json(runs.listing(app.jobs.busy_runs(owner)))
            elif method == "GET" and len(api) == 3 and api[0] == "runs":
                self._json(runs.overview(api[1], api[2]))
            elif method == "GET" and len(api) == 4 and api[0] == "runs" and api[3] == "tasks":
                self._json(runs.tasks(api[1], api[2], query))
            elif method == "GET" and len(api) == 5 and api[0] == "runs" and api[3] == "task":
                self._json(runs.task(api[1], api[2], api[4], query.get("view", "tasks")))
            elif method == "POST" and len(api) == 4 and api[0] == "runs" and api[3] == "delete":
                if api[1] != WRITABLE:
                    raise BadRequest("only runs in out/ can be deleted")
                path = runs.path(api[1], api[2])
                if (api[1], api[2]) in app.jobs.busy_runs(owner):
                    raise BadRequest("a job is still working on this run")
                shutil.rmtree(path)
                self._json({"deleted": f"{api[1]}/{api[2]}"})
            elif method == "POST" and len(api) == 4 and api[0] == "runs" and api[3] == "audit-import":
                if api[1] != WRITABLE:
                    raise BadRequest("committed samples are read-only here")
                run = runs.path(api[1], api[2])
                results = self._body()
                if not isinstance(results, dict) or "items" not in results:
                    raise BadRequest("that doesn't look like a results file from the audit page")
                upload = run / "audit_upload.json"
                upload.write_text(json.dumps(results), encoding="utf-8", newline="\n")
                folder = f"{runs.rel[api[1]]}/{api[2]}"
                job = app.jobs.submit(
                    f"Import audit results {api[1]}/{api[2]}",
                    [["audit", folder, "--import", f"{folder}/audit_upload.json"]],
                    {"root": api[1], "name": api[2]},
                    owner,
                )
                self._json(job.view())
            elif method == "POST" and api == ["score"]:
                from ..core.schema import Answer
                from ..validators.models import final_answer, score_response

                body = self._body()
                found = runs.task(body.get("root", ""), body.get("name", ""), body.get("id", ""), body.get("view", "tasks"))
                answer = Answer.model_validate(found["task"]["answer"])
                reply = str(body.get("reply", ""))[:2000]
                self._json({"correct": score_response(answer, reply), "read_as": final_answer(reply), "answer": answer.model_dump()})
            elif method == "GET" and api == ["jobs"]:
                with app.jobs.lock:
                    jobs = sorted((j for j in app.jobs.jobs.values() if j.owner == owner), key=lambda j: -j.id)[:50]
                    self._json([{**j.view(), "lines": j.lines[-3:]} for j in jobs])
            elif method == "GET" and len(api) == 2 and api[0] == "jobs":
                job = app.jobs.jobs.get(_int(api[1], 1, 10**9, "job"))
                if job is None or job.owner != owner:
                    raise FileNotFoundError("job")
                self._json(job.view(_int(query.get("since", 0), 0, 10**9, "since")))
            elif method == "POST" and api == ["jobs"]:
                spec = self._body()
                title, steps, ref = build_command(runs, app.base, spec)
                if ref and ref["root"] == "out" and steps[0][0] == "generate" and (runs.roots["out"] / ref["name"]).exists():
                    if ref and (ref["root"], ref["name"]) in app.jobs.busy_runs(owner):
                        raise BadRequest("a job is still working on this run")
                    shutil.rmtree(runs.roots["out"] / ref["name"])
                if steps[0][0] == "generate" and run_title(spec):  # keep the name as typed, for the dashboard
                    folder = runs.roots["out"] / ref["name"]
                    folder.mkdir(parents=True, exist_ok=True)
                    (folder / TITLE_FILE).write_text(json.dumps({"title": run_title(spec)}), encoding="utf-8")
                self._json(app.jobs.submit(title, steps, ref, owner).view())
            elif method == "POST" and len(api) == 3 and api[0] == "jobs" and api[2] == "cancel":
                job = app.jobs.jobs.get(_int(api[1], 1, 10**9, "job"))
                if job is None or job.owner != owner:
                    raise FileNotFoundError("job")
                self._json({"cancelled": app.jobs.cancel(job.id)})
            elif method == "POST" and api == ["keys"] and SECURITY.accounts:
                self._error(403, "API keys are shared by every account, so only the site owner sets them, on the server.")
            elif method == "POST" and api == ["keys"]:
                body = self._body()
                key, value = body.get("name"), str(body.get("value", "")).strip()
                if key not in KEY_NAMES:
                    raise BadRequest("unknown key")
                if any(c.isspace() for c in value) or len(value) > 500:
                    raise BadRequest("that doesn't look like an API key")
                write_env_key(app.base / ".env", key, value)
                self._json(app.info()["keys"])
            else:
                self._error(404, "not found")

    return Handler


_ALLOWED_HOSTS: set[str] = set()


def app_allow_host(host: str) -> bool:
    return host in _ALLOWED_HOSTS


class Security:
    """Public mode and the sign-in password. The password comes from --password or VTF_PASSWORD."""

    def __init__(self) -> None:
        self.public = False
        self.password: str | None = None
        self.accounts = False  # sign up / sign in with a username and password, one dashboard per account

    def token(self) -> str:
        # Derived from the password, so changing the password signs everyone out.
        return hmac.new((self.password or "").encode(), b"kernle-ai-session-v1", hashlib.sha256).hexdigest()


SECURITY = Security()
SESSION_COOKIE = "kernle_session"

LOGIN_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in · Kernle AI</title>
<style>
:root { --bg:#fafafa; --s:#fff; --ink:#0a0a0a; --mu:#6b6b73; --ln:#e7e7ea; --ln2:#d6d6db; --inv:#0a0a0a; --invk:#fff; color-scheme: light; }
@media (prefers-color-scheme: dark) { :root { --bg:#070707; --s:#0e0e0f; --ink:#f5f5f5; --mu:#9a9aa3; --ln:#222225; --ln2:#333338; --inv:#f5f5f5; --invk:#0a0a0a; color-scheme: dark; } }
* { box-sizing: border-box; }
body { margin:0; min-height:100vh; display:grid; place-items:center; background:var(--bg); color:var(--ink);
  font: 14px/1.5 Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif; -webkit-font-smoothing: antialiased;
  background-image: linear-gradient(var(--ln) 1px, transparent 1px), linear-gradient(90deg, var(--ln) 1px, transparent 1px); background-size: 34px 34px; }
form { width:min(380px, 92vw); background:var(--s); border:1px solid var(--ln); border-radius:16px; padding:34px 30px; box-shadow:0 24px 60px -20px rgba(0,0,0,.3); }
.logo { width:36px; height:36px; border-radius:9px; background:var(--inv); color:var(--invk); display:grid; place-items:center; margin-bottom:22px; }
h1 { margin:0 0 4px; font-size:22px; letter-spacing:-.03em; } p { margin:0 0 22px; color:var(--mu); }
label { font-size:12px; font-weight:500; color:var(--mu); }
input { width:100%; height:40px; margin:6px 0 16px; padding:0 12px; border-radius:9px; border:1px solid var(--ln2); background:var(--s); color:var(--ink); font:inherit; }
input:focus { outline:none; border-color:var(--ink); box-shadow:0 0 0 3px rgba(127,127,127,.18); }
button { width:100%; height:40px; border:0; border-radius:9px; background:var(--inv); color:var(--invk); font:inherit; font-weight:600; cursor:pointer; }
.err { margin:-6px 0 14px; padding:9px 12px; border:1px dashed var(--ln2); border-radius:8px; color:var(--ink); font-size:13px; }
</style></head><body>
<form method="post" action="/login">
  <div class="logo"><svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M4 2.5v11M4 8l6.5-5.5M6.3 6.2 12 13.5" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></div>
  <h1>Sign in to Kernle AI</h1><p>This workspace is private.</p>
  __ERROR__
  <label for="pw">Password</label><input id="pw" name="password" type="password" autocomplete="current-password" autofocus required>
  <button type="submit">Continue</button>
</form></body></html>"""


AUTH_TEXT = {
    "signup": ("Create your account", "Pick a username and a password. Your runs are private to you.", "Create account",
               'Already have an account? <a href="/login">Sign in</a>', "new-password"),
    "login": ("Welcome back", "Sign in to open your dashboard.", "Sign in",
              'New here? <a href="/signup">Create an account</a>', "current-password"),
}


def auth_page(mode: str, error: str = "", username: str = "") -> str:
    title, lead, button, switch, autocomplete = AUTH_TEXT[mode]
    form = f"""<form method="post" action="/{mode}">
  <div class="logo"><svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M4 2.5v11M4 8l6.5-5.5M6.3 6.2 12 13.5" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></div>
  <h1>{title}</h1><p>{lead}</p>
  {f'<p class="err">{html.escape(error)}</p>' if error else ''}
  <label for="un">Username</label><input id="un" name="username" value="{html.escape(username)}" autocomplete="username" autocapitalize="none" spellcheck="false" minlength="3" maxlength="32" {'' if username else 'autofocus'} required>
  <label for="pw">Password</label><input id="pw" name="password" type="password" autocomplete="{autocomplete}" minlength="6" maxlength="200" {'autofocus' if username else ''} required>
  <button type="submit">{button}</button>
  <div class="switch">{switch}</div>
</form>"""
    head, _, rest = LOGIN_PAGE.partition("<form")
    head = head.replace("<title>Sign in · Kernle AI</title>", f"<title>{button} · Kernle AI</title>")
    head = head.replace("</style>", ".switch { margin-top:18px; text-align:center; color:var(--mu); font-size:13px; } .switch a { color:var(--ink); font-weight:600; }\n</style>")
    return head + form + "</body></html>"


def serve(
    host: str = "127.0.0.1",
    port: int = 8765,
    base: Path | None = None,
    open_browser: bool = False,
    public: bool = False,
    password: str | None = None,
    no_auth: bool = False,
    accounts: bool = False,
) -> None:
    base = (base or Path.cwd()).resolve()
    (base / "out").mkdir(exist_ok=True)
    on = ("1", "true", "yes")
    accounts = accounts or os.environ.get("VTF_ACCOUNTS", "").strip().lower() in on
    no_auth = accounts or no_auth or os.environ.get("VTF_NO_AUTH", "").strip().lower() in on
    SECURITY.public = public
    SECURITY.accounts = accounts
    SECURITY.password = None if no_auth else (password or os.environ.get("VTF_PASSWORD") or None)
    if public and not SECURITY.password and not no_auth:
        raise SystemExit(
            "--public needs a password: set VTF_PASSWORD (or pass --password) so strangers can't run jobs. "
            "To let anyone in without signing in, pass --no-auth (or set VTF_NO_AUTH=1)."
        )
    if SECURITY.password and len(SECURITY.password) < 8:
        raise SystemExit("Use a password of at least 8 characters.")
    if host not in ("127.0.0.1", "localhost", "::1", "0.0.0.0", "::"):
        _ALLOWED_HOSTS.add(host)
    app = App(base)

    def warm_up() -> None:  # matplotlib and the SDKs take a few seconds to import the first time
        from .. import clients, families  # noqa: F401
        from ..validators import models  # noqa: F401

    threading.Thread(target=warm_up, daemon=True).start()
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    httpd.daemon_threads = True
    url = f"http://{'localhost' if host in ('127.0.0.1', '::1') else host}:{port}/"
    print(f"Kernle AI is running at {url}  (Ctrl+C to stop)", flush=True)
    print(f"Project folder: {base}", flush=True)
    if SECURITY.accounts:
        print("Accounts: people sign up with a username and password; each account has its own runs.", flush=True)
    elif SECURITY.public and SECURITY.password:
        print("Public mode: sign-in required; requests are accepted for any host name.", flush=True)
    elif SECURITY.public:
        print("Public mode without sign-in: anyone who can reach this address can use it.", flush=True)
    if open_browser:
        import webbrowser

        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
