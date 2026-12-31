"""The scene plan: a short call before narration that decides what the reply is about.

The narrator writes from its first word on without thinking ahead, so somebody has to. The plan is
saved with the reply. The next one starts from the matters it left open, and undo and branches
bring the right ones back.
"""

from collections.abc import Sequence
from dataclasses import replace
from string import Template
from typing import Annotated

from pydantic import BaseModel, StringConstraints, ValidationError

from ..models.adapter import Message, ModelRequest
from ..models.profiles import Profile
from ..paths import PROMPTS
from ..state.replay import State
from ..story.file import Move, Turn
from .narrate import about_the_story, as_told, story_so_far

STORY_CHARACTERS = 30_000
LONGEST_PLAN = 900  # tokens

type Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]


class Person(BaseModel):
    name: Note
    wants: Note = ""


class ScenePlan(BaseModel):
    open: list[Note] = []
    thread: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
    changes: list[Note] = []
    people: list[Person] = []
    explain: list[Note] = []
    new: Note = ""

    def told(self) -> str:
        """The plan as the narrator reads it."""
        lines = [f"This reply is about: {self.thread}"]
        if self.changes:
            steps = " ".join(f"({n}) {one}" for n, one in enumerate(self.changes[:4], start=1))
            lines.append(f"What happens, in order: {steps}")
        if self.people:
            wants = "; ".join(
                f"{one.name}: {one.wants}" if one.wants else one.name for one in self.people[:4]
            )
            lines.append(f"Who matters now, and what they want: {wants}")
        if self.explain:
            lines.append(f"Make sure the reader learns or remembers: {' '.join(self.explain[:4])}")
        lines.append(f"New: {self.new}" if self.new else "New people, places or problems: none.")
        return "\n".join(lines)


def read_plan(saved: str | None) -> ScenePlan | None:
    if not saved:
        return None
    try:
        return ScenePlan.model_validate_json(saved)
    except ValidationError:  # from a version that planned differently
        return None


def plan_request(profile: Profile, state: State, turns: Sequence[Turn], move: Move) -> ModelRequest:
    system = Template((PROMPTS / "plan.md").read_text("utf-8")).substitute(
        about=about_the_story(state)
    )
    last = read_plan(turns[-1].plan)
    asked = [
        f"The story so far:\n\n{story_so_far(turns, STORY_CHARACTERS)}",
        "Open after the last plan:\n" + "\n".join(f"- {one}" for one in last.open)
        if last and last.open
        else "",
        f"The player's move now:\n{as_told(move.raw_input, move.kind)}",
        f"They asked for this in the new version of the reply: {move.note}" if move.note else "",
    ]
    return ModelRequest(
        "plan",
        brief(profile, LONGEST_PLAN),
        (Message("system", system), Message("user", "\n\n".join(part for part in asked if part))),
    )


def brief(profile: Profile, tokens: int) -> Profile:
    """A lower limit for a short answer, unless the model thinks first and needs the room."""
    if profile.reasoning.get("enabled") is False:
        return replace(profile, max_output=min(tokens, profile.max_output))
    return profile
