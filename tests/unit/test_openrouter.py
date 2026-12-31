"""The OpenRouter client against recorded-style responses. Nothing here leaves the process."""

import asyncio
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from engine.models.adapter import Delta, Finished, Message, ModelError, ModelRequest
from engine.models.openrouter import OpenRouterClient, request_body
from engine.models.profiles import PROFILES

KEY = "test-key-value"
REQUEST = ModelRequest(
    "narrator", PROFILES["deepseek-v4.1-flash"], (Message("user", "I open the door."),)
)


def sse(*chunks: dict[str, Any] | str) -> bytes:
    lines = [": OPENROUTER PROCESSING"]
    lines += [f"data: {c if isinstance(c, str) else json.dumps(c)}" for c in chunks]
    return "\n\n".join(lines).encode() + b"\n\n"


def text(content: str, finish: str | None = None) -> dict[str, Any]:
    choice = {"index": 0, "delta": {"content": content}, "finish_reason": finish}
    return {"provider": "DeepInfra", "choices": [choice]}


def ask(handler: Callable[[httpx.Request], httpx.Response]) -> list[Delta | Finished]:
    async def call() -> list[Delta | Finished]:
        client = OpenRouterClient(
            lambda: ("ready", SecretStr(KEY)), transport=httpx.MockTransport(handler)
        )
        try:
            return [item async for item in client.stream(REQUEST)]
        finally:
            await client.close()

    return asyncio.run(call())


def test_reads_text_host_tokens_and_cost() -> None:
    usage = {"prompt_tokens": 1200, "completion_tokens": 9, "cost": 0.00017}
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = sse(
            text("The door "), text("opens.", "stop"), {"choices": [], "usage": usage}, "[DONE]"
        )
        return httpx.Response(200, content=body)

    assert ask(handler) == [
        Delta("The door "),
        Delta("opens."),
        Finished("stop", 1200, 9, 0.00017, "DeepInfra"),
    ]
    assert seen[0].url == "https://openrouter.ai/api/v1/chat/completions"
    assert seen[0].headers["authorization"] == f"Bearer {KEY}"
    assert KEY not in seen[0].content.decode()


@pytest.mark.parametrize("profile", [p for p in PROFILES.values() if p.client == "openrouter"])
def test_every_request_demands_private_hosts_and_a_price_ceiling(profile: Any) -> None:
    body = request_body(ModelRequest("narrator", profile, (Message("user", "hi"),)))
    routing = body["provider"]
    assert routing["data_collection"] == "deny"
    assert routing["zdr"] is True
    assert routing["require_parameters"] is True
    assert routing["order"] == [profile.host]
    assert routing["max_price"] == {
        "prompt": profile.ceiling_in,
        "completion": profile.ceiling_out,
    }
    assert body["max_tokens"] == profile.max_output


@pytest.mark.parametrize(
    ("status", "problem", "billed"),
    [
        (401, "key_rejected", False),
        (402, "no_credit", False),
        (404, "no_host", False),
        (429, "rate_limited", False),
        (502, "host_failed", True),
    ],
)
def test_refusals_say_what_went_wrong(status: int, problem: str, billed: bool) -> None:
    with pytest.raises(ModelError) as caught:
        ask(lambda _: httpx.Response(status, json={"error": {"message": f"bad {KEY}"}}))
    assert (caught.value.problem, caught.value.billed) == (problem, billed)
    assert KEY not in str(caught.value)


@pytest.mark.parametrize(
    "body",
    [
        sse(text("The door ")),  # the connection closes with no finish reason
        sse(text("The "), {"error": {"code": 502, "message": "x"}, "choices": []}),
        sse({"error": {"code": "server_error", "message": "x"}}),
        sse(text("The "), "{not json"),
        sse(text("", "error")),
    ],
)
def test_broken_streams_are_failures_not_short_replies(body: bytes) -> None:
    with pytest.raises(ModelError) as caught:
        ask(lambda _: httpx.Response(200, content=body))
    assert caught.value.problem == "host_failed"


def test_no_connection_is_not_billed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(ModelError) as caught:
        ask(handler)
    assert (caught.value.problem, caught.value.billed) == ("unreachable", False)
