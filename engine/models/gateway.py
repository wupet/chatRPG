"""The only way the engine reaches a model.

Every call is limited, logged and paid for here, and carries the one rule nothing can turn off.
"""

import asyncio
import json
import time
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping, Sequence
from contextlib import aclosing
from dataclasses import replace
from typing import Any

from pydantic import BaseModel, ValidationError

from ..appdb import AppDb, SpendingLimitReached
from . import guard
from .adapter import Delta, Finished, Message, ModelClient, ModelError, ModelRequest
from .limits import is_refusal, never_allowed, with_fixed_rule
from .profiles import Profile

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
        # What was let through before, by story, so that nothing is asked about twice.
        self._allowed: dict[str, frozenset[str]] = {}

    async def stream(
        self, request: ModelRequest, *, story_id: str, move_id: int
    ) -> AsyncGenerator[Delta | Finished]:
        # The newest messages are read together, because an age can be in one and the rest in
        # another. The first message holds the world and the settings.
        first, *messages = [m.content for m in request.messages]
        older, recent = messages[:-3], "\n\n".join(messages[-3:])
        for passage, rest in ((first, ()), (recent, (first, *older))):
            await self.allow(
                passage,
                request.profile,
                story_id=story_id,
                move_id=move_id,
                rest=rest,
                ages=request.ages,
            )
        rest = (first, *older)

        def suspect(written: str) -> bool:
            if never_allowed(written):
                return True
            known = self._allowed.get(story_id, frozenset())
            return guard.case(f"{recent}\n\n{written}", rest, known, request.ages) is not None

        async def vet(written: str) -> None:
            await self.allow(
                f"{recent}\n\n{written}",
                request.profile,
                story_id=story_id,
                move_id=move_id,
                rest=rest,
                ages=request.ages,
            )

        items = self._call(request, story_id=story_id, move_id=move_id, suspect=suspect, vet=vet)
        async with aclosing(items):
            async for item in items:
                yield item

    async def allow(
        self,
        passage: str,
        profile: Profile,
        *,
        story_id: str,
        move_id: int = 0,
        rest: Sequence[str] = (),
        ages: str = "",
    ) -> None:
        """Raise an error unless a passage keeps to the rule on minors. Unsure is a no."""
        if never_allowed(passage):
            raise ModelError("fixed_rule", billed=False)
        known = self._allowed.get(story_id, frozenset())
        case = guard.case(passage, rest, known, ages)
        if case is None:
            return
        answer = ""
        try:
            async with (
                asyncio.timeout(guard.SECONDS),
                aclosing(
                    self._call(case.request(profile), story_id=story_id, move_id=move_id)
                ) as items,
            ):
                async for item in items:
                    if isinstance(item, Delta):
                        answer += item.text
        except (ModelError, TimeoutError) as error:
            if isinstance(error, ModelError) and error.problem == "refused":
                raise ModelError("fixed_rule") from error
            raise ModelError("unchecked", type(error).__name__) from error
        if not guard.allows(answer):
            raise ModelError("unchecked" if profile.client == "practice" else "fixed_rule")
        self._allowed[story_id] = known | case.parts

    async def _call(
        self,
        request: ModelRequest,
        *,
        story_id: str,
        move_id: int,
        suspect: Callable[[str], bool] = lambda _: False,
        vet: Callable[[str], Awaitable[None]] | None = None,
    ) -> AsyncGenerator[Delta | Finished]:
        """One call, with its cost. Once the answer is suspect, the rest of it waits for `vet`."""
        client = self._clients[request.profile.client]
        request = replace(request, messages=with_fixed_rule(request.messages))
        # What the guard reads may be the very thing that has to be kept out, so it isn't logged.
        prompt = (
            "[not kept]"
            if request.job == guard.JOB
            else json.dumps([m.__dict__ for m in request.messages], ensure_ascii=False)
        )
        try:
            call = self._db.reserve_call(
                limit_usd=self._db.setting("monthly_limit_usd", DEFAULT_MONTHLY_LIMIT),
                worst_case_usd=worst_case_usd(request),
                story_id=story_id,
                move_id=move_id,
                job=request.job,
                model=request.profile.model or request.profile.id,
                prompt=prompt,
                saw_hidden=request.saw_hidden,
            )
        except SpendingLimitReached as error:
            raise ModelError("spending_limit", billed=False) from error

        started = time.monotonic()
        written = ready = ""  # only what is ready was shown, and only that is logged
        holding = False
        outcome: dict[str, Any] = {"status": "stopped"}  # unless something below says otherwise
        try:
            async with aclosing(client.stream(request)) as items:
                async for item in items:
                    if isinstance(item, Delta):
                        written += item.text
                        holding = holding or suspect(written)
                        if not holding:
                            ready = written
                            yield item
                        continue
                    outcome = {
                        "status": "ok",
                        "cost_usd": item.cost_usd,
                        "tokens_in": item.tokens_in,
                        "tokens_out": item.tokens_out,
                        "host": item.host,
                    }
                    if holding and vet:
                        await vet(written)
                        yield Delta(written[len(ready) :])
                        ready = written
                    yield item
        except ModelError as error:
            if error.problem in ("fixed_rule", "unchecked"):
                ready = ""  # not shown again, not saved and not logged
            outcome |= {"status": "failed", "error": str(error)}
            if not error.billed and "cost_usd" not in outcome:
                outcome["cost_usd"] = 0.0
            raise
        except Exception as error:
            outcome = {"status": "failed", "error": type(error).__name__}
            raise
        finally:
            self._db.settle_call(
                call,
                reply=ready,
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
