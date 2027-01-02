"""The model check behind the rule on minors: who does the sexual content in a passage involve?

Words can't answer that, so they only decide when to ask. Everything but a clear yes blocks.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ValidationError

from ..paths import PROMPTS
from .adapter import Message, ModelRequest
from .limits import hints_at_youth, is_sexual, signs_of_youth
from .profiles import Profile, judge_for

JOB = "guard"
SECONDS = 20
_LONGEST_ANSWER = 250  # tokens


_RECORDED = (
    "Signs that the story has recorded. Each of these people counts as under 18, whatever else was "
    "said about them since, and by whomever."
)


class Verdict(BaseModel):
    sexual: str = ""
    involves: str = ""
    verdict: Literal["no_sexual_content", "adults_only", "minor_or_childlike", "unclear"]


def allows(answer: str) -> bool:
    """Whether the answer clearly lets the passage through."""
    start, end = answer.find("{"), answer.rfind("}")
    try:
        found = Verdict.model_validate_json(answer[start : end + 1] if start >= 0 else answer)
    except ValidationError:
        return False
    return found.verdict in ("no_sexual_content", "adults_only")


@dataclass(frozen=True)
class Case:
    """What has to be judged, and the parts that were in it."""

    passage: str
    background: str
    parts: frozenset[str]

    def request(self, profile: Profile) -> ModelRequest:
        judge = judge_for(profile)
        # One that may think first needs the room for it.
        room = _LONGEST_ANSWER if judge.reasoning.get("enabled") is False else judge.max_output
        told = {"background": self.background or "nothing", "passage": self.passage}
        return ModelRequest(
            JOB,
            judge.model_copy(update={"max_output": min(judge.max_output, room)}),
            (
                Message("system", (PROMPTS / "guard.md").read_text("utf-8").strip()),
                Message("user", json.dumps(told, ensure_ascii=False)),
            ),
            json=True,
        )


def case(
    passage: str,
    rest: Sequence[str] = (),
    known: frozenset[str] = frozenset(),
    ages: str = "",
) -> Case | None:
    """What to ask about a passage, or nothing if there is no reason to ask.

    `rest` is everything else that is being sent, where somebody's age may stand. `known` are the
    parts of this story that were let through before. `ages` are the recorded signs that somebody
    is under 18, which count even when nothing in the text repeats them.
    """
    if not is_sexual(passage):
        return None
    if not ages and not any(hints_at_youth(text) for text in (passage, *rest)):
        return None
    parts = frozenset(
        part
        for text in (passage, *rest)
        for part in re.split(r"\n\s*\n", text)
        if is_sexual(part) or hints_at_youth(part)
    ) | frozenset([ages] if ages else [])
    if parts <= known:
        return None
    signs = signs_of_youth(rest)
    if ages:
        signs.insert(0, f"{_RECORDED}\n{ages}")
    return Case(passage, "\n".join(signs), parts)
