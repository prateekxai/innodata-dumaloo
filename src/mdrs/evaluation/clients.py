"""Model clients (architecture.md 11). Models are only ever evaluated, never used as judges.

- Anthropic: official SDK, streaming (max_tokens 64,000 needs it), `output_config.effort`; no
  `temperature` (rejected by the current Claude models; models.yaml sets it to null). Server-side
  refusal fallbacks are on; a reply served by a fallback model is recorded and excluded from the
  requested model's accuracy (see runner). Pattern adapted from vtf `vtf/clients.py::ClaudeClient`.
- OpenAI, OpenRouter and any OpenAI-compatible endpoint: official openai SDK, Chat Completions; adapted from
  vtf `vtf/clients.py::ChatCompletionsClient`.
- Gemini: official google-genai SDK; structure (env key, error handling) adapted from our MDRS
  `backend/gemini_client.py`. A model under test, never a judge.
- mock: fixed valid JSON (the task's own example, with impossible ids); never calls anything.

Clients do no retrying of their own (max_retries=0): the runner retries with exponential backoff
(rules.md 8.4) and classifies failures. Keys come only from the environment (rules.md 8.7).
"""

from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ..core.schema import ReplyStatus, SceneSpec, Task

KEY_VARS = {
    "anthropic": ("ANTHROPIC_API_KEY",),
    "openai": ("OPENAI_API_KEY",),
    "gemini": ("GEMINI_API_KEY",),
    "openai_compatible": ("OPENAI_COMPATIBLE_BASE_URL", "OPENAI_COMPATIBLE_API_KEY"),
    "openrouter": ("OPENROUTER_API_KEY",),
    "mock": (),
    "sim": (),
}
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class RetryableError(RuntimeError):
    """429, 5xx, timeouts, dropped connections: worth another attempt."""


class FatalClientError(RuntimeError):
    """Bad key, unknown model, rejected request: stop instead of retrying every task."""


@dataclass(frozen=True)
class Request:
    system: str
    text: str
    images: list[Path] = field(default_factory=list)
    max_tokens: int = 64000
    temperature: float | None = None
    effort: str | None = None


@dataclass(frozen=True)
class CallContext:
    """What offline models need to fake an answer; real clients ignore it."""

    task: Task
    condition: str
    scene: SceneSpec | None


@dataclass(frozen=True)
class RawReply:
    text: str
    status: ReplyStatus
    finish_reason: str | None
    input_tokens: int = 0
    output_tokens: int = 0
    served_model: str | None = None
    error: str | None = None


class ModelClient(Protocol):
    id: str
    provider: str
    model: str

    def complete(self, req: Request, ctx: CallContext) -> RawReply: ...


def missing_keys(provider: str) -> list[str]:
    return [v for v in KEY_VARS.get(provider, ()) if not os.environ.get(v)]


def _b64(path: Path) -> tuple[str, str]:
    kind = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    return kind, base64.standard_b64encode(path.read_bytes()).decode("ascii")


class AnthropicClient:
    provider = "anthropic"

    def __init__(self, model_id: str, model: str, fallback: bool = True) -> None:
        import anthropic

        self.id, self.model = model_id, model
        self.fallback = fallback
        self._sdk = anthropic
        self._client = anthropic.Anthropic(max_retries=0, timeout=900.0)

    def complete(self, req: Request, ctx: CallContext) -> RawReply:
        a = self._sdk
        content: list[dict[str, Any]] = []
        for path in req.images:
            kind, data = _b64(path)
            content.append({"type": "image", "source": {"type": "base64", "media_type": kind, "data": data}})
        content.append({"type": "text", "text": req.text})
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": req.max_tokens,
            "system": req.system,
            "messages": [{"role": "user", "content": content}],
        }
        if req.effort:
            kwargs["output_config"] = {"effort": req.effort}
        if req.temperature is not None:
            kwargs["temperature"] = req.temperature
        try:
            if self.fallback:
                with self._client.beta.messages.stream(betas=[FALLBACK_BETA], fallbacks="default", **kwargs) as stream:
                    msg = stream.get_final_message()
            else:
                with self._client.messages.stream(**kwargs) as stream:
                    msg = stream.get_final_message()
        except (a.AuthenticationError, a.PermissionDeniedError) as err:
            raise FatalClientError(f"Anthropic key rejected: {err.message}") from err
        except a.NotFoundError as err:
            raise FatalClientError(f"unknown Anthropic model {self.model!r}: {err.message}") from err
        except a.BadRequestError as err:
            raise FatalClientError(f"Anthropic rejected the request: {err.message}") from err
        except a.RateLimitError as err:
            raise RetryableError(f"429: {err.message}") from err
        except a.APIStatusError as err:
            if err.status_code >= 500:
                raise RetryableError(f"{err.status_code}: {err.message}") from err
            raise FatalClientError(f"{err.status_code}: {err.message}") from err
        except (a.APIConnectionError, a.APITimeoutError) as err:
            raise RetryableError(f"connection: {err}") from err
        stop = msg.stop_reason
        text = "".join(str(getattr(b, "text", "")) for b in msg.content if b.type == "text")
        status: ReplyStatus = "truncated" if stop == "max_tokens" else "refusal" if stop == "refusal" else "ok"
        return RawReply(
            text=text.strip(),
            status=status,
            finish_reason="length" if stop == "max_tokens" else stop,
            input_tokens=msg.usage.input_tokens,
            output_tokens=msg.usage.output_tokens,
            served_model=msg.model,
        )


class OpenAIClient:
    """OpenAI, or any OpenAI-compatible endpoint (open-weight models, organizer gateways)."""

    def __init__(self, model_id: str, model: str, provider: str = "openai") -> None:
        import openai

        self.id, self.model, self.provider = model_id, model, provider
        self._sdk = openai
        if provider == "openai_compatible":
            base_url = os.environ.get("OPENAI_COMPATIBLE_BASE_URL")
            key = os.environ.get("OPENAI_COMPATIBLE_API_KEY") or "missing"
        elif provider == "openrouter":
            base_url = "https://openrouter.ai/api/v1"
            key = os.environ.get("OPENROUTER_API_KEY") or "missing"
        else:
            base_url, key = None, os.environ.get("OPENAI_API_KEY") or "missing"
        self._client = openai.OpenAI(api_key=key, base_url=base_url, max_retries=0, timeout=900)

    def complete(self, req: Request, ctx: CallContext) -> RawReply:
        o = self._sdk
        content: list[dict[str, Any]] = []
        for path in req.images:
            kind, data = _b64(path)
            image: dict[str, Any] = {"url": f"data:{kind};base64,{data}"}
            if self.provider == "openai":
                image["detail"] = "high"
            content.append({"type": "image_url", "image_url": image})
        content.append({"type": "text", "text": req.text})
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": content}],
            "max_completion_tokens": req.max_tokens,
        }
        if req.effort and self.provider == "openai":
            kwargs["reasoning_effort"] = req.effort
        if req.temperature is not None:
            kwargs["temperature"] = req.temperature
        try:
            response = self._client.chat.completions.create(**kwargs)
        except (o.AuthenticationError, o.PermissionDeniedError) as err:
            raise FatalClientError(f"{self.provider} key rejected: {err.message}") from err
        except o.NotFoundError as err:
            raise FatalClientError(f"unknown {self.provider} model {self.model!r}: {err.message}") from err
        except o.BadRequestError as err:
            raise FatalClientError(f"{self.provider} rejected the request: {err.message}") from err
        except o.RateLimitError as err:
            raise RetryableError(f"429: {err.message}") from err
        except o.APIStatusError as err:
            if err.status_code >= 500:
                raise RetryableError(f"{err.status_code}: {err.message}") from err
            raise FatalClientError(f"{err.status_code}: {err.message}") from err
        except (o.APIConnectionError, o.APITimeoutError) as err:
            raise RetryableError(f"connection: {err}") from err
        choice = response.choices[0]
        text, finish = choice.message.content or "", choice.finish_reason
        status: ReplyStatus = "truncated" if finish == "length" else "ok"
        if getattr(choice.message, "refusal", None):
            text, finish, status = "", "refusal", "refusal"
        usage = response.usage
        return RawReply(
            text=text.strip(),
            status=status,
            finish_reason=finish,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            served_model=response.model or self.model,
        )


class GeminiClient:
    """Google Gemini through the official google-genai SDK (key: GEMINI_API_KEY)."""

    provider = "gemini"

    def __init__(self, model_id: str, model: str) -> None:
        from google import genai

        self.id, self.model = model_id, model
        self._client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY", ""))

    def complete(self, req: Request, ctx: CallContext) -> RawReply:
        from google.genai import errors, types

        parts: list[Any] = []
        for path in req.images:
            kind, _ = _b64(path)
            parts.append(types.Part.from_bytes(data=path.read_bytes(), mime_type=kind))
        parts.append(req.text)
        config = types.GenerateContentConfig(
            system_instruction=req.system,
            max_output_tokens=req.max_tokens,
            temperature=req.temperature,
        )
        try:
            response = self._client.models.generate_content(model=self.model, contents=parts, config=config)
        except errors.ClientError as err:
            code = getattr(err, "code", 400)
            if code == 429:
                raise RetryableError(f"429: {err}") from err
            raise FatalClientError(f"Gemini rejected the request ({code}): {err}") from err
        except errors.ServerError as err:
            raise RetryableError(f"Gemini server error: {err}") from err
        candidate = response.candidates[0] if response.candidates else None
        finish = str(candidate.finish_reason.value) if candidate and candidate.finish_reason else None
        status: ReplyStatus = "truncated" if finish == "MAX_TOKENS" else "refusal" if finish in ("SAFETY", "PROHIBITED_CONTENT") else "ok"
        usage = response.usage_metadata
        out_tokens = ((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)) if usage else 0
        return RawReply(
            text=(response.text or "").strip(),
            status=status,
            finish_reason="length" if finish == "MAX_TOKENS" else (finish or "").lower() or None,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=out_tokens,
            served_model=self.model,
        )


class MockClient:
    """Fixed, valid JSON: the task's own example answer (ids that cannot occur). For smoke tests."""

    provider = "mock"

    def __init__(self, model_id: str = "mock") -> None:
        self.id = self.model = model_id

    def complete(self, req: Request, ctx: CallContext) -> RawReply:
        time.sleep(0)
        text = json.dumps(ctx.task.answer_format_example)
        return RawReply(text=text, status="ok", finish_reason="stop", input_tokens=100, output_tokens=20, served_model=self.model)


def make_client(entry: dict[str, Any], sim_cfg: dict[str, Any] | None = None) -> ModelClient:
    """A client for one models.yaml entry (or an offline model)."""
    provider = entry["provider"]
    if provider == "anthropic":
        return AnthropicClient(entry["id"], entry["model"], fallback=bool(entry.get("refusal_fallback", True)))
    if provider in ("openai", "openai_compatible", "openrouter"):
        return OpenAIClient(entry["id"], entry["model"], provider)
    if provider == "gemini":
        return GeminiClient(entry["id"], entry["model"])
    if provider == "mock":
        return MockClient(entry["id"])
    if provider == "sim":
        from .sim import SimModel

        if sim_cfg is None:
            raise ValueError("the sim model needs configs/sim.yaml")
        return SimModel(entry["id"], sim_cfg)
    raise ValueError(f"unknown provider {provider!r}")
