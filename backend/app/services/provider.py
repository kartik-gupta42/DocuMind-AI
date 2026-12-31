"""OpenAI-compatible Chat Completions. Only the backend sees credentials."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Protocol

import httpx

from app.schemas.chat import Answer


class ProviderError(Exception):
    """Only pass public error codes."""


class Provider(Protocol):
    def generate(self, messages: list[dict]) -> AsyncIterator[str]: ...


def configured(settings):
    return settings.llm_local or bool(
        settings.llm_api_key and settings.llm_api_key.get_secret_value().strip()
    )


class ChatCompletions:
    def __init__(self, settings):
        self.settings = settings

    async def generate(self, messages):
        s = self.settings
        if not configured(s):
            raise ProviderError("configuration")
        headers = {}
        if s.llm_api_key and not s.llm_local:
            headers["Authorization"] = (
                "Bearer " + s.llm_api_key.get_secret_value().strip()
            )
        body = {
            "model": s.llm_model,
            "temperature": s.llm_temperature,
            "max_tokens": s.llm_max_tokens,
            "messages": messages,
            "stream": s.llm_stream,
        }
        if s.llm_format == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "document_answer",
                    "strict": True,
                    "schema": Answer.model_json_schema(),
                },
            }
        elif s.llm_format == "json_object":
            body["response_format"] = {"type": "json_object"}
        url = s.llm_base_url.rstrip("/") + "/chat/completions"
        try:
            async with (
                httpx.AsyncClient(
                    timeout=s.llm_timeout, trust_env=False, follow_redirects=False
                ) as client,
                client.stream("POST", url, headers=headers, json=body) as response,
            ):
                if response.status_code in (401, 403):
                    raise ProviderError("configuration")
                if response.status_code == 429:
                    raise ProviderError("rate_limited")
                if response.status_code != 200:
                    raise ProviderError("provider")
                if not s.llm_stream:
                    raw = bytearray()
                    async for block in response.aiter_bytes():
                        if len(raw) + len(block) > 262144:
                            raise ProviderError("format")
                        raw.extend(block)
                    choice = json.loads(raw)["choices"][0]
                    if choice.get("finish_reason") == "length":
                        raise ProviderError("length")
                    yield choice["message"]["content"]
                    return
                size = 0
                async for line in response.aiter_lines():
                    size += len(line)
                    if size > 4000000:
                        raise ProviderError("format")
                    if not line.startswith("data:"):
                        continue
                    event = line[5:].strip()
                    if event == "[DONE]":
                        return
                    obj = json.loads(event)
                    if "error" in obj:
                        raise ProviderError("provider")
                    if not obj.get("choices"):
                        continue
                    choice = obj["choices"][0]
                    if choice.get("finish_reason") == "length":
                        raise ProviderError("length")
                    if token := choice["delta"].get("content"):
                        yield token
                raise ProviderError("interrupted")
        except httpx.TimeoutException:
            raise ProviderError("timeout") from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("provider") from None


async def collect(provider: Provider, messages, timeout):
    """Expose complete claim objects only. Never stream unvalidated raw tokens."""
    raw = ""
    seen = 0
    decoder = json.JSONDecoder()
    async with asyncio.timeout(timeout):
        async for token in provider.generate(messages):
            if not isinstance(token, str) or len(raw) + len(token) > 32000:
                raise ProviderError("format")
            raw += token
            if "}" not in token or "[" not in raw:
                continue
            rest = raw.split("[", 1)[1].lstrip()
            for index in range(12):
                try:
                    claim, end = decoder.raw_decode(rest)
                except ValueError:
                    break
                if index >= seen:
                    seen += 1
                    yield claim
                rest = rest[end:].lstrip()
                if not rest.startswith(","):
                    break
                rest = rest[1:].lstrip()
    answer = Answer.model_validate_json(raw)
    if len(answer.claims) != seen:
        raise ProviderError("format")
