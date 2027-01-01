"""What the engine expects from any model, real or fake."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Literal, Protocol

from .profiles import Profile


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class ModelRequest:
    job: str
    profile: Profile
    messages: tuple[Message, ...]
    saw_hidden: bool = False
    json: bool = False
    ages: str = ""
    """Recorded signs that somebody in the story is under 18, for the rule on minors."""
    # How many times this was asked before. Only the practice model looks at it.
    attempt: int = 0


@dataclass(frozen=True)
class Delta:
    text: str


@dataclass(frozen=True)
class Finished:
    reason: Literal["stop", "length"]
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    host: str | None = None


Problem = Literal[
    "no_key",
    "key_unreadable",
    "key_rejected",
    "no_credit",
    "no_host",
    "rate_limited",
    "refused",
    "fixed_rule",
    "unchecked",
    "bad_answer",
    "unreachable",
    "too_slow",
    "host_failed",
    "empty_reply",
    "spending_limit",
]


class ModelError(Exception):
    """A call that failed. `billed` is False only when no model can have started work."""

    def __init__(self, problem: Problem, detail: str = "", *, billed: bool = True) -> None:
        super().__init__(f"{problem}: {detail}" if detail else problem)
        self.problem: Problem = problem
        self.billed = billed


class ModelClient(Protocol):
    def stream(self, request: ModelRequest) -> AsyncGenerator[Delta | Finished]: ...

    async def close(self) -> None: ...
