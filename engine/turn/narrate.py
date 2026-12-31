"""Builds the narrator's prompt. Hidden facts never get this far."""

from collections.abc import Sequence
from dataclasses import dataclass
from string import Template

from ..models.adapter import Message, ModelRequest
from ..models.profiles import Profile
from ..paths import PROMPTS
from ..state.replay import State
from ..story.file import Turn

# About 30,000 tokens of story. Older turns drop out in blocks, so that the start of the prompt
# stays the same from turn to turn and hosts can reuse their cache of it.
HISTORY_CHARACTERS = 120_000
DROP_BLOCK = 20


@dataclass(frozen=True)
class NarratorPrompt:
    request: ModelRequest
    facts_given: list[str]


def build(profile: Profile, state: State, turns: Sequence[Turn], move: str) -> NarratorPrompt:
    facts = state.visible_details()
    system = Template((PROMPTS / "narrator.md").read_text("utf-8")).substitute(
        style=state.settings.get("style", ""),
        facts="\n".join(f"- {fact.text}" for fact in facts) or "- None recorded yet.",
    )
    opening, *rest = turns
    messages = [
        Message("system", system),
        Message("user", "Begin the story."),
        Message("assistant", opening.reply),
    ]
    for turn in _recent(rest):
        messages.append(Message("user", turn.player_input or "Continue."))
        messages.append(Message("assistant", turn.reply))
    messages.append(Message("user", move))
    return NarratorPrompt(
        ModelRequest(job="narrator", profile=profile, messages=tuple(messages)),
        [fact.fact_id for fact in facts],
    )


def _recent(turns: Sequence[Turn]) -> Sequence[Turn]:
    start = 0
    while (
        len(turns) - start > DROP_BLOCK
        and sum(len(t.reply) + len(t.player_input or "") for t in turns[start:])
        > HISTORY_CHARACTERS
    ):
        start += DROP_BLOCK
    return turns[start:]


_CLOSERS = "\"'”\u2019)"


def finish_at_sentence(text: str) -> str:
    """Drop the half sentence left when a reply hits the length limit."""
    for index in range(len(text) - 1, -1, -1):
        if text[index] in ".!?…":
            end = index + 1
            while end < len(text) and text[end] in _CLOSERS:
                end += 1
            return text[:end]
    return text
