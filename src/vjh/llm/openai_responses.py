"""Text-only structured inference through the signed-in user's ChatGPT plan."""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx

from ..models.settings import LLMSettings
from .client import BackendUnavailable, LLMResult
from .openai_oauth import LOGIN_AGAIN, RESOURCE, ChatGPTAuth

_LIMIT_CODES = {"insufficient_quota", "rate_limit_exceeded", "usage_limit_reached", "usage_limit_exceeded"}


class OpenAILLM:
    def __init__(self, settings: LLMSettings, auth: ChatGPTAuth):
        self.settings = settings
        self.auth = auth

    def complete_json(self, *, system: str, user: str, schema: dict, model: str) -> LLMResult:
        body = {"model": model, "instructions": system, "input": [{"role": "user", "content": user}],
                "store": False, "stream": True,
                "text": {"format": {"type": "json_schema", "name": "job_hunter", "strict": True,
                                    "schema": schema}}}
        try:
            with httpx.Client(timeout=self.settings.cli_timeout_seconds) as client:
                account, token = self.auth.access_token(client)
                for attempt in range(2):
                    with client.stream("POST", f"{RESOURCE}/responses",
                                       headers={"Authorization": f"Bearer {token}"}, json=body) as response:
                        if response.status_code == 401 and attempt == 0:
                            pass  # Close this stream before refreshing and retrying.
                        elif response.status_code in {401, 403}:
                            raise BackendUnavailable(f"ChatGPT plan access was denied. {LOGIN_AGAIN}")
                        elif response.status_code == 429:
                            raise BackendUnavailable("ChatGPT plan usage limit reached. Try again later.")
                        elif response.is_error:
                            raise RuntimeError(f"OpenAI Responses request failed (HTTP {response.status_code}).")
                        else:
                            return _stream_result(response.iter_lines(), model)
                    account, token = self.auth.access_token(client, rejected=(account, token))
        except httpx.TimeoutException:
            raise RuntimeError("The OpenAI request timed out.") from None
        except httpx.RequestError:
            raise RuntimeError("Could not connect to OpenAI.") from None
        raise BackendUnavailable(f"ChatGPT plan access was denied. {LOGIN_AGAIN}")


def _events(lines: Iterator[str]) -> Iterator[dict]:
    data = []
    for line in lines:
        if not line and data:
            payload = "\n".join(data)
            data.clear()
            if payload != "[DONE]":
                yield json.loads(payload)
        elif line.startswith("data:"):
            data.append(line[5:].lstrip(" "))


def _stream_result(lines: Iterator[str], model: str) -> LLMResult:
    for event in _events(lines):
        kind = event.get("type")
        response = event.get("response") or {}
        if kind in {"error", "response.failed"}:
            code = event.get("code") or (response.get("error") or {}).get("code")
            if code in _LIMIT_CODES:
                raise BackendUnavailable("ChatGPT plan usage limit reached. Try again later.")
            raise RuntimeError("OpenAI reported a failed response.")
        if kind == "response.incomplete":
            reason = (response.get("incomplete_details") or {}).get("reason")
            if reason == "max_output_tokens":
                return LLMResult("", "max_tokens", model)
            if reason == "content_filter":
                return LLMResult("", "refusal", model, refusal_category="content_filter")
            raise RuntimeError("OpenAI returned an incomplete response.")
        if kind == "response.completed":
            parts = [part for item in response.get("output", []) if item.get("type") == "message"
                     for part in item.get("content", [])]
            refused = any(part.get("type") == "refusal" for part in parts)
            answer = "".join(part["text"] for part in parts if part.get("type") == "output_text")
            if not answer and not refused:
                raise RuntimeError("OpenAI completed the response without an answer.")
            usage = response.get("usage") or {}
            cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0) or 0
            return LLMResult(text=answer, stop_reason="refusal" if refused else "end_turn", model=model,
                             input_tokens=max((usage.get("input_tokens") or 0) - cached, 0),
                             output_tokens=usage.get("output_tokens") or 0, cache_read_tokens=cached)
    raise RuntimeError("The OpenAI response stream ended before completion.")
