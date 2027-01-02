"""The jobs beside the story: help with writing a move, word lookup, and the chat about the story.

None of them writes to the story. They get what the player has already seen and nothing else, so
they have nothing to give away: no facts that the player's character doesn't know, no notes on how
to play the characters, and no scene plans.
"""

import json
import re
from collections.abc import Mapping, Sequence
from string import Template
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..markup import parse
from ..models.adapter import Message, ModelRequest
from ..models.profiles import Profile
from ..paths import PROMPTS
from ..settings import Choice, Label, Notes, Short, StorySettings, built_in
from ..state.memory import Line
from ..state.replay import State
from ..story.file import OocMessage, Turn
from .check import says_without_words
from .correct import MemoryChange
from .narrate import story_so_far
from .recall import numbered

STORY_CHARACTERS = 24_000
PASSAGE_CHARACTERS = 6_000
ASIDES_SENT = 12

type Draft = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Ideas(BaseModel):
    drafts: Annotated[list[Draft], Field(min_length=2, max_length=4)]


class FleshedOut(BaseModel):
    move: Draft


class Change(BaseModel):
    """What the helper may suggest. The player decides, and code checks it both times."""

    model_config = ConfigDict(extra="forbid")

    length: str | None = None
    description: str | None = None
    guidance: Notes | None = None
    add_tags: list[Short] = []
    remove_tags: list[str] = []
    choices: dict[str, str] = {}
    memory: list[MemoryChange] = []
    """Corrections of what is recorded. They aren't settings, so `apply` leaves them alone."""

    def apply(
        self, settings: StorySettings, offered: tuple[Choice, ...], known: Sequence[Label]
    ) -> StorySettings:
        meanings = {label.name.lower(): label for label in known}
        gone = {name.lower() for name in self.remove_tags}
        kept = [tag for tag in settings.tags if tag.name.lower() not in gone]
        have = {tag.name.lower() for tag in kept}
        added = [
            meanings.get(name.lower(), Label(name=name))
            for name in self.add_tags
            if name.lower() not in have
        ]
        simple = self.model_dump(include={"length", "description", "guidance"}, exclude_none=True)
        asked = {one.id for one in offered}
        merged = {
            **settings.model_dump(),
            **simple,
            "tags": [tag.model_dump() for tag in (*kept, *added)],
            "choices": {
                **settings.choices,
                **{key: value for key, value in self.choices.items() if key in asked},
            },
        }
        return StorySettings.model_validate(merged).check_choices(offered)


def saved_change(saved: Mapping[str, Any]) -> Change:
    """A suggestion from before, without what can no longer be changed."""
    return Change.model_validate({k: v for k, v in saved.items() if k in Change.model_fields})


class AsideAnswer(BaseModel):
    reply: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    change: Change | None = None


def _prompt(name: str, **values: str) -> str:
    return Template((PROMPTS / f"{name}.md").read_text("utf-8")).substitute(values)


def _about(settings: StorySettings) -> str:
    told = settings.character.told()
    return f"\nWho the character is\n{told}\n" if told else ""


def _before(earlier: Sequence[str]) -> str:
    listed = "\n".join(f"- {one}" for one in earlier)
    return f"\nThe player has seen these and wants something else:\n{listed}\n" if listed else ""


def ideas_request(
    profile: Profile, turns: Sequence[Turn], settings: StorySettings, earlier: Sequence[str]
) -> ModelRequest:
    """Different moves to choose from, for a player who has written nothing yet."""
    system = _prompt("ideas", about=_about(settings), before=_before(earlier))
    story = story_so_far(turns, STORY_CHARACTERS)
    return ModelRequest("draft", profile, (Message("system", system), Message("user", story)))


def flesh_out_request(
    profile: Profile,
    turns: Sequence[Turn],
    settings: StorySettings,
    written: str,
    earlier: Sequence[str],
) -> ModelRequest:
    """The player's own move, written out more fully."""
    system = _prompt("flesh_out", about=_about(settings), before=_before(earlier))
    story = story_so_far(turns, STORY_CHARACTERS)
    asked = f"The story so far:\n\n{story}\n\nWhat the player wrote for the next move:\n\n{written}"
    return ModelRequest("draft", profile, (Message("system", system), Message("user", asked)))


def wrong_speech(written: str, fleshed: str) -> str | None:
    """What to say if a spoken line of the player's is missing or changed, or a new one is there."""

    def words(text: str) -> str:
        return f" {' '.join(re.findall(r'\w+', text.replace('\u2019', "'").lower()))} "

    lines = [one.text for one in parse(written) if one.kind == "speech"]
    missing = [line for line in lines if words(line) not in words(fleshed)]
    if missing:
        return "these spoken lines have to stay word for word: " + " / ".join(missing)
    if not lines or says_without_words(written):
        return None  # what was said without quotes may be put in quotes
    said = words(" ".join(lines))
    new = [
        one.text for one in parse(fleshed) if one.kind == "speech" and words(one.text) not in said
    ]
    return "the player didn't write these spoken lines: " + " / ".join(new) if new else None


def lookup_request(profile: Profile, turns: Sequence[Turn], words: str) -> ModelRequest:
    """`turns` ends with the turn that the words are in, so nothing later is given away."""
    passage = story_so_far(turns, PASSAGE_CHARACTERS)
    return ModelRequest(
        "lookup",
        profile,
        (Message("system", _prompt("lookup", passage=passage)), Message("user", words)),
    )


def aside_request(
    profile: Profile,
    turns: Sequence[Turn],
    settings: StorySettings,
    offered: tuple[Choice, ...],
    before: Sequence[OocMessage],
    question: str,
    state: State,
    recorded: Sequence[Line],
) -> ModelRequest:
    def options(choice: Choice, now: str) -> str:
        listed = "; ".join(f'"{one.id}" ({one.name})' for one in choice.options)
        return f'- "{choice.id}" ({choice.name}), now "{now}". One of: {listed}'

    lines = [options(one, getattr(settings, one.id)) for one in built_in().values()]
    lines.append(f'- "guidance", now {json.dumps(settings.guidance, ensure_ascii=False)}')
    lines += [
        f'- in "choices": {options(one, settings.choices.get(one.id, one.default))[2:]}'
        for one in offered
    ]
    labels = [*([settings.genre] if settings.genre else []), *settings.more_genres, *settings.tags]
    system = _prompt(
        "aside",
        settings="\n".join(lines),
        genre=", ".join(label.name for label in labels) or "none chosen",
        keys=", ".join(Change.model_fields),
        recorded=numbered(state, recorded),
    )
    messages = [
        Message("system", system),
        Message("user", f"The story so far:\n\n{story_so_far(turns, STORY_CHARACTERS)}"),
        Message("assistant", '{"reply": "I have read it. What would you like?", "change": null}'),
    ]
    for one in before[-ASIDES_SENT:]:
        if one.author == "player":
            messages.append(Message("user", one.text))
        else:
            messages.append(
                Message(
                    "assistant",
                    json.dumps({"reply": one.text, "change": None}, ensure_ascii=False),
                )
            )
    messages.append(Message("user", question))
    return ModelRequest("aside", profile, tuple(messages))
