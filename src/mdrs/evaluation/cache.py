"""Reply cache (rules.md 8.5): one stored reply per (model, condition, prompt_hash, image_hash,
settings_hash). A cached reply is never re-asked to get a better answer. API failures are not
cached, so an interrupted or failed run resumes and retries only what is missing."""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any

from ..core.hashing import canonical_json
from ..core.schema import ModelReply


def settings_hash(entry: dict[str, Any], system: str, max_tokens: int) -> str:
    data = {
        "provider": entry["provider"],
        "model": entry["model"],
        "temperature": entry.get("temperature"),
        "effort": entry.get("effort"),
        "max_tokens": max_tokens,
        "system": system,
        "refusal_fallback": entry.get("refusal_fallback", True) if entry["provider"] == "anthropic" else None,
    }
    return hashlib.sha256(canonical_json(data).encode()).hexdigest()


def cache_key(model: str, condition: str, prompt_hash: str, image_hash: str, settings: str) -> str:
    return hashlib.sha256("|".join([model, condition, prompt_hash, image_hash, settings]).encode()).hexdigest()


class ReplyCache:
    """Append-only JSONL per model under <results>/cache/."""

    def __init__(self, directory: Path, model: str) -> None:
        self.path = directory / f"{model}.jsonl"
        self._lock = threading.Lock()
        self._entries: dict[str, dict[str, Any]] = {}
        if self.path.is_file():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self._entries[row["cache_key"]] = row

    def get(self, key: str) -> ModelReply | None:
        with self._lock:
            row = self._entries.get(key)
        return ModelReply.model_validate({**row, "cached": True}) if row else None

    def put(self, reply: ModelReply) -> None:
        if reply.status == "api_error":
            return
        row = reply.model_dump(mode="json")
        row["cached"] = False
        with self._lock:
            self._entries[reply.cache_key] = row
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(canonical_json(row) + "\n")

    def __len__(self) -> int:
        return len(self._entries)
