"""An OpenAI-compatible streaming client, set up for OpenRouter's routing and privacy options."""

import asyncio
import json
import os
from collections.abc import AsyncGenerator, Callable
from typing import Any, cast

import httpx
from pydantic import SecretStr

from ..config import KeyStatus
from .adapter import Delta, Finished, ModelError, ModelRequest, Problem

BASE_URL = "https://openrouter.ai/api/v1"
FIRST_WORD_SECONDS = 90
QUIET_SECONDS = 45

# Jobs where a model writes for the reader. The others have a right answer.
WRITING = ("narrator", "draft", "aside", "lookup")

_STATUS_PROBLEMS: dict[int, Problem] = {
    401: "key_rejected",
    402: "no_credit",
    403: "refused",
    404: "no_host",
    408: "too_slow",
    429: "rate_limited",
}


class OpenRouterClient:
    def __init__(
        self,
        read_key: Callable[[], tuple[KeyStatus, SecretStr | None]],
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._read_key = read_key
        self._offline = transport is None and "ENGINE_OFFLINE" in os.environ
        self._http = httpx.AsyncClient(
            base_url=BASE_URL,
            transport=transport,
            timeout=httpx.Timeout(QUIET_SECONDS, connect=10),
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def stream(self, request: ModelRequest) -> AsyncGenerator[Delta | Finished]:
        if self._offline:
            raise RuntimeError("Real model calls are switched off while tests run.")
        status, key = self._read_key()
        if key is None:
            raise ModelError("no_key" if status == "missing" else "key_unreadable", billed=False)
        try:
            async with self._http.stream(
                "POST",
                "/chat/completions",
                json=request_body(request),
                headers={"Authorization": f"Bearer {key.get_secret_value()}"},
            ) as response:
                if response.status_code != 200:
                    # Only the code is kept: an error body could echo parts of the request.
                    code = response.status_code
                    raise ModelError(
                        _STATUS_PROBLEMS.get(code, "host_failed"),
                        f"HTTP {code}",
                        billed=code >= 500,
                    )
                async for item in _read(response):
                    yield item
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise ModelError("unreachable", type(error).__name__, billed=False) from error
        except (httpx.TimeoutException, TimeoutError) as error:
            raise ModelError("too_slow", type(error).__name__) from error
        except httpx.HTTPError as error:
            raise ModelError("host_failed", type(error).__name__) from error


def request_body(request: ModelRequest) -> dict[str, Any]:
    profile = request.profile
    routing: dict[str, Any] = {
        "allow_fallbacks": True,
        "data_collection": "deny",
        "zdr": True,
        "require_parameters": True,
        "max_price": {"prompt": profile.ceiling_in, "completion": profile.ceiling_out},
    }
    if profile.host:
        routing["order"] = [profile.host]
    if profile.precisions:
        routing["quantizations"] = list(profile.precisions)
    body: dict[str, Any] = {
        "model": profile.model,
        "messages": [{"role": m.role, "content": m.content} for m in request.messages],
        "max_tokens": profile.max_output,
        "stream": True,
        "usage": {"include": True},
        "provider": routing,
    }
    if profile.reasoning:
        body["reasoning"] = profile.reasoning
    body |= profile.sampling if request.job in WRITING else profile.steady
    if request.json and profile.json_mode:
        body["response_format"] = {"type": "json_object"}
    return body


async def _read(response: httpx.Response) -> AsyncGenerator[Delta | Finished]:
    reason = ""
    host: str | None = None
    usage: dict[str, Any] = {}
    waiting_for_first_word = True
    lines = response.aiter_lines()
    loop = asyncio.get_running_loop()
    # Keep-alive comments reset the HTTP timeout, so words need a clock of their own.
    deadline = loop.time() + FIRST_WORD_SECONDS
    while True:
        try:
            async with asyncio.timeout_at(deadline):
                line = await anext(lines)
        except StopAsyncIteration:
            break
        if not line.startswith("data:"):
            continue
        data = line.removeprefix("data:").strip()
        if data == "[DONE]":
            break
        try:
            chunk = cast(dict[str, Any], json.loads(data))
        except ValueError as error:
            raise ModelError("host_failed", "unreadable stream") from error
        if chunk.get("error"):
            raise ModelError("host_failed", "the host reported an error")
        host = chunk.get("provider") or host
        usage = chunk.get("usage") or usage
        for choice in cast(list[dict[str, Any]], chunk.get("choices") or []):
            reason = choice.get("finish_reason") or reason
            delta = cast(dict[str, Any], choice.get("delta") or {})
            if delta.get("refusal"):
                raise ModelError("refused", "the model said no")
            text = delta.get("content")
            if text:
                waiting_for_first_word = False
                yield Delta(text)
        if not waiting_for_first_word:
            deadline = loop.time() + QUIET_SECONDS
    if reason == "content_filter":
        raise ModelError("refused", "content filter")
    if reason not in ("stop", "length"):
        raise ModelError("host_failed", "the stream ended early")
    yield Finished(
        reason="length" if reason == "length" else "stop",
        tokens_in=usage.get("prompt_tokens"),
        tokens_out=usage.get("completion_tokens"),
        cost_usd=usage.get("cost"),
        host=host,
    )
