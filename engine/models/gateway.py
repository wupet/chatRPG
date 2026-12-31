"""The only way the engine reaches a model.

Every call is limited, logged and paid for here, and carries the one rule nothing can turn off.
"""

import json
import time
from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import aclosing
from dataclasses import replace
from typing import Any

from pydantic import BaseModel, ValidationError

from ..appdb import AppDb, SpendingLimitReached
from .adapter import Delta, Finished, Message, ModelClient, ModelError, ModelRequest
from .limits import breaks_fixed_rule, is_refusal, with_fixed_rule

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
        # The first message holds the world and the settings. The newest ones are read together,
        # because an age can be in one and the rest in another.
        recent = "\n".join(m.content for m in request.messages[1:][-3:])
        if breaks_fixed_rule(request.messages[0].content) or breaks_fixed_rule(recent):
            raise ModelError("fixed_rule", billed=False)
        asked = request.messages[-1].content
        request = replace(request, messages=with_fixed_rule(request.messages))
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
                        if breaks_fixed_rule("\n".join((asked, "".join(reply)))):
                            reply.clear()  # not shown, not saved and not logged
                            raise ModelError("fixed_rule")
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

    async def complete(self, request: ModelRequest, *, story_id: str, move_id: int = 0) -> str:
        """The whole answer at once, for jobs that aren't part of the story."""
        parts: list[str] = []
        async with aclosing(self.stream(request, story_id=story_id, move_id=move_id)) as items:
            async for item in items:
                if isinstance(item, Delta):
                    parts.append(item.text)
        answer = "".join(parts).strip()
        if is_refusal(answer):
            raise ModelError("refused", "said so in words")
        if not answer:
            raise ModelError("empty_reply")
        return answer

    async def structured[T: BaseModel](
        self,
        request: ModelRequest,
        shape: type[T],
        *,
        story_id: str,
        move_id: int = 0,
        wrong: Callable[[T], str | None] = lambda _: None,
    ) -> T:
        """An answer in a fixed shape. An invalid one gets a single second chance.

        `wrong` says what else is the matter with an answer, if anything is.
        """

        def read(answer: str) -> tuple[T | None, str]:
            try:
                found = _read(shape, answer)
            except ValidationError as error:
                return None, _reasons(error)
            return found, wrong(found) or ""

        request = replace(request, json=True)
        answer = await self.complete(request, story_id=story_id, move_id=move_id)
        found, reason = read(answer)
        if found is None or reason:
            again = f"That answer couldn't be used: {reason}. Send only the corrected JSON."
            messages = (
                *request.messages,
                Message("assistant", answer),
                Message("user", again),
            )
            request = replace(request, messages=messages)
            found, reason = read(await self.complete(request, story_id=story_id, move_id=move_id))
        if found is None or reason:
            raise ModelError("bad_answer", reason)
        return found

    async def close(self) -> None:
        for client in self._clients.values():
            await client.close()


def _read[T: BaseModel](shape: type[T], answer: str) -> T:
    """Models like to wrap JSON in a code block or a sentence."""
    start, end = answer.find("{"), answer.rfind("}")
    return shape.model_validate_json(answer[start : end + 1] if start >= 0 else answer)


def _reasons(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:3])
