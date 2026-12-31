"""The only way the engine reaches a model. Every call is limited, logged and paid for here."""

import json
import time
from collections.abc import AsyncGenerator, Mapping
from contextlib import aclosing
from typing import Any

from ..appdb import AppDb, SpendingLimitReached
from .adapter import Delta, Finished, ModelClient, ModelError, ModelRequest

DEFAULT_MONTHLY_LIMIT = 10.0


def worst_case_usd(request: ModelRequest) -> float:
    """More than the call can cost: a token is never shorter than one byte."""
    profile = request.profile
    if profile.ceiling_in is None or profile.ceiling_out is None:
        raise ModelError("spending_limit", "no known price", billed=False)
    prompt_tokens = sum(len(m.content.encode()) + 32 for m in request.messages)
    return (prompt_tokens * profile.ceiling_in + profile.max_output * profile.ceiling_out) / 1e6


class Gateway:
    def __init__(self, clients: Mapping[str, ModelClient], app_db: AppDb) -> None:
        self._clients = clients
        self._db = app_db

    async def stream(
        self, request: ModelRequest, *, story_id: str, move_id: int
    ) -> AsyncGenerator[Delta | Finished]:
        client = self._clients[request.profile.client]
        try:
            call = self._db.reserve_call(
                limit_usd=self._db.setting("monthly_limit_usd", DEFAULT_MONTHLY_LIMIT),
                worst_case_usd=worst_case_usd(request),
                story_id=story_id,
                move_id=move_id,
                job=request.job,
                model=request.profile.model or request.profile.id,
                prompt=json.dumps([m.__dict__ for m in request.messages], ensure_ascii=False),
                saw_hidden=request.saw_hidden,
            )
        except SpendingLimitReached as error:
            raise ModelError("spending_limit", billed=False) from error

        started = time.monotonic()
        reply: list[str] = []
        outcome: dict[str, Any] = {"status": "stopped"}  # unless something below says otherwise
        try:
            async with aclosing(client.stream(request)) as items:
                async for item in items:
                    if isinstance(item, Delta):
                        reply.append(item.text)
                    else:
                        outcome = {
                            "status": "ok",
                            "cost_usd": item.cost_usd,
                            "tokens_in": item.tokens_in,
                            "tokens_out": item.tokens_out,
                            "host": item.host,
                        }
                    yield item
        except ModelError as error:
            outcome = {"status": "failed", "error": str(error)}
            if not error.billed:
                outcome["cost_usd"] = 0.0
            raise
        except Exception as error:
            outcome = {"status": "failed", "error": type(error).__name__}
            raise
        finally:
            self._db.settle_call(
                call,
                reply="".join(reply),
                duration_ms=round((time.monotonic() - started) * 1000),
                **outcome,
            )

    async def close(self) -> None:
        for client in self._clients.values():
            await client.close()
